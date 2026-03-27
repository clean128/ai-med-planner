"""
Auth Middleware & Refresh Endpoint - PR1.4

- POST /auth/refresh - Refresh access token using httpOnly cookie
- Dependency: get_current_user - Validates access token and returns user info
- Mutex-safe refresh handling hints for frontend
"""

from typing import Optional, Annotated
from datetime import datetime, timezone

from fastapi import APIRouter, HTTPException, Request, Response, Depends, status, Header
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from pydantic import BaseModel

from .jwt import (
    verify_access_token,
    verify_refresh_token,
    extract_token_from_header,
    JWTConfig,
    TokenClaims,
    TokenType,
)
from .service import RefreshTokenService, UserTokenVersionService
from .router import (
    get_refresh_token_from_cookie,
    set_refresh_token_cookie,
    clear_refresh_token_cookie,
    get_client_ip,
    StructuredLogger,
    RateLimiter,
)


logger = StructuredLogger("auth.middleware")

# Rate limiter for refresh endpoint
refresh_limiter = RateLimiter()


# ============ MODELS ============

class RefreshResponse(BaseModel):
    """Response from /auth/refresh"""
    access_token: str
    token_type: str = "Bearer"
    expires_in: int


class CurrentUser(BaseModel):
    """Authenticated user info from JWT"""
    clinic_id: str
    email: Optional[str] = None
    role: Optional[str] = None
    token_version: int
    jti: str  # For session tracking
    
    @property
    def is_owner(self) -> bool:
        return self.role == "owner"
    
    @property
    def is_admin(self) -> bool:
        return self.role in ("owner", "admin")


# ============ SECURITY SCHEME ============

bearer_scheme = HTTPBearer(auto_error=False)


# ============ DEPENDENCIES ============

async def get_current_user_optional(
    request: Request,
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(bearer_scheme),
    authorization: Optional[str] = Header(None)
) -> Optional[CurrentUser]:
    """
    Dependency that extracts and validates the access token.
    Returns None if no token or invalid token.
    Use for optional authentication.
    """
    # Try to get token from different sources
    token = None
    
    if credentials:
        token = credentials.credentials
    elif authorization:
        token = extract_token_from_header(authorization)
    
    if not token:
        return None
    
    # Validate token
    result = verify_access_token(token)
    
    if not result.valid:
        return None
    
    claims = result.claims
    
    return CurrentUser(
        clinic_id=claims.sub,
        email=claims.email,
        role=claims.role,
        token_version=claims.token_version,
        jti=claims.jti
    )


async def get_current_user(
    request: Request,
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(bearer_scheme),
    authorization: Optional[str] = Header(None)
) -> CurrentUser:
    """
    Dependency that requires a valid access token.
    Raises 401 if not authenticated.
    
    Usage:
        @router.get("/protected")
        async def protected(user: CurrentUser = Depends(get_current_user)):
            return {"clinic_id": user.clinic_id}
    """
    user = await get_current_user_optional(request, credentials, authorization)
    
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={
                "error": "No autenticado",
                "error_code": "not_authenticated"
            },
            headers={"WWW-Authenticate": "Bearer"}
        )
    
    return user


async def get_current_user_with_version_check(
    request: Request,
    db,
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(bearer_scheme),
    authorization: Optional[str] = Header(None)
) -> CurrentUser:
    """
    Like get_current_user but also checks token_version against database.
    Use for sensitive operations where you want to ensure token hasn't been revoked.
    """
    user = await get_current_user(request, credentials, authorization)
    
    # Check current token version in database
    version_service = UserTokenVersionService(db)
    current_version = await version_service.get_token_version(user.clinic_id)
    
    if user.token_version < current_version:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={
                "error": "Sesión revocada",
                "error_code": "session_revoked"
            },
            headers={"WWW-Authenticate": "Bearer"}
        )
    
    return user


