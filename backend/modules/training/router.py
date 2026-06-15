"""实训模块路由"""
from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import PlainTextResponse
from sqlalchemy.ext.asyncio import AsyncSession

from core.database import get_async_session
from core.dependencies import get_current_user
from modules.training.schemas import (
    FaultInjectRequest, LabCreate, LabUpdate, OperationLogCreate,
    SandboxStartRequest, SessionCreate,
)
from modules.training.service import TrainingService

router = APIRouter(prefix="/training", tags=["实训考核"])


async def _require_session_owner(
    session_id: int,
    db: AsyncSession,
    current_user: dict,
):
    """验证当前用户是会话拥有者或管理员"""
    session = await TrainingService.get_session(db, session_id)
    if not session:
        raise HTTPException(status_code=404, detail="会话不存在")
    is_owner = session.trainee_id == current_user["user_id"]
    is_admin = current_user["role"] == "admin"
    if not is_owner and not is_admin:
        raise HTTPException(status_code=403, detail="无权操作此会话")
    return session


# ── Lab 管理 ──────────────────────────────────────────────────────────
@router.post("/labs")
async def create_lab(
    data: LabCreate,
    db: AsyncSession = Depends(get_async_session),
    current_user: dict = Depends(get_current_user),
):
    if current_user["role"] not in ["admin"]:
        raise HTTPException(status_code=403, detail="需要管理员权限")
    lab = await TrainingService.create_lab(
        db, data.title, data.description, data.topology_id,
        current_user["user_id"], data.objectives, data.scoring_rules,
        data.time_limit_minutes, data.is_sandbox,
    )
    return {"id": lab.id, "title": lab.title, "status": lab.status.value}


@router.get("/labs")
async def list_labs(
    db: AsyncSession = Depends(get_async_session),
    current_user: dict = Depends(get_current_user),
):
    labs = await TrainingService.list_labs(db)
    if current_user["role"] != "admin":
        labs = [l for l in labs if l["status"] != "draft"]
    return labs


@router.get("/labs/{lab_id}")
async def get_lab(
    lab_id: int,
    db: AsyncSession = Depends(get_async_session),
    current_user: dict = Depends(get_current_user),
):
    lab = await TrainingService.get_lab(db, lab_id)
    if not lab:
        raise HTTPException(status_code=404, detail="Lab不存在")
    return {
        "id": lab.id, "title": lab.title, "description": lab.description,
        "status": lab.status.value, "topology_id": lab.topology_id,
        "objectives": lab.objectives, "scoring_rules": lab.scoring_rules,
        "time_limit_minutes": lab.time_limit_minutes, "is_sandbox": lab.is_sandbox,
        "created_at": lab.created_at.isoformat() if lab.created_at else None,
    }


@router.put("/labs/{lab_id}")
async def update_lab(
    lab_id: int,
    data: LabUpdate,
    db: AsyncSession = Depends(get_async_session),
    current_user: dict = Depends(get_current_user),
):
    if current_user["role"] not in ["admin"]:
        raise HTTPException(status_code=403, detail="需要管理员权限")
    try:
        lab = await TrainingService.update_lab(db, lab_id, **data.model_dump(exclude_unset=True))
        return {"id": lab.id, "title": lab.title, "status": lab.status.value}
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.delete("/labs/{lab_id}")
async def delete_lab(
    lab_id: int,
    db: AsyncSession = Depends(get_async_session),
    current_user: dict = Depends(get_current_user),
):
    if current_user["role"] not in ["admin"]:
        raise HTTPException(status_code=403, detail="需要管理员权限")
    try:
        await TrainingService.delete_lab(db, lab_id)
        return {"detail": "已删除"}
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


# ── 会话管理 ──────────────────────────────────────────────────────────
@router.post("/sessions")
async def start_session(
    data: SessionCreate,
    db: AsyncSession = Depends(get_async_session),
    current_user: dict = Depends(get_current_user),
):
    try:
        session = await TrainingService.start_session(db, data.lab_id, current_user["user_id"])
        return {"id": session.id, "lab_id": session.lab_id, "status": session.status}
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.get("/sessions/{session_id}")
async def get_session(
    session_id: int,
    db: AsyncSession = Depends(get_async_session),
    current_user: dict = Depends(get_current_user),
):
    session = await _require_session_owner(session_id, db, current_user)
    return {
        "id": session.id, "lab_id": session.lab_id, "trainee_id": session.trainee_id,
        "status": session.status, "score": session.score, "score_detail": session.score_detail,
        "passed": session.passed, "started_at": session.started_at.isoformat() if session.started_at else None,
        "completed_at": session.completed_at.isoformat() if session.completed_at else None,
        "time_spent_seconds": session.time_spent_seconds,
    }


