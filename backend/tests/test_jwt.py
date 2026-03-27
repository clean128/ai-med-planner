"""
Tests for JWT Authentication Module - PR1.1

Run with: pytest tests/test_jwt.py -v
"""

import pytest
from datetime import datetime, timezone, timedelta
import time

import sys
sys.path.insert(0, '/app/backend')

from app.auth.jwt import (
    JWTConfig,
    TokenType,
    TokenClaims,
    TokenPair,
    RefreshTokenData,
    TokenValidationResult,
    generate_jti,
    generate_family_id,
    hash_refresh_token,
    create_access_token,
    create_refresh_token,
    create_token_pair,
    verify_token,
    verify_access_token,
    verify_refresh_token,
    decode_token_unsafe,
    extract_token_from_header,
    get_token_expiry_seconds,
)


class TestJWTConfig:
    """Test JWT configuration"""
    
    def test_config_has_required_fields(self):
        assert hasattr(JWTConfig, 'SECRET_KEY')
        assert hasattr(JWTConfig, 'REFRESH_TOKEN_PEPPER')
        assert hasattr(JWTConfig, 'ALGORITHM')
        assert hasattr(JWTConfig, 'ACCESS_TOKEN_EXPIRE_MINUTES')
        assert hasattr(JWTConfig, 'REFRESH_TOKEN_EXPIRE_DAYS')
        assert hasattr(JWTConfig, 'ISSUER')
        assert hasattr(JWTConfig, 'AUDIENCE')
    
    def test_config_values_are_reasonable(self):
        assert JWTConfig.ACCESS_TOKEN_EXPIRE_MINUTES == 15
        assert JWTConfig.REFRESH_TOKEN_EXPIRE_DAYS == 7
        assert JWTConfig.ALGORITHM == "HS256"
        assert JWTConfig.ISSUER == "aimedplanner.com"
        assert JWTConfig.AUDIENCE == "aimedplanner-api"


class TestTokenGeneration:
    """Test token generation utilities"""
    
    def test_generate_jti_is_unique(self):
        jti1 = generate_jti()
        jti2 = generate_jti()
        assert jti1 != jti2
        assert len(jti1) == 36  # UUID format
    
    def test_generate_family_id_is_unique(self):
        fid1 = generate_family_id()
        fid2 = generate_family_id()
        assert fid1 != fid2
    
    def test_hash_refresh_token_is_consistent(self):
        token = "test_token_123"
        hash1 = hash_refresh_token(token)
        hash2 = hash_refresh_token(token)
        assert hash1 == hash2
        assert len(hash1) == 64  # SHA256 hex
    
    def test_hash_refresh_token_different_tokens(self):
        hash1 = hash_refresh_token("token1")
        hash2 = hash_refresh_token("token2")
        assert hash1 != hash2


class TestAccessToken:
    """Test access token creation and verification"""
    
    def test_create_access_token_returns_tuple(self):
        token, claims = create_access_token(
            clinic_id="test-clinic-123",
            token_version=1,
            role="owner",
            email="test@example.com"
        )
        
        assert isinstance(token, str)
        assert isinstance(claims, TokenClaims)
    
    def test_access_token_has_required_claims(self):
        token, claims = create_access_token(
            clinic_id="test-clinic-123",
            token_version=1,
            role="admin",
            email="admin@clinic.com"
        )
        
        # Required claims
        assert claims.iss == JWTConfig.ISSUER
        assert claims.aud == JWTConfig.AUDIENCE
        assert claims.sub == "test-clinic-123"
        assert claims.jti is not None
        assert claims.exp is not None
        assert claims.iat is not None
        
        # Custom claims
        assert claims.token_type == TokenType.ACCESS
        assert claims.token_version == 1
        assert claims.role == "admin"
        assert claims.email == "admin@clinic.com"
    
    def test_access_token_expiry_is_correct(self):
        token, claims = create_access_token(clinic_id="test")
        
        expected_expiry = datetime.now(timezone.utc) + timedelta(
            minutes=JWTConfig.ACCESS_TOKEN_EXPIRE_MINUTES
        )
        
        # Allow 5 second tolerance
        diff = abs((claims.exp - expected_expiry).total_seconds())
        assert diff < 5
    
    def test_verify_access_token_success(self):
        token, original_claims = create_access_token(
            clinic_id="test-clinic",
            token_version=1
        )
        
        result = verify_access_token(token, current_token_version=1)
        
        assert result.valid is True
        assert result.claims is not None
        assert result.claims.sub == "test-clinic"
        assert result.claims.token_type == TokenType.ACCESS
        assert result.error is None
    
    def test_verify_access_token_wrong_type_fails(self):
        # Create refresh token
        token, _, _ = create_refresh_token(clinic_id="test")
        
        # Try to verify as access token
        result = verify_access_token(token)
        
        assert result.valid is False
        assert result.error_code == "invalid_type"
    
    def test_verify_access_token_revoked_version(self):
        token, _ = create_access_token(
            clinic_id="test",
            token_version=1
        )
        
        # User incremented token_version (revoked all old tokens)
        result = verify_access_token(token, current_token_version=2)
        
        assert result.valid is False
        assert result.error_code == "revoked"
    
    def test_verify_access_token_invalid_signature(self):
        token, _ = create_access_token(clinic_id="test")
        
        # Tamper with token
        tampered = token[:-5] + "XXXXX"
        
        result = verify_access_token(tampered)
        
        assert result.valid is False
        assert result.error_code == "invalid"


