"""
Auth Module - JWT Authentication with Refresh Tokens

This module provides secure authentication with:
- Access tokens (15 min, stateless)
- Refresh tokens (7 days, stored in MongoDB, httpOnly cookie)
- Token families with reuse detection
- Atomic rotation with race condition handling
- Rate limiting on login/refresh
- No user enumeration
- Structured logging

Usage:
------

1. Create routers with database:

    from app.auth import create_auth_router, create_refresh_router
    
    auth_router = create_auth_router(db)
    refresh_router = create_refresh_router(db)
    
    app.include_router(auth_router, prefix="/api")
    app.include_router(refresh_router, prefix="/api")

2. Protect endpoints:

    from app.auth import get_current_user, require_role, CurrentUser
    
    @router.get("/protected")
    async def protected(user: CurrentUser = Depends(get_current_user)):
        return {"clinic_id": user.clinic_id}
    
    @router.delete("/admin-only")
    async def admin_only(user: CurrentUser = Depends(require_role("owner", "admin"))):
        return {"deleted": True}

3. Ensure indexes on startup:

    from app.auth import RefreshTokenService
    
    @app.on_event("startup")
    async def startup():
        service = RefreshTokenService(db)
        await service.ensure_indexes()
"""

# JWT Core
from .jwt import (
    JWTConfig,
    TokenType,
    TokenClaims,
    TokenPair,
    create_access_token,
    create_refresh_token,
    create_token_pair,
    verify_access_token,
    verify_refresh_token,
    verify_token,
    hash_refresh_token,
    extract_token_from_header,
)

# Refresh Token Service
from .service import (
    RefreshTokenService,
    RefreshTokenDocument,
    RotationResult,
    UserTokenVersionService,
    TokenReuseDetected,
    TokenNotFound,
    TokenRevoked,
    TokenExpired,
)

# Router (login, logout, register)
from .router import (
    create_auth_router,
    LoginRequest,
    LoginResponse,
    RegisterRequest,
    LogoutRequest,
    CookieConfig,
    hash_password,
    verify_password,
)

# Middleware & Dependencies
from .middleware import (
    create_refresh_router,
    CurrentUser,
    RefreshResponse,
    get_current_user,
    get_current_user_optional,
    get_current_user_with_version_check,
    require_role,
)


__all__ = [
    # Config
    "JWTConfig",
    "CookieConfig",
    
    # Models
    "TokenType",
    "TokenClaims",
    "TokenPair",
    "CurrentUser",
    "LoginRequest",
    "LoginResponse",
    "RegisterRequest",
    "LogoutRequest",
    "RefreshResponse",
    "RefreshTokenDocument",
    "RotationResult",
    
    # JWT Functions
    "create_access_token",
    "create_refresh_token",
    "create_token_pair",
    "verify_access_token",
    "verify_refresh_token",
    "verify_token",
    "hash_refresh_token",
    "extract_token_from_header",
    
    # Password Functions
    "hash_password",
    "verify_password",
    
    # Services
    "RefreshTokenService",
    "UserTokenVersionService",
    
    # Router Factories
    "create_auth_router",
    "create_refresh_router",
    
    # Dependencies
    "get_current_user",
    "get_current_user_optional",
    "get_current_user_with_version_check",
    "require_role",
    
    # Exceptions
    "TokenReuseDetected",
    "TokenNotFound",
    "TokenRevoked",
    "TokenExpired",
]
