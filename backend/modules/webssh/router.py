"""WebSSH路由"""
from fastapi import APIRouter, WebSocket, WebSocketDisconnect
from core.database import get_session_factory
from core.security import decode_access_token
from modules.webssh.proxy import SSHProxySession
from modules.webssh.session_logger import TerminalSessionLogger
from modules.device.service import DeviceService
import json

# 确保所有模型已导入
from modules.auth.models import User, AuditLog
from modules.device.models import Device, Topology, TopologyLink
from modules.deploy.models import DeployTask, ConfigTemplate, ConfigVersion
from modules.monitor.models import MetricRecord, Alarm
from modules.training.models import TrainingLab, TrainingSession, FaultInjection

router = APIRouter(tags=["WebSSH终端"])


@router.websocket("/ws/ssh/{device_id}")
async def webssh_websocket(websocket: WebSocket, device_id: int):
    """WebSSH WebSocket端点 - token通过子协议传递，accept前验证"""

    # 从sec-websocket-protocol头提取token
    protocols = websocket.headers.get("sec-websocket-protocol", "").split(", ")
    token = None
    for p in protocols:
        p = p.strip().strip('"')
        if p and p != "token":
            token = p
            break

    # accept前验证token，无效则拒绝连接
    if not token:
        await websocket.close(code=4001, reason="缺少认证token")
        return

    try:
        payload = decode_access_token(token)
        user_id = int(payload["sub"])
    except Exception:
        await websocket.close(code=4001, reason="认证失败")
        return

    # token有效，接受WebSocket连接
    await websocket.accept()

    # 获取数据库会话工厂
    session_factory = get_session_factory()
    if session_factory is None:
        await websocket.send_text(json.dumps({"type": "error", "message": "数据库未初始化"}))
        await websocket.close(code=4005)
        return

    # 获取设备信息
    async with session_factory() as db:
        try:
            device = await DeviceService.get_device(db, device_id)
        except ValueError:
            await websocket.send_text(json.dumps({"type": "error", "message": "设备不存在"}))
            await websocket.close(code=4004)
            return

        credentials = await DeviceService.get_device_credentials(device)
        session_logger = TerminalSessionLogger(user_id=user_id, device_ip=device.mgmt_ip)
        proxy = SSHProxySession(
            websocket=websocket, device_ip=device.mgmt_ip,
            ssh_port=device.ssh_port, username=credentials["username"],
            password=credentials["password"], session_logger=session_logger
        )
        await proxy.start()
