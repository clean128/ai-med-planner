"""
Test suite for P2/P3 Features: A/B Testing, Hot Leads, Daily Summary Config
Tests endpoints:
- GET /api/clinic/{clinic_id}/ab-tests - list all A/B tests
- POST /api/clinic/{clinic_id}/ab-tests - create new A/B test
- DELETE /api/clinic/{clinic_id}/ab-tests/{test_id} - delete test
- PATCH /api/clinic/{clinic_id}/ab-tests/{test_id}/toggle - toggle test active status
- GET /api/clinic/{clinic_id}/ab-tests/results - get test results
- GET /api/clinic/{clinic_id}/follow-ups/hot-leads - get hot leads (score >= 60)
- GET /api/clinic/{clinic_id}/daily-summary-config - get config
- POST /api/clinic/{clinic_id}/daily-summary-config - save config
"""
import pytest
import requests
import os

BASE_URL = os.environ.get('REACT_APP_BACKEND_URL', 'https://spanish-voice-agent.preview.emergentagent.com')
API = f"{BASE_URL}/api"

# Test credentials - created test user for testing
TEST_CLINIC_ID_1 = "9e035afa-11b7-4fe2-986d-11bab0e2c5a5"  # Test Clinic P2P3
TEST_CLINIC_ID_2 = "0476280a-82ca-4713-bb61-0a9ade950bcd"  # Optall Vision
TEST_EMAIL = "test.p2p3@example.com"
TEST_PASSWORD = "TestPass123"


class TestVersionEndpoint:
    """Test API version to confirm P2/P3 features are deployed"""
    
    def test_debug_version_has_p2p3_features(self):
        """Verify version 5.1.0 with P2/P3 features"""
        response = requests.get(f"{API}/debug/version")
        assert response.status_code == 200
        data = response.json()
        
        # Check version
        assert data["version"] == "5.1.0"
        assert "P3: A/B Testing UI & endpoints" in data["features"]
        assert "P2: Hot Leads Dashboard" in data["features"]
        assert "P3: Daily WhatsApp summary scheduler" in data["features"]
        print(f"✅ Version: {data['version']}, Deploy marker: {data['deploy_marker']}")


class TestAuthentication:
    """Test login to get auth token for protected endpoints"""
    
    @pytest.fixture(scope="class")
    def auth_token(self):
        """Login and get auth token"""
        response = requests.post(f"{API}/auth/login", json={
            "email": TEST_EMAIL,
            "password": TEST_PASSWORD
        })
        if response.status_code == 200:
            data = response.json()
            return data.get("token")
        pytest.skip(f"Login failed: {response.status_code} - {response.text}")
    
    def test_login_success(self):
        """Test login with valid credentials"""
        response = requests.post(f"{API}/auth/login", json={
            "email": TEST_EMAIL,
            "password": TEST_PASSWORD
        })
        assert response.status_code == 200
        data = response.json()
        assert "token" in data
        assert "clinic_id" in data
        print(f"✅ Login successful. Clinic ID: {data['clinic_id']}")


