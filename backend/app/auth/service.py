"""
Refresh Token Service - PR1.2

MongoDB storage for refresh tokens with:
- Atomic rotation using findOneAndUpdate
- Token family management with reuse detection
- Race condition handling
- Automatic TTL cleanup
- Secure hash storage (sha256 + pepper)

Document schema:
{
    "token_hash": str,       # sha256(token + pepper), UNIQUE
    "sid": str,              # Session ID (same as jti)
    "family_id": str,        # Token family for rotation chain
    "user_id": str,          # clinic_id
    "expires_at": Date,      # TTL index
    "created_at": Date,
    "rotated_at": Date,      # When this token was rotated (replaced)
    "replaced_by": str,      # sid of replacement token
    "revoked": bool,
    "revoked_at": Date,
    "revoke_reason": str,
    "device_info": str,
    "ip_address": str
}
"""

from datetime import datetime, timezone, timedelta
from typing import Optional, List, Dict, Any, Tuple
from motor.motor_asyncio import AsyncIOMotorDatabase
from pymongo import ReturnDocument
from pydantic import BaseModel, Field, field_validator
import logging

from .jwt import (
    RefreshTokenData,
    TokenClaims,
    hash_refresh_token,
    create_refresh_token,
    create_access_token,
    create_token_pair,
    verify_refresh_token,
    TokenPair,
    JWTConfig,
    generate_family_id,
)

logger = logging.getLogger(__name__)


# ============ EXCEPTIONS ============

class TokenReuseDetected(Exception):
    """Exception raised when refresh token reuse is detected"""
    def __init__(self, family_id: str, user_id: str):
        self.family_id = family_id
        self.user_id = user_id
        super().__init__(f"Token reuse detected for family {family_id}")


class TokenNotFound(Exception):
    """Token not found in database"""
    pass


class TokenRevoked(Exception):
    """Token has been revoked"""
    pass


class TokenExpired(Exception):
    """Token has expired"""
    pass


class RaceConditionDetected(Exception):
    """Race condition detected during token rotation"""
    pass


# ============ MODELS ============

class RefreshTokenDocument(BaseModel):
    """MongoDB document for refresh token"""
    token_hash: str = Field(..., description="sha256(token + pepper)")
    sid: str = Field(..., description="Session ID (JWT jti)")
    family_id: str = Field(..., description="Token family ID")
    user_id: str = Field(..., description="User/clinic ID")
    expires_at: datetime = Field(..., description="Expiration time (Date)")
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    rotated_at: Optional[datetime] = Field(default=None, description="When rotated")
    replaced_by: Optional[str] = Field(default=None, description="SID of replacement")
    revoked: bool = Field(default=False)
    revoked_at: Optional[datetime] = Field(default=None)
    revoke_reason: Optional[str] = Field(default=None)
    device_info: Optional[str] = Field(default=None)
    ip_address: Optional[str] = Field(default=None)
    
    @field_validator('expires_at', mode='before')
    @classmethod
    def validate_expires_at(cls, v):
        """Ensure expires_at is a proper datetime"""
        if isinstance(v, str):
            return datetime.fromisoformat(v.replace('Z', '+00:00'))
        if isinstance(v, datetime):
            if v.tzinfo is None:
                return v.replace(tzinfo=timezone.utc)
            return v
        raise ValueError("expires_at must be a datetime")
    
    def is_expired(self) -> bool:
        """Check if token is expired"""
        return datetime.now(timezone.utc) > self.expires_at
    
    def is_usable(self) -> bool:
        """Check if token can be used (not expired, not revoked, not rotated)"""
        return (
            not self.is_expired() and
            not self.revoked and
            self.replaced_by is None
        )


class RotationResult(BaseModel):
    """Result of token rotation"""
    success: bool
    token_pair: Optional[TokenPair] = None
    error: Optional[str] = None
    reuse_detected: bool = False
    family_revoked: bool = False


# ============ SERVICE ============

