"""AI模块路由"""
from fastapi import APIRouter, Depends, HTTPException, UploadFile, File, Query
from fastapi.responses import StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession
from core.database import get_async_session
from core.dependencies import get_current_user
from modules.ai_text.schemas import (
    CLIRequest, CLIResponse, ReviewRequest, ReviewResponse, AskRequest,
    GenerateValidateRequest, GenerateValidateResponse,
    FeedbackRequest, AILogResponse, AILogListResponse,
)
from modules.ai_text.llm_service import LLMService
from modules.ai_text.rag_client import RAGWebUIClient

router = APIRouter(prefix="/ai", tags=["AI服务"])


def _get_service(db: AsyncSession, current_user: dict) -> LLMService:
    """创建带日志的LLMService"""
    return LLMService(db=db, user_id=current_user.get("id"))


@router.post("/generate-cli", response_model=CLIResponse)
async def generate_cli(
    data: CLIRequest,
    db: AsyncSession = Depends(get_async_session),
    current_user: dict = Depends(get_current_user),
):
    """自然语言转CLI命令"""
    try:
        service = _get_service(db, current_user)
        return await service.generate_cli_commands(data.natural_language, data.device_model)
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/generate-and-validate", response_model=GenerateValidateResponse)
async def generate_and_validate(
    data: GenerateValidateRequest,
    db: AsyncSession = Depends(get_async_session),
    current_user: dict = Depends(get_current_user),
):
    """配置生成闭环：自然语言→LLM生成→VRP四层校验→预览"""
    try:
        service = _get_service(db, current_user)
        return await service.generate_and_validate(data.natural_language, data.device_model)
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/review-config", response_model=ReviewResponse)
async def review_config(
    data: ReviewRequest,
    db: AsyncSession = Depends(get_async_session),
    current_user: dict = Depends(get_current_user),
):
    """配置智能审查"""
    try:
        service = _get_service(db, current_user)
        return await service.review_config(data.config_text, data.device_model)
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/ask")
async def ask_knowledge(
    data: AskRequest,
    db: AsyncSession = Depends(get_async_session),
    current_user: dict = Depends(get_current_user),
):
    """知识库问答（RAG检索 + LLM生成）"""
    try:
        async with RAGWebUIClient() as rag:
            rag_result = await rag.ask(data.question, data.kb_id, data.top_k)
        context_docs = [s.get("content", "") for s in rag_result.get("sources", [])]
        service = _get_service(db, current_user)
        answer = await service.ask_knowledge(data.question, context_docs)
        return {
            "question": data.question,
            "answer": answer,
            "sources": rag_result.get("sources", []),
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail="知识库问答失败，请稍后重试")


@router.get("/stream/{request_id}")
async def stream_response(request_id: str, current_user: dict = Depends(get_current_user)):
    """流式响应"""

    async def generate():
        service = LLMService()
        async for chunk in service.stream_response(f"请求ID: {request_id}"):
            yield f"data: {chunk}\n\n"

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
        service = _get_service(db, current_user)
        return await service.get_logs(page, page_size, request_type)
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/logs/{log_id}/feedback")
async def set_feedback(
    log_id: int,
    data: FeedbackRequest,
    db: AsyncSession = Depends(get_async_session),
    current_user: dict = Depends(get_current_user),
):
    """设置AI交互反馈"""
    if data.feedback not in ("good", "bad"):
        raise HTTPException(status_code=400, detail="feedback必须为good或bad")
    try:
        service = _get_service(db, current_user)
        success = await service.set_feedback(log_id, data.feedback)
        if not success:
            raise HTTPException(status_code=404, detail="日志不存在")
        return {"message": "反馈已记录"}
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/knowledge/upload")
async def upload_knowledge(
    kb_id: str = None,
    file: UploadFile = File(...),
    current_user: dict = Depends(get_current_user),
):
    """上传知识库文档"""
    try:
        content = await file.read()
        if len(content) > 10 * 1024 * 1024:
            raise HTTPException(status_code=413, detail="文件大小超过限制(最大10MB)")
        async with RAGWebUIClient() as rag:
            return await rag.upload_document(kb_id, file.filename, content)
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail="文档上传失败，请稍后重试")


@router.get("/knowledge/documents")
async def list_knowledge_documents(
    kb_id: str = None,
    current_user: dict = Depends(get_current_user),
):
    """获取知识库文档列表"""
    try:
        async with RAGWebUIClient() as rag:
            return await rag.list_documents(kb_id)
    except Exception as e:
        raise HTTPException(status_code=500, detail="获取文档列表失败")


@router.delete("/knowledge/documents/{doc_id}")
async def delete_knowledge_document(
    doc_id: str,
    kb_id: str = None,
    current_user: dict = Depends(get_current_user),
):
    """删除知识库文档"""
    try:
        async with RAGWebUIClient() as rag:
            return await rag.delete_document(kb_id, doc_id)
    except Exception as e:
        raise HTTPException(status_code=500, detail="删除文档失败")


@router.post("/knowledge/search")
async def search_knowledge(
    data: AskRequest,
    current_user: dict = Depends(get_current_user),
):
    """检索知识库"""
    try:
        async with RAGWebUIClient() as rag:
            return await rag.search(data.question, data.kb_id, data.top_k)
    except Exception as e:
        raise HTTPException(status_code=500, detail="检索失败，请稍后重试")
