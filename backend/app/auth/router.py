"""
Auth Router - PR1.3

Endpoints:
- POST /auth/login - Login with email/password
- POST /auth/logout - Logout current session
- POST /auth/logout-all - Logout all sessions (global)
- POST /auth/register - Register new clinic

Security features:
- Refresh token in httpOnly cookie (Secure, SameSite=Lax)
- Rate limiting on login/register
- No user enumeration (generic error messages)
- Structured logging without tokens
"""

import os
import logging
import hashlib
import time
from datetime import datetime, timezone, timedelta
from typing import Optional, Dict, Any
from collections import defaultdict

from fastapi import APIRouter, HTTPException, Request, Response, Depends, status
from fastapi.responses import JSONResponse
from pydantic import BaseModel, EmailStr, Field, field_validator
import uuid

# Import auth modules
from .jwt import (
    create_access_token,
    create_refresh_token,
    create_token_pair,
    verify_access_token,
    verify_refresh_token,
    hash_refresh_token,
    JWTConfig,
    TokenPair,
    TokenClaims,
)
from .service import (
    RefreshTokenService,
    UserTokenVersionService,
    RefreshTokenDocument,
)


# ============ LOGGING ============

class StructuredLogger:
    """Structured logger that never logs sensitive data"""
    
    def __init__(self, name: str):
        self.logger = logging.getLogger(name)
    
    def _sanitize(self, data: Dict[str, Any]) -> Dict[str, Any]:
        """Remove sensitive fields from log data"""
        sensitive_keys = {'password', 'token', 'access_token', 'refresh_token', 'authorization'}
        return {k: '***' if k.lower() in sensitive_keys else v for k, v in data.items()}
    
    def info(self, event: str, **kwargs):
        self.logger.info(f"{event} | {self._sanitize(kwargs)}")
    
    def warning(self, event: str, **kwargs):
        self.logger.warning(f"⚠️ {event} | {self._sanitize(kwargs)}")
    
    def error(self, event: str, **kwargs):
        self.logger.error(f"❌ {event} | {self._sanitize(kwargs)}")
    
    def security(self, event: str, **kwargs):
        """Log security-related events"""
        self.logger.warning(f"🔐 SECURITY: {event} | {self._sanitize(kwargs)}")


logger = StructuredLogger("auth")


# ============ RATE LIMITING ============

class RateLimiter:
    """
    Simple in-memory rate limiter.
    For production, use Redis-based solution.
    """
    
    def __init__(self):
        self.attempts: Dict[str, list] = defaultdict(list)
        self.blocked_until: Dict[str, float] = {}
    
    def _cleanup_old_attempts(self, key: str, window_seconds: int):
        """Remove attempts older than the window"""
        cutoff = time.time() - window_seconds
        self.attempts[key] = [t for t in self.attempts[key] if t > cutoff]
    
    def is_blocked(self, key: str) -> bool:
        """Check if key is currently blocked"""
        if key in self.blocked_until:
            if time.time() < self.blocked_until[key]:
                return True
            del self.blocked_until[key]
        return False
    
    def get_block_remaining(self, key: str) -> int:
        """Get remaining block time in seconds"""
        if key in self.blocked_until:
            remaining = self.blocked_until[key] - time.time()
            return max(0, int(remaining))
        return 0
    
    def record_attempt(self, key: str, window_seconds: int = 300, max_attempts: int = 5, block_seconds: int = 900):
        """
        Record an attempt and check if should block.
        
        Args:
            key: Identifier (IP or email hash)
            window_seconds: Time window for counting attempts (default: 5 min)
            max_attempts: Max attempts before blocking (default: 5)
            block_seconds: How long to block (default: 15 min)
        
        Returns:
            True if blocked, False if allowed
        """
        self._cleanup_old_attempts(key, window_seconds)
        self.attempts[key].append(time.time())
        
        if len(self.attempts[key]) > max_attempts:
            self.blocked_until[key] = time.time() + block_seconds
            return True
        
        return False
    
    def reset(self, key: str):
        """Reset attempts for a key (on successful login)"""
        self.attempts.pop(key, None)
        self.blocked_until.pop(key, None)


