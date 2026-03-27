"""
Tests for Refresh Token Service - PR1.2

Includes tests for:
- Token storage and retrieval
- Atomic rotation
- Reuse detection
- Race condition handling
- Family revocation

Run with: pytest tests/test_refresh_token_service.py -v
"""

import pytest
import asyncio
from datetime import datetime, timezone, timedelta
from unittest.mock import AsyncMock, MagicMock, patch
import sys

sys.path.insert(0, '/app/backend')

from app.auth.jwt import (
    create_refresh_token,
    create_access_token,
    create_token_pair,
    hash_refresh_token,
    generate_family_id,
    JWTConfig,
    TokenType,
)
from app.auth.service import (
    RefreshTokenService,
    RefreshTokenDocument,
    RotationResult,
    UserTokenVersionService,
    TokenReuseDetected,
)


# ============ FIXTURES ============

@pytest.fixture
def mock_collection():
    """Create a mock MongoDB collection"""
    collection = AsyncMock()
    collection.find_one = AsyncMock(return_value=None)
    collection.insert_one = AsyncMock()
    collection.update_one = AsyncMock()
    collection.update_many = AsyncMock()
    collection.find_one_and_update = AsyncMock(return_value=None)
    collection.find = MagicMock()
    collection.create_index = AsyncMock()
    return collection


@pytest.fixture
def mock_db(mock_collection):
    """Create a mock MongoDB database"""
    db = MagicMock()
    db.__getitem__ = MagicMock(return_value=mock_collection)
    return db


@pytest.fixture
def service(mock_db):
    """Create RefreshTokenService with mock DB"""
    return RefreshTokenService(mock_db)


@pytest.fixture
def sample_token_and_claims():
    """Create a sample refresh token with claims"""
    token, claims, _ = create_refresh_token(
        clinic_id="test-clinic-123",
        token_version=1,
        role="owner",
        email="test@clinic.com"
    )
    return token, claims


# ============ INDEX TESTS ============

class TestIndexCreation:
    """Test index creation"""
    
    @pytest.mark.asyncio
    async def test_ensure_indexes_creates_all_indexes(self, service, mock_collection):
        await service.ensure_indexes()
        
        # Should create 6 indexes
        assert mock_collection.create_index.call_count == 6
        
        # Verify index names
        call_args = [call.kwargs.get('name') or call.args[0] for call in mock_collection.create_index.call_args_list]
        
        assert any('token_hash' in str(call) for call in mock_collection.create_index.call_args_list)
        assert any('sid' in str(call) for call in mock_collection.create_index.call_args_list)
    
    @pytest.mark.asyncio
    async def test_ensure_indexes_only_runs_once(self, service, mock_collection):
        await service.ensure_indexes()
        await service.ensure_indexes()  # Second call
        
        # Should only create indexes once
        assert mock_collection.create_index.call_count == 6


# ============ DOCUMENT MODEL TESTS ============