class TestABTestingEndpoints:
    """Test A/B Testing CRUD endpoints"""
    
    @pytest.fixture(autouse=True)
    def setup(self):
        """Setup auth for each test"""
        response = requests.post(f"{API}/auth/login", json={
            "email": TEST_EMAIL,
            "password": TEST_PASSWORD
        })
        if response.status_code == 200:
            self.token = response.json()["token"]
            self.clinic_id = response.json()["clinic_id"]
            self.headers = {"Authorization": f"Bearer {self.token}"}
        else:
            pytest.skip("Authentication failed")
    
    def test_get_ab_tests_list(self):
        """GET /api/clinic/{clinic_id}/ab-tests - list all A/B tests"""
        response = requests.get(
            f"{API}/clinic/{self.clinic_id}/ab-tests",
            headers=self.headers
        )
        assert response.status_code == 200
        data = response.json()
        assert "tests" in data
        assert "total" in data
        assert isinstance(data["tests"], list)
        print(f"✅ GET /ab-tests: Found {data['total']} tests")
    
    def test_get_ab_tests_results(self):
        """GET /api/clinic/{clinic_id}/ab-tests/results - get test results"""
        response = requests.get(
            f"{API}/clinic/{self.clinic_id}/ab-tests/results",
            headers=self.headers
        )
        assert response.status_code == 200
        data = response.json()
        assert "results" in data
        assert "total_tests" in data
        assert isinstance(data["results"], list)
        print(f"✅ GET /ab-tests/results: Found {data['total_tests']} result records")
    
    def test_create_ab_test(self):
        """POST /api/clinic/{clinic_id}/ab-tests - create new A/B test"""
        response = requests.post(
            f"{API}/clinic/{self.clinic_id}/ab-tests",
            headers=self.headers,
            params={
                "message_type": "day0_initial",
                "variant_a": "TEST_Hola {nombre}, soy el asistente de Optall Vision",
                "variant_b": "TEST_¡Hola! Gracias por contactarnos"
            }
        )
        assert response.status_code == 200
        data = response.json()
        assert data.get("success") == True
        assert "test_id" in data
        self.test_id = data["test_id"]
        print(f"✅ POST /ab-tests: Created test with ID: {data['test_id']}")
        
        # Verify the test was created by fetching it
        verify_response = requests.get(
            f"{API}/clinic/{self.clinic_id}/ab-tests",
            headers=self.headers
        )
        assert verify_response.status_code == 200
        tests = verify_response.json()["tests"]
        created_test = next((t for t in tests if t["id"] == data["test_id"]), None)
        assert created_test is not None
        assert created_test["message_type"] == "day0_initial"
        assert created_test["is_active"] == True
        print(f"✅ Verified test exists with correct data")
    
    def test_toggle_ab_test(self):
        """PATCH /api/clinic/{clinic_id}/ab-tests/{test_id}/toggle - toggle test active status"""
        # First create a test
        create_response = requests.post(
            f"{API}/clinic/{self.clinic_id}/ab-tests",
            headers=self.headers,
            params={
                "message_type": "day3_warm",
                "variant_a": "TEST_Toggle_A",
                "variant_b": "TEST_Toggle_B"
            }
        )
        assert create_response.status_code == 200
        test_id = create_response.json()["test_id"]
        
        # Toggle it off
        toggle_response = requests.patch(
            f"{API}/clinic/{self.clinic_id}/ab-tests/{test_id}/toggle",
            headers=self.headers
        )
        assert toggle_response.status_code == 200
        data = toggle_response.json()
        assert data.get("success") == True
        assert data.get("is_active") == False
        print(f"✅ PATCH /ab-tests/{test_id}/toggle: Test toggled to inactive")
        
        # Toggle it back on
        toggle_response2 = requests.patch(
            f"{API}/clinic/{self.clinic_id}/ab-tests/{test_id}/toggle",
            headers=self.headers
        )
        assert toggle_response2.status_code == 200
        assert toggle_response2.json().get("is_active") == True
        print(f"✅ Toggle again: Test toggled back to active")
        
        # Cleanup
        requests.delete(
            f"{API}/clinic/{self.clinic_id}/ab-tests/{test_id}",
            headers=self.headers
        )
    
    def test_delete_ab_test(self):
        """DELETE /api/clinic/{clinic_id}/ab-tests/{test_id} - delete test"""
        # First create a test to delete
        create_response = requests.post(
            f"{API}/clinic/{self.clinic_id}/ab-tests",
            headers=self.headers,
            params={
                "message_type": "day7_final",
                "variant_a": "TEST_Delete_A",
                "variant_b": "TEST_Delete_B"
            }
        )
        assert create_response.status_code == 200
        test_id = create_response.json()["test_id"]
        
        # Delete the test
        delete_response = requests.delete(
            f"{API}/clinic/{self.clinic_id}/ab-tests/{test_id}",
            headers=self.headers
        )
        assert delete_response.status_code == 200
        data = delete_response.json()
        assert data.get("success") == True
        assert data.get("deleted") == True
        print(f"✅ DELETE /ab-tests/{test_id}: Test deleted successfully")
        
        # Verify deletion by trying to get the test
        verify_response = requests.get(
            f"{API}/clinic/{self.clinic_id}/ab-tests",
            headers=self.headers
        )
        tests = verify_response.json()["tests"]
        deleted_test = next((t for t in tests if t["id"] == test_id), None)
        assert deleted_test is None
        print(f"✅ Verified test no longer exists")
    
    def test_delete_nonexistent_ab_test(self):
        """DELETE nonexistent test should return 404"""
        response = requests.delete(
            f"{API}/clinic/{self.clinic_id}/ab-tests/nonexistent-test-id",
            headers=self.headers
        )
        assert response.status_code == 404
        print(f"✅ DELETE nonexistent test returns 404 correctly")
    
    def test_toggle_nonexistent_ab_test(self):
        """PATCH toggle nonexistent test should return 404"""
        response = requests.patch(
            f"{API}/clinic/{self.clinic_id}/ab-tests/nonexistent-test-id/toggle",
            headers=self.headers
        )
        assert response.status_code == 404
        print(f"✅ PATCH toggle nonexistent test returns 404 correctly")