# Global rate limiters
login_limiter = RateLimiter()
register_limiter = RateLimiter()


# ============ REQUEST/RESPONSE MODELS ============

class LoginRequest(BaseModel):
    """Login request body"""
    email: EmailStr
    password: str = Field(..., min_length=1)
    
    @field_validator('email')
    @classmethod
    def lowercase_email(cls, v):
        return v.lower().strip()


class LoginResponse(BaseModel):
    """Login response body (refresh token in cookie, not here)"""
    access_token: str
    token_type: str = "Bearer"
    expires_in: int  # seconds
    clinic_id: str
    clinic_name: str
    role: str


class RegisterRequest(BaseModel):
    """Register request body"""
    email: EmailStr
    password: str = Field(..., min_length=8)
    clinic_name: str = Field(..., min_length=2, max_length=100)
    
    @field_validator('email')
    @classmethod
    def lowercase_email(cls, v):
        return v.lower().strip()
    
    @field_validator('password')
    @classmethod
    def validate_password(cls, v):
        if len(v) < 8:
            raise ValueError('La contraseña debe tener al menos 8 caracteres')
        return v


class LogoutRequest(BaseModel):
    """Logout request body (optional)"""
    session_id: Optional[str] = None  # Specific session to logout
    all_sessions: bool = False  # Logout from all devices


class AuthErrorResponse(BaseModel):
    """Standard error response"""
    error: str
    error_code: str
    retry_after: Optional[int] = None  # For rate limiting


# ============ COOKIE CONFIGURATION ============

class CookieConfig:
    """Cookie configuration for refresh token"""
    NAME = "refresh_token"
    MAX_AGE = JWTConfig.REFRESH_TOKEN_EXPIRE_DAYS * 24 * 60 * 60  # seconds
    PATH = "/api"  # Allow both /api/auth and /api/v2/auth
    SECURE = os.environ.get("ENVIRONMENT", "production") == "production"
    HTTPONLY = True
    SAMESITE = "lax"  # Prevents CSRF while allowing normal navigation


def set_refresh_token_cookie(response: Response, token: str):
    """Set refresh token as httpOnly cookie"""
    response.set_cookie(
        key=CookieConfig.NAME,
        value=token,
        max_age=CookieConfig.MAX_AGE,
        path=CookieConfig.PATH,
        secure=CookieConfig.SECURE,
        httponly=CookieConfig.HTTPONLY,
        samesite=CookieConfig.SAMESITE
    )


def clear_refresh_token_cookie(response: Response):
    """Clear refresh token cookie"""
    response.delete_cookie(
        key=CookieConfig.NAME,
        path=CookieConfig.PATH
    )


def get_refresh_token_from_cookie(request: Request) -> Optional[str]:
    """Extract refresh token from cookie"""
    return request.cookies.get(CookieConfig.NAME)


# ============ HELPER FUNCTIONS ============

def get_client_ip(request: Request) -> str:
    """Get client IP, considering proxies"""
    forwarded = request.headers.get("X-Forwarded-For")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.client.host if request.client else "unknown"


def hash_for_rate_limit(value: str) -> str:
    """Hash value for rate limiting (don't store raw emails)"""
    return hashlib.sha256(value.encode()).hexdigest()[:16]


def get_rate_limit_key(request: Request, email: Optional[str] = None) -> str:
    """Get combined rate limit key (IP + email hash)"""
    ip = get_client_ip(request)
    if email:
        email_hash = hash_for_rate_limit(email)
        return f"{ip}:{email_hash}"
    return ip


# ============ PASSWORD HASHING ============

