"""AI模块路由"""
from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession
from core.database import get_async_session
from core.dependencies import get_current_user
from modules.ai_text.schemas import CLIRequest, CLIResponse, ReviewRequest, ReviewResponse, AskRequest
from modules.ai_text.llm_service import LLMService
from modules.ai_text.rag_client import RAGWebUIClient

router = APIRouter(prefix="/ai", tags=["AI服务"])


@router.post("/generate-cli", response_model=CLIResponse)
async def generate_cli(data: CLIRequest, current_user: dict = Depends(get_current_user)):
    """自然语言转CLI命令"""
    try:
        service = LLMService()
        result = await service.generate_cli_commands(data.natural_language, data.device_model)
        return result
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/review-config", response_model=ReviewResponse)
async def review_config(data: ReviewRequest, current_user: dict = Depends(get_current_user)):
    """配置智能审查"""
    try:
        service = LLMService()
        result = await service.review_config(data.config_text, data.device_model)
        return result
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/ask")
async def ask_knowledge(data: AskRequest, current_user: dict = Depends(get_current_user)):
    """知识库问答"""
    try:
        rag = RAGWebUIClient()
        result = await rag.ask(data.question, data.kb_id, data.top_k)
        return result
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/stream/{request_id}")
async def stream_response(request_id: str, current_user: dict = Depends(get_current_user)):
    """流式响应"""
    async def generate():
        service = LLMService()
        async for chunk in service.stream_response(f"请求ID: {request_id}"):
            yield f"data: {chunk}\n\n"

    return StreamingResponse(generate(), media_type="text/event-stream")
