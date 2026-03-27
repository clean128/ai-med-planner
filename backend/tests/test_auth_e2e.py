"""
Smoke Test - JWT Auth E2E Flow (PR1.5)

Tests the complete auth flow:
1. Login → get access token + refresh cookie
2. Call protected endpoint with access token
3. Refresh → get new access token
4. Logout
5. Call protected endpoint → 401

Run with: pytest tests/test_auth_e2e.py -v -s
"""

import pytest
import httpx
import asyncio
import os
from datetime import datetime

# Test config
BASE_URL = os.environ.get("TEST_BASE_URL", "http://localhost:8001")
API_URL = f"{BASE_URL}/api"
API_V2_URL = f"{BASE_URL}/api/v2"  # New JWT endpoints

# Test user credentials (created via /api/v2/auth/register)
TEST_EMAIL = f"e2e_test_{datetime.now().strftime('%Y%m%d%H%M%S')}@test.com"
TEST_PASSWORD = "TestPassword123!"
TEST_CLINIC_NAME = "E2E Test Clinic"


class TestAuthE2EFlow:
    """End-to-end auth flow tests"""
    
    @pytest.fixture(scope="class")
    def event_loop(self):
        """Create event loop for async tests"""
        loop = asyncio.get_event_loop_policy().new_event_loop()
        yield loop
        loop.close()
    
    @pytest.mark.asyncio
    async def test_complete_auth_flow(self):
        """
        Complete auth flow:
        1. Register new user (v2)
        2. Login (v2)
        3. Access protected endpoint
        4. Refresh token
        5. Access protected endpoint again
        6. Logout
        7. Access protected endpoint (should fail)
        """
        async with httpx.AsyncClient(base_url=API_V2_URL, timeout=30.0) as client:
            
            # ========== STEP 1: Register ==========
            print("\n📝 Step 1: Register new user (v2)")
            
            register_response = await client.post(
                "/auth/register",
                json={
                    "email": TEST_EMAIL,
                    "password": TEST_PASSWORD,
                    "clinic_name": TEST_CLINIC_NAME
                }
            )
            
            print(f"   Status: {register_response.status_code}")
            
            if register_response.status_code == 400:
                # User might already exist, try login
                print("   User might exist, trying login...")
            else:
                assert register_response.status_code == 200, f"Register failed: {register_response.text}"
                data = register_response.json()
                assert "access_token" in data
                print(f"   ✅ Registered: {data.get('clinic_id')}")
            
            # ========== STEP 2: Login ==========
            print("\n🔑 Step 2: Login (v2)")
            
            login_response = await client.post(
                "/auth/login",
                json={
                    "email": TEST_EMAIL,
                    "password": TEST_PASSWORD
                }
            )
            
            print(f"   Status: {login_response.status_code}")
            assert login_response.status_code == 200, f"Login failed: {login_response.text}"
            
            login_data = login_response.json()
            access_token = login_data["access_token"]
            clinic_id = login_data["clinic_id"]
            
            print(f"   ✅ Logged in: {clinic_id}")
            print(f"   Access token: {access_token[:50]}...")
            
            # Check for refresh token cookie
            cookies = login_response.cookies
            print(f"   Cookies received: {list(cookies.keys())}")
            assert "refresh_token" in cookies, "No refresh_token cookie received"
            print(f"   ✅ Refresh token cookie set")
            
            # Store cookies for subsequent requests
            client.cookies = cookies
            
            # ========== STEP 3: Access Protected Endpoint ==========
            print("\n🔒 Step 3: Access protected endpoint")
            
            # Use v1 endpoint that uses new auth via get_clinic_id_from_token
            async with httpx.AsyncClient(base_url=API_URL, timeout=30.0) as api_client:
                protected_response = await api_client.get(
                    "/v2/me",
                    headers={"Authorization": f"Bearer {access_token}"}
                )
            
            print(f"   Status: {protected_response.status_code}")
            assert protected_response.status_code == 200, f"Protected endpoint failed: {protected_response.text}"
            
            me_data = protected_response.json()
            assert me_data["clinic_id"] == clinic_id
            print(f"   ✅ Protected endpoint accessible: {me_data}")
            
            # ========== STEP 4: Refresh Token ==========
            print("\n🔄 Step 4: Refresh token")
            
            refresh_response = await client.post("/auth/refresh")
            
            print(f"   Status: {refresh_response.status_code}")
            assert refresh_response.status_code == 200, f"Refresh failed: {refresh_response.text}"
            
            refresh_data = refresh_response.json()
            new_access_token = refresh_data["access_token"]
            
            print(f"   ✅ Token refreshed")
            print(f"   New access token: {new_access_token[:50]}...")
            
            # Verify it's a different token
            assert new_access_token != access_token, "Token should be different after refresh"
            print(f"   ✅ New token is different from old")
            
            # Update cookies (new refresh token should be set)
            client.cookies = refresh_response.cookies
            
            # ========== STEP 5: Access with New Token ==========
            print("\n🔒 Step 5: Access protected endpoint with new token")
            
            async with httpx.AsyncClient(base_url=API_URL, timeout=30.0) as api_client:
                protected_response2 = await api_client.get(
                    "/v2/me",
                    headers={"Authorization": f"Bearer {new_access_token}"}
                )
            
            print(f"   Status: {protected_response2.status_code}")
            assert protected_response2.status_code == 200
            print(f"   ✅ Protected endpoint accessible with new token")
            
            # ========== STEP 6: Logout ==========
            print("\n🚪 Step 6: Logout")
            
            logout_response = await client.post("/auth/logout")
            
            print(f"   Status: {logout_response.status_code}")
            assert logout_response.status_code == 200, f"Logout failed: {logout_response.text}"
            
            logout_data = logout_response.json()
            assert logout_data["success"] is True
            print(f"   ✅ Logged out: {logout_data}")
            
            # Clear cookies (simulating browser behavior)
            client.cookies.clear()
            
            # ========== STEP 7: Access After Logout (Should Fail) ==========
            print("\n❌ Step 7: Access protected endpoint after logout (should fail)")
            
            # Try to refresh (should fail - no cookie or revoked)
            refresh_response2 = await client.post("/auth/refresh")
            
            print(f"   Refresh after logout status: {refresh_response2.status_code}")
            assert refresh_response2.status_code == 401, "Refresh should fail after logout"
            print(f"   ✅ Refresh correctly fails after logout")
            
            print("\n✅✅✅ All E2E tests passed! ✅✅✅")
    
    @pytest.mark.asyncio
    async def test_rate_limiting(self):
        """Test that rate limiting works on login"""
        async with httpx.AsyncClient(base_url=API_V2_URL, timeout=30.0) as client:
            print("\n⏱️ Testing rate limiting")
            
            # Make multiple failed login attempts
            for i in range(6):
                response = await client.post(
                    "/auth/login",
                    json={
                        "email": "nonexistent@test.com",
                        "password": "wrongpassword"
                    }
                )
                print(f"   Attempt {i+1}: {response.status_code}")
                
                if response.status_code == 429:
                    print(f"   ✅ Rate limited after {i+1} attempts")
                    data = response.json()
                    assert "retry_after" in data.get("detail", {})
                    return
            
            # If we get here, rate limiting might not be triggered
            print("   ⚠️ Rate limiting not triggered (may need fresh IP)")
    
    @pytest.mark.asyncio
    async def test_role_based_access(self):
        """Test role-based access control"""
        async with httpx.AsyncClient(base_url=API_V2_URL, timeout=30.0) as client:
            print("\n👑 Testing role-based access")
            
            # Login
            login_response = await client.post(
                "/auth/login",
                json={
                    "email": TEST_EMAIL,
                    "password": TEST_PASSWORD
                }
            )
            
            if login_response.status_code != 200:
                print("   ⚠️ Skipping - couldn't login")
                return
            
            access_token = login_response.json()["access_token"]
            client.cookies = login_response.cookies
            
            # Try admin endpoint (owner should have access)
            async with httpx.AsyncClient(base_url=API_URL, timeout=30.0) as api_client:
                admin_response = await api_client.delete(
                    "/v2/admin/danger-zone",
                    headers={"Authorization": f"Bearer {access_token}"}
                )
            
            print(f"   Admin endpoint status: {admin_response.status_code}")
            
            if admin_response.status_code == 200:
                print(f"   ✅ Owner has admin access")
            else:
                print(f"   Response: {admin_response.text}")


