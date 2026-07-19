"""实训模块路由"""
from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import PlainTextResponse
from sqlalchemy.ext.asyncio import AsyncSession

from core.database import get_async_session
from core.dependencies import get_current_user
from modules.ai_text.llm_service import LLMService
from modules.knowledge.service import KnowledgeService
from modules.system.service import SystemService
from modules.training.schemas import (
    FaultInjectRequest, LabCreate, LabUpdate, OperationLogCreate,
    SandboxStartRequest, SessionCreate, TrainingHintResponse, TrainingReportResponse,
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


async def _get_ai_service(db: AsyncSession, current_user: dict) -> LLMService:
    provider = await SystemService.build_llm_provider(db)
    return LLMService(db=db, user_id=current_user.get("user_id"), provider=provider)


def _get_knowledge_service() -> KnowledgeService:
    return KnowledgeService.from_settings()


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


@router.get("/sessions/{session_id}/hint", response_model=TrainingHintResponse)
async def get_training_hint(
    session_id: int,
    db: AsyncSession = Depends(get_async_session),
    current_user: dict = Depends(get_current_user),
):
    """生成训练步骤提示。"""
    await _require_session_owner(session_id, db, current_user)
    snapshot = await TrainingService.build_session_snapshot(db, session_id)
    knowledge_sources: list[dict] = []
    try:
        query_parts = [
            snapshot["lab"].title,
            *(snapshot["lab"].objectives or []),
        ]
        latest = snapshot["logs"][-1] if snapshot["logs"] else None
        if latest:
            query_parts.append(latest.get("command") or latest.get("action") or "")
            query_parts.append(latest.get("result") or "")
        query = "\n".join(part for part in query_parts if part)
        if query:
            knowledge_sources = await _get_knowledge_service().search(query, top_k=3)
    except Exception:
        knowledge_sources = []

    try:
        ai_service = await _get_ai_service(db, current_user)
        coach = await ai_service.coach_training(
            goal=snapshot["lab"].title,
            scenario="\n".join([
                f"训练目标: {snapshot['lab'].title}",
                f"训练要求: {snapshot['lab'].objectives or []}",
                f"当前会话状态: {snapshot['session'].status}",
                f"最新操作: {snapshot['logs'][-1] if snapshot['logs'] else '无'}",
                f"知识引用: {knowledge_sources[:3]}",
            ]),
            current_step=snapshot["logs"][-1].get("command") if snapshot["logs"] else None,
            history="\n".join([str(item) for item in snapshot["logs"][-10:]]),
        )
        return {
            "session_id": snapshot["session"].id,
            "lab_id": snapshot["lab"].id,
            "goal": snapshot["lab"].title,
            "summary": coach.get("summary", "已生成训练提示。"),
            "next_steps": coach.get("next_steps", []),
            "corrections": coach.get("corrections", []),
            "explanations": coach.get("explanations", []),
            "risk_notes": coach.get("risk_notes", []),
            "coach_text": coach.get("coach_text", ""),
            "sources": knowledge_sources,
        }
    except Exception:
        hint = TrainingService.build_training_hint(snapshot)
        hint["sources"] = knowledge_sources
        return hint


@router.get("/sessions/{session_id}/report", response_model=TrainingReportResponse)
async def get_training_report(
    session_id: int,
    db: AsyncSession = Depends(get_async_session),
    current_user: dict = Depends(get_current_user),
):
    """生成训练复盘报告。"""
    await _require_session_owner(session_id, db, current_user)
    snapshot = await TrainingService.build_session_snapshot(db, session_id)
    knowledge_sources: list[dict] = []
    try:
        query_parts = [
            snapshot["lab"].title,
            *(snapshot["lab"].objectives or []),
            *(log.get("command", "") for log in snapshot["logs"][-5:]),
        ]
        query = "\n".join(part for part in query_parts if part)
        if query:
            knowledge_sources = await _get_knowledge_service().search(query, top_k=3)
    except Exception:
        knowledge_sources = []

    source_lines = [
        f"训练目标: {snapshot['lab'].title}",
        f"训练要求: {snapshot['lab'].objectives or []}",
        f"当前状态: {snapshot['session'].status}",
        f"会话得分: {snapshot['session'].score}",
        "操作记录:",
        *[str(item) for item in snapshot["logs"]],
        "知识引用:",
        *[str(item) for item in knowledge_sources[:3]],
    ]
    source_text = "\n".join(source_lines)
    try:
        ai_service = await _get_ai_service(db, current_user)
        report = await ai_service.generate_report(
            title=f"{snapshot['lab'].title} 复盘报告",
            source_text=source_text,
            context="训练复盘与过程记录",
        )
        return {
            "session_id": snapshot["session"].id,
            "lab_id": snapshot["lab"].id,
            "title": report.get("title", f"{snapshot['lab'].title} 复盘报告"),
            "summary": report.get("summary", ""),
            "key_findings": report.get("key_findings", []),
            "root_causes": report.get("root_causes", []),
            "impact_analysis": report.get("impact_analysis", []),
            "recommendations": report.get("recommendations", []),
            "timeline": snapshot["logs"],
            "faults": [
                {
                    "id": fault.id,
                    "fault_type": fault.fault_type.value,
                    "resolved_correctly": fault.resolved_correctly,
                    "device_id": fault.device_id,
                }
                for fault in snapshot["faults"]
            ],
            "report_text": report.get("report_text", ""),
        }
    except Exception:
        return TrainingService.build_recap_report(snapshot)
