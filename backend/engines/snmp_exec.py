"""SNMP采集执行器"""
import asyncio
from core.logger import get_logger

logger = get_logger("monitor")


class SNMPExecutor:
    """SNMP采集执行器"""

    def __init__(self, host: str, community: str = "public", port: int = 161, timeout: int = 10):
        self.host = host
        self.community = community
        self.port = port
        self.timeout = timeout

    async def get(self, oid: str) -> str | None:
        """SNMP GET"""
        try:
            from pysnmp.hlapi.v3arch.asyncio import (
                get_cmd, SnmpEngine, CommunityData, UdpTransportTarget, ContextData, ObjectType, ObjectIdentity
            )
            iterator = get_cmd(
                SnmpEngine(),
                CommunityData(self.community),
                await UdpTransportTarget.create((self.host, self.port), timeout=self.timeout, retries=1),
                ContextData(),
                ObjectType(ObjectIdentity(oid))
            )
            errorIndication, errorStatus, errorIndex, varBinds = await iterator
            if errorIndication or errorStatus:
                return None
            for varBind in varBinds:
                return str(varBind[1])
            return None
        except Exception as e:
            logger.warning("snmp_get_failed", host=self.host, oid=oid, error=str(e))
            return None

    async def walk(self, oid: str) -> dict:
        """SNMP WALK"""
        results = {}
        try:
            from pysnmp.hlapi.v3arch.asyncio import (
                next_cmd, SnmpEngine, CommunityData, UdpTransportTarget, ContextData, ObjectType, ObjectIdentity
            )
            iterator = next_cmd(
                SnmpEngine(),
                CommunityData(self.community),
                await UdpTransportTarget.create((self.host, self.port), timeout=self.timeout, retries=1),
                ContextData(),
                ObjectType(ObjectIdentity(oid)),
                lexicographicMode=False
            )
            async for errorIndication, errorStatus, errorIndex, varBinds in iterator:
                if errorIndication or errorStatus:
                    break
                for varBind in varBinds:
                    results[str(varBind[0])] = str(varBind[1])
        except Exception as e:
            logger.warning("snmp_walk_failed", host=self.host, oid=oid, error=str(e))
        return results

    async def close(self):
        pass