class RefreshTokenService:
    """
    Service for managing refresh tokens in MongoDB.
    
    Security features:
    - Tokens stored as sha256(token + pepper) - not reversible
    - Atomic rotation using findOneAndUpdate
    - Token families track rotation chain
    - Reuse detection: if old token is used, entire family is revoked
    - Race condition handling
    - Automatic TTL cleanup via MongoDB index
    """
    
    COLLECTION_NAME = "refresh_tokens"
    
    def __init__(self, db: AsyncIOMotorDatabase):
        self.db = db
        self.collection = db[self.COLLECTION_NAME]
        self._indexes_created = False
    
    async def ensure_indexes(self):
        """Create required indexes for performance and TTL cleanup"""
        if self._indexes_created:
            return
        
        try:
            # UNIQUE index for token lookup (most common operation)
            await self.collection.create_index(
                "token_hash",
                unique=True,
                name="idx_token_hash_unique"
            )
            
            # UNIQUE index for session ID
            await self.collection.create_index(
                "sid",
                unique=True,
                name="idx_sid_unique"
            )
            
            # Index for user's tokens (for listing/revoking all)
            await self.collection.create_index(
                "user_id",
                name="idx_user_id"
            )
            
            # Index for family lookup (for reuse detection)
            await self.collection.create_index(
                "family_id",
                name="idx_family_id"
            )
            
            # TTL index - MongoDB automatically deletes expired documents
            # Documents deleted when expires_at + 0 seconds is reached
            await self.collection.create_index(
                "expires_at",
                expireAfterSeconds=0,
                name="idx_expires_at_ttl"
            )
            
            # Compound index for efficient active session queries
            await self.collection.create_index(
                [
                    ("user_id", 1),
                    ("revoked", 1),
                    ("replaced_by", 1),
                    ("expires_at", -1)
                ],
                name="idx_user_active_sessions"
            )
            
            self._indexes_created = True
            logger.info("✅ Refresh token indexes created/verified")
            
        except Exception as e:
            logger.error(f"Error creating indexes: {e}")
            raise
    
    async def store_token(
        self,
        token: str,
        claims: TokenClaims,
        device_info: Optional[str] = None,
        ip_address: Optional[str] = None
    ) -> RefreshTokenDocument:
        """
        Store a new refresh token in the database.
        
        Args:
            token: The raw JWT token string
            claims: Token claims from jwt.create_refresh_token()
            device_info: Optional device/browser info
            ip_address: Optional client IP
        
        Returns:
            RefreshTokenDocument
        """
        doc = RefreshTokenDocument(
            token_hash=hash_refresh_token(token),
            sid=claims.jti,
            family_id=claims.family_id,
            user_id=claims.sub,
            expires_at=claims.exp,
            device_info=device_info,
            ip_address=ip_address
        )
        
        await self.collection.insert_one(doc.model_dump())
        logger.info(f"🔐 Refresh token stored: user={claims.sub}, family={claims.family_id}, sid={claims.jti}")
        
        return doc
    
    async def find_by_token(self, token: str) -> Optional[RefreshTokenDocument]:
        """Find refresh token by its hash"""
        token_hash = hash_refresh_token(token)
        doc = await self.collection.find_one({"token_hash": token_hash})
        if doc:
            doc.pop("_id", None)
            return RefreshTokenDocument(**doc)
        return None
    
    async def find_by_sid(self, sid: str) -> Optional[RefreshTokenDocument]:
        """Find refresh token by session ID"""
        doc = await self.collection.find_one({"sid": sid})
        if doc:
            doc.pop("_id", None)
            return RefreshTokenDocument(**doc)
        return None
    
    async def atomic_rotate(
        self,
        token: str,
        current_token_version: int,
        role: Optional[str] = None,
        email: Optional[str] = None,
        device_info: Optional[str] = None,
        ip_address: Optional[str] = None,
        increment_version_on_reuse: bool = True
    ) -> RotationResult:
        """
        Atomically rotate a refresh token.
        
        Uses findOneAndUpdate to prevent race conditions.
        If token was already rotated (replaced_by set), detects reuse and revokes family.
        
        Args:
            token: The refresh token to rotate
            current_token_version: User's current token_version
            role: User role for new tokens
            email: User email for new tokens
            device_info: Device info for new token
            ip_address: Client IP for new token
            increment_version_on_reuse: If reuse detected, increment user's token_version
        
        Returns:
            RotationResult with new token pair or error
        """
        # 1. Verify token cryptographically first
        validation = verify_refresh_token(token, current_token_version)
        if not validation.valid:
            return RotationResult(
                success=False,
                error=f"Token validation failed: {validation.error}"
            )
        
        claims = validation.claims
        token_hash = hash_refresh_token(token)
        now = datetime.now(timezone.utc)
        
        # 2. Create new token pair BEFORE the atomic update
        # This ensures we have the new sid ready
        new_refresh_token, new_claims, _ = create_refresh_token(
            clinic_id=claims.sub,
            token_version=current_token_version,
            family_id=claims.family_id,  # Same family
            role=role or claims.role,
            email=email or claims.email
        )
        
        new_access_token, _ = create_access_token(
            clinic_id=claims.sub,
            token_version=current_token_version,
            role=role or claims.role,
            email=email or claims.email
        )
        
        # 3. Atomic update: mark old token as rotated ONLY if not already rotated
        result = await self.collection.find_one_and_update(
            {
                "token_hash": token_hash,
                "revoked": {"$ne": True},
                "$or": [
                    {"replaced_by": None},
                    {"replaced_by": {"$exists": False}}
                ]
            },
            {
                "$set": {
                    "rotated_at": now,
                    "replaced_by": new_claims.jti
                }
            },
            return_document=ReturnDocument.BEFORE  # Get state before update
        )
        
        # 4. Handle different scenarios
        if result is None:
            # Token not found or already used - check why
            existing = await self.collection.find_one({"token_hash": token_hash})
            
            if existing is None:
                return RotationResult(success=False, error="Token not found in database")
            
            if existing.get("revoked"):
                return RotationResult(success=False, error="Token has been revoked")
            
            if existing.get("replaced_by"):
                # REUSE DETECTED! Token was already rotated
                logger.warning(
                    f"🚨 TOKEN REUSE DETECTED! family={claims.family_id}, user={claims.sub}, sid={claims.jti}"
                )
                
                # Revoke entire family
                revoked_count = await self.revoke_family(
                    claims.family_id,
                    reason="reuse_detected"
                )
                
                # Optionally increment token_version to invalidate ALL tokens
                if increment_version_on_reuse:
                    await self._increment_user_token_version(claims.sub)
                
                return RotationResult(
                    success=False,
                    error="Token reuse detected - all sessions revoked",
                    reuse_detected=True,
                    family_revoked=True
                )
            
            # Race condition - another request rotated the token
            return RotationResult(
                success=False,
                error="Race condition detected - token already being rotated"
            )
        
        # 5. Old token successfully marked as rotated - store new token
        try:
            await self.store_token(
                new_refresh_token,
                new_claims,
                device_info=device_info,
                ip_address=ip_address
            )
        except Exception as e:
            # Failed to store new token - rollback the rotation
            logger.error(f"Failed to store new token, rolling back: {e}")
            await self.collection.update_one(
                {"token_hash": token_hash},
                {"$unset": {"rotated_at": "", "replaced_by": ""}}
            )
            return RotationResult(success=False, error=f"Failed to store new token: {e}")
        
        # 6. Success!
        logger.info(
            f"🔄 Token rotated: user={claims.sub}, family={claims.family_id}, "
            f"old_sid={claims.jti}, new_sid={new_claims.jti}"
        )
        
        return RotationResult(
            success=True,
            token_pair=TokenPair(
                access_token=new_access_token,
                refresh_token=new_refresh_token,
                expires_in=JWTConfig.ACCESS_TOKEN_EXPIRE_MINUTES * 60
            )
        )
    
    async def revoke_token(self, token: str, reason: str = "manual") -> bool:
        """Revoke a single refresh token"""
        token_hash = hash_refresh_token(token)
        result = await self.collection.update_one(
            {"token_hash": token_hash, "revoked": {"$ne": True}},
            {
                "$set": {
                    "revoked": True,
                    "revoked_at": datetime.now(timezone.utc),
                    "revoke_reason": reason
                }
            }
        )
        
        if result.modified_count > 0:
            logger.info(f"🔒 Token revoked: reason={reason}")
            return True
        return False
    
    async def revoke_by_sid(self, sid: str, reason: str = "manual") -> bool:
        """Revoke a refresh token by session ID"""
        result = await self.collection.update_one(
            {"sid": sid, "revoked": {"$ne": True}},
            {
                "$set": {
                    "revoked": True,
                    "revoked_at": datetime.now(timezone.utc),
                    "revoke_reason": reason
                }
            }
        )
        return result.modified_count > 0
    
    async def revoke_family(self, family_id: str, reason: str = "manual") -> int:
        """
        Revoke all tokens in a family.
        Used when reuse is detected or user explicitly logs out everywhere.
        
        Returns:
            Number of tokens revoked
        """
        result = await self.collection.update_many(
            {"family_id": family_id, "revoked": {"$ne": True}},
            {
                "$set": {
                    "revoked": True,
                    "revoked_at": datetime.now(timezone.utc),
                    "revoke_reason": reason
                }
            }
        )
        
        logger.warning(f"🔒 Family revoked: family={family_id}, count={result.modified_count}, reason={reason}")
        return result.modified_count
    
    async def revoke_all_user_tokens(self, user_id: str, reason: str = "logout_all") -> int:
        """Revoke all refresh tokens for a user"""
        result = await self.collection.update_many(
            {"user_id": user_id, "revoked": {"$ne": True}},
            {
                "$set": {
                    "revoked": True,
                    "revoked_at": datetime.now(timezone.utc),
                    "revoke_reason": reason
                }
            }
        )
        
        logger.info(f"🔒 All tokens revoked: user={user_id}, count={result.modified_count}")
        return result.modified_count
    
    async def get_active_sessions(self, user_id: str) -> List[Dict[str, Any]]:
        """Get all active sessions for a user"""
        cursor = self.collection.find(
            {
                "user_id": user_id,
                "revoked": {"$ne": True},
                "replaced_by": {"$exists": False},
                "expires_at": {"$gt": datetime.now(timezone.utc)}
            },
            {
                "_id": 0,
                "token_hash": 0,  # Don't expose
                "sid": 1,
                "family_id": 1,
                "created_at": 1,
                "expires_at": 1,
                "device_info": 1,
                "ip_address": 1
            }
        ).sort("created_at", -1)
        
        return await cursor.to_list(100)
    
    async def get_family_chain(self, family_id: str) -> List[Dict[str, Any]]:
        """Get the rotation chain for a token family (for debugging/audit)"""
        cursor = self.collection.find(
            {"family_id": family_id},
            {"_id": 0, "token_hash": 0}
        ).sort("created_at", 1)
        
        return await cursor.to_list(100)
    
    async def _increment_user_token_version(self, user_id: str) -> int:
        """Increment user's token_version to invalidate all tokens"""
        result = await self.db["clinic_auth"].find_one_and_update(
            {"clinic_id": user_id},
            {
                "$inc": {"token_version": 1},
                "$set": {"sessions_revoked_at": datetime.now(timezone.utc)}
            },
            return_document=ReturnDocument.AFTER
        )
        
        new_version = result.get("token_version", 2) if result else 2
        logger.info(f"🔄 Token version incremented: user={user_id}, version={new_version}")
        return new_version
    
    async def cleanup_expired(self) -> int:
        """Manual cleanup of expired tokens (TTL index handles this automatically)"""
        result = await self.collection.delete_many({
            "expires_at": {"$lt": datetime.now(timezone.utc)}
        })
        
        if result.deleted_count > 0:
            logger.info(f"🧹 Cleaned {result.deleted_count} expired tokens")
        
        return result.deleted_count