class TestRefreshTokenDocument:
    """Test RefreshTokenDocument model"""
    
    def test_document_creation(self):
        doc = RefreshTokenDocument(
            token_hash="abc123",
            sid="session-1",
            family_id="family-1",
            user_id="user-1",
            expires_at=datetime.now(timezone.utc) + timedelta(days=7)
        )
        
        assert doc.token_hash == "abc123"
        assert doc.revoked is False
        assert doc.replaced_by is None
    
    def test_is_expired_false(self):
        doc = RefreshTokenDocument(
            token_hash="abc",
            sid="s1",
            family_id="f1",
            user_id="u1",
            expires_at=datetime.now(timezone.utc) + timedelta(hours=1)
        )
        assert doc.is_expired() is False
    
    def test_is_expired_true(self):
        doc = RefreshTokenDocument(
            token_hash="abc",
            sid="s1",
            family_id="f1",
            user_id="u1",
            expires_at=datetime.now(timezone.utc) - timedelta(hours=1)
        )
        assert doc.is_expired() is True
    
    def test_is_usable_true(self):
        doc = RefreshTokenDocument(
            token_hash="abc",
            sid="s1",
            family_id="f1",
            user_id="u1",
            expires_at=datetime.now(timezone.utc) + timedelta(hours=1),
            revoked=False,
            replaced_by=None
        )
        assert doc.is_usable() is True
    
    def test_is_usable_false_when_revoked(self):
        doc = RefreshTokenDocument(
            token_hash="abc",
            sid="s1",
            family_id="f1",
            user_id="u1",
            expires_at=datetime.now(timezone.utc) + timedelta(hours=1),
            revoked=True
        )
        assert doc.is_usable() is False
    
    def test_is_usable_false_when_replaced(self):
        doc = RefreshTokenDocument(
            token_hash="abc",
            sid="s1",
            family_id="f1",
            user_id="u1",
            expires_at=datetime.now(timezone.utc) + timedelta(hours=1),
            replaced_by="s2"
        )
        assert doc.is_usable() is False
    
    def test_expires_at_validation_string(self):
        """Test that string dates are converted"""
        doc = RefreshTokenDocument(
            token_hash="abc",
            sid="s1",
            family_id="f1",
            user_id="u1",
            expires_at="2026-01-29T12:00:00Z"
        )
        assert isinstance(doc.expires_at, datetime)
    
    def test_expires_at_validation_naive_datetime(self):
        """Test that naive datetime gets UTC timezone"""
        naive_dt = datetime(2026, 1, 29, 12, 0, 0)
        doc = RefreshTokenDocument(
            token_hash="abc",
            sid="s1",
            family_id="f1",
            user_id="u1",
            expires_at=naive_dt
        )
        assert doc.expires_at.tzinfo is not None


# ============ STORAGE TESTS ============

class TestTokenStorage:
    """Test token storage"""
    
    @pytest.mark.asyncio
    async def test_store_token(self, service, mock_collection, sample_token_and_claims):
        token, claims = sample_token_and_claims
        
        result = await service.store_token(token, claims, device_info="Chrome", ip_address="1.2.3.4")
        
        assert result.sid == claims.jti
        assert result.family_id == claims.family_id
        assert result.user_id == claims.sub
        mock_collection.insert_one.assert_called_once()
    
    @pytest.mark.asyncio
    async def test_find_by_token(self, service, mock_collection, sample_token_and_claims):
        token, claims = sample_token_and_claims
        
        # Mock found document
        mock_collection.find_one.return_value = {
            "token_hash": hash_refresh_token(token),
            "sid": claims.jti,
            "family_id": claims.family_id,
            "user_id": claims.sub,
            "expires_at": claims.exp,
            "created_at": datetime.now(timezone.utc),
            "revoked": False
        }
        
        result = await service.find_by_token(token)
        
        assert result is not None
        assert result.sid == claims.jti
    
    @pytest.mark.asyncio
    async def test_find_by_token_not_found(self, service, mock_collection):
        mock_collection.find_one.return_value = None
        
        result = await service.find_by_token("nonexistent-token")
        
        assert result is None


# ============ ATOMIC ROTATION TESTS ============

