"""LLM业务服务层"""
import json
import re


def strip_markdown_json(text: str) -> str:
    """剥离markdown代码块包裹的JSON，返回纯净的JSON字符串"""
    # 先剥离<think>...</think>思考标签（qwen3等思考模型）
    text = re.sub(r'<think>.*?</think>', '', text, flags=re.DOTALL).strip()
    # 剥离 "Thinking Process:" 开头的思考文本
    if 'Thinking Process:' in text or 'Thinking process:' in text:
        # 找到最后一个{开始的JSON
        idx = text.rfind('{')
        if idx >= 0:
            text = text[idx:]
    # 匹配 ```json ... ``` 或 ``` ... ```
    match = re.search(r'```(?:json)?\s*\n?(\{.*?\})\s*\n?```', text, re.DOTALL)
    if match:
        return match.group(1).strip()
    # 尝试找到完整的JSON对象（支持嵌套）
    depth = 0
    start = -1
    for i, ch in enumerate(text):
        if ch == '{':
            if depth == 0:
                start = i
            depth += 1
        elif ch == '}':
            depth -= 1
            if depth == 0 and start >= 0:
                return text[start:i+1]
    # 回退：找最后一个}
    idx = text.rfind('}')
    if idx > 0:
        return text[:idx+1]
    return text.strip()

import time
from typing import Any, AsyncIterator, Optional

from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession

from core.llm_provider import create_llm_provider, LLMProvider
from core.logger import get_logger
from modules.ai_text.models import AILog
from modules.deploy.vrp_validator import VRPValidator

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
        # 文件系统破坏命令
        r"rm\s+-rf",
        r"format\s+flash",
        r"format\s+harddisk",
        r"delete\s+/unreserved",
        r"reset\s+saved-configuration",
        r"reset\s+recycle-bin",
        
        # 配置清除命令
        r"clear\s+configuration",
        r"undo\s+configuration",
        r"reset\s+factory",
        
        # 危险的系统命令
        r"reboot",
        r"restart",
        r"shutdown",
        r"power-off",
        
        # 网络攻击相关
        r"ping\s+flood",
        r"smurf",
        r"land\s+attack",
        
        # 权限提升
        r"super\s+password",
        r"authentication-mode\s+none",
        
        # 配置回退（可能导致断连）
        r"startup\s+saved-configuration",
        r"rollback",
    ]

    def __init__(
        self,
        db: Optional[AsyncSession] = None,
        user_id: Optional[int] = None,
        provider: Optional[LLMProvider] = None,
    ):
        self.provider = provider or create_llm_provider()
        self.db = db
        self.user_id = user_id
        self.validator = VRPValidator()

    async def _log_request(
        self,
        request_type: str,
        prompt: str,
        response: str,
        start_time: float,
    ) -> Optional[int]:
        """记录AI请求日志，返回日志ID"""
        if not self.db or not self.user_id:
            return None
        try:
            latency_ms = int((time.time() - start_time) * 1000)
            log_entry = AILog(
                user_id=self.user_id,
                request_type=request_type,
                prompt=prompt[:2000],
                response=response[:5000] if response else None,
                model_used=self.provider.name,
                latency_ms=latency_ms,
            )
            self.db.add(log_entry)
            await self.db.commit()
            await self.db.refresh(log_entry)
            return log_entry.id
        except Exception as e:
            logger.error("ai_log_write_failed", error=str(e))
            return None

    def _filter_dangerous_commands(
        self, commands: list[str]
    ) -> tuple[list[str], list[str]]:
        """过滤危险命令，返回 (安全命令列表, 警告列表)"""
        safe_commands = []
        warnings = []
        for cmd in commands:
            blocked = False
            for pattern in self.SAFETY_FILTERS:
                if re.search(pattern, cmd, re.IGNORECASE):
                    warnings.append(f"高危命令已拦截: {cmd}")
                    blocked = True
                    break
            if not blocked:
                safe_commands.append(cmd)
        return safe_commands, warnings

    @staticmethod
    def _ensure_list(value: object) -> list[str]:
        if not isinstance(value, list):
            return []
        return [str(item) for item in value if item is not None and str(item).strip()]

    @staticmethod
    def _safe_load_json(response: str, fallback: dict[str, Any]) -> dict[str, Any]:
        try:
            parsed = json.loads(strip_markdown_json(response))
            if isinstance(parsed, dict):
                return parsed
        except json.JSONDecodeError:
            pass
        return fallback

    @staticmethod
    def _resolve_plan_device_id(item: dict[str, Any], known_ids: set[int], device_names: dict[str, int]) -> Optional[int]:
        value = item.get("device_id")
        try:
            if int(value) in known_ids:
                return int(value)
        except (TypeError, ValueError):
            pass
        for key in ("device", "device_name", "hostname", "name"):
            value = item.get(key)
            if isinstance(value, str):
                device_id = device_names.get(re.sub(r"[\W_]+", "", value).casefold())
                if device_id is not None:
                    return device_id
        return None

    @staticmethod
    def _extract_markdown_plan(response: str, device_names: dict[str, int]) -> list[dict[str, Any]]:
        items: list[dict[str, Any]] = []
        device_id: Optional[int] = None
        commands: list[str] = []

        def flush() -> None:
            if device_id is not None and any(line.strip() for line in commands):
                items.append({"device_id": device_id, "config_content": "\n".join(commands).strip()})

        for line in response.splitlines():
            heading = re.match(r"^\s*(?:#{1,6}\s+|设备\s*[:：]\s*)(.+?)\s*$", line)
            name = re.sub(r"\s*(?:配置|脚本)\s*$", "", heading.group(1)).strip() if heading else ""
            matched_id = device_names.get(re.sub(r"[\W_]+", "", name).casefold()) if name else None
            if matched_id is not None:
                flush()
                device_id, commands = matched_id, []
            elif device_id is not None and not line.strip().startswith("```"):
                commands.append(line)
        flush()
        return items

    def _build_default_report(self, title: str, source_text: str, context: Optional[str] = None) -> dict[str, Any]:
        preview = [line.strip() for line in source_text.splitlines() if line.strip()][:5]
        summary = context or "已根据输入生成报告草稿。"
        return {
            "title": title,
            "summary": summary,
            "key_findings": preview,
            "root_causes": [],
            "impact_analysis": [],
            "recommendations": [],
            "report_text": "\n".join([f"# {title}", "", summary, "", source_text[:3000]]).strip(),
        }

    def _build_default_coach(self, goal: str, scenario: str, current_step: Optional[str] = None) -> dict[str, Any]:
        preview = [line.strip() for line in scenario.splitlines() if line.strip()][:5]
        return {
            "goal": goal,
            "summary": "已根据当前训练场景给出下一步建议。",
            "next_steps": [step for step in [current_step.strip() if current_step else None, preview[0] if preview else None] if step],
            "corrections": [],
            "explanations": preview,
            "risk_notes": [],
            "coach_text": "\n".join([f"目标: {goal}", "", scenario[:3000]]).strip(),
        }

    async def generate_cli_commands(
        self,
        natural_language: str,
        device_model: Optional[str] = None,
        include_raw: bool = False,
    ) -> dict:
        """自然语言转CLI命令"""
        prompt = f"""将以下网络运维需求转换为华为VRP CLI命令。

需求: {natural_language}
设备型号: {device_model or '通用'}

严格按以下JSON格式返回（必须包含commands、explanation、warnings三个字段）：
{{"commands": ["命令1", "命令2"], "explanation": "简要解释生成的命令", "warnings": ["警告1"]}}

注意：
1. 只返回JSON，不要包含markdown代码块
2. commands数组中的每个元素是一条完整的CLI命令
3. explanation字段必须存在，简要说明生成了什么命令
4. 如果需求包含多个操作，按顺序生成所有命令"""

        start = time.time()
        response = await self.provider.generate(prompt, system=self.SYSTEM_PROMPT)

        # 尝试解析JSON，失败时重试一次
        result = None
        for attempt in range(2):
            try:
                cleaned = strip_markdown_json(response)
                result = json.loads(cleaned)
                if isinstance(result, list):
                    result = {
                        "commands": result,
                        "explanation": "命令已生成",
                        "warnings": [],
                    }
                elif not isinstance(result, dict):
                    raise ValueError("LLM JSON响应必须是对象或命令数组")
                raw_commands = result.get("commands", [])
                safe_commands, warnings = self._filter_dangerous_commands(
                    raw_commands
                )
                result["commands"] = safe_commands
                if include_raw:
                    result["_raw_commands"] = raw_commands
                result.setdefault("warnings", []).extend(warnings)
                # 确保explanation字段存在
                result.setdefault("explanation", "命令已生成")
                break
            except (json.JSONDecodeError, ValueError):
                if attempt == 0:
                    # 重试：用更简单的prompt
                    retry_prompt = f"""将以下需求转为VRP CLI命令，只返回JSON对象：
{{"commands": ["命令1"], "explanation": "简要说明", "warnings": []}}

需求: {natural_language}"""
                    response = await self.provider.generate(retry_prompt, system="你只返回JSON，不返回其他内容。")
                else:
                    result = {
                        "commands": [],
                        "explanation": f"LLM输出格式异常，请重试。原始响应: {response[:200]}",
                        "warnings": ["LLM输出格式异常，请重试"],
                    }

        await self._log_request(
            "generate_cli",
            natural_language,
            json.dumps(
                {k: v for k, v in result.items() if not k.startswith("_")},
                ensure_ascii=False,
            ),
            start,
        )
        return result

    async def generate_and_validate(
        self,
        natural_language: str,
        device_model: str = "NE40E",
    ) -> dict:
        """配置生成闭环：自然语言→LLM生成CLI→VRP四层校验→返回预览"""
        start = time.time()

        # Step 1: LLM生成CLI命令
        cli_result = await self.generate_cli_commands(
            natural_language,
            device_model,
            include_raw=True,
        )
        commands = cli_result.get("commands", [])

        # Step 2: 高危命令检测（必须在过滤前，用原始命令）
        raw_commands = cli_result.get("_raw_commands", commands)
        original_text = "\n".join(raw_commands)
        high_risk = VRPValidator.check_high_risk_commands(original_text)

        # Step 3: 安全过滤（兜底）
        safe_commands, warnings = self._filter_dangerous_commands(commands)
        warnings.extend(cli_result.get("warnings", []))

        # Step 4: VRP四层校验（用过滤后的安全命令）
        config_text = "\n".join(safe_commands)
        validation_results = self.validator.validate(config_text, device_model)

        all_passed = (
            all(r["passed"] for r in validation_results) and len(high_risk) == 0
        )

        result = {
            "commands": safe_commands,
            "explanation": cli_result.get("explanation", ""),
            "warnings": warnings,
            "validation_results": validation_results,
            "all_passed": all_passed,
            "high_risk_commands": high_risk,
            "risk_level": "dangerous" if high_risk else ("safe" if all_passed else "warning"),
            "validation_suggestions": [
                item["message"]
                for item in validation_results
                if not item.get("passed") and item.get("message")
            ],
        }

        await self._log_request(
            "generate_validate",
            natural_language,
            json.dumps(result, ensure_ascii=False),
            start,
        )
        return result

    async def review_config(
        self, config_text: str, device_model: Optional[str] = None
    ) -> dict:
        """配置智能审查"""
        prompt = f"""请审查以下华为VRP设备配置，指出潜在问题和优化建议：

设备型号: {device_model or '通用'}

配置内容:
{config_text}

请以JSON格式返回：
{{"issues": [{{"severity": "high/medium/low", "description": "问题描述", "suggestion": "建议"}}], "summary": "总体评估"}}"""

        start = time.time()
        response = await self.provider.generate(prompt, system=self.SYSTEM_PROMPT)
        logger.info("review_config_raw_response", response=response[:500])

        fallback = {
            "issues": [],
            "summary": response,
            "risk_level": "unknown",
            "validation_suggestions": [],
            "warnings": [],
        }
        result = self._safe_load_json(response, fallback)
        result.setdefault("issues", [])
        result.setdefault("summary", response)
        result.setdefault("risk_level", "unknown")
        result.setdefault("validation_suggestions", [])
        result.setdefault("warnings", [])
        result["issues"] = [issue for issue in result["issues"] if isinstance(issue, dict)]

        await self._log_request(
            "review_config",
            config_text[:500],
            json.dumps(result, ensure_ascii=False),
            start,
        )
        return result

    async def generate_report(
        self,
        title: str,
        source_text: str,
        context: Optional[str] = None,
    ) -> dict:
        """生成AI报告助手输出"""
        prompt = f"""请基于以下材料生成华为VRP/IP运维报告，要求输出严格JSON。

报告标题: {title}
附加上下文: {context or '无'}

原始材料:
{source_text}

输出格式:
{{"title": "{title}", "summary": "一句话概括", "key_findings": ["关键发现"], "root_causes": ["根因"], "impact_analysis": ["影响分析"], "recommendations": ["建议"], "report_text": "适合直接展示的完整报告文本"}}"""

        start = time.time()
        response = await self.provider.generate(prompt, system=self.SYSTEM_PROMPT)
        result = self._safe_load_json(response, self._build_default_report(title, source_text, context))
        result.setdefault("title", title)
        result.setdefault("summary", "已生成报告草稿。")
        result.setdefault("key_findings", [])
        result.setdefault("root_causes", [])
        result.setdefault("impact_analysis", [])
        result.setdefault("recommendations", [])
        result.setdefault("report_text", response or "")
        result["key_findings"] = self._ensure_list(result.get("key_findings"))
        result["root_causes"] = self._ensure_list(result.get("root_causes"))
        result["impact_analysis"] = self._ensure_list(result.get("impact_analysis"))
        result["recommendations"] = self._ensure_list(result.get("recommendations"))

        await self._log_request(
            "generate_report",
            title,
            json.dumps(result, ensure_ascii=False),
            start,
        )
        return result

    async def generate_config_plan(self, natural_language: str, devices: list[dict]) -> dict:
        """生成仅供人工审阅的多设备分脚本草稿。"""
        prompt = f"""根据以下仿真运维需求，为每台设备生成独立华为VRP配置脚本。只输出JSON。
需求: {natural_language}
设备: {json.dumps(devices, ensure_ascii=False)}
格式: {{"assumptions":["..."],"warnings":["..."],"order":[设备ID],"items":[{{"device_id":1,"config_content":"命令\\n命令"}}]}}
每个items.device_id必须来自设备列表；不能执行或连接设备。"""
        start = time.time()
        response = await self.provider.generate(prompt, system=self.SYSTEM_PROMPT)
        fallback = {"assumptions": [], "warnings": ["LLM输出格式异常，请重试。"], "order": [], "items": []}
        result = (
            {"assumptions": [], "warnings": ["AI服务连接失败，请稍后重试。"], "order": [], "items": []}
            if response == "当前AI服务不可用，请稍后重试。"
            else self._safe_load_json(response, fallback)
        )
        known_ids = {int(device["device_id"]) for device in devices}
        device_names = {
            re.sub(r"[\W_]+", "", str(device.get("hostname", ""))).casefold(): int(device["device_id"])
            for device in devices if device.get("hostname")
        }
        items = [
            {"device_id": device_id, "config_content": str(item["config_content"]).strip()}
            for item in result.get("items", [])
            if isinstance(item, dict)
            and (device_id := self._resolve_plan_device_id(item, known_ids, device_names)) is not None
            and str(item.get("config_content", "")).strip()
        ]
        if not items:
            items = self._extract_markdown_plan(response, device_names)
        if not items and result.get("warnings") != ["AI服务连接失败，请稍后重试。"]:
            result = fallback
        else:
            result = {"assumptions": self._ensure_list(result.get("assumptions")), "warnings": self._ensure_list(result.get("warnings")), "order": [device_id for device_id in result.get("order", []) if device_id in known_ids], "items": items}
        await self._log_request("generate_config_plan", natural_language[:500], json.dumps(result, ensure_ascii=False), start)
        return result

    async def coach_training(
        self,
        goal: str,
        scenario: str,
        current_step: Optional[str] = None,
        history: Optional[str] = None,
    ) -> dict:
        """生成AI实训教练建议"""
        prompt = f"""你是IP仿真运维工作台的实训教练。请基于以下内容输出严格JSON，帮助用户下一步完成训练。

训练目标: {goal}
当前步骤: {current_step or '无'}
历史操作: {history or '无'}
场景与状态:
{scenario}

输出格式:
{{"goal": "{goal}", "summary": "简要总结", "next_steps": ["下一步操作"], "corrections": ["纠错建议"], "explanations": ["知识解释"], "risk_notes": ["风险提示"], "coach_text": "可直接展示的教练说明"}}"""

        start = time.time()
        response = await self.provider.generate(prompt, system=self.SYSTEM_PROMPT)
        result = self._safe_load_json(response, self._build_default_coach(goal, scenario, current_step))
        result.setdefault("goal", goal)
        result.setdefault("summary", "已生成训练建议。")
        result.setdefault("next_steps", [])
        result.setdefault("corrections", [])
        result.setdefault("explanations", [])
        result.setdefault("risk_notes", [])
        result.setdefault("coach_text", response or "")
        result["next_steps"] = self._ensure_list(result.get("next_steps"))
        result["corrections"] = self._ensure_list(result.get("corrections"))
        result["explanations"] = self._ensure_list(result.get("explanations"))
        result["risk_notes"] = self._ensure_list(result.get("risk_notes"))

        await self._log_request(
            "coach_training",
            goal,
            json.dumps(result, ensure_ascii=False),
            start,
        )
        return result

    async def ask_knowledge(
        self, question: str, context_docs: Optional[list] = None
    ) -> str:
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

    async def set_feedback(self, log_id: int, feedback: str) -> bool:
        """设置AI交互反馈"""
        if feedback not in ("good", "bad"):
            raise ValueError("feedback must be 'good' or 'bad'")
        if not self.db:
            return False
        result = await self.db.execute(select(AILog).where(AILog.id == log_id))
        log_entry = result.scalar_one_or_none()
        if not log_entry:
            return False
        if self.user_id and log_entry.user_id != self.user_id:
            return False
        log_entry.feedback = feedback
        await self.db.commit()
        return True

    async def get_logs(
        self,
        page: int = 1,
        page_size: int = 20,
        request_type: Optional[str] = None,
    ) -> dict:
        """查询AI交互日志"""
        if not self.db:
            return {"items": [], "total": 0, "page": page, "page_size": page_size}

        query = select(AILog)
        count_query = select(func.count(AILog.id))

        if request_type:
            query = query.where(AILog.request_type == request_type)
            count_query = count_query.where(AILog.request_type == request_type)

        if self.user_id:
            query = query.where(AILog.user_id == self.user_id)
            count_query = count_query.where(AILog.user_id == self.user_id)

        total_result = await self.db.execute(count_query)
        total = total_result.scalar()

        query = query.order_by(AILog.created_at.desc())
        query = query.offset((page - 1) * page_size).limit(page_size)
        result = await self.db.execute(query)
        items = result.scalars().all()

        return {
            "items": items,
            "total": total,
            "page": page,
            "page_size": page_size,
        }
