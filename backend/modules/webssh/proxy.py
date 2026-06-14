"""WebSSH代理 - WebSocket与SSH之间的双向数据转发"""
import asyncio
import paramiko
import json
from datetime import datetime
from fastapi import WebSocket, WebSocketDisconnect
from core.logger import get_logger
from core.config import get_settings

logger = get_logger("webssh")


class SSHProxySession:
    """SSH代理会话 - 管理WebSocket与SSH之间的双向数据转发"""

    def __init__(self, websocket: WebSocket, device_ip: str, ssh_port: int, username: str, password: str, session_logger=None):
        self.websocket = websocket
        self.device_ip = device_ip
        self.ssh_port = ssh_port
        self.username = username
        self.password = password
        self.session_logger = session_logger
        self._ssh_client: paramiko.SSHClient | None = None
        self._channel: paramiko.Channel | None = None
        self._running = False

    async def start(self):
        """启动SSH代理会话"""
        try:
            self._ssh_client = paramiko.SSHClient()
            self._ssh_client.set_missing_host_key_policy(paramiko.AutoAddPolicy())
            settings = get_settings()
            loop = asyncio.get_event_loop()
            await loop.run_in_executor(None, lambda: self._ssh_client.connect(
                hostname=self.device_ip, port=self.ssh_port,
                username=self.username, password=self.password,
                timeout=settings.ssh_connect_timeout,
                allow_agent=False, look_for_keys=False
            ))
            self._channel = self._ssh_client.invoke_shell(term="xterm-256color", width=120, height=40)
            self._channel.setblocking(0)
            self._running = True
            logger.info("webssh_session_started", device_ip=self.device_ip)
            await asyncio.gather(self._ws_to_ssh(), self._ssh_to_ws())
        except Exception as e:
            logger.error("webssh_start_failed", error=str(e))
            await self.websocket.send_text(json.dumps({"type": "error", "message": f"SSH连接失败: {e}"}))
        finally:
            await self.stop()

    async def _ws_to_ssh(self):
        """WebSocket -> SSH：转发用户输入"""
        try:
            while self._running:
                data = await self.websocket.receive_text()
                msg = json.loads(data)
                if msg.get("type") == "input":
                    if self._channel:
                        self._channel.send(msg.get("data", "").encode("utf-8"))
                        if self.session_logger:
                            self.session_logger.log_input(msg.get("data", ""))
                elif msg.get("type") == "resize":
                    if self._channel:
                        self._channel.resize_pty(width=msg.get("cols", 120), height=msg.get("rows", 40))
        except WebSocketDisconnect:
            self._running = False

    async def _ssh_to_ws(self):
        """SSH -> WebSocket：转发设备输出"""
        loop = asyncio.get_event_loop()
        try:
            while self._running:
                if self._channel and self._channel.recv_ready():
                    data = await loop.run_in_executor(None, lambda: self._channel.recv(4096))
                    if data:
                        output = data.decode("utf-8", errors="replace")
                        await self.websocket.send_text(json.dumps({"type": "output", "data": output}))
                        if self.session_logger:
                            self.session_logger.log_output(output)
                    else:
                        break
                else:
                    await asyncio.sleep(0.05)
        except Exception as e:
            logger.error("ssh_to_ws_error", error=str(e))
        finally:
            self._running = False

    async def stop(self):
        self._running = False
        if self._channel:
            self._channel.close()
        if self._ssh_client:
            self._ssh_client.close()
        if self.session_logger:
            self.session_logger.close()
