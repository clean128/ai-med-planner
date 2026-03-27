"""
JWT Authentication Module - PR1.1

Security features:
- Access tokens: short-lived (15 min), stateless validation with token_version
- Refresh tokens: sha256(token+pepper) storage, token family with reuse detection
- Required claims: iss, aud, sub, exp, iat, jti with strict validation
- Revocation via token_version/sessions_revoked_at per user
"""

import os
import hashlib
import secrets
from datetime import datetime, timezone, timedelta
from typing import Optional, Dict, Any, Tuple
from enum import Enum
import uuid

from jose import jwt, JWTError, ExpiredSignatureError
from pydantic import BaseModel, Field


# ============ CONFIGURATION ============

class JWTConfig:
    """JWT Configuration - load from environment"""
    SECRET_KEY: str = os.environ.get('JWT_SECRET_KEY', secrets.token_urlsafe(32))
    REFRESH_TOKEN_PEPPER: str = os.environ.get('JWT_REFRESH_PEPPER', secrets.token_urlsafe(16))
    ALGORITHM: str = "HS256"
    
    # Token lifetimes
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 15
    REFRESH_TOKEN_EXPIRE_DAYS: int = 7
    
    # Claims
    ISSUER: str = "aimedplanner.com"
    AUDIENCE: str = "aimedplanner-api"


# ============ MODELS ============

class TokenType(str, Enum):
    ACCESS = "access"
    REFRESH = "refresh"


class TokenClaims(BaseModel):
    """Standard JWT claims with strict validation"""
    iss: str = Field(..., description="Issuer")
    aud: str = Field(..., description="Audience")
    sub: str = Field(..., description="Subject (clinic_id)")
    exp: datetime = Field(..., description="Expiration time")
    iat: datetime = Field(..., description="Issued at")
    jti: str = Field(..., description="JWT ID (unique identifier)")
    
    # Custom claims
    token_type: TokenType = Field(..., description="Token type (access/refresh)")
    token_version: int = Field(default=1, description="Token version for revocation")
    role: Optional[str] = Field(default=None, description="User role")
    email: Optional[str] = Field(default=None, description="User email")
    
    # Refresh token specific
    family_id: Optional[str] = Field(default=None, description="Token family ID for refresh tokens")


class TokenPair(BaseModel):
    """Access + Refresh token pair"""
    access_token: str
    refresh_token: str
    token_type: str = "Bearer"
    expires_in: int  # seconds until access token expires


class RefreshTokenData(BaseModel):
    """Data stored in MongoDB for refresh tokens"""
    token_hash: str = Field(..., description="SHA256(token + pepper)")
    family_id: str = Field(..., description="Token family for reuse detection")
    user_id: str = Field(..., description="clinic_id")
    jti: str = Field(..., description="JWT ID")
    expires_at: datetime
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    revoked: bool = False
    revoked_at: Optional[datetime] = None
    replaced_by: Optional[str] = None  # jti of replacement token
    device_info: Optional[str] = None
    ip_address: Optional[str] = None


class TokenValidationResult(BaseModel):
    """Result of token validation"""
    valid: bool
    claims: Optional[TokenClaims] = None
    error: Optional[str] = None
    error_code: Optional[str] = None  # expired, invalid, revoked, reused


# ============ TOKEN GENERATION ============

def generate_jti() -> str:
    """Generate unique JWT ID"""
    return str(uuid.uuid4())


def generate_family_id() -> str:
    """Generate unique token family ID"""
    return str(uuid.uuid4())


def hash_refresh_token(token: str) -> str:
    """Hash refresh token with pepper using SHA256"""
    pepper = JWTConfig.REFRESH_TOKEN_PEPPER
    return hashlib.sha256(f"{token}{pepper}".encode()).hexdigest()