@router.post("/sessions/{session_id}/complete")
async def complete_session(
    session_id: int,
    db: AsyncSession = Depends(get_async_session),
    current_user: dict = Depends(get_current_user),
):
    await _require_session_owner(session_id, db, current_user)
    try:
        return await TrainingService.complete_session(db, session_id)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


# ── 故障注入 ──────────────────────────────────────────────────────────
@router.post("/sessions/{session_id}/inject")
async def inject_faults(
    session_id: int,
    data: FaultInjectRequest,
    db: AsyncSession = Depends(get_async_session),
    current_user: dict = Depends(get_current_user),
):
    if current_user["role"] not in ["admin"]:
        raise HTTPException(status_code=403, detail="需要管理员权限")
    session = await TrainingService.get_session(db, session_id)
    if not session:
        raise HTTPException(status_code=404, detail="会话不存在")
    if session.status != "in_progress":
        raise HTTPException(status_code=400, detail="只能对进行中的会话注入故障")
    fault_dicts = [item.model_dump() for item in data.fault_scenario]
    injections = await TrainingService.inject_faults(db, session_id, fault_dicts)
    return {"injected": len(injections)}


@router.post("/faults/{fault_id}/resolve")
async def resolve_fault(
    fault_id: int,
    resolved_correctly: bool = True,
    db: AsyncSession = Depends(get_async_session),
    current_user: dict = Depends(get_current_user),
):
    from modules.training.models import FaultInjection
    fault = await db.get(FaultInjection, fault_id)
    if not fault:
        raise HTTPException(status_code=404, detail="故障记录不存在")
    is_admin = current_user["role"] == "admin"
    if not is_admin:
        await _require_session_owner(fault.session_id, db, current_user)
    try:
        fault = await TrainingService.resolve_fault(db, fault_id, resolved_correctly)
        return {"id": fault.id, "resolved_correctly": fault.resolved_correctly}
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


# ── 评分 ──────────────────────────────────────────────────────────────
@router.post("/sessions/{session_id}/score")
async def score_session(
    session_id: int,
    db: AsyncSession = Depends(get_async_session),
    current_user: dict = Depends(get_current_user),
):
    await _require_session_owner(session_id, db, current_user)
    try:
        return await TrainingService.score_session(db, session_id)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


# ── 独立Lab模式(沙箱) ────────────────────────────────────────────────
@router.post("/sandbox/start")
async def start_sandbox(
    data: SandboxStartRequest,
    db: AsyncSession = Depends(get_async_session),
    current_user: dict = Depends(get_current_user),
):
    try:
        session = await TrainingService.start_sandbox_session(
            db, data.lab_id, current_user["user_id"], data.fault_types,
        )
        return {"id": session.id, "lab_id": session.lab_id, "status": session.status}
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


# ── 操作日志 ──────────────────────────────────────────────────────────
@router.post("/sessions/{session_id}/log")
async def log_operation(
    session_id: int,
    data: OperationLogCreate,
    db: AsyncSession = Depends(get_async_session),
    current_user: dict = Depends(get_current_user),
):
    await _require_session_owner(session_id, db, current_user)
    log = await TrainingService.log_operation(
        db, session_id, data.lab_id, data.action,
        data.target_device, data.command, data.result,
        data.success, data.meta,
    )
    return {"id": log.id}


@router.get("/sessions/{session_id}/logs")
async def get_logs(
    session_id: int,
    db: AsyncSession = Depends(get_async_session),
    current_user: dict = Depends(get_current_user),
):
    await _require_session_owner(session_id, db, current_user)
    return await TrainingService.get_operation_logs(db, session_id)


@router.get("/sessions/{session_id}/logs/jsonl", response_class=PlainTextResponse)
async def export_logs_jsonl(
    session_id: int,
    db: AsyncSession = Depends(get_async_session),
    current_user: dict = Depends(get_current_user),
):
    await _require_session_owner(session_id, db, current_user)
    return await TrainingService.export_operation_logs_jsonl(db, session_id)
