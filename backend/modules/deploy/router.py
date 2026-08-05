"""配置下发模块路由"""
import json
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from core.database import get_async_session
from core.dependencies import get_current_user, require_role
from core.logger import get_logger
from modules.deploy.service import DeployService
from modules.deploy.config_template_engine import ConfigTemplateEngine, TemplateRenderError
from modules.deploy.config_verifier import ConfigVerifier
from modules.deploy.models import DeployBatch, DeployTask, DeployStatus, ChangeLevel, ConfigTemplate, ConfigVersion
from modules.deploy.schemas import (
    DeployRequest, DeployResponse, TemplateCreate, TemplateResponse,
    ConfigVersionResponse, VerifyBatchRequest, TemplateRenderRequest,
    TemplateValidateRequest, ConfigValidateRequest, DeployConfirmRequest, DeployBatchCreateRequest, SnapshotCaptureRequest,
)
from modules.deploy.vrp_validator import VRPValidator
from modules.auth.service import AuditService
from modules.auth.models import AuditLog
from modules.device.models import Device
from core.exceptions import DeviceLockError
from modules.deploy.schemas import ExecuteResponse

logger = get_logger("deploy")
router = APIRouter(tags=["配置下发"])


@router.post("/deploy/batches")
async def create_deploy_batch(
    data: DeployBatchCreateRequest,
    db: AsyncSession = Depends(get_async_session),
    current_user: dict = Depends(require_role("admin", "user")),
):
    """创建具名配置任务；每个设备配置为独立待确认执行项。"""
    try:
        return await DeployService.create_batch(
            db,
            name=data.name,
            description=data.description,
            source=data.source,
            planned_at=data.planned_at,
            items=data.items,
            engine=data.engine,
            operator_id=current_user["user_id"],
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))


def _task_stage(task: DeployTask) -> str:
    if task.status == DeployStatus.SUCCESS:
        return "success"
    if task.status in {DeployStatus.FAILED, DeployStatus.ROLLED_BACK, DeployStatus.CANCELLED}:
        return "failed"
    if task.status == DeployStatus.DEPLOYING:
        return "deploying"
    if task.status == DeployStatus.VERIFYING:
        return "readback"
    if task.status == DeployStatus.CONFIRMED:
        return "waiting"
    return "pending"


@router.get("/deploy/batches")
async def list_deploy_batches(
    db: AsyncSession = Depends(get_async_session),
    current_user: dict = Depends(get_current_user),
):
    batches = (await db.execute(select(DeployBatch).order_by(DeployBatch.created_at.desc()))).scalars().all()
    return [
        {"id": batch.id, "name": batch.name, "source": batch.source, "planned_at": batch.planned_at,
         "created_at": batch.created_at, "operator_id": batch.operator_id}
        for batch in batches
    ]


@router.get("/deploy/batches/{batch_id}")
async def get_deploy_batch(
    batch_id: int,
    db: AsyncSession = Depends(get_async_session),
    current_user: dict = Depends(get_current_user),
):
    batch = await db.get(DeployBatch, batch_id)
    if not batch:
        raise HTTPException(status_code=404, detail="任务不存在")
    tasks = (await db.execute(
        select(DeployTask).where(DeployTask.batch_id == batch.id).order_by(DeployTask.id)
    )).scalars().all()
    stages = [_task_stage(task) for task in tasks]
    return {
        "id": batch.id,
        "name": batch.name,
        "description": batch.description,
        "source": batch.source,
        "planned_at": batch.planned_at,
        "created_at": batch.created_at,
        "summary": {
            "total": len(tasks), "pending": sum(stage == "pending" for stage in stages),
            "running": sum(stage in {"deploying", "readback"} for stage in stages),
            "success": sum(stage == "success" for stage in stages), "failed": sum(stage == "failed" for stage in stages),
        },
        "items": [
            {
                "id": task.id, "device_id": task.device_id, "config_content": task.config_content,
                "status": task.status.value, "stage": _task_stage(task),
                "links": {
                    "change_log": f"/config-versions?tab=logs&task_id={task.id}",
                    "snapshot": f"/config-versions?tab=snapshots&task_id={task.id}",
                    "compare": f"/config-versions?tab=compare&task_id={task.id}",
                },
            }
            for task in tasks
        ],
    }


@router.get("/deploy/change-logs")
async def list_deploy_change_logs(task_id: int | None = None, db: AsyncSession = Depends(get_async_session), current_user: dict = Depends(get_current_user)):
    query = select(AuditLog).where(AuditLog.module == "deploy")
    if task_id:
        query = query.where(AuditLog.resource_id == str(task_id))
    logs = (await db.execute(query.order_by(AuditLog.created_at.desc()))).scalars().all()
    return [{"id": log.id, "task_id": log.resource_id, "action": log.action, "result": log.result, "created_at": log.created_at, "detail": log.detail} for log in logs]