class TestRefreshToken:
    """Test refresh token creation and verification"""
    
    def test_create_refresh_token_returns_tuple(self):
        token, claims, db_data = create_refresh_token(
            clinic_id="test-clinic",
            token_version=1
        )
        
        assert isinstance(token, str)
        assert isinstance(claims, TokenClaims)
        assert isinstance(db_data, RefreshTokenData)
    
    def test_refresh_token_has_family_id(self):
        token, claims, db_data = create_refresh_token(clinic_id="test")
        
        assert claims.family_id is not None
        assert db_data.family_id == claims.family_id
    
    def test_refresh_token_preserves_family_id(self):
        # First token in family
        _, claims1, db_data1 = create_refresh_token(clinic_id="test")
        family_id = claims1.family_id
        
        # Rotated token (same family)
        _, claims2, db_data2 = create_refresh_token(
            clinic_id="test",
            family_id=family_id
        )
        
        assert claims2.family_id == family_id
        assert db_data2.family_id == family_id
    
    def test_refresh_token_db_data_has_hash(self):
        token, claims, db_data = create_refresh_token(clinic_id="test")
        
        assert db_data.token_hash is not None
        assert db_data.token_hash == hash_refresh_token(token)
        assert db_data.jti == claims.jti
        assert db_data.user_id == "test"
        assert db_data.revoked is False
    
    def test_refresh_token_expiry_is_correct(self):
        token, claims, db_data = create_refresh_token(clinic_id="test")
        
        expected_expiry = datetime.now(timezone.utc) + timedelta(
            days=JWTConfig.REFRESH_TOKEN_EXPIRE_DAYS
        )
        
        # Allow 5 second tolerance
        diff = abs((claims.exp - expected_expiry).total_seconds())
        assert diff < 5
        
        # DB data expiry matches
        assert db_data.expires_at == claims.exp
    
    def test_verify_refresh_token_success(self):
        token, original_claims, _ = create_refresh_token(
            clinic_id="test-clinic",
            token_version=1
        )
        
        result = verify_refresh_token(token, current_token_version=1)
        
        assert result.valid is True
        assert result.claims.sub == "test-clinic"
        assert result.claims.token_type == TokenType.REFRESH
        assert result.claims.family_id is not None


class TestTokenPair:
    """Test token pair creation"""
    
    def test_create_token_pair_returns_both_tokens(self):
        pair, db_data = create_token_pair(
            clinic_id="test-clinic",
            token_version=1,
            role="owner",
            email="owner@clinic.com"
        )
        
        assert isinstance(pair, TokenPair)
        assert isinstance(db_data, RefreshTokenData)
        
        assert pair.access_token is not None
        assert pair.refresh_token is not None
        assert pair.token_type == "Bearer"
        assert pair.expires_in == JWTConfig.ACCESS_TOKEN_EXPIRE_MINUTES * 60
    
    def test_token_pair_both_tokens_valid(self):
        pair, _ = create_token_pair(
            clinic_id="test-clinic",
            token_version=1
        )
        
        access_result = verify_access_token(pair.access_token, current_token_version=1)
        refresh_result = verify_refresh_token(pair.refresh_token, current_token_version=1)
        
        assert access_result.valid is True
        assert refresh_result.valid is True
        
        # Same clinic_id
        assert access_result.claims.sub == refresh_result.claims.sub == "test-clinic"


