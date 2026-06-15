"""配置下发模块路由"""
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from core.database import get_async_session
from core.dependencies import get_current_user
from core.logger import get_logger
from modules.deploy.service import DeployService
from modules.deploy.models import DeployTask, DeployStatus, ChangeLevel, ConfigTemplate, ConfigVersion
from modules.deploy.schemas import DeployRequest, DeployResponse, TemplateCreate, TemplateResponse, ConfigVersionResponse
from modules.deploy.vrp_validator import VRPValidator
from modules.device.models import Device
from modules.device.service import DeviceService

logger = get_logger("deploy")
router = APIRouter(tags=["配置下发"])


@router.post("/deploy", response_model=DeployResponse)
async def create_deploy(data: DeployRequest, db: AsyncSession = Depends(get_async_session), current_user: dict = Depends(get_current_user)):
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
async def validate_config(data: dict, current_user: dict = Depends(get_current_user)):
    """校验配置内容"""
    config_content = data.get("config_content", "")
    validator = VRPValidator()
    results = validator.validate(config_content, "unknown")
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