@router.post("/deploy", response_model=DeployResponse)
async def create_deploy(data: DeployRequest, db: AsyncSession = Depends(get_async_session), current_user: dict = Depends(require_role("admin", "user"))):
    """创建配置下发任务"""
    try:
        change_level = ChangeLevel(data.change_level)
        result = await DeployService.create_pending_tasks(
            db, data.device_ids, data.config_content, data.template_id,
            change_level, data.engine, current_user["user_id"]
        )
        return result
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))


@router.post("/deploy/tasks/{task_id}/confirm")
async def confirm_deploy_task(task_id: int, data: DeployConfirmRequest, db: AsyncSession = Depends(get_async_session), current_user: dict = Depends(get_current_user)):
    try:
        task = await DeployService.confirm_task(db, task_id, current_user, data.risk_confirm)
        return {"task_id": task.id, "status": task.status.value}
    except DeviceLockError as exc:
        raise HTTPException(status_code=409, detail=str(exc))
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))


@router.post("/deploy/tasks/{task_id}/execute", response_model=ExecuteResponse)
async def execute_deploy_task(
    task_id: int,
    db: AsyncSession = Depends(get_async_session),
    current_user: dict = Depends(get_current_user),
):
    """执行已确认且持锁的任务；默认模拟执行。"""
    try:
        result = await DeployService.execute_task(db, task_id, current_user)
        return result
    except ValueError as exc:
        detail = str(exc)
        status = 409 if "锁" in detail or "状态" in detail else 422
        raise HTTPException(status_code=status, detail=detail)


@router.get("/deploy/tasks")
async def list_deploy_tasks(status: str = None, db: AsyncSession = Depends(get_async_session), current_user: dict = Depends(get_current_user)):
    """获取下发任务列表"""
    query = select(DeployTask)
    if status:
        query = query.where(DeployTask.status == DeployStatus(status))
    result = await db.execute(query.order_by(DeployTask.created_at.desc()))
    return [{"id": t.id, "transaction_id": t.transaction_id, "device_id": t.device_id, "status": t.status.value, "engine": t.engine, "change_level": t.change_level.value, "error_message": t.error_message, "created_at": t.created_at.isoformat()} for t in result.scalars().all()]


@router.get("/deploy/tasks/{task_id}")
async def get_deploy_task(task_id: int, db: AsyncSession = Depends(get_async_session), current_user: dict = Depends(get_current_user)):
    """获取下发任务详情"""
    task = await db.get(DeployTask, task_id)
    if not task:
        raise HTTPException(status_code=404, detail="任务不存在")
    return {
        "id": task.id, "transaction_id": task.transaction_id, "device_id": task.device_id,
        "status": task.status.value, "engine": task.engine, "config_content": task.config_content,
        "result_output": task.result_output, "error_message": task.error_message,
        "backup_config": task.backup_config, "verified": task.verified, "verify_diff": task.verify_diff,
        "created_at": task.created_at.isoformat()
    }


@router.get("/config-versions", response_model=list[ConfigVersionResponse])
async def list_config_versions(device_id: int = None, db: AsyncSession = Depends(get_async_session), current_user: dict = Depends(get_current_user)):
    """获取配置版本列表"""
    query = select(ConfigVersion)
    if device_id:
        query = query.where(ConfigVersion.device_id == device_id)
    result = await db.execute(query.order_by(ConfigVersion.created_at.desc()))
    return result.scalars().all()


@router.post("/config-versions/capture")
async def capture_config_versions(data: SnapshotCaptureRequest, db: AsyncSession = Depends(get_async_session), current_user: dict = Depends(require_role("admin", "user"))):
    try:
        return await DeployService.capture_snapshots(db, data.device_ids, current_user["user_id"])
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))


@router.post("/config-templates", response_model=TemplateResponse)
async def create_template(data: TemplateCreate, db: AsyncSession = Depends(get_async_session), current_user: dict = Depends(get_current_user)):
    """创建配置模板"""
    errors = ConfigTemplateEngine().validate_variables(data.content, data.variables)
    if errors:
        raise HTTPException(status_code=422, detail="; ".join(errors))
    template = ConfigTemplate(name=data.name, description=data.description, content=data.content, variables=data.variables, category=data.category, created_by=current_user["user_id"])
    db.add(template)
    await db.commit()
    await db.refresh(template)
    detail = json.dumps({"template_name": template.name, "variable_names": sorted((data.variables or {}).keys())}, ensure_ascii=False)[:1000]
    await AuditService.log(db, current_user["user_id"], current_user.get("username", ""), "deploy", "template_created", "config_template", str(template.id), {"summary": detail})
    return template


@router.get("/config-templates", response_model=list[TemplateResponse])
async def list_templates(db: AsyncSession = Depends(get_async_session), current_user: dict = Depends(get_current_user)):
    """获取配置模板列表"""
    result = await db.execute(select(ConfigTemplate).order_by(ConfigTemplate.created_at.desc()))
    return result.scalars().all()