def require_role(*roles: str):
    """
    Dependency factory that requires specific roles.
    
    Usage:
        @router.delete("/clinic/{id}")
        async def delete_clinic(
            user: CurrentUser = Depends(require_role("owner"))
        ):
            pass
    """
    async def role_checker(
        user: CurrentUser = Depends(get_current_user)
    ) -> CurrentUser:
        if user.role not in roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail={
                    "error": "No tienes permisos para esta acción",
                    "error_code": "forbidden"
                }
            )
        return user
    
    return role_checker


# ============ REFRESH ROUTER FACTORY ============

def create_refresh_router(db) -> APIRouter:
    """
    Create refresh endpoint router.
    Separate from main auth router for clarity.
    """
    router = APIRouter(prefix="/auth", tags=["Authentication"])
    
    refresh_service = RefreshTokenService(db)
    version_service = UserTokenVersionService(db)
    
    @router.post("/refresh", response_model=RefreshResponse)
    async def refresh_token(
        request: Request,
        response: Response
    ):
        """
        Refresh the access token using the refresh token from httpOnly cookie.
        
        This endpoint:
        1. Validates the refresh token from cookie
        2. Checks token_version for revocation
        3. Rotates the refresh token (old one becomes invalid)
        4. Returns new access token + sets new refresh token cookie
        
        Rate limited: 10 attempts per minute.
        
        Frontend note: Use mutex/lock to prevent concurrent refresh requests
        (refresh storm). Example:
        
        ```javascript
        let refreshPromise = null;
        
        async function refreshToken() {
            if (refreshPromise) return refreshPromise;
            refreshPromise = fetch('/api/auth/refresh', {method: 'POST'})
                .finally(() => refreshPromise = null);
            return refreshPromise;
        }
        ```
        """
        client_ip = get_client_ip(request)
        rate_key = f"refresh:{client_ip}"
        
        # Rate limit check
        if refresh_limiter.is_blocked(rate_key):
            remaining = refresh_limiter.get_block_remaining(rate_key)
            logger.security(
                "refresh_rate_limited",
                ip=client_ip,
                remaining=remaining
            )
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail={
                    "error": "Demasiadas solicitudes. Intenta más tarde.",
                    "error_code": "rate_limited",
                    "retry_after": remaining
                }
            )
        
        # Get refresh token from cookie
        refresh_token = get_refresh_token_from_cookie(request)
        
        if not refresh_token:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail={
                    "error": "No hay sesión activa",
                    "error_code": "no_session"
                }
            )
        
        # Verify token cryptographically first
        validation = verify_refresh_token(refresh_token)
        
        if not validation.valid:
            clear_refresh_token_cookie(response)
            
            error_code = validation.error_code or "invalid_token"
            
            if error_code == "expired":
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail={
                        "error": "Sesión expirada. Inicia sesión nuevamente.",
                        "error_code": "session_expired"
                    }
                )
            
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail={
                    "error": "Sesión inválida",
                    "error_code": "invalid_session"
                }
            )
        
        claims = validation.claims
        
        # Get current token version from DB
        current_version = await version_service.get_token_version(claims.sub)
        
        # Check if token version is still valid
        if claims.token_version < current_version:
            clear_refresh_token_cookie(response)
            logger.security(
                "refresh_revoked_version",
                clinic_id=claims.sub,
                token_version=claims.token_version,
                current_version=current_version
            )
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail={
                    "error": "Sesión revocada. Inicia sesión nuevamente.",
                    "error_code": "session_revoked"
                }
            )
        
        # Atomic rotation
        logger.info(
            "refresh_attempt",
            clinic_id=claims.sub,
            token_version=current_version
        )
        
        result = await refresh_service.atomic_rotate(
            token=refresh_token,
            current_token_version=current_version,
            role=claims.role,
            email=claims.email,
            device_info=request.headers.get("User-Agent"),
            ip_address=client_ip,
            increment_version_on_reuse=True
        )
        
        if not result.success:
            logger.warning(
                "refresh_failed",
                clinic_id=claims.sub,
                error=result.error,
                reuse_detected=result.reuse_detected
            )
            clear_refresh_token_cookie(response)
            
            if result.reuse_detected:
                logger.security(
                    "refresh_reuse_detected",
                    clinic_id=claims.sub,
                    ip=client_ip
                )
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail={
                        "error": "Actividad sospechosa detectada. Todas las sesiones han sido cerradas.",
                        "error_code": "security_alert"
                    }
                )
            
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail={
                    "error": "Error al refrescar sesión",
                    "error_code": "refresh_failed"
                }
            )
        
        # Success - set new refresh token cookie
        set_refresh_token_cookie(response, result.token_pair.refresh_token)
        
        # Record successful attempt (for rate limiting)
        refresh_limiter.record_attempt(rate_key, window_seconds=60, max_attempts=10, block_seconds=60)
        
        logger.info(
            "token_refreshed",
            clinic_id=claims.sub,
            ip=client_ip
        )
        
        return RefreshResponse(
            access_token=result.token_pair.access_token,
            expires_in=JWTConfig.ACCESS_TOKEN_EXPIRE_MINUTES * 60
        )
    
    @router.post("/verify")
    async def verify_token_endpoint(
        user: CurrentUser = Depends(get_current_user)
    ):
        """
        Verify that the current access token is valid.
        Returns user info if valid.
        """
        return {
            "valid": True,
            "clinic_id": user.clinic_id,
            "role": user.role,
            "email": user.email
        }
    
    return router


