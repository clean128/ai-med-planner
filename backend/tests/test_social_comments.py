"""
Test suite for Social Comments feature - Facebook/Instagram auto-reply and TikTok Helper
Tests: comment-settings, social-comments, tiktok-settings, tiktok-comment-helper, webhook/comments
"""
import pytest
import requests
import os
import json
from datetime import datetime

BASE_URL = os.environ.get('REACT_APP_BACKEND_URL', '').rstrip('/')

# Test credentials
TEST_EMAIL = "optallvision@gmail.com"
TEST_PASSWORD = "Ca235689$"
TEST_CLINIC_ID = "0476280a-82ca-4713-bb61-0a9ade950bcd"


class TestAuth:
    """Authentication for subsequent tests"""
    
    @pytest.fixture(scope="class")
    def auth_token(self):
        """Get authentication token"""
        response = requests.post(
            f"{BASE_URL}/api/auth/login",
            json={"email": TEST_EMAIL, "password": TEST_PASSWORD}
        )
        assert response.status_code == 200, f"Login failed: {response.text}"
        data = response.json()
        assert "token" in data
        assert "clinic_id" in data
        return data["token"]
    
    def test_login_success(self, auth_token):
        """Verify login works and returns token"""
        assert auth_token is not None
        assert len(auth_token) > 10


class TestCommentSettings:
    """Test GET/POST /api/clinic/{clinic_id}/comment-settings"""
    
    @pytest.fixture(scope="class")
    def auth_token(self):
        response = requests.post(
            f"{BASE_URL}/api/auth/login",
            json={"email": TEST_EMAIL, "password": TEST_PASSWORD}
        )
        return response.json().get("token")
    
    def test_get_comment_settings(self, auth_token):
        """GET /api/clinic/{clinic_id}/comment-settings - should return settings or defaults"""
        response = requests.get(
            f"{BASE_URL}/api/clinic/{TEST_CLINIC_ID}/comment-settings",
            headers={"Authorization": f"Bearer {auth_token}"}
        )
        assert response.status_code == 200, f"Failed: {response.text}"
        data = response.json()
        
        # Verify default fields exist
        assert "enabled" in data
        assert "auto_reply" in data
        assert "use_ai" in data
        assert "reply_template" in data
        assert "invite_to_whatsapp" in data
        assert "keywords_to_reply" in data
        print(f"✅ GET comment-settings: enabled={data.get('enabled')}, use_ai={data.get('use_ai')}")
    
    def test_post_comment_settings(self, auth_token):
        """POST /api/clinic/{clinic_id}/comment-settings - save settings"""
        settings = {
            "enabled": True,
            "auto_reply": True,
            "use_ai": True,
            "reply_template": "¡Gracias por tu comentario! 💙 Test template",
            "invite_to_dm": True,
            "invite_to_whatsapp": True,
            "whatsapp_number": "5549168798",
            "keywords_to_reply": ["precio", "cita", "horario"]
        }
        
        response = requests.post(
            f"{BASE_URL}/api/clinic/{TEST_CLINIC_ID}/comment-settings",
            headers={
                "Authorization": f"Bearer {auth_token}",
                "Content-Type": "application/json"
            },
            json=settings
        )
        assert response.status_code == 200, f"Failed: {response.text}"
        data = response.json()
        assert data.get("success") == True
        print("✅ POST comment-settings: saved successfully")
    
    def test_verify_settings_persisted(self, auth_token):
        """Verify settings were persisted after POST"""
        response = requests.get(
            f"{BASE_URL}/api/clinic/{TEST_CLINIC_ID}/comment-settings",
            headers={"Authorization": f"Bearer {auth_token}"}
        )
        assert response.status_code == 200
        data = response.json()
        
        # Verify our saved values
        assert data.get("enabled") == True
        assert data.get("use_ai") == True
        assert "precio" in data.get("keywords_to_reply", [])
        print(f"✅ Settings persisted: keywords={data.get('keywords_to_reply')}")