def create_access_token(
    clinic_id: str,
    token_version: int = 1,
    role: Optional[str] = None,
    email: Optional[str] = None,
    extra_claims: Optional[Dict[str, Any]] = None
) -> Tuple[str, TokenClaims]:
    """
    Create a short-lived access token.
    
    Args:
        clinic_id: The clinic/user ID (sub claim)
        token_version: Current token version for revocation check
        role: User role (owner, admin, staff)
        email: User email
        extra_claims: Additional claims to include
    
    Returns:
        Tuple of (token_string, claims)
    """
    now = datetime.now(timezone.utc)
    expires = now + timedelta(minutes=JWTConfig.ACCESS_TOKEN_EXPIRE_MINUTES)
    jti = generate_jti()
    
    claims = TokenClaims(
        iss=JWTConfig.ISSUER,
        aud=JWTConfig.AUDIENCE,
        sub=clinic_id,
        exp=expires,
        iat=now,
        jti=jti,
        token_type=TokenType.ACCESS,
        token_version=token_version,
        role=role,
        email=email
    )
    
    payload = claims.model_dump()
    # Convert datetime to timestamps for JWT
    payload['exp'] = int(expires.timestamp())
    payload['iat'] = int(now.timestamp())
    
    if extra_claims:
        payload.update(extra_claims)
    
    token = jwt.encode(payload, JWTConfig.SECRET_KEY, algorithm=JWTConfig.ALGORITHM)
    
    return token, claims


def create_refresh_token(
    clinic_id: str,
    token_version: int = 1,
    family_id: Optional[str] = None,
    role: Optional[str] = None,
    email: Optional[str] = None
) -> Tuple[str, TokenClaims, RefreshTokenData]:
    """
    Create a long-lived refresh token.
    
    Args:
        clinic_id: The clinic/user ID
        token_version: Current token version
        family_id: Existing family ID (for rotation) or None for new family
        role: User role
        email: User email
    
    Returns:
        Tuple of (token_string, claims, refresh_token_data_for_db)
    """
    now = datetime.now(timezone.utc)
    expires = now + timedelta(days=JWTConfig.REFRESH_TOKEN_EXPIRE_DAYS)
    jti = generate_jti()
    
    # Create new family if not provided (first login)
    if family_id is None:
        family_id = generate_family_id()
    
    claims = TokenClaims(
        iss=JWTConfig.ISSUER,
        aud=JWTConfig.AUDIENCE,
        sub=clinic_id,
        exp=expires,
        iat=now,
        jti=jti,
        token_type=TokenType.REFRESH,
        token_version=token_version,
        role=role,
        email=email,
        family_id=family_id
    )
    
    payload = claims.model_dump()
    payload['exp'] = int(expires.timestamp())
    payload['iat'] = int(now.timestamp())
    
    token = jwt.encode(payload, JWTConfig.SECRET_KEY, algorithm=JWTConfig.ALGORITHM)
    
    # Create DB record
    db_data = RefreshTokenData(
        token_hash=hash_refresh_token(token),
        family_id=family_id,
        user_id=clinic_id,
        jti=jti,
        expires_at=expires
    )
    
    return token, claims, db_data


def create_token_pair(
    clinic_id: str,
    token_version: int = 1,
    role: Optional[str] = None,
    email: Optional[str] = None,
    family_id: Optional[str] = None
) -> Tuple[TokenPair, RefreshTokenData]:
    """
    Create both access and refresh tokens.
    
    Returns:
        Tuple of (TokenPair, RefreshTokenData for DB)
    """
    access_token, _ = create_access_token(
        clinic_id=clinic_id,
        token_version=token_version,
        role=role,
        email=email
    )
    
    refresh_token, _, refresh_db_data = create_refresh_token(
        clinic_id=clinic_id,
        token_version=token_version,
        family_id=family_id,
        role=role,
        email=email
    )
    
    token_pair = TokenPair(
        access_token=access_token,
        refresh_token=refresh_token,
        expires_in=JWTConfig.ACCESS_TOKEN_EXPIRE_MINUTES * 60
    )
    
    return token_pair, refresh_db_data


