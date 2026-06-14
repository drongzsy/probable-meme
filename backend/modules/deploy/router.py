"""配置下发模块路由"""
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from core.database import get_async_session
from core.dependencies import get_current_user
from modules.deploy.service import DeployService
from modules.deploy.models import DeployTask, DeployStatus, ChangeLevel, ConfigTemplate, ConfigVersion
from modules.deploy.schemas import DeployRequest, DeployResponse, TemplateCreate, TemplateResponse, ConfigVersionResponse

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