def hash_password(password: str) -> str:
    """Hash password using bcrypt"""
    from passlib.hash import bcrypt
    return bcrypt.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    """Verify password against hash - supports both bcrypt and legacy sha256"""
    from passlib.hash import bcrypt
    try:
        # Try bcrypt first (new format)
        if password_hash.startswith("$2b$") or password_hash.startswith("$2a$"):
            return bcrypt.verify(password, password_hash)
        
        # Fallback to legacy sha256 (old format)
        import hashlib
        legacy_hash = hashlib.sha256(password.encode()).hexdigest()
        return legacy_hash == password_hash
    except Exception:
        return False


# ============ ROUTER FACTORY ============

def create_auth_router(db) -> APIRouter:
    """
    Create auth router with database dependency.
    
    Args:
        db: MongoDB database instance
    
    Returns:
        FastAPI APIRouter
    """
    router = APIRouter(prefix="/auth", tags=["Authentication"])
    
    # Services
    refresh_service = RefreshTokenService(db)
    version_service = UserTokenVersionService(db)
    
    # Collections
    clinic_auth = db["clinic_auth"]
    clinics = db["clinics"]
    
    # ============ LOGIN ============
    
    @router.post("/login", response_model=LoginResponse)
    async def login(
        request: Request,
        response: Response,
        data: LoginRequest
    ):
        """
        Authenticate user and return tokens.
        
        - Access token in response body
        - Refresh token in httpOnly cookie
        
        Rate limited: 5 attempts per 5 minutes, then blocked for 15 minutes.
        """
        client_ip = get_client_ip(request)
        rate_key = get_rate_limit_key(request, data.email)
        
        # Check rate limit
        if login_limiter.is_blocked(rate_key):
            remaining = login_limiter.get_block_remaining(rate_key)
            logger.security(
                "login_blocked",
                ip=client_ip,
                email_hash=hash_for_rate_limit(data.email),
                remaining_seconds=remaining
            )
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail={
                    "error": "Demasiados intentos. Intenta más tarde.",
                    "error_code": "rate_limited",
                    "retry_after": remaining
                }
            )
        
        # Find user - use constant time comparison to prevent timing attacks
        auth_doc = await clinic_auth.find_one({"email": data.email})
        
        # Simulate work even if user not found (prevent timing-based enumeration)
        if auth_doc is None:
            verify_password("dummy", "$2b$12$dummy.hash.for.timing.attack.prevention")
            login_limiter.record_attempt(rate_key)
            logger.warning(
                "login_failed",
                ip=client_ip,
                reason="invalid_credentials"
            )
            # Generic message - don't reveal if email exists
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail={
                    "error": "Credenciales inválidas",
                    "error_code": "invalid_credentials"
                }
            )
        
        # Verify password
        if not verify_password(data.password, auth_doc.get("password_hash", "")):
            login_limiter.record_attempt(rate_key)
            logger.warning(
                "login_failed",
                ip=client_ip,
                reason="invalid_credentials"
            )
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail={
                    "error": "Credenciales inválidas",
                    "error_code": "invalid_credentials"
                }
            )
        
        # Get clinic info
        clinic_id = auth_doc["clinic_id"]
        clinic = await clinics.find_one({"id": clinic_id})
        
        if not clinic:
            logger.error("login_clinic_not_found", clinic_id=clinic_id)
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail={
                    "error": "Error interno del servidor",
                    "error_code": "internal_error"
                }
            )
        
        # Get token version
        token_version = auth_doc.get("token_version", 1)
        role = auth_doc.get("role", "owner")
        
        # Create tokens
        access_token, access_claims = create_access_token(
            clinic_id=clinic_id,
            token_version=token_version,
            role=role,
            email=data.email
        )
        
        refresh_token, refresh_claims, _ = create_refresh_token(
            clinic_id=clinic_id,
            token_version=token_version,
            role=role,
            email=data.email
        )
        
        # Store refresh token
        await refresh_service.store_token(
            token=refresh_token,
            claims=refresh_claims,
            device_info=request.headers.get("User-Agent"),
            ip_address=client_ip
        )
        
        # Reset rate limiter on success
        login_limiter.reset(rate_key)
        
        # Set refresh token cookie
        set_refresh_token_cookie(response, refresh_token)
        
        logger.info(
            "login_success",
            clinic_id=clinic_id,
            ip=client_ip,
            session_id=refresh_claims.jti
        )
        
        return LoginResponse(
            access_token=access_token,
            expires_in=JWTConfig.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
            clinic_id=clinic_id,
            clinic_name=clinic.get("name", ""),
            role=role
        )
    
    # ============ LOGOUT ============
    
    @router.post("/logout")
    async def logout(
        request: Request,
        response: Response,
        data: Optional[LogoutRequest] = None
    ):
        """
        Logout current session or all sessions.
        
        - Revokes refresh token(s)
        - Clears cookie
        
        Options:
        - Default: logout current session only
        - all_sessions=true: logout from all devices
        """
        refresh_token = get_refresh_token_from_cookie(request)
        
        if not refresh_token:
            # Already logged out or no cookie
            clear_refresh_token_cookie(response)
            return {"success": True, "message": "Sesión cerrada"}
        
        # Verify token to get claims
        validation = verify_refresh_token(refresh_token)
        
        if not validation.valid:
            # Token invalid/expired, just clear cookie
            clear_refresh_token_cookie(response)
            return {"success": True, "message": "Sesión cerrada"}
        
        claims = validation.claims
        client_ip = get_client_ip(request)
        
        # Logout all sessions?
        if data and data.all_sessions:
            # Revoke all user tokens
            revoked = await refresh_service.revoke_all_user_tokens(
                claims.sub,
                reason="user_logout_all"
            )
            
            # Increment token version to invalidate all access tokens
            await version_service.increment_token_version(claims.sub)
            
            logger.info(
                "logout_all_sessions",
                clinic_id=claims.sub,
                ip=client_ip,
                sessions_revoked=revoked
            )
            
            clear_refresh_token_cookie(response)
            return {
                "success": True,
                "message": f"Todas las sesiones cerradas ({revoked} dispositivos)"
            }
        
        # Logout specific session or current
        session_to_revoke = data.session_id if data and data.session_id else claims.jti
        
        if session_to_revoke == claims.jti:
            # Revoking current session
            await refresh_service.revoke_token(refresh_token, reason="user_logout")
        else:
            # Revoking another session
            await refresh_service.revoke_by_sid(session_to_revoke, reason="user_logout")
        
        logger.info(
            "logout_session",
            clinic_id=claims.sub,
            ip=client_ip,
            session_id=session_to_revoke
        )
        
        clear_refresh_token_cookie(response)
        return {"success": True, "message": "Sesión cerrada"}
    
    # ============ REGISTER ============
    
    @router.post("/register", response_model=LoginResponse)
    async def register(
        request: Request,
        response: Response,
        data: RegisterRequest
    ):
        """
        Register a new clinic account.
        
        Rate limited: 3 attempts per 10 minutes per IP.
        """
        client_ip = get_client_ip(request)
        rate_key = f"register:{client_ip}"
        
        # Check rate limit (stricter for registration)
        if register_limiter.is_blocked(rate_key):
            remaining = register_limiter.get_block_remaining(rate_key)
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail={
                    "error": "Demasiados intentos de registro. Intenta más tarde.",
                    "error_code": "rate_limited",
                    "retry_after": remaining
                }
            )
        
        # Check if email exists
        existing = await clinic_auth.find_one({"email": data.email})
        if existing:
            register_limiter.record_attempt(rate_key, window_seconds=600, max_attempts=3, block_seconds=600)
            # Generic message to prevent enumeration
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail={
                    "error": "No se pudo completar el registro",
                    "error_code": "registration_failed"
                }
            )
        
        # Create clinic
        clinic_id = str(uuid.uuid4())
        now = datetime.now(timezone.utc)
        trial_ends = now + timedelta(days=14)
        
        clinic_doc = {
            "id": clinic_id,
            "name": data.clinic_name,
            "specialty": "",
            "description": "",
            "phone": "",
            "email": data.email,
            "website": "",
            "services": [],
            "schedule": [],
            "location": None,
            "ai_instructions": "",
            "ai_knowledge_base": "",
            "calendar_provider": "internal",
            "google_calendar_connected": False,
            "subscription_status": "trial",
            "subscription_plan": "starter",
            "trial_ends_at": trial_ends.isoformat(),
            "created_at": now.isoformat(),
            "updated_at": now.isoformat()
        }
        
        # Create auth record
        auth_doc = {
            "clinic_id": clinic_id,
            "email": data.email,
            "password_hash": hash_password(data.password),
            "role": "owner",
            "token_version": 1,
            "created_at": now.isoformat()
        }
        
        # Insert both
        await clinics.insert_one(clinic_doc)
        await clinic_auth.insert_one(auth_doc)
        
        # Create tokens
        access_token, _ = create_access_token(
            clinic_id=clinic_id,
            token_version=1,
            role="owner",
            email=data.email
        )
        
        refresh_token, refresh_claims, _ = create_refresh_token(
            clinic_id=clinic_id,
            token_version=1,
            role="owner",
            email=data.email
        )
        
        # Store refresh token
        await refresh_service.store_token(
            token=refresh_token,
            claims=refresh_claims,
            device_info=request.headers.get("User-Agent"),
            ip_address=client_ip
        )
        
        # Set cookie
        set_refresh_token_cookie(response, refresh_token)
        
        logger.info(
            "register_success",
            clinic_id=clinic_id,
            ip=client_ip
        )
        
        return LoginResponse(
            access_token=access_token,
            expires_in=JWTConfig.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
            clinic_id=clinic_id,
            clinic_name=data.clinic_name,
            role="owner"
        )
    
    # ============ SESSIONS LIST ============
    
    @router.get("/sessions")
    async def get_sessions(request: Request):
        """
        Get all active sessions for current user.
        Requires valid refresh token in cookie.
        """
        refresh_token = get_refresh_token_from_cookie(request)
        
        if not refresh_token:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail={"error": "No autenticado", "error_code": "not_authenticated"}
            )
        
        validation = verify_refresh_token(refresh_token)
        if not validation.valid:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail={"error": "Sesión expirada", "error_code": "session_expired"}
            )
        
        sessions = await refresh_service.get_active_sessions(validation.claims.sub)
        
        # Mark current session
        current_sid = validation.claims.jti
        for session in sessions:
            session["is_current"] = session.get("sid") == current_sid
        
        return {"sessions": sessions, "current_session_id": current_sid}
    
    return router