# ============ TOKEN VALIDATION ============

def verify_token(
    token: str,
    expected_type: TokenType,
    current_token_version: Optional[int] = None
) -> TokenValidationResult:
    """
    Verify and decode a JWT token with strict validation.
    
    Args:
        token: The JWT token string
        expected_type: Expected token type (access/refresh)
        current_token_version: Current user's token_version for revocation check
    
    Returns:
        TokenValidationResult with claims if valid
    """
    try:
        # Decode with verification
        payload = jwt.decode(
            token,
            JWTConfig.SECRET_KEY,
            algorithms=[JWTConfig.ALGORITHM],
            options={
                "verify_exp": True,
                "verify_iat": True,
                "verify_aud": True,
                "verify_iss": True,
                "require": ["exp", "iat", "sub", "jti", "iss", "aud"]
            },
            audience=JWTConfig.AUDIENCE,
            issuer=JWTConfig.ISSUER
        )
        
        # Convert timestamps back to datetime
        payload['exp'] = datetime.fromtimestamp(payload['exp'], tz=timezone.utc)
        payload['iat'] = datetime.fromtimestamp(payload['iat'], tz=timezone.utc)
        
        # Parse claims
        claims = TokenClaims(**payload)
        
        # Verify token type
        if claims.token_type != expected_type:
            return TokenValidationResult(
                valid=False,
                error=f"Invalid token type. Expected {expected_type.value}, got {claims.token_type.value}",
                error_code="invalid_type"
            )
        
        # Verify token_version (revocation check)
        if current_token_version is not None:
            if claims.token_version < current_token_version:
                return TokenValidationResult(
                    valid=False,
                    error="Token has been revoked (version mismatch)",
                    error_code="revoked"
                )
        
        return TokenValidationResult(valid=True, claims=claims)
        
    except ExpiredSignatureError:
        return TokenValidationResult(
            valid=False,
            error="Token has expired",
            error_code="expired"
        )
    except JWTError as e:
        return TokenValidationResult(
            valid=False,
            error=f"Invalid token: {str(e)}",
            error_code="invalid"
        )
    except Exception as e:
        return TokenValidationResult(
            valid=False,
            error=f"Token validation error: {str(e)}",
            error_code="error"
        )


def verify_access_token(
    token: str,
    current_token_version: Optional[int] = None
) -> TokenValidationResult:
    """Convenience function to verify access tokens"""
    return verify_token(token, TokenType.ACCESS, current_token_version)


def verify_refresh_token(
    token: str,
    current_token_version: Optional[int] = None
) -> TokenValidationResult:
    """Convenience function to verify refresh tokens"""
    return verify_token(token, TokenType.REFRESH, current_token_version)


def decode_token_unsafe(token: str) -> Optional[Dict[str, Any]]:
    """
    Decode token without verification (for debugging/logging).
    DO NOT use for authentication decisions.
    """
    try:
        return jwt.decode(
            token,
            JWTConfig.SECRET_KEY,
            algorithms=[JWTConfig.ALGORITHM],
            options={
                "verify_signature": False,
                "verify_exp": False,
                "verify_aud": False,
                "verify_iss": False
            }
        )
    except Exception:
        return None


# ============ UTILITY FUNCTIONS ============

def extract_token_from_header(authorization: str) -> Optional[str]:
    """Extract Bearer token from Authorization header"""
    if not authorization:
        return None
    
    parts = authorization.split()
    if len(parts) != 2 or parts[0].lower() != "bearer":
        return None
    
    return parts[1]


def get_token_expiry_seconds(claims: TokenClaims) -> int:
    """Get remaining seconds until token expires"""
    now = datetime.now(timezone.utc)
    remaining = (claims.exp - now).total_seconds()
    return max(0, int(remaining))
