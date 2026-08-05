"""配置回读差异比较工具。"""


class ConfigVerifier:
    """阶段4只提供纯差异比较；状态、锁和审计均由 DeployService 受控处理。"""

    @staticmethod
    def compare(left: str, right: str) -> dict[str, list[str]]:
        """返回可供页面、导出和 AI 报告复用的结构化差异。"""
        left_lines = ConfigVerifier._normalize_config(left)
        right_lines = ConfigVerifier._normalize_config(right)
        return {
            "added": sorted(right_lines - left_lines),
            "removed": sorted(left_lines - right_lines),
            "changed": [],
        }

    @staticmethod
    def _compare_config(expected: str, actual: str) -> str | None:
        """对比期望配置与实际配置。"""
        expected_lines = ConfigVerifier._normalize_config(expected)
        actual_lines = ConfigVerifier._normalize_config(actual)
        missing = set(expected_lines) - set(actual_lines)
        extra = set(actual_lines) - set(expected_lines)
        if not missing and not extra:
            return None
        diff_parts = []
        if missing:
            diff_parts.append(f"缺失配置行: {sorted(missing)}")
        if extra:
            diff_parts.append(f"多余配置行: {sorted(extra)}")
        return "; ".join(diff_parts)

    @staticmethod
    def _normalize_config(config_text: str) -> set[str]:
        """去除注释、空行和无关空白后进行不区分大小写比较。"""
        lines = set()
        for line in config_text.splitlines():
            stripped = line.strip()
            if not stripped or stripped.startswith("#") or stripped.startswith("!"):
                continue
            if "[SIM-ENV]" in stripped:
                continue
            lines.add(" ".join(stripped.split()).lower())
        return lines
