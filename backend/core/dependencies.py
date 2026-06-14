"""FastAPI依赖注入"""
from fastapi import Depends, HTTPException
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from core.security import decode_access_token
from jose import JWTError

security = HTTPBearer()


async def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(security),
):
    """解析JWT获取当前用户"""
    try:
        payload = decode_access_token(credentials.credentials)
        return {"user_id": int(payload["sub"]), "username": payload["username"], "role": payload["role"]}
    except (JWTError, KeyError, ValueError):
        raise HTTPException(status_code=401, detail="无效的认证令牌")


def require_role(*roles: str):
    """角色权限校验工厂"""
    async def _check(current_user: dict = Depends(get_current_user)):
        if current_user["role"] not in roles:
            raise HTTPException(status_code=403, detail=f"需要角色: {list(roles)}")
        return current_user
    return _check
