"""Ansible执行器测试"""
import asyncio
import os
import pytest
from unittest.mock import patch, AsyncMock
from engines.ansible_exec import AnsibleExecutor


class TestAnsibleExecutor:
    """Ansible执行器测试"""

    def setup_method(self):
        self.executor = AnsibleExecutor(
            hosts=["192.168.100.1", "192.168.100.2"],
            username="admin",
            password="test_password_123",
            port=22,
            timeout=10,
        )

    def teardown_method(self):
        self.executor._cleanup()

    # === 初始化 ===

    def test_init_stores_params(self):
        assert self.executor.hosts == ["192.168.100.1", "192.168.100.2"]
        assert self.executor.username == "admin"
        assert self.executor.password == "test_password_123"
        assert self.executor.port == 22
        assert self.executor.timeout == 10

    def test_init_defaults(self):
        ex = AnsibleExecutor(hosts=["10.0.0.1"], username="u", password="p")
        assert ex.port == 22
        assert ex.timeout == 30
        assert ex.become_password is None

    # === Inventory生成 ===

    def test_write_inventory_creates_file(self):
        self.executor._write_inventory()
        assert self.executor._inventory_path is not None
        assert os.path.exists(self.executor._inventory_path)

    def test_write_inventory_content(self):
        self.executor._write_inventory()
        with open(self.executor._inventory_path) as f:
            content = f.read()
        assert "[targets]" in content
        assert "192.168.100.1" in content
        assert "192.168.100.2" in content
        assert "ansible_user=admin" in content
        assert "ansible_network_os=huawei_vrp" in content
        assert "ansible_connection=network_cli" in content

    # === Playbook生成 ===

    def test_write_playbook_creates_file(self):
        self.executor._write_playbook("---\n- hosts: all\n  tasks: []")
        assert self.executor._playbook_path is not None
        assert os.path.exists(self.executor._playbook_path)

    def test_write_playbook_content(self):
        pb = "---\n- hosts: all\n  tasks:\n    - name: test\n      shell: echo hello"
        self.executor._write_playbook(pb)
        with open(self.executor._playbook_path) as f:
            assert f.read() == pb

    # === 命令构建 ===

    def test_build_command_basic(self):
        self.executor._playbook_path = "/tmp/pb.yml"
        self.executor._inventory_path = "/tmp/inv.ini"
        cmd = self.executor._build_command()
        assert "ansible-playbook" in cmd
        assert "/tmp/pb.yml" in cmd
        assert "-i" in cmd
        assert "/tmp/inv.ini" in cmd
        assert "--timeout" in cmd
        assert "10" in cmd

    def test_build_command_with_extra_vars(self):
        self.executor._playbook_path = "/tmp/pb.yml"
        self.executor._inventory_path = "/tmp/inv.ini"
        cmd = self.executor._build_command(extra_vars={"vlan": 100})
        assert "--extra-vars" in cmd
        assert '{"vlan": 100}' in cmd

    def test_build_command_with_become(self):
        self.executor.become_password = "root123"
        self.executor._playbook_path = "/tmp/pb.yml"
        self.executor._inventory_path = "/tmp/inv.ini"
        cmd = self.executor._build_command()
        assert "--become" in cmd
        assert "--become-pass" in cmd

    def test_build_adhoc_command(self):
        self.executor._inventory_path = "/tmp/inv.ini"
        cmd = self.executor._build_adhoc_command("shell", "display version")
        assert "ansible" in cmd
        assert "-m" in cmd
        assert "shell" in cmd
        assert "-a" in cmd
        assert "display version" in cmd

    def test_build_adhoc_command_no_args(self):
        self.executor._inventory_path = "/tmp/inv.ini"
        cmd = self.executor._build_adhoc_command("ping", "")
        assert "-a" not in cmd

    # === 清理 ===

    def test_cleanup_removes_temp_files(self):
        self.executor._write_inventory()
        self.executor._write_playbook("---\n- hosts: all")
        inv_path = self.executor._inventory_path
        pb_path = self.executor._playbook_path
        assert os.path.exists(inv_path)
        assert os.path.exists(pb_path)
        self.executor._cleanup()
        assert not os.path.exists(inv_path)
        assert not os.path.exists(pb_path)
        assert self.executor._inventory_path is None
        assert self.executor._playbook_path is None

    def test_cleanup_handles_none_paths(self):
        self.executor._inventory_path = None
        self.executor._playbook_path = None
        self.executor._cleanup()  # should not raise

    def test_cleanup_handles_missing_files(self):
        self.executor._inventory_path = "/nonexistent/path"
        self.executor._playbook_path = "/nonexistent/path"
        self.executor._cleanup()  # should not raise

    # === Playbook执行（mock subprocess）===

    def test_run_playbook_success(self):
        mock_proc = AsyncMock()
        mock_proc.communicate = AsyncMock(return_value=(b"PLAY RECAP ***\nok=1", b""))
        mock_proc.returncode = 0

        async def _run():
            with patch("asyncio.create_subprocess_exec", return_value=mock_proc):
                return await self.executor.run_playbook("---\n- hosts: all\n  tasks: []")

        result = asyncio.run(_run())
        assert result["success"] is True
        assert result["rc"] == 0
        assert "PLAY RECAP" in result["output"]
        assert result["error"] == ""

    def test_run_playbook_failure(self):
        mock_proc = AsyncMock()
        mock_proc.communicate = AsyncMock(return_value=(b"", b"ERROR: unreachable"))
        mock_proc.returncode = 2

        async def _run():
            with patch("asyncio.create_subprocess_exec", return_value=mock_proc):
                return await self.executor.run_playbook("---\n- hosts: all\n  tasks: []")

        result = asyncio.run(_run())
        assert result["success"] is False
        assert result["rc"] == 2
        assert "unreachable" in result["error"]

    def test_run_playbook_exception(self):
        async def _run():
            with patch("asyncio.create_subprocess_exec", side_effect=OSError("not found")):
                return await self.executor.run_playbook("---\n- hosts: all")

        result = asyncio.run(_run())
        assert result["success"] is False
        assert result["rc"] == -1
        assert "not found" in result["error"]

    # === Ad-Hoc执行（mock subprocess）===

    def test_run_adhoc_success(self):
        mock_proc = AsyncMock()
        mock_proc.communicate = AsyncMock(return_value=(b"192.168.100.1 | SUCCESS", b""))
        mock_proc.returncode = 0

        async def _run():
            with patch("asyncio.create_subprocess_exec", return_value=mock_proc):
                return await self.executor.run_adhoc("shell", "display version")

        result = asyncio.run(_run())
        assert result["success"] is True
        assert "SUCCESS" in result["output"]

    def test_run_adhoc_failure(self):
        mock_proc = AsyncMock()
        mock_proc.communicate = AsyncMock(return_value=(b"", b"UNREACHABLE"))
        mock_proc.returncode = 4

        async def _run():
            with patch("asyncio.create_subprocess_exec", return_value=mock_proc):
                return await self.executor.run_adhoc("shell", "display version")

        result = asyncio.run(_run())
        assert result["success"] is False
        assert result["rc"] == 4

    # === Playbook内容生成场景 ===

    def test_generate_vrp_config_playbook(self):
        """测试生成VRP配置下发playbook的场景"""
        playbook = """---
- hosts: all
  gather_facts: no
  tasks:
    - name: 配置下发
      huawei_vrp_config:
        lines:
          - sysname CoreRouter
          - interface GigabitEthernet0/0/1
          - ip address 10.0.0.1 255.255.255.0
        save_when: changed
"""
        self.executor._write_playbook(playbook)
        with open(self.executor._playbook_path) as f:
            content = f.read()
        assert "huawei_vrp_config" in content
        assert "sysname CoreRouter" in content

    def test_generate_backup_playbook(self):
        """测试生成配置备份playbook的场景"""
        playbook = """---
- hosts: all
  gather_facts: no
  tasks:
    - name: 备份当前配置
      huawei_vrp_config:
        backup: yes
        backup_options:
          dir_path: /tmp/backup
"""
        self.executor._write_playbook(playbook)
        with open(self.executor._playbook_path) as f:
            content = f.read()
        assert "backup" in content