class TestSocialComments:
    """Test GET /api/clinic/{clinic_id}/social-comments"""
    
    @pytest.fixture(scope="class")
    def auth_token(self):
        response = requests.post(
            f"{BASE_URL}/api/auth/login",
            json={"email": TEST_EMAIL, "password": TEST_PASSWORD}
        )
        return response.json().get("token")
    
    def test_get_social_comments(self, auth_token):
        """GET /api/clinic/{clinic_id}/social-comments - should return comments list"""
        response = requests.get(
            f"{BASE_URL}/api/clinic/{TEST_CLINIC_ID}/social-comments?limit=50",
            headers={"Authorization": f"Bearer {auth_token}"}
        )
        assert response.status_code == 200, f"Failed: {response.text}"
        data = response.json()
        
        # Verify response structure
        assert "comments" in data
        assert isinstance(data["comments"], list)
        print(f"✅ GET social-comments: {len(data['comments'])} comments found")
    
    def test_get_social_comments_with_platform_filter(self, auth_token):
        """GET /api/clinic/{clinic_id}/social-comments?platform=facebook"""
        response = requests.get(
            f"{BASE_URL}/api/clinic/{TEST_CLINIC_ID}/social-comments?platform=facebook&limit=10",
            headers={"Authorization": f"Bearer {auth_token}"}
        )
        assert response.status_code == 200, f"Failed: {response.text}"
        data = response.json()
        assert "comments" in data
        print(f"✅ GET social-comments (facebook filter): {len(data['comments'])} comments")


class TestTikTokSettings:
    """Test GET/POST /api/clinic/{clinic_id}/tiktok-settings"""
    
    @pytest.fixture(scope="class")
    def auth_token(self):
        response = requests.post(
            f"{BASE_URL}/api/auth/login",
            json={"email": TEST_EMAIL, "password": TEST_PASSWORD}
        )
        return response.json().get("token")
    
    def test_get_tiktok_settings(self, auth_token):
        """GET /api/clinic/{clinic_id}/tiktok-settings - should return settings or defaults"""
        response = requests.get(
            f"{BASE_URL}/api/clinic/{TEST_CLINIC_ID}/tiktok-settings",
            headers={"Authorization": f"Bearer {auth_token}"}
        )
        assert response.status_code == 200, f"Failed: {response.text}"
        data = response.json()
        
        # Verify default fields exist
        assert "enabled" in data
        assert "username" in data
        assert "notify_on_comment" in data
        print(f"✅ GET tiktok-settings: enabled={data.get('enabled')}, username={data.get('username')}")
    
    def test_post_tiktok_settings(self, auth_token):
        """POST /api/clinic/{clinic_id}/tiktok-settings - save settings"""
        settings = {
            "enabled": True,
            "username": "@optallvision",
            "notify_on_comment": True,
            "notify_whatsapp": "5549168798",
            "auto_reply_template": ""
        }
        
        response = requests.post(
            f"{BASE_URL}/api/clinic/{TEST_CLINIC_ID}/tiktok-settings",
            headers={
                "Authorization": f"Bearer {auth_token}",
                "Content-Type": "application/json"
            },
            json=settings
        )
        assert response.status_code == 200, f"Failed: {response.text}"
        data = response.json()
        assert data.get("success") == True
        print("✅ POST tiktok-settings: saved successfully")
    
    def test_verify_tiktok_settings_persisted(self, auth_token):
        """Verify TikTok settings were persisted"""
        response = requests.get(
            f"{BASE_URL}/api/clinic/{TEST_CLINIC_ID}/tiktok-settings",
            headers={"Authorization": f"Bearer {auth_token}"}
        )
        assert response.status_code == 200
        data = response.json()
        
        assert data.get("enabled") == True
        assert data.get("username") == "@optallvision"
        print(f"✅ TikTok settings persisted: username={data.get('username')}")


class TestTikTokCommentHelper:
    """Test POST /api/clinic/{clinic_id}/tiktok-comment-helper - AI response generation"""
    
    @pytest.fixture(scope="class")
    def auth_token(self):
        response = requests.post(
            f"{BASE_URL}/api/auth/login",
            json={"email": TEST_EMAIL, "password": TEST_PASSWORD}
        )
        return response.json().get("token")
    
    def test_tiktok_comment_helper_basic(self, auth_token):
        """POST /api/clinic/{clinic_id}/tiktok-comment-helper - generate AI response"""
        payload = {
            "comment": "Hola! Cuanto cuesta una consulta?",
            "username": "test_user"
        }
        
        response = requests.post(
            f"{BASE_URL}/api/clinic/{TEST_CLINIC_ID}/tiktok-comment-helper",
            headers={
                "Authorization": f"Bearer {auth_token}",
                "Content-Type": "application/json"
            },
            json=payload,
            timeout=30  # AI generation may take time
        )
        assert response.status_code == 200, f"Failed: {response.text}"
        data = response.json()
        
        # Verify response has suggestion
        assert "suggestion" in data
        assert len(data["suggestion"]) > 0
        assert len(data["suggestion"]) <= 150  # TikTok limit
        print(f"✅ TikTok helper response: '{data['suggestion'][:50]}...'")
    
    def test_tiktok_comment_helper_compliment(self, auth_token):
        """Test AI response for a compliment comment"""
        payload = {
            "comment": "Me encanta tu contenido! Muy informativo 👏",
            "username": "fan_user"
        }
        
        response = requests.post(
            f"{BASE_URL}/api/clinic/{TEST_CLINIC_ID}/tiktok-comment-helper",
            headers={
                "Authorization": f"Bearer {auth_token}",
                "Content-Type": "application/json"
            },
            json=payload,
            timeout=30
        )
        assert response.status_code == 200, f"Failed: {response.text}"
        data = response.json()
        
        assert "suggestion" in data
        assert len(data["suggestion"]) > 0
        print(f"✅ TikTok helper (compliment): '{data['suggestion'][:50]}...'")