@router.post("/deploy/validate")
async def validate_config(data: ConfigValidateRequest, current_user: dict = Depends(get_current_user)):
    """校验配置内容"""
    return VRPValidator().assess(data.config_content, data.device_model)


@router.get("/config-versions/compare")
async def compare_versions(version1: int, version2: int, db: AsyncSession = Depends(get_async_session), current_user: dict = Depends(get_current_user)):
    """对比两个配置版本"""
    v1 = await db.get(ConfigVersion, version1)
    v2 = await db.get(ConfigVersion, version2)
    if not v1 or not v2:
        raise HTTPException(status_code=404, detail="版本不存在")
    return {
        "diff": ConfigVerifier.compare(v1.config_snapshot, v2.config_snapshot),
        "version1": {
            "id": v1.id,
            "version_number": v1.version_number,
            "config_snapshot": v1.config_snapshot,
            "created_at": v1.created_at.isoformat()
        },
        "version2": {
            "id": v2.id,
            "version_number": v2.version_number,
            "config_snapshot": v2.config_snapshot,
            "created_at": v2.created_at.isoformat()
        }
    }


@router.post("/config-versions/{version_id}/rollback")
async def rollback_version(version_id: int, db: AsyncSession = Depends(get_async_session), current_user: dict = Depends(get_current_user)):
    """旧版本回滚入口在阶段4中禁用，避免绕过当前任务的锁和授权校验。"""
    raise HTTPException(status_code=409, detail="请通过受控部署任务验证流程执行回滚")


# ── P3-D2: 事务下发 + SSE + 验证 + 模板引擎 ──────────────────────────


@router.post("/deploy/transaction", response_model=DeployResponse)
async def create_transaction_deploy(
    data: DeployRequest,
    db: AsyncSession = Depends(get_async_session),
    current_user: dict = Depends(require_role("admin", "user")),
):
    """旧事务下发入口在阶段4中禁用，避免绕过确认、写锁和服务端模拟开关。"""
    raise HTTPException(status_code=409, detail="请使用受控部署任务流程")


@router.post("/deploy/transaction/stream")
async def stream_deploy_progress(
    data: DeployRequest,
    db: AsyncSession = Depends(get_async_session),
    current_user: dict = Depends(require_role("admin", "user")),
):
    """旧事务SSE入口同样禁用，防止以流式接口绕过受控部署链路。"""
    raise HTTPException(status_code=409, detail="请使用受控部署任务流程")


@router.post("/deploy/tasks/{task_id}/verify")
async def verify_deploy_task(
    task_id: int,
    db: AsyncSession = Depends(get_async_session),
    current_user: dict = Depends(get_current_user),
):
    """验证单个下发任务的配置一致性（双写验证）"""
    try:
        return await DeployService.verify_task(db, task_id, current_user)
    except ValueError as e:
        detail = str(e)
        raise HTTPException(status_code=409 if "锁" in detail or "状态" in detail else 422, detail=detail)


@router.post("/deploy/tasks/verify-batch")
async def verify_deploy_batch(
    data: VerifyBatchRequest,
    db: AsyncSession = Depends(get_async_session),
    current_user: dict = Depends(get_current_user),
):
    """批量验证下发任务"""
    return [await DeployService.verify_task(db, task_id, current_user) for task_id in data.task_ids]


@router.post("/config-templates/render")
async def render_template(
    data: TemplateRenderRequest,
    db: AsyncSession = Depends(get_async_session),
    current_user: dict = Depends(get_current_user),
):
    """渲染配置模板"""
    engine = ConfigTemplateEngine()
    valid, errors = engine.validate_template(data.content)
    if not valid:
        raise HTTPException(status_code=422, detail=errors)

    errors = engine.validate_variables(data.content, data.declarations, data.variables)
    if errors:
        raise HTTPException(status_code=422, detail="; ".join(errors))

    try:
        rendered = engine.render(data.content, data.variables)
        detail = json.dumps({"variable_names": engine.extract_variables(data.content)}, ensure_ascii=False)[:1000]
        await AuditService.log(db, current_user["user_id"], current_user.get("username", ""), "deploy", "template_previewed", "config_template", None, {"summary": detail})
        return {"rendered": rendered, "variables_used": engine.extract_variables(data.content), "validation_errors": []}
    except TemplateRenderError as e:
        raise HTTPException(status_code=422, detail=str(e))


@router.post("/config-templates/validate")
async def validate_template(
    data: TemplateValidateRequest,
    current_user: dict = Depends(get_current_user),
):
    """校验模板语法"""
    engine = ConfigTemplateEngine()
    valid, errors = engine.validate_template(data.content)
    variables = engine.extract_variables(data.content) if valid else []
    return {"valid": valid, "errors": errors, "variables": variables}
