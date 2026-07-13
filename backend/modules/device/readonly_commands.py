"""Read-only command profiles used by topology runtime checks."""

COMMON_READONLY_COMMANDS = (
    "display version",
    "display interface brief",
    "display lldp neighbor brief",
)


def get_readonly_commands(device_type: str, model: str | None = None) -> tuple[str, ...]:
    # Current eNSP Huawei routers and switches share this verified command baseline.
    return COMMON_READONLY_COMMANDS