class TestWebhookComments:
    """Test POST /api/webhook/comments - Meta webhook for FB/IG comments"""
    
    def test_webhook_facebook_comment(self):
        """POST /api/webhook/comments - simulate Facebook comment webhook"""
        # Simulate Facebook comment webhook payload
        payload = {
            "object": "page",
            "entry": [{
                "id": "test_page_123",
                "changes": [{
                    "field": "feed",
                    "value": {
                        "item": "comment",
                        "comment_id": "test_comment_001",
                        "post_id": "test_post_001",
                        "from": {
                            "id": "user_123",
                            "name": "Juan García"
                        },
                        "message": "Hola! Cuanto cuesta una consulta de oftalmología?"
                    }
                }]
            }]
        }
        
        response = requests.post(
            f"{BASE_URL}/api/webhook/comments",
            headers={"Content-Type": "application/json"},
            json=payload
        )
        # Webhook should always return 200 to acknowledge receipt
        assert response.status_code == 200, f"Failed: {response.text}"
        data = response.json()
        assert data.get("status") == "ok"
        print("✅ Webhook (Facebook comment): acknowledged")
    
    def test_webhook_instagram_comment(self):
        """POST /api/webhook/comments - simulate Instagram comment webhook"""
        payload = {
            "object": "instagram",
            "entry": [{
                "id": "ig_account_123",
                "changes": [{
                    "field": "comments",
                    "value": {
                        "id": "ig_comment_001",
                        "media": {"id": "ig_media_001"},
                        "from": {
                            "id": "ig_user_123",
                            "username": "maria_lopez"
                        },
                        "text": "Que bonita clínica! Tienen promociones?"
                    }
                }]
            }]
        }
        
        response = requests.post(
            f"{BASE_URL}/api/webhook/comments",
            headers={"Content-Type": "application/json"},
            json=payload
        )
        assert response.status_code == 200, f"Failed: {response.text}"
        data = response.json()
        assert data.get("status") == "ok"
        print("✅ Webhook (Instagram comment): acknowledged")
    
    def test_webhook_empty_payload(self):
        """POST /api/webhook/comments - handle empty payload gracefully"""
        response = requests.post(
            f"{BASE_URL}/api/webhook/comments",
            headers={"Content-Type": "application/json"},
            json={}
        )
        # Should still return 200 to not break webhook
        assert response.status_code == 200
        print("✅ Webhook (empty payload): handled gracefully")


class TestAccessControl:
    """Test access control - unauthorized requests should fail"""
    
    def test_comment_settings_without_auth(self):
        """GET comment-settings without token should fail"""
        response = requests.get(
            f"{BASE_URL}/api/clinic/{TEST_CLINIC_ID}/comment-settings"
        )
        # Should return 401 or 403
        assert response.status_code in [401, 403], f"Expected 401/403, got {response.status_code}"
        print("✅ Access control: comment-settings requires auth")
    
    def test_tiktok_helper_without_auth(self):
        """POST tiktok-comment-helper without token should fail"""
        response = requests.post(
            f"{BASE_URL}/api/clinic/{TEST_CLINIC_ID}/tiktok-comment-helper",
            headers={"Content-Type": "application/json"},
            json={"comment": "test", "username": "test"}
        )
        assert response.status_code in [401, 403], f"Expected 401/403, got {response.status_code}"
        print("✅ Access control: tiktok-helper requires auth")
    
    def test_wrong_clinic_access(self):
        """Access to wrong clinic_id should fail"""
        # Login first
        login_response = requests.post(
            f"{BASE_URL}/api/auth/login",
            json={"email": TEST_EMAIL, "password": TEST_PASSWORD}
        )
        token = login_response.json().get("token")
        
        # Try to access a different clinic
        response = requests.get(
            f"{BASE_URL}/api/clinic/wrong-clinic-id-12345/comment-settings",
            headers={"Authorization": f"Bearer {token}"}
        )
        # Should return 403 (access denied) or 404 (not found)
        assert response.status_code in [403, 404], f"Expected 403/404, got {response.status_code}"
        print("✅ Access control: wrong clinic_id blocked")


if __name__ == "__main__":
    pytest.main([__file__, "-v", "--tb=short"])