# ============ MIDDLEWARE (OPTIONAL) ============

class AuthMiddleware:
    """
    Optional middleware for automatic token refresh.
    
    Can be added to FastAPI app if you want automatic refresh
    when access token is close to expiring.
    
    Note: This is usually better handled on the frontend.
    """
    
    def __init__(self, app, db):
        self.app = app
        self.db = db
    
    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        
        # Just pass through - actual auth is done via dependencies
        await self.app(scope, receive, send)


# ============ API CONTRACT ============

"""
API Contract - Refresh & Middleware
===================================

POST /api/auth/refresh
----------------------
Request:
    No body needed. Refresh token is read from httpOnly cookie.

Response (200):
    {
        "access_token": "eyJ...",
        "token_type": "Bearer",
        "expires_in": 900
    }
    + Set-Cookie: refresh_token=<new_token>; HttpOnly; Secure; SameSite=Lax

Response (401 - expired):
    {"error": "Sesión expirada...", "error_code": "session_expired"}

Response (401 - revoked):
    {"error": "Sesión revocada...", "error_code": "session_revoked"}

Response (401 - reuse detected):
    {"error": "Actividad sospechosa...", "error_code": "security_alert"}

Response (429):
    {"error": "Demasiadas solicitudes...", "error_code": "rate_limited", "retry_after": 60}


POST /api/auth/verify
---------------------
Request:
    Authorization: Bearer <access_token>

Response (200):
    {
        "valid": true,
        "clinic_id": "uuid",
        "role": "owner",
        "email": "user@example.com"
    }


FRONTEND IMPLEMENTATION NOTES
=============================

1. Store access_token in memory (not localStorage):
   ```javascript
   let accessToken = null;
   ```

2. Use mutex for refresh to prevent refresh storm:
   ```javascript
   let refreshPromise = null;
   
   async function getAccessToken() {
       if (accessToken && !isExpiringSoon(accessToken)) {
           return accessToken;
       }
       
       if (!refreshPromise) {
           refreshPromise = refreshToken()
               .finally(() => refreshPromise = null);
       }
       
       return refreshPromise;
   }
   ```

3. Axios interceptor:
   ```javascript
   axios.interceptors.response.use(
       response => response,
       async error => {
           if (error.response?.status === 401) {
               try {
                   await refreshToken();
                   return axios.request(error.config);
               } catch {
                   // Redirect to login
               }
           }
           return Promise.reject(error);
       }
   );
   ```

4. On logout/tab close, access_token is lost (intentional security).
   Refresh token in httpOnly cookie persists for auto-login on next visit.
"""
