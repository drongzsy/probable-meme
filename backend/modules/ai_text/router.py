"""AI模块路由"""
import re
from pathlib import Path
from fastapi import APIRouter, Depends, HTTPException, UploadFile, File, Query
from fastapi.responses import StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession
from core.database import get_async_session
from core.dependencies import get_current_user
from core.logger import get_logger
from modules.knowledge.service import KnowledgeService
from modules.system.service import SystemService
from modules.ai_text.schemas import (
    CLIRequest, CLIResponse, ReviewRequest, ReviewResponse, AskRequest,
    GenerateValidateRequest, GenerateValidateResponse, ConfigPlanRequest, ConfigPlanResponse,
    ReportRequest, ReportResponse, CoachRequest, CoachResponse,
    FeedbackRequest, AILogResponse, AILogListResponse,
)
from modules.ai_text.llm_service import LLMService

logger = get_logger("ai")

router = APIRouter(prefix="/ai", tags=["AI服务"])

ALLOWED_UPLOAD_EXTENSIONS = {".pdf", ".txt", ".md", ".docx", ".csv", ".json", ".xlsx", ".xls", ".pptx", ".png", ".jpg", ".jpeg"}
ALLOWED_CONTENT_TYPES = {
    "application/pdf",
    "text/plain",
    "text/markdown",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    "application/vnd.openxmlformats-officedocument.presentationml.presentation",
    "text/csv",
    "application/json",
    "image/png",
    "image/jpeg",
}


async def _get_service(db: AsyncSession, current_user: dict) -> LLMService:
    """创建带日志的LLMService"""
    provider = await SystemService.build_llm_provider(db)
    return LLMService(db=db, user_id=current_user.get("user_id"), provider=provider)


def _get_knowledge_service() -> KnowledgeService:
    """创建知识库服务。"""
    return KnowledgeService.from_settings()


@router.post("/generate-cli", response_model=CLIResponse)
async def generate_cli(
    data: CLIRequest,
    db: AsyncSession = Depends(get_async_session),
    current_user: dict = Depends(get_current_user),
):
    """自然语言转CLI命令"""
    try:
        service = await _get_service(db, current_user)
        return await service.generate_cli_commands(data.natural_language, data.device_model)
    except Exception as e:
        logger.error("generate_cli_failed", error=str(e), exc_info=True)
        raise HTTPException(status_code=500, detail="命令生成失败，请稍后重试")


@router.post("/generate-and-validate", response_model=GenerateValidateResponse)
async def generate_and_validate(
    data: GenerateValidateRequest,
    db: AsyncSession = Depends(get_async_session),
    current_user: dict = Depends(get_current_user),
):
    """配置生成闭环：自然语言→LLM生成→VRP四层校验→预览"""
    try:
        service = await _get_service(db, current_user)
        return await service.generate_and_validate(data.natural_language, data.device_model)
    except Exception as e:
        logger.error("generate_and_validate_failed", error=str(e), exc_info=True)
        raise HTTPException(status_code=500, detail="配置生成失败，请稍后重试")


@router.post("/config-plans", response_model=ConfigPlanResponse)
async def generate_config_plan(data: ConfigPlanRequest, db: AsyncSession = Depends(get_async_session), current_user: dict = Depends(get_current_user)):
    service = await _get_service(db, current_user)
    return await service.generate_config_plan(data.natural_language, [item.model_dump() for item in data.devices])


@router.post("/review-config", response_model=ReviewResponse)
async def review_config(
    data: ReviewRequest,
    db: AsyncSession = Depends(get_async_session),
    current_user: dict = Depends(get_current_user),
):
    """配置智能审查"""
    try:
        service = await _get_service(db, current_user)
        return await service.review_config(data.config_text, data.device_model)
    except Exception as e:
        logger.error("review_config_failed", error=str(e), exc_info=True)
        raise HTTPException(status_code=500, detail="配置审查失败，请稍后重试")


@router.post("/ask")
async def ask_knowledge(
    data: AskRequest,
    db: AsyncSession = Depends(get_async_session),
    current_user: dict = Depends(get_current_user),
):
    """知识库问答（RAG检索 + LLM生成）"""
    try:
        knowledge = await _get_knowledge_service().ask(data.question, data.kb_id, data.top_k)
        sources = knowledge.get("sources", [])
        answer = knowledge.get("answer") or ""
        if not answer and sources:
            context_docs = [s.get("text", "") for s in sources if s.get("text")]
            if context_docs:
                service = await _get_service(db, current_user)
                answer = await service.ask_knowledge(data.question, context_docs)
        if not answer:
            answer = "当前知识库不可用或未命中文档，请先导入可信资料后再提问。"
            knowledge["status"] = "degraded"
        return {
            "question": data.question,
            "answer": answer,
            "sources": sources,
            "status": knowledge.get("status", "ok"),
            "provider": knowledge.get("provider", "anythingllm"),
        }
    except Exception as e:
        logger.error("ask_knowledge_failed", error=str(e), exc_info=True)
        raise HTTPException(status_code=500, detail="知识库问答失败，请稍后重试")


@router.get("/stream/{request_id}")
async def stream_response(
    request_id: str,
    db: AsyncSession = Depends(get_async_session),
    current_user: dict = Depends(get_current_user),
):
    """流式响应"""
    if not re.match(r'^[a-zA-Z0-9\-]{1,64}$', request_id):
        raise HTTPException(status_code=400, detail="无效的请求ID格式")

    async def generate():
        try:
            service = await _get_service(db, current_user)
            async for chunk in service.stream_response(f"请求ID: {request_id}"):
                yield f"data: {chunk}\n\n"
        except Exception as e:
            logger.error("stream_failed", error=str(e), exc_info=True)
            yield f"data: [ERROR]\n\n"

    return StreamingResponse(generate(), media_type="text/event-stream")


