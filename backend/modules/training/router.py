"""实训模块路由"""
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from core.database import get_async_session
from core.dependencies import get_current_user
from modules.training.service import TrainingService
from modules.training.models import TrainingLab, TrainingSession, FaultInjection
from modules.training.schemas import LabCreate, SessionCreate, FaultInjectRequest, ScoreRequest

router = APIRouter(prefix="/training", tags=["实训考核"])


@router.post("/labs")
async def create_lab(data: LabCreate, db: AsyncSession = Depends(get_async_session), current_user: dict = Depends(get_current_user)):
    """创建实训Lab"""
    if current_user["role"] not in ["admin"]:
        raise HTTPException(status_code=403, detail="需要管理员权限")
    lab = await TrainingService.create_lab(db, data.title, data.description, data.topology_id, current_user["user_id"], data.objectives, data.scoring_rules)
    return {"id": lab.id, "title": lab.title, "status": lab.status.value}


@router.get("/labs")
async def list_labs(db: AsyncSession = Depends(get_async_session), current_user: dict = Depends(get_current_user)):
    """获取Lab列表"""
    result = await db.execute(select(TrainingLab))
    return [{"id": l.id, "title": l.title, "status": l.status.value, "topology_id": l.topology_id} for l in result.scalars().all()]


@router.post("/sessions")
async def start_session(data: SessionCreate, db: AsyncSession = Depends(get_async_session), current_user: dict = Depends(get_current_user)):
    """开始实训"""
    session = await TrainingService.start_session(db, data.lab_id, current_user["user_id"])
    return {"id": session.id, "lab_id": session.lab_id, "status": session.status}


@router.post("/sessions/{session_id}/inject")
async def inject_faults(session_id: int, data: FaultInjectRequest, db: AsyncSession = Depends(get_async_session), current_user: dict = Depends(get_current_user)):
    """注入故障"""
    if current_user["role"] not in ["admin"]:
        raise HTTPException(status_code=403, detail="需要管理员权限")
    injections = await TrainingService.inject_faults(db, session_id, data.fault_scenario)
    return {"injected": len(injections)}


@router.post("/sessions/{session_id}/score")
async def score_session(session_id: int, db: AsyncSession = Depends(get_async_session), current_user: dict = Depends(get_current_user)):
    """评分"""
    try:
        result = await TrainingService.score_session(db, session_id)
        return result
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.get("/sessions/{session_id}")
async def get_session(session_id: int, db: AsyncSession = Depends(get_async_session), current_user: dict = Depends(get_current_user)):
    """获取会话详情"""
    session = await db.get(TrainingSession, session_id)
    if not session:
        raise HTTPException(status_code=404, detail="会话不存在")
    return {
        "id": session.id, "lab_id": session.lab_id, "trainee_id": session.trainee_id,
        "status": session.status, "score": session.score, "score_detail": session.score_detail,
        "passed": session.passed, "started_at": session.started_at.isoformat() if session.started_at else None,
        "completed_at": session.completed_at.isoformat() if session.completed_at else None
    }
