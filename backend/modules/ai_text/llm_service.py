"""LLM业务服务层"""
import json
import re
import time
from typing import AsyncIterator, Optional
from sqlalchemy.ext.asyncio import AsyncSession
from core.llm_provider import create_llm_provider, LLMProvider
from core.logger import get_logger
from modules.ai_text.models import AILog

logger = get_logger("ai")


class LLMService:
    """LLM业务服务层"""

    SYSTEM_PROMPT = """你是一位资深的华为VRP网络设备运维专家助手。
你的职责是帮助用户解决华为网络设备的配置、故障排除和运维问题。
请遵循以下规则：
1. 只回答与华为VRP网络设备相关的问题
2. 给出的CLI命令必须是合法的VRP命令
3. 涉及高危操作时必须明确提醒用户风险
4. 不确定的答案要明确说明不确定
5. 这是仿真环境，不会影响生产网络
6. 回答要简洁专业，避免冗余"""

    SAFETY_FILTERS = [
        r"rm\s+-rf", r"format\s+flash", r"clear\s+configuration", r"delete\s+/unreserved",
    ]

    def __init__(self, db: AsyncSession = None, user_id: int = None):
        self.provider: LLMProvider = create_llm_provider()
        self.db = db
        self.user_id = user_id

    async def _log_request(
        self,
        request_type: str,
        prompt: str,
        response: str,
        start_time: float,
    ) -> None:
        """记录AI请求日志"""
        if not self.db or not self.user_id:
            return
        latency_ms = int((time.time() - start_time) * 1000)
        log_entry = AILog(
            user_id=self.user_id,
            request_type=request_type,
            prompt=prompt[:2000],
            response=response[:5000] if response else None,
            model_used=self.provider.__class__.__name__,
            latency_ms=latency_ms,
        )
        self.db.add(log_entry)
        await self.db.commit()

    async def generate_cli_commands(self, natural_language: str, device_model: str = None) -> dict:
        """自然语言转CLI命令"""
        prompt = f"""请将以下网络运维需求转换为华为VRP CLI命令：

需求: {natural_language}
设备型号: {device_model or '通用'}

请以JSON格式返回：
{{"commands": ["命令列表"], "explanation": "解释", "warnings": ["警告"]}}"""

        start = time.time()
        response = await self.provider.generate(prompt, system=self.SYSTEM_PROMPT)

        try:
            result = json.loads(response)
            for cmd in list(result.get("commands", [])):
                for pattern in self.SAFETY_FILTERS:
                    if re.search(pattern, cmd, re.IGNORECASE):
                        result.setdefault("warnings", []).append(f"高危命令已拦截: {cmd}")
                        result["commands"].remove(cmd)
                        break
        except json.JSONDecodeError:
            result = {"commands": [], "explanation": response, "warnings": ["LLM输出格式异常，请重试"]}

        await self._log_request("generate_cli", natural_language, json.dumps(result, ensure_ascii=False), start)
        return result

    async def review_config(self, config_text: str, device_model: str = None) -> dict:
        """配置智能审查"""
        prompt = f"""请审查以下华为VRP设备配置，指出潜在问题和优化建议：

设备型号: {device_model or '通用'}

配置内容:
{config_text}

请以JSON格式返回：
{{"issues": [{{"severity": "high/medium/low", "description": "问题描述", "suggestion": "建议"}}], "summary": "总体评估"}}"""

        start = time.time()
        response = await self.provider.generate(prompt, system=self.SYSTEM_PROMPT)

        try:
            result = json.loads(response)
        except json.JSONDecodeError:
            result = {"issues": [], "summary": response}

        await self._log_request("review_config", config_text[:500], json.dumps(result, ensure_ascii=False), start)
        return result

    async def ask_knowledge(self, question: str, context_docs: list = None) -> str:
        """知识库问答"""
        context = ""
        if context_docs:
            context = "\n\n参考文档:\n" + "\n---\n".join(context_docs)
        prompt = f"{question}{context}\n\n请基于以上参考资料和你的专业知识回答问题。"

        start = time.time()
        response = await self.provider.generate(prompt, system=self.SYSTEM_PROMPT)

        await self._log_request("ask_knowledge", question, response, start)
        return response

    async def stream_response(self, prompt: str) -> AsyncIterator[str]:
        """流式响应"""
        async for chunk in self.provider.stream(prompt, system=self.SYSTEM_PROMPT):
            yield chunk
