"""拓扑自动发现引擎"""
import asyncio
import time
from dataclasses import dataclass, field
from typing import Optional
from core.logger import get_logger
from core.retry_engine import RetryEngine
from core.config import get_settings

logger = get_logger("topology")


@dataclass
class DiscoveredDevice:
    mgmt_ip: str
    hostname: str = ""
    device_type: str = "router"
    model: str = ""
    vrp_version: str = ""
    lldp_neighbors: list = field(default_factory=list)
    interfaces: dict = field(default_factory=dict)
    discovery_source: str = "lldp"


@dataclass
class DiscoveredLink:
    source_ip: str
    source_interface: str
    target_ip: str
    target_interface: str
    discovery_source: str = "lldp"


@dataclass
class DiscoveryResult:
    devices: list = field(default_factory=list)
    links: list = field(default_factory=list)
    errors: list = field(default_factory=list)
    elapsed_seconds: float = 0.0
    total_discovered: int = 0


class TopologyDiscovery:
    """
    拓扑自动发现引擎
    支持三种发现模式：eNSP API > LLDP递归 > CDP降级 > 子网扫描
    """

    def __init__(self, db, credential_resolver):
        self.db = db
        self.credential_resolver = credential_resolver
        self.settings = get_settings()
        self.retry = RetryEngine(max_retries=3, backoff_base=1.0)
        self._visited_ips: set = set()
        self._semaphore = asyncio.Semaphore(self.settings.topology_concurrent_ssh)

    async def discover_from_seed(self, seed_ip: str, max_depth: int = None) -> DiscoveryResult:
        """LLDP递归发现 - 从种子设备出发逐跳发现邻居"""
        if max_depth is None:
            max_depth = min(self.settings.topology_max_depth, 10)

        start_time = time.monotonic()
        result = DiscoveryResult()
        self._visited_ips = set()

        queue = asyncio.Queue()
        await queue.put((seed_ip, 0))

        while not queue.empty():
            elapsed = time.monotonic() - start_time
            if elapsed > self.settings.topology_discovery_timeout:
                result.errors.append(f"发现超时: 已用时{elapsed:.1f}s, 已发现{result.total_discovered}台设备")
                break

            batch = []
            while not queue.empty() and len(batch) < self.settings.topology_concurrent_ssh:
                ip, depth = await queue.get()
                if ip not in self._visited_ips and depth <= max_depth:
                    self._visited_ips.add(ip)
                    batch.append((ip, depth))

            if not batch:
                break

            tasks = [self._discover_single_device(ip, depth) for ip, depth in batch]
            discoveries = await asyncio.gather(*tasks, return_exceptions=True)

            for (ip, depth), discovery in zip(batch, discoveries):
                if isinstance(discovery, Exception):
                    result.errors.append(f"发现 {ip} 失败: {discovery}")
                    continue
                if discovery is None:
                    continue
                device, links, neighbors = discovery
                result.devices.append(device)
                result.links.extend(links)
                result.total_discovered += 1
                for neighbor_ip, local_if, remote_if in neighbors:
                    if neighbor_ip not in self._visited_ips:
                        await queue.put((neighbor_ip, depth + 1))

        result.elapsed_seconds = time.monotonic() - start_time
        logger.info("topology_discovery_complete", seed_ip=seed_ip, devices_found=len(result.devices), links_found=len(result.links), elapsed=f"{result.elapsed_seconds:.1f}s")
        return result

    async def _discover_single_device(self, ip: str, depth: int):
        """发现单台设备"""
        async with self._semaphore:
            try:
                credentials = await self.credential_resolver(ip)
                device_info = await self.retry.execute(self._ssh_get_device_info, ip, credentials)
                lldp_neighbors = await self.retry.execute(self._ssh_get_lldp_neighbors, ip, credentials)

                if lldp_neighbors is None:
                    # LLDP未开启，尝试CDP
                    logger.info("lldp_unavailable_try_cdp", ip=ip, depth=depth)
                    cdp_neighbors = await self.retry.execute(self._ssh_get_cdp_neighbors, ip, credentials)
                    if cdp_neighbors is not None:
                        lldp_neighbors = cdp_neighbors
                        discovery_source = "cdp"
                    else:
                        # 标记为isolated
                        device = DiscoveredDevice(mgmt_ip=ip, hostname=device_info.get("hostname", ""), device_type=device_info.get("device_type", "router"), model=device_info.get("model", ""), vrp_version=device_info.get("vrp_version", ""), discovery_source="isolated")
                        return device, [], []

                links = []
                neighbor_ips = []
                for neighbor in lldp_neighbors:
                    neighbor_ip = neighbor.get("neighbor_mgmt_ip", "")
                    local_if = neighbor.get("local_interface", "")
                    remote_if = neighbor.get("remote_interface", "")
                    if neighbor_ip:
                        links.append(DiscoveredLink(source_ip=ip, source_interface=local_if, target_ip=neighbor_ip, target_interface=remote_if, discovery_source="lldp"))
                        neighbor_ips.append((neighbor_ip, local_if, remote_if))

                device = DiscoveredDevice(mgmt_ip=ip, hostname=device_info.get("hostname", ""), device_type=device_info.get("device_type", "router"), model=device_info.get("model", ""), vrp_version=device_info.get("vrp_version", ""), lldp_neighbors=lldp_neighbors, discovery_source="lldp")
                return device, links, neighbor_ips
            except Exception as e:
                logger.error("discover_device_failed", ip=ip, error=str(e))
                raise

    async def _ssh_get_device_info(self, ip: str, credentials: dict) -> dict:
        """SSH获取设备基本信息"""
        from engines.netmiko_exec import NetmikoExecutor
        executor = NetmikoExecutor(host=ip, username=credentials["username"], password=credentials["password"], timeout=self.settings.ssh_connect_timeout)
        try:
            await executor.connect()
            hostname = await executor.send_command("display current-configuration | include sysname")
            version = await executor.send_command("display version")
            return {"hostname": self._parse_sysname(hostname), "model": self._parse_model(version), "vrp_version": self._parse_vrp_version(version), "device_type": "router"}
        finally:
            await executor.disconnect()

    async def _ssh_get_lldp_neighbors(self, ip: str, credentials: dict) -> Optional[list]:
        """SSH获取LLDP邻居信息"""
        from engines.netmiko_exec import NetmikoExecutor
        executor = NetmikoExecutor(host=ip, username=credentials["username"], password=credentials["password"], timeout=self.settings.ssh_connect_timeout)
        try:
            await executor.connect()
            lldp_status = await executor.send_command("display lldp neighbor brief")
            if "Error" in lldp_status or "Unrecognized" in lldp_status:
                return None
            return self._parse_lldp_output(lldp_status)
        finally:
            await executor.disconnect()

    async def _ssh_get_cdp_neighbors(self, ip: str, credentials: dict) -> Optional[list]:
        """SSH获取CDP邻居信息（LLDP降级）"""
        from engines.netmiko_exec import NetmikoExecutor
        executor = NetmikoExecutor(host=ip, username=credentials["username"], password=credentials["password"], timeout=self.settings.ssh_connect_timeout)
        try:
            await executor.connect()
            cdp_status = await executor.send_command("display cdp neighbor brief")
            if "Error" in cdp_status or "Unrecognized" in cdp_status:
                return None
            return self._parse_cdp_output(cdp_status)
        finally:
            await executor.disconnect()

    async def discover_from_subnet(self, subnet: str) -> DiscoveryResult:
        """子网扫描发现（兜底方案）"""
        import ipaddress
        start_time = time.monotonic()
        result = DiscoveryResult()
        network = ipaddress.ip_network(subnet, strict=False)
        hosts = list(network.hosts())

        batch_size = self.settings.topology_concurrent_ssh
        for i in range(0, len(hosts), batch_size):
            batch = hosts[i:i + batch_size]
            tasks = [self._ping_and_identify(str(host)) for host in batch]
            discoveries = await asyncio.gather(*tasks, return_exceptions=True)
            for host, discovery in zip(batch, discoveries):
                if isinstance(discovery, Exception):
                    continue
                if discovery:
                    result.devices.append(discovery)
                    result.total_discovered += 1

        result.elapsed_seconds = time.monotonic() - start_time
        logger.info("subnet_scan_complete", subnet=subnet, devices_found=result.total_discovered)
        return result

    async def refresh_topology(self, topology_id: int) -> dict:
        """刷新拓扑中所有设备的状态"""
        from modules.device.service import DeviceService
        from modules.device.models import DeviceStatus
        devices = await DeviceService.get_devices_by_topology(self.db, topology_id)

        results = {"online": 0, "offline": 0, "skipped": 0, "errors": []}
        for device in devices:
            if device.status == DeviceStatus.MAINTENANCE:
                results["skipped"] += 1
                continue
            try:
                health = await self._check_device_health(device)
                new_status = DeviceStatus.ONLINE if health else DeviceStatus.OFFLINE
                if device.status != new_status:
                    await DeviceService.update_device_status(self.db, device.id, new_status)
                results["online" if health else "offline"] += 1
            except Exception as e:
                results["errors"].append(f"{device.hostname}: {e}")

        return results

    async def export_topology_json(self, topology_id: int) -> dict:
        """导出拓扑为AntV G6兼容的JSON格式"""
        from modules.device.service import DeviceService, TopologyService
        devices = await DeviceService.get_devices_by_topology(self.db, topology_id)
        links = await TopologyService.get_links(self.db, topology_id)

        nodes = []
        for dev in devices:
            from modules.device.models import DeviceStatus
            if dev.status == DeviceStatus.UNKNOWN:
                continue
            color_map = {"online": "#52c41a", "offline": "#d9d9d9", "maintenance": "#faad14"}
            nodes.append({
                "id": str(dev.id), "label": dev.hostname, "type": dev.device_type.value,
                "status": dev.status.value, "model": dev.model or "", "mgmt_ip": dev.mgmt_ip,
                "style": {"fill": color_map.get(dev.status.value, "#d9d9d9"), "stroke": "#333", "lineWidth": 2 if dev.status == DeviceStatus.MAINTENANCE else 1}
            })

        edges = []
        for link in links:
            edges.append({
                "source": str(link.source_device_id), "target": str(link.target_device_id),
                "label": f"{link.source_interface} <-> {link.target_interface}",
                "status": link.status, "discovery_source": link.discovery_source or "",
                "style": {"stroke": "#52c41a" if link.status == "up" else "#d9d9d9", "lineDash": None if link.status == "up" else [4, 4], "lineWidth": 2}
            })

        return {"nodes": nodes, "edges": edges}

    async def _check_device_health(self, device) -> bool:
        """检查设备健康状态：先ping再SSH"""
        import subprocess
        try:
            proc = await asyncio.create_subprocess_exec("ping", "-c", "1", "-W", "3", device.mgmt_ip, stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.DEVNULL)
            await asyncio.wait_for(proc.wait(), timeout=5)
            if proc.returncode != 0:
                return False
        except Exception:
            return False

        try:
            credentials = await self.credential_resolver(device.mgmt_ip)
            from engines.ssh_exec import SSHExecutor
            ssh = SSHExecutor(host=device.mgmt_ip, port=device.ssh_port, username=credentials["username"], password=credentials["password"], timeout=5)
            await ssh.connect()
            await ssh.disconnect()
            return True
        except Exception:
            return False

    async def _ping_and_identify(self, ip: str):
        """Ping并识别设备"""
        try:
            proc = await asyncio.create_subprocess_exec("ping", "-c", "1", "-W", "2", ip, stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.DEVNULL)
            await asyncio.wait_for(proc.wait(), timeout=3)
            if proc.returncode == 0:
                return DiscoveredDevice(mgmt_ip=ip, hostname=f"device-{ip}", discovery_source="subnet")
        except Exception:
            pass
        return None

    @staticmethod
    def _parse_sysname(output: str) -> str:
        for line in output.strip().splitlines():
            if "sysname" in line.lower():
                parts = line.split()
                return parts[-1] if parts else ""
        return ""

    @staticmethod
    def _parse_model(output: str) -> str:
        for line in output.strip().splitlines():
            if "HUAWEI" in line or "Quidway" in line:
                parts = line.split()
                for part in parts:
                    if any(part.startswith(p) for p in ["NE", "AR", "S", "USG"]):
                        return part
        return ""

    @staticmethod
    def _parse_vrp_version(output: str) -> str:
        import re
        for line in output.strip().splitlines():
            if "VRP" in line:
                match = re.search(r'VRP.*?(\d+\.\d+[\w]*)', line)
                if match:
                    return match.group(1)
        return ""

    @staticmethod
    def _parse_lldp_output(output: str) -> list:
        neighbors = []
        lines = output.strip().splitlines()
        for line in lines[1:]:
            parts = line.split()
            if len(parts) >= 4:
                neighbors.append({
                    "local_interface": parts[0], "neighbor_name": parts[1],
                    "neighbor_mgmt_ip": parts[2] if len(parts) > 2 else "",
                    "remote_interface": parts[3] if len(parts) > 3 else "",
                })
        return neighbors

    @staticmethod
    def _parse_cdp_output(output: str) -> list:
        neighbors = []
        lines = output.strip().split('\n')
        for line in lines:
            if '|' in line and 'Local' not in line and 'Device' not in line:
                parts = [p.strip() for p in line.split('|')]
                if len(parts) >= 4:
                    neighbors.append({
                        "local_interface": parts[1], "neighbor_hostname": parts[2],
                        "neighbor_mgmt_ip": parts[3] if len(parts) > 3 else "",
                        "remote_interface": parts[4] if len(parts) > 4 else "",
                        "discovery_protocol": "cdp"
                    })
        return neighbors if neighbors else None