class TestAtomicRotation:
    """Test atomic token rotation"""
    
    @pytest.mark.asyncio
    async def test_successful_rotation(self, service, mock_collection, sample_token_and_claims):
        token, claims = sample_token_and_claims
        
        # Mock: token exists and not yet rotated
        mock_collection.find_one_and_update.return_value = {
            "token_hash": hash_refresh_token(token),
            "sid": claims.jti,
            "family_id": claims.family_id,
            "user_id": claims.sub,
            "expires_at": claims.exp,
            "revoked": False
            # No replaced_by - not yet rotated
        }
        
        result = await service.atomic_rotate(token, current_token_version=1)
        
        assert result.success is True
        assert result.token_pair is not None
        assert result.token_pair.access_token is not None
        assert result.token_pair.refresh_token is not None
        assert result.reuse_detected is False
    
    @pytest.mark.asyncio
    async def test_rotation_with_invalid_token(self, service):
        result = await service.atomic_rotate("invalid.jwt.token", current_token_version=1)
        
        assert result.success is False
        assert "validation failed" in result.error.lower()
    
    @pytest.mark.asyncio
    async def test_rotation_token_not_found(self, service, mock_collection, sample_token_and_claims):
        token, claims = sample_token_and_claims
        
        # Mock: atomic update returns None (token not found or already used)
        mock_collection.find_one_and_update.return_value = None
        mock_collection.find_one.return_value = None  # Token doesn't exist
        
        result = await service.atomic_rotate(token, current_token_version=1)
        
        assert result.success is False
        assert "not found" in result.error.lower()
    
    @pytest.mark.asyncio
    async def test_rotation_token_revoked(self, service, mock_collection, sample_token_and_claims):
        token, claims = sample_token_and_claims
        
        mock_collection.find_one_and_update.return_value = None
        mock_collection.find_one.return_value = {
            "token_hash": hash_refresh_token(token),
            "sid": claims.jti,
            "revoked": True
        }
        
        result = await service.atomic_rotate(token, current_token_version=1)
        
        assert result.success is False
        assert "revoked" in result.error.lower()


# ============ REUSE DETECTION TESTS ============

class TestReuseDetection:
    """Test token reuse detection"""
    
    @pytest.mark.asyncio
    async def test_reuse_detected_revokes_family(self, service, mock_collection, sample_token_and_claims):
        token, claims = sample_token_and_claims
        
        # Mock: atomic update fails (token already rotated)
        mock_collection.find_one_and_update.return_value = None
        
        # Mock: token exists but was already replaced (reuse!)
        mock_collection.find_one.return_value = {
            "token_hash": hash_refresh_token(token),
            "sid": claims.jti,
            "family_id": claims.family_id,
            "user_id": claims.sub,
            "revoked": False,
            "replaced_by": "some-other-sid"  # Already rotated!
        }
        
        # Mock: family revocation
        mock_collection.update_many.return_value = MagicMock(modified_count=3)
        
        result = await service.atomic_rotate(token, current_token_version=1)
        
        assert result.success is False
        assert result.reuse_detected is True
        assert result.family_revoked is True
        
        # Verify family was revoked
        mock_collection.update_many.assert_called()
    
    @pytest.mark.asyncio
    async def test_reuse_increments_token_version(self, service, mock_db, mock_collection, sample_token_and_claims):
        token, claims = sample_token_and_claims
        
        # Mock auth collection
        auth_collection = AsyncMock()
        auth_collection.find_one_and_update = AsyncMock(return_value={"token_version": 2})
        mock_db.__getitem__ = MagicMock(side_effect=lambda name: auth_collection if name == "clinic_auth" else mock_collection)
        
        mock_collection.find_one_and_update.return_value = None
        mock_collection.find_one.return_value = {
            "token_hash": hash_refresh_token(token),
            "sid": claims.jti,
            "family_id": claims.family_id,
            "user_id": claims.sub,
            "revoked": False,
            "replaced_by": "some-other-sid"
        }
        mock_collection.update_many.return_value = MagicMock(modified_count=3)
        
        result = await service.atomic_rotate(
            token,
            current_token_version=1,
            increment_version_on_reuse=True
        )
        
        assert result.reuse_detected is True


# ============ RACE CONDITION TESTS ============

