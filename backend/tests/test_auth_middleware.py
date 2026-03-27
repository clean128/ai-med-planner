"""
Tests for Auth Middleware & Refresh - PR1.4

Tests for:
- get_current_user dependency
- get_current_user_optional dependency
- require_role dependency
- refresh endpoint
- CurrentUser model

Run with: pytest tests/test_auth_middleware.py -v
"""

import pytest
from datetime import datetime, timezone, timedelta
from unittest.mock import AsyncMock, MagicMock, patch
import sys

sys.path.insert(0, '/app/backend')

from app.auth.jwt import (
    create_access_token,
    create_refresh_token,
    JWTConfig,
)
from app.auth.middleware import (
    CurrentUser,
    RefreshResponse,
    get_current_user_optional,
    get_current_user,
    require_role,
    create_refresh_router,
)


# ============ CURRENT USER MODEL TESTS ============

class TestCurrentUserModel:
    """Test CurrentUser model"""
    
    def test_current_user_creation(self):
        user = CurrentUser(
            clinic_id="clinic-123",
            email="test@example.com",
            role="owner",
            token_version=1,
            jti="session-abc"
        )
        
        assert user.clinic_id == "clinic-123"
        assert user.email == "test@example.com"
        assert user.role == "owner"
    
    def test_is_owner_true(self):
        user = CurrentUser(
            clinic_id="123",
            role="owner",
            token_version=1,
            jti="abc"
        )
        assert user.is_owner is True
        assert user.is_admin is True
    
    def test_is_owner_false(self):
        user = CurrentUser(
            clinic_id="123",
            role="staff",
            token_version=1,
            jti="abc"
        )
        assert user.is_owner is False
    
    def test_is_admin_true_for_admin(self):
        user = CurrentUser(
            clinic_id="123",
            role="admin",
            token_version=1,
            jti="abc"
        )
        assert user.is_admin is True
        assert user.is_owner is False
    
    def test_is_admin_false_for_staff(self):
        user = CurrentUser(
            clinic_id="123",
            role="staff",
            token_version=1,
            jti="abc"
        )
        assert user.is_admin is False


# ============ REFRESH RESPONSE MODEL TESTS ============

class TestRefreshResponse:
    """Test RefreshResponse model"""
    
    def test_refresh_response(self):
        response = RefreshResponse(
            access_token="eyJ...",
            expires_in=900
        )
        
        assert response.access_token == "eyJ..."
        assert response.token_type == "Bearer"
        assert response.expires_in == 900


# ============ DEPENDENCY TESTS ============

class TestGetCurrentUserOptional:
    """Test get_current_user_optional dependency"""
    
    @pytest.mark.asyncio
    async def test_returns_none_without_token(self):
        request = MagicMock()
        
        result = await get_current_user_optional(
            request=request,
            credentials=None,
            authorization=None
        )
        
        assert result is None
    
    @pytest.mark.asyncio
    async def test_returns_none_with_invalid_token(self):
        request = MagicMock()
        credentials = MagicMock()
        credentials.credentials = "invalid.jwt.token"
        
        result = await get_current_user_optional(
            request=request,
            credentials=credentials,
            authorization=None
        )
        
        assert result is None
    
    @pytest.mark.asyncio
    async def test_returns_user_with_valid_token(self):
        token, claims = create_access_token(
            clinic_id="test-clinic",
            token_version=1,
            role="owner",
            email="test@example.com"
        )
        
        request = MagicMock()
        credentials = MagicMock()
        credentials.credentials = token
        
        result = await get_current_user_optional(
            request=request,
            credentials=credentials,
            authorization=None
        )
        
        assert result is not None
        assert result.clinic_id == "test-clinic"
        assert result.role == "owner"
        assert result.email == "test@example.com"
    
    @pytest.mark.asyncio
    async def test_extracts_from_authorization_header(self):
        token, _ = create_access_token(
            clinic_id="test-clinic",
            token_version=1
        )
        
        request = MagicMock()
        
        result = await get_current_user_optional(
            request=request,
            credentials=None,
            authorization=f"Bearer {token}"
        )
        
        assert result is not None
        assert result.clinic_id == "test-clinic"