class TestHotLeadsEndpoint:
    """Test Hot Leads Dashboard endpoint"""
    
    @pytest.fixture(autouse=True)
    def setup(self):
        """Setup auth for each test"""
        response = requests.post(f"{API}/auth/login", json={
            "email": TEST_EMAIL,
            "password": TEST_PASSWORD
        })
        if response.status_code == 200:
            self.token = response.json()["token"]
            self.clinic_id = response.json()["clinic_id"]
            self.headers = {"Authorization": f"Bearer {self.token}"}
        else:
            pytest.skip("Authentication failed")
    
    def test_get_hot_leads(self):
        """GET /api/clinic/{clinic_id}/follow-ups/hot-leads - get hot leads"""
        response = requests.get(
            f"{API}/clinic/{self.clinic_id}/follow-ups/hot-leads",
            headers=self.headers
        )
        assert response.status_code == 200
        data = response.json()
        
        # Verify response structure
        assert "hot_leads" in data
        assert "total" in data
        assert "grade_a_count" in data
        assert "grade_b_count" in data
        assert "message" in data
        
        assert isinstance(data["hot_leads"], list)
        assert isinstance(data["total"], int)
        assert isinstance(data["grade_a_count"], int)
        assert isinstance(data["grade_b_count"], int)
        
        print(f"✅ GET /follow-ups/hot-leads: Found {data['total']} hot leads")
        print(f"   Grade A: {data['grade_a_count']}, Grade B: {data['grade_b_count']}")
        
        # If there are hot leads, verify their structure
        if data["hot_leads"]:
            lead = data["hot_leads"][0]
            # Hot leads should have score >= 60
            if "lead_score" in lead:
                assert lead["lead_score"] >= 60, f"Hot lead score should be >= 60, got {lead['lead_score']}"
            print(f"   Sample lead: {lead.get('lead_name', 'N/A')} - Score: {lead.get('lead_score', 'N/A')}")
    
    def test_hot_leads_unauthorized(self):
        """GET hot leads without auth should fail"""
        response = requests.get(f"{API}/clinic/{self.clinic_id}/follow-ups/hot-leads")
        assert response.status_code in [401, 403]
        print(f"✅ Unauthorized request returns {response.status_code}")


class TestDailySummaryConfig:
    """Test Daily Summary Configuration endpoints"""
    
    @pytest.fixture(autouse=True)
    def setup(self):
        """Setup auth for each test"""
        response = requests.post(f"{API}/auth/login", json={
            "email": TEST_EMAIL,
            "password": TEST_PASSWORD
        })
        if response.status_code == 200:
            self.token = response.json()["token"]
            self.clinic_id = response.json()["clinic_id"]
            self.headers = {"Authorization": f"Bearer {self.token}"}
        else:
            pytest.skip("Authentication failed")
    
    def test_get_daily_summary_config(self):
        """GET /api/clinic/{clinic_id}/daily-summary-config - get config"""
        response = requests.get(
            f"{API}/clinic/{self.clinic_id}/daily-summary-config",
            headers=self.headers
        )
        assert response.status_code == 200
        data = response.json()
        
        # Verify response structure
        assert "clinic_id" in data
        assert "enabled" in data
        assert "send_time" in data
        
        print(f"✅ GET /daily-summary-config: enabled={data['enabled']}, send_time={data['send_time']}")
    
    def test_save_daily_summary_config(self):
        """POST /api/clinic/{clinic_id}/daily-summary-config - save config"""
        response = requests.post(
            f"{API}/clinic/{self.clinic_id}/daily-summary-config",
            headers=self.headers,
            params={
                "enabled": True,
                "send_time": "20:00",
                "phone_number": "5512345678"
            }
        )
        assert response.status_code == 200
        data = response.json()
        
        assert data.get("success") == True
        assert "config" in data
        assert data["config"]["enabled"] == True
        assert data["config"]["send_time"] == "20:00"
        print(f"✅ POST /daily-summary-config: Config saved successfully")
        
        # Verify by fetching again
        verify_response = requests.get(
            f"{API}/clinic/{self.clinic_id}/daily-summary-config",
            headers=self.headers
        )
        assert verify_response.status_code == 200
        config = verify_response.json()
        assert config["enabled"] == True
        assert config["send_time"] == "20:00"
        print(f"✅ Verified config was persisted correctly")


class TestCleanupTestData:
    """Clean up test data created during tests"""
    
    @pytest.fixture(autouse=True)
    def setup(self):
        """Setup auth for cleanup"""
        response = requests.post(f"{API}/auth/login", json={
            "email": TEST_EMAIL,
            "password": TEST_PASSWORD
        })
        if response.status_code == 200:
            self.token = response.json()["token"]
            self.clinic_id = response.json()["clinic_id"]
            self.headers = {"Authorization": f"Bearer {self.token}"}
        else:
            pytest.skip("Authentication failed")
    
    def test_cleanup_test_ab_tests(self):
        """Delete TEST_ prefixed A/B tests"""
        # Get all tests
        response = requests.get(
            f"{API}/clinic/{self.clinic_id}/ab-tests",
            headers=self.headers
        )
        if response.status_code == 200:
            tests = response.json().get("tests", [])
            deleted = 0
            for test in tests:
                variants = test.get("variants", {})
                if "TEST_" in (variants.get("A", "") + variants.get("B", "")):
                    delete_response = requests.delete(
                        f"{API}/clinic/{self.clinic_id}/ab-tests/{test['id']}",
                        headers=self.headers
                    )
                    if delete_response.status_code == 200:
                        deleted += 1
            print(f"✅ Cleanup: Deleted {deleted} test A/B tests")
        else:
            print(f"⚠️ Could not fetch tests for cleanup")


if __name__ == "__main__":
    pytest.main([__file__, "-v", "--tb=short"])