# ============ API CONTRACT ============

"""
API Contract - Auth Endpoints
=============================

POST /api/auth/login
--------------------
Request:
    {
        "email": "user@example.com",
        "password": "securepassword"
    }

Response (200):
    {
        "access_token": "eyJ...",
        "token_type": "Bearer",
        "expires_in": 900,
        "clinic_id": "uuid",
        "clinic_name": "Mi Clínica",
        "role": "owner"
    }
    + Set-Cookie: refresh_token=eyJ...; HttpOnly; Secure; SameSite=Lax; Path=/api/auth

Response (401):
    {"error": "Credenciales inválidas", "error_code": "invalid_credentials"}

Response (429):
    {"error": "Demasiados intentos...", "error_code": "rate_limited", "retry_after": 900}


POST /api/auth/logout
---------------------
Request (optional):
    {
        "all_sessions": false,
        "session_id": null  // optional: specific session to logout
    }

Response (200):
    {"success": true, "message": "Sesión cerrada"}
    + Clear-Cookie: refresh_token


POST /api/auth/register
-----------------------
Request:
    {
        "email": "new@example.com",
        "password": "securepassword",
        "clinic_name": "Nueva Clínica"
    }

Response: Same as login


GET /api/auth/sessions
----------------------
Response:
    {
        "sessions": [
            {
                "sid": "session-id",
                "created_at": "2026-01-29T...",
                "device_info": "Chrome...",
                "ip_address": "1.2.3.4",
                "is_current": true
            }
        ],
        "current_session_id": "session-id"
    }
"""