class TestGetCurrentUser:
    """Test get_current_user dependency"""
    
    @pytest.mark.asyncio
    async def test_raises_401_without_token(self):
        from fastapi import HTTPException
        
        request = MagicMock()
        
        with pytest.raises(HTTPException) as exc_info:
            await get_current_user(
                request=request,
                credentials=None,
                authorization=None
            )
        
        assert exc_info.value.status_code == 401
        assert exc_info.value.detail["error_code"] == "not_authenticated"
    
    @pytest.mark.asyncio
    async def test_raises_401_with_invalid_token(self):
        from fastapi import HTTPException
        
        request = MagicMock()
        credentials = MagicMock()
        credentials.credentials = "invalid.token"
        
        with pytest.raises(HTTPException) as exc_info:
            await get_current_user(
                request=request,
                credentials=credentials,
                authorization=None
            )
        
        assert exc_info.value.status_code == 401
    
    @pytest.mark.asyncio
    async def test_returns_user_with_valid_token(self):
        token, _ = create_access_token(
            clinic_id="test-clinic",
            token_version=1,
            role="admin"
        )
        
        request = MagicMock()
        credentials = MagicMock()
        credentials.credentials = token
        
        result = await get_current_user(
            request=request,
            credentials=credentials,
            authorization=None
        )
        
        assert result.clinic_id == "test-clinic"
        assert result.role == "admin"


class TestRequireRole:
    """Test require_role dependency factory"""
    
    @pytest.mark.asyncio
    async def test_allows_matching_role(self):
        user = CurrentUser(
            clinic_id="123",
            role="owner",
            token_version=1,
            jti="abc"
        )
        
        checker = require_role("owner")
        
        # Mock the dependency injection
        with patch('app.auth.middleware.get_current_user', return_value=user):
            result = await checker(user=user)
            assert result.clinic_id == "123"
    
    @pytest.mark.asyncio
    async def test_allows_any_matching_role(self):
        user = CurrentUser(
            clinic_id="123",
            role="admin",
            token_version=1,
            jti="abc"
        )
        
        checker = require_role("owner", "admin")
        
        with patch('app.auth.middleware.get_current_user', return_value=user):
            result = await checker(user=user)
            assert result.role == "admin"
    
    @pytest.mark.asyncio
    async def test_rejects_non_matching_role(self):
        from fastapi import HTTPException
        
        user = CurrentUser(
            clinic_id="123",
            role="staff",
            token_version=1,
            jti="abc"
        )
        
        checker = require_role("owner")
        
        with pytest.raises(HTTPException) as exc_info:
            await checker(user=user)
        
        assert exc_info.value.status_code == 403
        assert exc_info.value.detail["error_code"] == "forbidden"


# ============ ROUTER TESTS ============

class TestRefreshRouter:
    """Test refresh router creation"""
    
    @pytest.fixture
    def mock_db(self):
        db = MagicMock()
        
        def get_collection(name):
            return AsyncMock()
        
        db.__getitem__ = MagicMock(side_effect=get_collection)
        return db
    
    def test_router_creation(self, mock_db):
        router = create_refresh_router(mock_db)
        
        assert router is not None
        assert router.prefix == "/auth"
    
    def test_router_has_refresh_endpoint(self, mock_db):
        router = create_refresh_router(mock_db)
        
        routes = [route.path for route in router.routes]
        
        assert "/auth/refresh" in routes
        assert "/auth/verify" in routes


# ============ TOKEN VERSION CHECK TESTS ============

class TestTokenVersionCheck:
    """Test token version validation"""
    
    def test_token_with_old_version_should_fail(self):
        """Token version 1 should be invalid if current version is 2"""
        from app.auth.jwt import verify_access_token
        
        token, _ = create_access_token(
            clinic_id="test",
            token_version=1
        )
        
        # Verify with higher version (simulating revocation)
        result = verify_access_token(token, current_token_version=2)
        
        assert result.valid is False
        assert result.error_code == "revoked"
    
    def test_token_with_current_version_should_pass(self):
        from app.auth.jwt import verify_access_token
        
        token, _ = create_access_token(
            clinic_id="test",
            token_version=2
        )
        
        result = verify_access_token(token, current_token_version=2)
        
        assert result.valid is True


# ============ SECURITY TESTS ============

class TestSecurityFeatures:
    """Test security features"""
    
    def test_refresh_token_not_usable_as_access(self):
        """Refresh token should not work as access token"""
        from app.auth.jwt import verify_access_token
        
        refresh_token, _, _ = create_refresh_token(
            clinic_id="test",
            token_version=1
        )
        
        # Try to use refresh token as access token
        result = verify_access_token(refresh_token)
        
        assert result.valid is False
        assert result.error_code == "invalid_type"
    
    def test_access_token_not_usable_as_refresh(self):
        """Access token should not work as refresh token"""
        from app.auth.jwt import verify_refresh_token
        
        access_token, _ = create_access_token(
            clinic_id="test",
            token_version=1
        )
        
        # Try to use access token as refresh token
        result = verify_refresh_token(access_token)
        
        assert result.valid is False
        assert result.error_code == "invalid_type"


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