class TestClaimsValidation:
    """Test strict claims validation"""
    
    def test_verify_requires_all_claims(self):
        from jose import jwt
        
        # Token missing required claims
        incomplete_payload = {
            "sub": "test",
            "exp": int((datetime.now(timezone.utc) + timedelta(hours=1)).timestamp())
            # Missing: iss, aud, iat, jti
        }
        
        token = jwt.encode(
            incomplete_payload,
            JWTConfig.SECRET_KEY,
            algorithm=JWTConfig.ALGORITHM
        )
        
        result = verify_access_token(token)
        
        assert result.valid is False
        assert result.error_code == "invalid"
    
    def test_verify_checks_issuer(self):
        from jose import jwt
        
        payload = {
            "iss": "wrong-issuer.com",
            "aud": JWTConfig.AUDIENCE,
            "sub": "test",
            "exp": int((datetime.now(timezone.utc) + timedelta(hours=1)).timestamp()),
            "iat": int(datetime.now(timezone.utc).timestamp()),
            "jti": generate_jti(),
            "token_type": "access",
            "token_version": 1
        }
        
        token = jwt.encode(payload, JWTConfig.SECRET_KEY, algorithm=JWTConfig.ALGORITHM)
        result = verify_access_token(token)
        
        assert result.valid is False
        assert result.error_code == "invalid"
    
    def test_verify_checks_audience(self):
        from jose import jwt
        
        payload = {
            "iss": JWTConfig.ISSUER,
            "aud": "wrong-audience",
            "sub": "test",
            "exp": int((datetime.now(timezone.utc) + timedelta(hours=1)).timestamp()),
            "iat": int(datetime.now(timezone.utc).timestamp()),
            "jti": generate_jti(),
            "token_type": "access",
            "token_version": 1
        }
        
        token = jwt.encode(payload, JWTConfig.SECRET_KEY, algorithm=JWTConfig.ALGORITHM)
        result = verify_access_token(token)
        
        assert result.valid is False
        assert result.error_code == "invalid"


class TestUtilityFunctions:
    """Test utility functions"""
    
    def test_extract_token_from_header_valid(self):
        token = extract_token_from_header("Bearer abc123xyz")
        assert token == "abc123xyz"
    
    def test_extract_token_from_header_invalid(self):
        assert extract_token_from_header("") is None
        assert extract_token_from_header("InvalidHeader") is None
        assert extract_token_from_header("Basic abc123") is None
        assert extract_token_from_header("Bearer") is None
    
    def test_decode_token_unsafe(self):
        token, claims = create_access_token(clinic_id="test")
        
        decoded = decode_token_unsafe(token)
        
        assert decoded is not None
        assert decoded['sub'] == "test"
    
    def test_decode_token_unsafe_invalid_token(self):
        decoded = decode_token_unsafe("not.a.valid.token")
        assert decoded is None
    
    def test_get_token_expiry_seconds(self):
        token, claims = create_access_token(clinic_id="test")
        
        seconds = get_token_expiry_seconds(claims)
        
        # Should be close to 15 minutes (900 seconds)
        expected = JWTConfig.ACCESS_TOKEN_EXPIRE_MINUTES * 60
        assert abs(seconds - expected) < 5


class TestTokenVersionRevocation:
    """Test token revocation via token_version"""
    
    def test_token_version_1_valid_against_1(self):
        token, _ = create_access_token(clinic_id="test", token_version=1)
        result = verify_access_token(token, current_token_version=1)
        assert result.valid is True
    
    def test_token_version_1_invalid_against_2(self):
        token, _ = create_access_token(clinic_id="test", token_version=1)
        result = verify_access_token(token, current_token_version=2)
        assert result.valid is False
        assert result.error_code == "revoked"
    
    def test_token_version_2_valid_against_2(self):
        token, _ = create_access_token(clinic_id="test", token_version=2)
        result = verify_access_token(token, current_token_version=2)
        assert result.valid is True
    
    def test_token_version_none_skips_check(self):
        token, _ = create_access_token(clinic_id="test", token_version=1)
        result = verify_access_token(token, current_token_version=None)
        assert result.valid is True


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
