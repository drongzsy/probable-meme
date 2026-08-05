"""VRP四层校验引擎"""
import re
from typing import Optional
from core.logger import get_logger

logger = get_logger("deploy")

# VRP命令知识库
VRP_COMMAND_REGISTRY = {
    "sysname": {"view": "system", "params": [{"name": "hostname", "pattern": r"^\S{1,64}$"}], "models": ["*"]},
    "interface": {"view": "system", "params": [{"name": "interface_type", "pattern": r"^(GigabitEthernet|Ethernet|LoopBack|Vlanif)\S*$"}], "models": ["*"]},
    "ip address": {"view": "interface", "params": [{"name": "ip", "pattern": r"^\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3}$"}, {"name": "mask", "pattern": r"^\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3}$|^\d{1,2}$"}], "models": ["*"]},
    "ospf": {"view": "system", "params": [{"name": "process_id", "pattern": r"^\d{1,5}$"}], "models": ["NE40E", "AR6000", "S6700"]},
    "bgp": {"view": "system", "params": [{"name": "as_number", "pattern": r"^\d{1,10}$"}], "models": ["NE40E", "AR6000"]},
}

HIGH_RISK_COMMANDS = [
    r"^reset\s+", r"^delete\s+", r"^format\s+", r"^reboot\b", r"^save\b",
    r"^shutdown\b", r"^clear\s+configuration", r"^undo\s+(sysname|interface|ip\s+address|route|ospf|bgp)\b",
]


class VRPValidator:
    """VRP四层校验引擎"""

    def __init__(self):
        self.command_registry = VRP_COMMAND_REGISTRY

    def validate(self, config_text: str, device_model: str, current_view: str = "system") -> list:
        results = []
        for line in config_text.strip().splitlines():
            line = line.strip()
            if not line or line.startswith("#") or line.startswith("!"):
                continue
            if line.endswith("-view"):
                current_view = line.replace("-view", "").strip()
                continue
            if line in ("quit", "return"):
                current_view = "system"
                continue

            l1 = self._check_command_exists(line)
            results.append(l1)
            if not l1["passed"]:
                continue
            l2 = self._check_view_match(line, current_view)
            results.append(l2)
            if not l2["passed"]:
                continue
            l3 = self._check_params(line)
            results.append(l3)
            if not l3["passed"]:
                continue
            l4 = self._check_model_match(line, device_model)
            results.append(l4)
            if l4["passed"] and self._find_command_key(line) == "interface":
                current_view = "interface"
        return results

    def assess(self, config_text: str, device_model: str) -> dict:
        """返回模拟器配置预检结果；真实执行仍由任务确认链路控制。"""
        details = self.validate(config_text, device_model)
        for detail in details:
            detail["risk_level"] = self._risk_level(detail)

        errors = [
            detail["message"] if not detail["passed"] else f"不允许作为配置任务执行: {detail['command']}"
            for detail in details
            if not detail["passed"] or detail["risk_level"] == "blocked"
        ]
        return {
            "valid": not errors,
            "deploy_allowed": not errors,
            "requires_confirmation": False,
            "config_preview": config_text,
            "details": details,
            "errors": errors,
        }

    @staticmethod
    def _risk_level(detail: dict) -> str:
        if not detail["passed"] or VRPValidator.check_high_risk_commands(detail["command"]):
            return "blocked"
        command = detail["command"].lower()
        if command.startswith(("ospf ", "bgp ")):
            return "dangerous"
        if command.startswith(("ip address ", "sysname ")):
            return "warning"
        return "safe"

    def _check_command_exists(self, line: str) -> dict:
        if line.lower() == "display" or line.lower().startswith(("display ", "dis ")):
            return {"level": "L1", "command": line, "passed": False, "message": "展示命令不能作为配置下发"}
        cmd_key = self._find_command_key(line)
        if cmd_key and cmd_key in self.command_registry:
            return {"level": "L1", "command": line, "passed": True, "message": f"命令已注册: {cmd_key}"}
        return {"level": "L1", "command": line, "passed": True, "message": "未注册命令交由模拟器设备校验"}

    def _check_view_match(self, line: str, current_view: str) -> dict:
        cmd_key = self._find_command_key(line)
        if not cmd_key:
            return {"level": "L2", "command": line, "passed": True, "message": "跳过"}
        expected_view = self.command_registry[cmd_key]["view"]
        if expected_view == current_view or expected_view == "*":
            return {"level": "L2", "command": line, "passed": True, "message": f"视图匹配: {current_view}"}
        return {"level": "L2", "command": line, "passed": False, "message": f"视图不匹配: 需要{expected_view}，当前{current_view}"}

    def _check_params(self, line: str) -> dict:
        cmd_key = self._find_command_key(line)
        if not cmd_key:
            return {"level": "L3", "command": line, "passed": True, "message": "跳过"}
        param_defs = self.command_registry[cmd_key].get("params", [])
        if not param_defs:
            return {"level": "L3", "command": line, "passed": True, "message": "无参数需校验"}
        parts = line.split()
        cmd_parts = cmd_key.split()
        param_values = parts[len(cmd_parts):]
        for i, param_def in enumerate(param_defs):
            if i >= len(param_values):
                return {"level": "L3", "command": line, "passed": False, "message": f"缺少参数: {param_def['name']}"}
            if not re.match(param_def["pattern"], param_values[i]):
                return {"level": "L3", "command": line, "passed": False, "message": f"参数{param_def['name']}格式不合法: {param_values[i]}"}
        return {"level": "L3", "command": line, "passed": True, "message": "参数校验通过"}

    def _check_model_match(self, line: str, model: str) -> dict:
        cmd_key = self._find_command_key(line)
        if not cmd_key:
            return {"level": "L4", "command": line, "passed": True, "message": "跳过"}
        compatible = self.command_registry[cmd_key].get("models", ["*"])
        if "*" in compatible or model in compatible:
            return {"level": "L4", "command": line, "passed": True, "message": f"型号兼容: {model}"}
        return {"level": "L4", "command": line, "passed": False, "message": f"型号不兼容: 命令适用于{compatible}，目标{model}"}

    def _find_command_key(self, line: str) -> Optional[str]:
        parts = line.split()
        for length in range(min(len(parts), 4), 0, -1):
            candidate = " ".join(parts[:length])
            if candidate in self.command_registry:
                return candidate
        return None

    @staticmethod
    def check_high_risk_commands(config_text: str) -> list:
        detected = []
        for line in config_text.strip().splitlines():
            line = line.strip()
            for pattern in HIGH_RISK_COMMANDS:
                if re.match(pattern, line, re.IGNORECASE):
                    detected.append(line)
                    break
        return detected