class TestRaceConditions:
    """Test race condition handling"""
    
    @pytest.mark.asyncio
    async def test_concurrent_rotation_one_wins(self, service, mock_collection, sample_token_and_claims):
        """
        Simulate two concurrent rotation attempts.
        Only one should succeed due to atomic findOneAndUpdate.
        """
        token, claims = sample_token_and_claims
        
        call_count = 0
        
        async def mock_find_one_and_update(*args, **kwargs):
            nonlocal call_count
            call_count += 1
            if call_count == 1:
                # First call succeeds
                return {
                    "token_hash": hash_refresh_token(token),
                    "sid": claims.jti,
                    "family_id": claims.family_id,
                    "user_id": claims.sub,
                    "expires_at": claims.exp,
                    "revoked": False
                }
            else:
                # Second call fails (token already rotated)
                return None
        
        mock_collection.find_one_and_update = mock_find_one_and_update
        mock_collection.find_one.return_value = {
            "token_hash": hash_refresh_token(token),
            "sid": claims.jti,
            "family_id": claims.family_id,
            "replaced_by": "new-sid"  # Already rotated by first call
        }
        
        # First rotation should succeed
        result1 = await service.atomic_rotate(token, current_token_version=1)
        assert result1.success is True
        
        # Second rotation should detect reuse
        result2 = await service.atomic_rotate(token, current_token_version=1)
        assert result2.success is False
        assert result2.reuse_detected is True
    
    @pytest.mark.asyncio
    async def test_atomic_update_prevents_double_rotation(self, service, mock_collection, sample_token_and_claims):
        """
        Test that the atomic update query correctly prevents double rotation.
        The query filter ensures replaced_by is None or doesn't exist.
        """
        token, claims = sample_token_and_claims
        
        # First call: token not rotated yet -> success
        mock_collection.find_one_and_update.return_value = {
            "token_hash": hash_refresh_token(token),
            "sid": claims.jti,
            "family_id": claims.family_id,
            "user_id": claims.sub,
            "expires_at": claims.exp,
            "revoked": False
        }
        
        result1 = await service.atomic_rotate(token, current_token_version=1)
        
        # Verify the atomic query includes replaced_by check
        call_args = mock_collection.find_one_and_update.call_args
        query = call_args[0][0] if call_args[0] else call_args[1].get('filter', {})
        
        # Query should use $or for replaced_by: None or doesn't exist
        assert "$or" in query
        or_conditions = query["$or"]
        # Check that one condition is replaced_by: None
        has_none_check = any(cond.get("replaced_by") is None for cond in or_conditions)
        # Check that one condition is replaced_by: {"$exists": False}
        has_exists_check = any(
            isinstance(cond.get("replaced_by"), dict) and 
            cond.get("replaced_by", {}).get("$exists") is False 
            for cond in or_conditions
        )
        assert has_none_check, "Should check for replaced_by: None"
        assert has_exists_check, "Should check for replaced_by: {$exists: false}"


# ============ REVOCATION TESTS ============

class TestRevocation:
    """Test token revocation"""
    
    @pytest.mark.asyncio
    async def test_revoke_single_token(self, service, mock_collection, sample_token_and_claims):
        token, claims = sample_token_and_claims
        
        mock_collection.update_one.return_value = MagicMock(modified_count=1)
        
        result = await service.revoke_token(token, reason="user_logout")
        
        assert result is True
        mock_collection.update_one.assert_called_once()
    
    @pytest.mark.asyncio
    async def test_revoke_family(self, service, mock_collection):
        mock_collection.update_many.return_value = MagicMock(modified_count=5)
        
        result = await service.revoke_family("family-123", reason="reuse_detected")
        
        assert result == 5
        
        call_args = mock_collection.update_many.call_args
        query = call_args[0][0]
        assert query["family_id"] == "family-123"
    
    @pytest.mark.asyncio
    async def test_revoke_all_user_tokens(self, service, mock_collection):
        mock_collection.update_many.return_value = MagicMock(modified_count=10)
        
        result = await service.revoke_all_user_tokens("user-123", reason="password_change")
        
        assert result == 10
        
        call_args = mock_collection.update_many.call_args
        query = call_args[0][0]
        assert query["user_id"] == "user-123"


