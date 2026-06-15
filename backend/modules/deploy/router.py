"""配置下发模块路由"""
import json
from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from core.database import get_async_session
from core.dependencies import get_current_user, require_role
from core.logger import get_logger
from modules.deploy.service import DeployService
from modules.deploy.deploy_transaction import DeployTransactionManager
from modules.deploy.config_verifier import ConfigVerifier
from modules.deploy.config_template_engine import ConfigTemplateEngine, TemplateRenderError
from modules.deploy.models import DeployTask, DeployStatus, ChangeLevel, ConfigTemplate, ConfigVersion
from modules.deploy.schemas import (
    DeployRequest, DeployResponse, TemplateCreate, TemplateResponse,
    ConfigVersionResponse, VerifyBatchRequest, TemplateRenderRequest,
    TemplateValidateRequest, ConfigValidateRequest,
)
from modules.deploy.vrp_validator import VRPValidator
from modules.device.models import Device
from modules.device.service import DeviceService

logger = get_logger("deploy")
router = APIRouter(tags=["配置下发"])


@router.post("/deploy", response_model=DeployResponse)
async def create_deploy(data: DeployRequest, db: AsyncSession = Depends(get_async_session), current_user: dict = Depends(require_role("admin", "user"))):
    """创建配置下发任务"""
    try:
        change_level = ChangeLevel(data.change_level)
        result = await DeployService.create_deploy_task(
            db, data.device_ids, data.config_content, data.template_id,
            change_level, data.engine, current_user["user_id"]
        )
        return result
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))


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


@router.post("/config-templates", response_model=TemplateResponse)
async def create_template(data: TemplateCreate, db: AsyncSession = Depends(get_async_session), current_user: dict = Depends(get_current_user)):
    """创建配置模板"""
    template = ConfigTemplate(name=data.name, description=data.description, content=data.content, variables=data.variables, category=data.category, created_by=current_user["user_id"])
    db.add(template)
    await db.commit()
    await db.refresh(template)
    return template


@router.get("/config-templates", response_model=list[TemplateResponse])
async def list_templates(db: AsyncSession = Depends(get_async_session), current_user: dict = Depends(get_current_user)):
    """获取配置模板列表"""
    result = await db.execute(select(ConfigTemplate).order_by(ConfigTemplate.created_at.desc()))
    return result.scalars().all()


@router.post("/deploy/validate")
async def validate_config(data: ConfigValidateRequest, current_user: dict = Depends(get_current_user)):
    """校验配置内容"""
    validator = VRPValidator()
    results = validator.validate(data.config_content, data.device_model)
    failures = [r for r in results if not r["passed"]]
    return {
        "valid": len(failures) == 0,
        "errors": [f["message"] for f in failures],
        "details": results
    }


@router.get("/config-versions/compare")
async def compare_versions(version1: int, version2: int, db: AsyncSession = Depends(get_async_session), current_user: dict = Depends(get_current_user)):
    """对比两个配置版本"""
    v1 = await db.get(ConfigVersion, version1)
    v2 = await db.get(ConfigVersion, version2)
    if not v1 or not v2:
        raise HTTPException(status_code=404, detail="版本不存在")
    return {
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
    """回滚到指定配置版本"""
    version = await db.get(ConfigVersion, version_id)
    if not version:
        raise HTTPException(status_code=404, detail="版本不存在")

    # 获取设备信息
    device = await db.get(Device, version.device_id)
    if not device:
        raise HTTPException(status_code=404, detail="设备不存在")

    try:
        # 执行回滚
        credentials = await DeviceService.get_device_credentials(device)
        from engines.netmiko_exec import NetmikoExecutor
        executor = NetmikoExecutor(
            host=device.mgmt_ip,
            username=credentials["username"],
            password=credentials["password"]
        )
        await executor.connect()
        try:
            await executor.send_config_set(version.config_snapshot.splitlines())
            await executor.save_config()
        finally:
            await executor.disconnect()

        # 记录回滚操作
        new_version = ConfigVersion(
            device_id=device.id,
            version_number=version.version_number + 1,
            config_snapshot=version.config_snapshot,
            change_description=f"回滚到版本 V{version.version_number}",
            created_by=current_user["user_id"]
        )
        db.add(new_version)
        await db.commit()

        return {"message": "回滚成功", "new_version": new_version.version_number}
    except Exception as e:
        logger.error(f"Rollback failed for version {version_id}: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail="回滚操作失败，请联系管理员")


# ── P3-D2: 事务下发 + SSE + 验证 + 模板引擎 ──────────────────────────


@router.post("/deploy/transaction", response_model=DeployResponse)
async def create_transaction_deploy(
    data: DeployRequest,
    db: AsyncSession = Depends(get_async_session),
    current_user: dict = Depends(require_role("admin", "user")),
):
    """事务性配置下发（SELECT FOR UPDATE行锁 + 分批 + 自动回滚）"""
    try:
        change_level = ChangeLevel(data.change_level)
        results = {}
        async for event in DeployTransactionManager.execute_batch_deploy(
            db, data.device_ids, data.config_content, data.template_id,
            change_level, data.engine, current_user["user_id"],
        ):
            if event["type"] == "transaction_complete":
                results = event
        return results
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))


@router.post("/deploy/transaction/stream")
async def stream_deploy_progress(
    data: DeployRequest,
    db: AsyncSession = Depends(get_async_session),
    current_user: dict = Depends(require_role("admin", "user")),
):
    """SSE推送配置下发进度（POST接收配置内容，避免查询字符串泄露）"""
    change_lvl = ChangeLevel(data.change_level)

    async def event_generator():
        async for event in DeployTransactionManager.execute_batch_deploy(
            db, data.device_ids, data.config_content, data.template_id,
            change_lvl, data.engine, current_user["user_id"],
        ):
            yield f"data: {json.dumps(event, ensure_ascii=False)}\n\n"

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@router.post("/deploy/tasks/{task_id}/verify")
async def verify_deploy_task(
    task_id: int,
    db: AsyncSession = Depends(get_async_session),
    current_user: dict = Depends(get_current_user),
):
    """验证单个下发任务的配置一致性（双写验证）"""
    try:
        result = await ConfigVerifier.verify_deploy(db, task_id)
        return {
            "device_id": result.device_id,
            "hostname": result.hostname,
            "task_id": result.task_id,
            "verified": result.verified,
            "diff": result.diff,
            "error": result.error,
        }
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))


@router.post("/deploy/tasks/verify-batch")
async def verify_deploy_batch(
    data: VerifyBatchRequest,
    db: AsyncSession = Depends(get_async_session),
    current_user: dict = Depends(get_current_user),
):
    """批量验证下发任务"""
    results = await ConfigVerifier.verify_batch(db, data.task_ids)
    return [
        {
            "device_id": r.device_id,
            "hostname": r.hostname,
            "task_id": r.task_id,
            "verified": r.verified,
            "diff": r.diff,
            "error": r.error,
        }
        for r in results
    ]


@router.post("/config-templates/render")
async def render_template(
    data: TemplateRenderRequest,
    current_user: dict = Depends(get_current_user),
):
    """渲染配置模板"""
    engine = ConfigTemplateEngine()
    valid, errors = engine.validate_template(data.content)
    if not valid:
        raise HTTPException(status_code=422, detail=errors)

    try:
        rendered = engine.render(data.content, data.variables)
        return {"rendered": rendered, "variables_used": engine.extract_variables(data.content)}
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