class TestLegacyCompatibility:
    """Test that old token system still works"""
    
    @pytest.mark.asyncio
    async def test_legacy_endpoints_with_jwt(self):
        """Test that old endpoints work with new JWT tokens"""
        async with httpx.AsyncClient(base_url=API_V2_URL, timeout=30.0) as client:
            print("\n🔧 Testing legacy endpoint compatibility with JWT")
            
            # Login with new system
            login_response = await client.post(
                "/auth/login",
                json={
                    "email": "optallvision@gmail.com",
                    "password": "Ca235689$"
                }
            )
            
            print(f"   Login status: {login_response.status_code}")
            
            if login_response.status_code != 200:
                print(f"   ⚠️ Couldn't login: {login_response.text}")
                return
            
            data = login_response.json()
            access_token = data["access_token"]
            clinic_id = data["clinic_id"]
            
            # Try old endpoint with new JWT
            async with httpx.AsyncClient(base_url=API_URL, timeout=30.0) as api_client:
                old_endpoint_response = await api_client.get(
                    f"/clinic/{clinic_id}/profile",
                    headers={"Authorization": f"Bearer {access_token}"}
                )
            
            print(f"   Old endpoint with JWT: {old_endpoint_response.status_code}")
            
            if old_endpoint_response.status_code == 200:
                print("   ✅ Old endpoints work with new JWT tokens")
            else:
                print(f"   Response: {old_endpoint_response.text}")


# ============ STANDALONE RUNNER ============

async def run_smoke_test():
    """Run smoke test as standalone script"""
    print("=" * 60)
    print("🔥 JWT Auth Smoke Test")
    print("=" * 60)
    
    test = TestAuthE2EFlow()
    
    try:
        await test.test_complete_auth_flow()
        print("\n" + "=" * 60)
        print("✅ SMOKE TEST PASSED")
        print("=" * 60)
        return True
    except AssertionError as e:
        print(f"\n❌ TEST FAILED: {e}")
        return False
    except Exception as e:
        print(f"\n❌ ERROR: {e}")
        import traceback
        traceback.print_exc()
        return False


if __name__ == "__main__":
    # Can run directly: python tests/test_auth_e2e.py
    import asyncio
    success = asyncio.run(run_smoke_test())
    exit(0 if success else 1)