# ============ SESSION LISTING TESTS ============

class TestSessionListing:
    """Test active session listing"""
    
    @pytest.mark.asyncio
    async def test_get_active_sessions(self, service, mock_collection):
        mock_cursor = MagicMock()
        mock_cursor.sort = MagicMock(return_value=mock_cursor)
        mock_cursor.to_list = AsyncMock(return_value=[
            {"sid": "s1", "device_info": "Chrome", "created_at": datetime.now(timezone.utc)},
            {"sid": "s2", "device_info": "Firefox", "created_at": datetime.now(timezone.utc)}
        ])
        mock_collection.find.return_value = mock_cursor
        
        result = await service.get_active_sessions("user-123")
        
        assert len(result) == 2
        assert result[0]["sid"] == "s1"


# ============ USER TOKEN VERSION TESTS ============

class TestUserTokenVersionService:
    """Test UserTokenVersionService"""
    
    @pytest.mark.asyncio
    async def test_get_token_version_default(self):
        mock_collection = AsyncMock()
        mock_collection.find_one.return_value = None
        
        mock_db = MagicMock()
        mock_db.__getitem__ = MagicMock(return_value=mock_collection)
        
        service = UserTokenVersionService(mock_db)
        version = await service.get_token_version("user-123")
        
        assert version == 1
    
    @pytest.mark.asyncio
    async def test_get_token_version_existing(self):
        mock_collection = AsyncMock()
        mock_collection.find_one.return_value = {"token_version": 5}
        
        mock_db = MagicMock()
        mock_db.__getitem__ = MagicMock(return_value=mock_collection)
        
        service = UserTokenVersionService(mock_db)
        version = await service.get_token_version("user-123")
        
        assert version == 5
    
    @pytest.mark.asyncio
    async def test_increment_token_version(self):
        mock_collection = AsyncMock()
        mock_collection.find_one_and_update.return_value = {"token_version": 3}
        
        mock_db = MagicMock()
        mock_db.__getitem__ = MagicMock(return_value=mock_collection)
        
        service = UserTokenVersionService(mock_db)
        new_version = await service.increment_token_version("user-123")
        
        assert new_version == 3
        
        # Verify increment was called
        call_args = mock_collection.find_one_and_update.call_args
        update = call_args[0][1]
        assert "$inc" in update
        assert update["$inc"]["token_version"] == 1


# ============ INTEGRATION-LIKE TESTS ============

class TestTokenLifecycle:
    """Test full token lifecycle scenarios"""
    
    def test_token_family_preserved_through_rotation(self):
        """Test that family_id stays the same through rotations"""
        # Create initial token
        token1, claims1, _ = create_refresh_token(
            clinic_id="clinic-1",
            token_version=1
        )
        family_id = claims1.family_id
        
        # "Rotate" - create new token with same family
        token2, claims2, _ = create_refresh_token(
            clinic_id="clinic-1",
            token_version=1,
            family_id=family_id
        )
        
        # Family should be preserved
        assert claims2.family_id == family_id
        
        # But tokens should be different
        assert token1 != token2
        assert claims1.jti != claims2.jti
    
    def test_hash_is_deterministic(self):
        """Test that same token always produces same hash"""
        token, _, _ = create_refresh_token(clinic_id="test", token_version=1)
        
        hash1 = hash_refresh_token(token)
        hash2 = hash_refresh_token(token)
        
        assert hash1 == hash2
    
    def test_different_tokens_different_hashes(self):
        """Test that different tokens produce different hashes"""
        token1, _, _ = create_refresh_token(clinic_id="test", token_version=1)
        token2, _, _ = create_refresh_token(clinic_id="test", token_version=1)
        
        hash1 = hash_refresh_token(token1)
        hash2 = hash_refresh_token(token2)
        
        assert hash1 != hash2


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
