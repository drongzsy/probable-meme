"""Netmiko SSH执行器"""
import asyncio
from core.logger import get_logger

logger = get_logger("ssh")


class NetmikoExecutor:
    def __init__(self, host: str, username: str, password: str, port: int = 22, timeout: int = 10):
        self.host = host
        self.username = username
        self.password = password
        self.port = port
        self.timeout = timeout
        self._device = None

    async def connect(self):
        from netmiko import ConnectHandler
        device_params = {
            "device_type": "huawei_vrp",
            "host": self.host,
            "username": self.username,
            "password": self.password,
            "port": self.port,
            "timeout": self.timeout,
        }
        loop = asyncio.get_event_loop()
        self._device = await loop.run_in_executor(None, lambda: ConnectHandler(**device_params))

    async def disconnect(self):
        if self._device:
            loop = asyncio.get_event_loop()
            await loop.run_in_executor(None, self._device.disconnect)
            self._device = None

    async def send_command(self, command: str) -> str:
        if not self._device:
            raise RuntimeError("未连接")
        loop = asyncio.get_event_loop()
        return await loop.run_in_executor(None, lambda: self._device.send_command(command))

    async def send_config_set(self, commands: list) -> str:
        if not self._device:
            raise RuntimeError("未连接")
        loop = asyncio.get_event_loop()
        return await loop.run_in_executor(None, lambda: self._device.send_config_set(commands))

    async def save_config(self) -> str:
        if not self._device:
            raise RuntimeError("未连接")
        loop = asyncio.get_event_loop()
        return await loop.run_in_executor(None, lambda: self._device.save_config())


class SSHExecutor:
    """原生SSH执行器（paramiko封装）"""
    def __init__(self, host: str, username: str, password: str, port: int = 22, timeout: int = 10):
        self.host = host
        self.username = username
        self.password = password
        self.port = port
        self.timeout = timeout
        self._client = None
        self._channel = None

    async def connect(self):
        import paramiko
        self._client = paramiko.SSHClient()
        self._client.set_missing_host_key_policy(paramiko.AutoAddPolicy())
        loop = asyncio.get_event_loop()
        await loop.run_in_executor(None, lambda: self._client.connect(
            hostname=self.host, port=self.port, username=self.username,
            password=self.password, timeout=self.timeout, allow_agent=False, look_for_keys=False
        ))

    async def disconnect(self):
        if self._client:
            self._client.close()
            self._client = None

    async def execute(self, command: str, timeout: int = 30) -> str:
        if not self._client:
            raise RuntimeError("未连接")
        loop = asyncio.get_event_loop()
        stdin, stdout, stderr = await loop.run_in_executor(None, lambda: self._client.exec_command(command, timeout=timeout))
        return stdout.read().decode("utf-8", errors="replace")
