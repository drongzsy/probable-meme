"""认证模块服务"""
from datetime import datetime, timezone
import re
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from core.security import hash_password, verify_password, create_access_token
from core.logger import get_logger
from modules.auth.models import User, AuditLog, UserRole

logger = get_logger("audit")


def _validate_password(password: str) -> None:
    """验证密码复杂度"""
    if len(password) < 8:
        raise ValueError("密码长度不能少于8位")
    if not re.search(r'[A-Z]', password):
        raise ValueError("密码必须包含大写字母")
    if not re.search(r'[a-z]', password):
        raise ValueError("密码必须包含小写字母")
    if not re.search(r'\d', password):
        raise ValueError("密码必须包含数字")


class AuthService:
    @staticmethod
    async def login(db: AsyncSession, username: str, password: str) -> dict:
        result = await db.execute(select(User).where(User.username == username))
        user = result.scalar_one_or_none()
        if not user or not verify_password(password, user.hashed_password):
            raise ValueError("用户名或密码错误")
        if not user.is_active:
            raise ValueError("账号已被禁用")

        user.last_login_at = datetime.now(timezone.utc)
        await db.commit()
        await db.refresh(user)

        token = create_access_token(user.id, user.username, user.role.value)
        return {
            "access_token": token,
            "token_type": "bearer",
            "user": user  # 返回User对象，让Pydantic序列化
        }

    @staticmethod
    async def create_user(db: AsyncSession, username: str, password: str, display_name: str = None, role: str = "user") -> User:
        _validate_password(password)

        existing = await db.execute(select(User).where(User.username == username))
        if existing.scalar_one_or_none():
            raise ValueError("用户名已存在")

        user = User(username=username, hashed_password=hash_password(password), display_name=display_name or username, role=UserRole(role))
        db.add(user)
        await db.commit()
        await db.refresh(user)
        return user

    @staticmethod
    async def change_password(db: AsyncSession, user_id: int, old_password: str, new_password: str):
        _validate_password(new_password)

        user = await db.get(User, user_id)
        if not user or not verify_password(old_password, user.hashed_password):
            raise ValueError("旧密码错误")
        user.hashed_password = hash_password(new_password)
        await db.commit()


class AuditService:
    @staticmethod
    async def log(db: AsyncSession, user_id: int, username: str, module: str, action: str, resource_type: str = None, resource_id: str = None, detail: dict = None, ip_address: str = None, result: str = "success"):
        entry = AuditLog(user_id=user_id, username=username, module=module, action=action, resource_type=resource_type, resource_id=resource_id, detail=str(detail) if detail else None, ip_address=ip_address, result=result)
        db.add(entry)
        await db.commit()
        logger.info("audit_event", user=username, module=module, action=action, resource=resource_type, result=result)