@router.get("/logs", response_model=AILogListResponse)
async def get_ai_logs(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    request_type: str = Query(None),
    db: AsyncSession = Depends(get_async_session),
    current_user: dict = Depends(get_current_user),
):
    """查询AI交互日志"""
    try:
        service = await _get_service(db, current_user)
        return await service.get_logs(page, page_size, request_type)
    except Exception as e:
        logger.error("get_ai_logs_failed", error=str(e), exc_info=True)
        raise HTTPException(status_code=500, detail="查询日志失败，请稍后重试")


@router.post("/logs/{log_id}/feedback")
async def set_feedback(
    log_id: int,
    data: FeedbackRequest,
    db: AsyncSession = Depends(get_async_session),
    current_user: dict = Depends(get_current_user),
):
    """设置AI交互反馈"""
    try:
        service = await _get_service(db, current_user)
        success = await service.set_feedback(log_id, data.feedback)
        if not success:
            raise HTTPException(status_code=404, detail="日志不存在")
        return {"message": "反馈已记录"}
    except HTTPException:
        raise
    except Exception as e:
        logger.error("set_feedback_failed", error=str(e), exc_info=True)
        raise HTTPException(status_code=500, detail="反馈记录失败，请稍后重试")


@router.post("/report", response_model=ReportResponse)
async def generate_report(
    data: ReportRequest,
    db: AsyncSession = Depends(get_async_session),
    current_user: dict = Depends(get_current_user),
):
    """AI报告助手"""
    try:
        service = await _get_service(db, current_user)
        return await service.generate_report(data.title, data.source_text, data.context)
    except Exception as e:
        logger.error("generate_report_failed", error=str(e), exc_info=True)
        raise HTTPException(status_code=500, detail="报告生成失败，请稍后重试")


@router.post("/coach", response_model=CoachResponse)
async def coach_training(
    data: CoachRequest,
    db: AsyncSession = Depends(get_async_session),
    current_user: dict = Depends(get_current_user),
):
    """AI实训教练"""
    try:
        service = await _get_service(db, current_user)
        return await service.coach_training(data.goal, data.scenario, data.current_step, data.history)
    except Exception as e:
        logger.error("coach_training_failed", error=str(e), exc_info=True)
        raise HTTPException(status_code=500, detail="训练建议生成失败，请稍后重试")


@router.get("/knowledge/health")
async def knowledge_health(
    current_user: dict = Depends(get_current_user),
):
    """知识库健康检查。"""
    try:
        return await _get_knowledge_service().health_check()
    except Exception as e:
        logger.error("knowledge_health_failed", error=str(e), exc_info=True)
        return {
            "available": False,
            "provider": "anythingllm",
            "error": "知识库健康检查失败",
        }


@router.post("/knowledge/upload")
async def upload_knowledge(
    kb_id: str = None,
    file: UploadFile = File(...),
    current_user: dict = Depends(get_current_user),
):
    """上传知识库文档"""
    try:
        ext = Path(file.filename).suffix.lower()
        if ext not in ALLOWED_UPLOAD_EXTENSIONS:
            raise HTTPException(status_code=400, detail=f"不支持的文件类型: {ext}")
        if file.content_type and file.content_type not in ALLOWED_CONTENT_TYPES:
            raise HTTPException(status_code=400, detail=f"不支持的MIME类型: {file.content_type}")

        content = await file.read()
        policy = _get_knowledge_service().policy
        if len(content) > policy.max_file_size_mb * 1024 * 1024:
            raise HTTPException(status_code=413, detail=f"文件大小超过限制(最大{policy.max_file_size_mb}MB)")

        # 校验文档数量上限（防止并发超限）
        ks = _get_knowledge_service()
        existing_docs = await ks.list_documents(kb_id)
        if len(existing_docs) >= policy.max_upload_files:
            raise HTTPException(
                status_code=400,
                detail=f"知识库文档数量已达上限({policy.max_upload_files}个)，请先删除部分文档",
            )

        safe_name = re.sub(r'[^\w\-.]', '_', Path(file.filename).name)[:255]
        return await ks.upload_document(
            safe_name,
            content,
            file.content_type,
            kb_id,
        )
    except HTTPException:
        raise
    except Exception as e:
        logger.error("upload_knowledge_failed", error=str(e), exc_info=True)
        raise HTTPException(status_code=500, detail="文档上传失败，请稍后重试")


@router.get("/knowledge/documents")
async def list_knowledge_documents(
    kb_id: str = None,
    current_user: dict = Depends(get_current_user),
):
    """获取知识库文档列表"""
    try:
        return await _get_knowledge_service().list_documents(kb_id)
    except Exception as e:
        logger.error("list_knowledge_documents_failed", error=str(e), exc_info=True)
        return []


@router.delete("/knowledge/documents/{doc_id}")
async def delete_knowledge_document(
    doc_id: str,
    kb_id: str = None,
    current_user: dict = Depends(get_current_user),
):
    """删除知识库文档"""
    try:
        return await _get_knowledge_service().delete_document(doc_id, kb_id)
    except Exception as e:
        logger.error("delete_knowledge_document_failed", error=str(e), exc_info=True)
        return {"deleted": [], "status": "degraded", "error": "删除文档失败"}


@router.post("/knowledge/search")
async def search_knowledge(
    data: AskRequest,
    current_user: dict = Depends(get_current_user),
):
    """检索知识库"""
    try:
        return await _get_knowledge_service().search(data.question, data.kb_id, data.top_k)
    except Exception as e:
        logger.error("search_knowledge_failed", error=str(e), exc_info=True)
        return []
