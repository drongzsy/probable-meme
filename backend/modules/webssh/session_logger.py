"""终端会话日志记录器"""
import json
import os
from datetime import datetime
from core.config import get_settings


class TerminalSessionLogger:
    """终端会话日志记录器 - JSON Lines格式保存"""

    def __init__(self, user_id: int, device_ip: str, session_id: str = None):
        self.user_id = user_id
        self.device_ip = device_ip
        self.session_id = session_id or datetime.utcnow().strftime("%Y%m%d_%H%M%S")
        settings = get_settings()
        log_dir = os.path.join(settings.log_dir, "webssh_sessions")
        os.makedirs(log_dir, exist_ok=True)
        self._file_path = os.path.join(log_dir, f"user{user_id}_{device_ip}_{self.session_id}.jsonl")
        self._file = open(self._file_path, "a", encoding="utf-8")
        self._write_entry({"type": "session_start", "user_id": user_id, "device_ip": device_ip, "timestamp": datetime.utcnow().isoformat()})

    def log_input(self, data: str):
        self._write_entry({"type": "input", "data": data, "timestamp": datetime.utcnow().isoformat()})

    def log_output(self, data: str):
        self._write_entry({"type": "output", "data": data, "timestamp": datetime.utcnow().isoformat()})

    def _write_entry(self, entry: dict):
        self._file.write(json.dumps(entry, ensure_ascii=False) + "\n")
        self._file.flush()

    def close(self):
        self._write_entry({"type": "session_end", "timestamp": datetime.utcnow().isoformat()})
        self._file.close()