# ============ USER TOKEN VERSION SERVICE ============

class UserTokenVersionService:
    """Service for managing user token versions"""
    
    def __init__(self, db: AsyncIOMotorDatabase):
        self.db = db
        self.collection = db["clinic_auth"]
    
    async def get_token_version(self, user_id: str) -> int:
        """Get current token version for a user"""
        doc = await self.collection.find_one(
            {"clinic_id": user_id},
            {"token_version": 1}
        )
        return doc.get("token_version", 1) if doc else 1
    
    async def increment_token_version(self, user_id: str) -> int:
        """Increment token version, invalidating all existing tokens"""
        result = await self.collection.find_one_and_update(
            {"clinic_id": user_id},
            {
                "$inc": {"token_version": 1},
                "$set": {"sessions_revoked_at": datetime.now(timezone.utc)}
            },
            return_document=ReturnDocument.AFTER
        )
        
        new_version = result.get("token_version", 2) if result else 2
        logger.info(f"🔄 Token version: user={user_id}, version={new_version}")
        return new_version
    
    async def ensure_token_version_field(self, user_id: str) -> None:
        """Ensure user has token_version field (for migration)"""
        await self.collection.update_one(
            {"clinic_id": user_id, "token_version": {"$exists": False}},
            {"$set": {"token_version": 1}}
        )
