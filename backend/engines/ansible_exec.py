"""Ansible Playbook执行器"""
import asyncio
import json
import os
import re
import tempfile
from typing import Optional
from core.logger import get_logger

logger = get_logger("ansible")

_HOST_RE = re.compile(r"^[a-zA-Z0-9._:/\[\]\-]+$")

# 允许的Ansible模块白名单（防止命令注入）
ALLOWED_MODULES = frozenset({
    "command", "shell", "copy", "template", "service",
    "file", "lineinfile", "replace", "stat", "wait_for",
})


class AnsibleExecutor:
    """Ansible Playbook执行器 - 通过subprocess调用ansible-playbook"""

    def __init__(
        self,
        hosts: list[str],
        username: str,
        password: str,
        port: int = 22,
        timeout: int = 30,
        become_password: Optional[str] = None,
    ) -> None:
        for host in hosts:
            if not _HOST_RE.match(host):
                raise ValueError(f"Invalid host format: {host}")
        self.hosts = hosts
        self.username = username
        self.password = password
        self.port = port
        self.timeout = timeout
        self.become_password = become_password
        self._inventory_path: Optional[str] = None
        self._playbook_path: Optional[str] = None

    async def run_playbook(
        self,
        playbook_content: str,
        extra_vars: Optional[dict] = None,
    ) -> dict:
        """执行Ansible Playbook

        Args:
            playbook_content: YAML格式的playbook内容
            extra_vars: 额外变量

        Returns:
            dict: {"success": bool, "output": str, "error": str, "rc": int}
        """
        try:
            self._write_inventory()
            self._write_playbook(playbook_content)
            cmd = self._build_command(extra_vars)
            result = await self._execute(cmd)
            return {
                "success": result["rc"] == 0,
                "output": result["stdout"],
                "error": result["stderr"],
                "rc": result["rc"],
            }
        except (Exception, asyncio.TimeoutError) as e:
            logger.error("ansible_playbook_failed", error=str(e))
            return {"success": False, "output": "", "error": str(e), "rc": -1}
        finally:
            self._cleanup()

    async def run_adhoc(self, module: str, args: str = "") -> dict:
        """执行Ansible Ad-Hoc命令

        Args:
            module: Ansible模块名 (如 shell, command, copy)
            args: 模块参数

        Returns:
            dict: {"success": bool, "output": str, "error": str, "rc": int}
        """
        if module not in ALLOWED_MODULES:
            return {"success": False, "output": "", "error": f"不允许的模块: {module}，允许: {sorted(ALLOWED_MODULES)}", "rc": -1}
        try:
            self._write_inventory()
            cmd = self._build_adhoc_command(module, args)
            result = await self._execute(cmd)
            return {
                "success": result["rc"] == 0,
                "output": result["stdout"],
                "error": result["stderr"],
                "rc": result["rc"],
            }
        except (Exception, asyncio.TimeoutError) as e:
            logger.error("ansible_adhoc_failed", error=str(e))
            return {"success": False, "output": "", "error": str(e), "rc": -1}
        finally:
            self._cleanup()

    def _write_inventory(self) -> None:
        """生成临时inventory文件"""
        lines = ["[targets]"]
        for host in self.hosts:
            lines.append(
                f"{host} ansible_user={self.username} ansible_password={self.password} "
                f"ansible_port={self.port} ansible_timeout={self.timeout} "
                f"ansible_network_os=huawei_vrp ansible_connection=network_cli"
            )
        fd, self._inventory_path = tempfile.mkstemp(suffix=".ini", prefix="ansible_inv_")
        os.chmod(self._inventory_path, 0o600)
        with os.fdopen(fd, "w") as f:
            f.write("\n".join(lines) + "\n")

    def _write_playbook(self, content: str) -> None:
        """生成临时playbook文件"""
        fd, self._playbook_path = tempfile.mkstemp(suffix=".yml", prefix="ansible_pb_")
        os.chmod(self._playbook_path, 0o600)
        with os.fdopen(fd, "w") as f:
            f.write(content)

    def _build_command(self, extra_vars: Optional[dict] = None) -> list[str]:
        """构建ansible-playbook命令"""
        cmd = [
            "ansible-playbook",
            self._playbook_path,
            "-i", self._inventory_path,
            "--timeout", str(self.timeout),
            "-v",
        ]
        if extra_vars:
            cmd.extend(["--extra-vars", json.dumps(extra_vars)])
        if self.become_password:
            cmd.extend(["--become", "--become-pass", self.become_password])
        return cmd

    def _build_adhoc_command(self, module: str, args: str) -> list[str]:
        """构建ansible ad-hoc命令"""
        cmd = [
            "ansible",
            "all",
            "-i", self._inventory_path,
            "-m", module,
            "--timeout", str(self.timeout),
        ]
        if args:
            cmd.extend(["-a", args])
        return cmd

    async def _execute(self, cmd: list[str]) -> dict:
        """异步执行命令"""
        sensitive = {self.password, self.become_password}
        safe_cmd = [c if c not in sensitive else "***" for c in cmd]
        logger.info("ansible_exec", cmd=safe_cmd)
        proc = await asyncio.create_subprocess_exec(
            *cmd,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
            env={**os.environ, "ANSIBLE_HOST_KEY_CHECKING": "False"},
        )
        try:
            stdout, stderr = await asyncio.wait_for(
                proc.communicate(), timeout=self.timeout * len(self.hosts) + 60
            )
        except asyncio.TimeoutError:
            proc.kill()
            await proc.wait()
            return {"rc": -1, "stdout": "", "stderr": "Execution timed out"}
        return {
            "rc": proc.returncode or 0,
            "stdout": stdout.decode("utf-8", errors="replace"),
            "stderr": stderr.decode("utf-8", errors="replace"),
        }

    def _cleanup(self) -> None:
        """清理临时文件"""
        for path in (self._inventory_path, self._playbook_path):
            if path and os.path.exists(path):
                try:
                    os.unlink(path)
                except OSError as e:
                    logger.warning("cleanup_failed", path=path, error=str(e))
        self._inventory_path = None
        self._playbook_path = None
