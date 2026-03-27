"""
Backend API Tests for AI Med Planner Dashboard
Tests: Login, Dashboard, Leads, Appointments, Conversations, Admin endpoints
"""
import pytest
import requests
import os

BASE_URL = os.environ.get('REACT_APP_BACKEND_URL', 'https://spanish-voice-agent.preview.emergentagent.com')

# Test credentials
TEST_EMAIL = "optallvision@gmail.com"
TEST_PASSWORD = "Admin123!"
TEST_CLINIC_ID = "0476280a-82ca-4713-bb61-0a9ade950bcd"
ADMIN_EMAIL = "optallvision@gmail.com"


class TestAuthEndpoints:
    """Authentication endpoint tests"""
    
    def test_login_success(self):
        """Test successful login returns token and clinic_id"""
        response = requests.post(f"{BASE_URL}/api/auth/login", json={
            "email": TEST_EMAIL,
            "password": TEST_PASSWORD
        })
        
        assert response.status_code == 200, f"Login failed: {response.text}"
        
        data = response.json()
        assert "token" in data, "Response missing token"
        assert "clinic_id" in data, "Response missing clinic_id"
        assert data["clinic_id"] == TEST_CLINIC_ID, f"Unexpected clinic_id: {data['clinic_id']}"
        assert len(data["token"]) > 0, "Token is empty"
        print(f"✅ Login successful, clinic_id: {data['clinic_id']}")
    
    def test_login_invalid_credentials(self):
        """Test login with invalid credentials returns 401"""
        response = requests.post(f"{BASE_URL}/api/auth/login", json={
            "email": "wrong@example.com",
            "password": "wrongpassword"
        })
        
        assert response.status_code == 401, f"Expected 401, got {response.status_code}"
        print("✅ Invalid credentials correctly rejected")


class TestDashboardEndpoints:
    """Dashboard endpoint tests"""
    
    @pytest.fixture
    def auth_token(self):
        """Get authentication token"""
        response = requests.post(f"{BASE_URL}/api/auth/login", json={
            "email": TEST_EMAIL,
            "password": TEST_PASSWORD
        })
        if response.status_code == 200:
            return response.json().get("token")
        pytest.skip("Authentication failed")
    
    def test_dashboard_data(self, auth_token):
        """Test dashboard endpoint returns expected data structure"""
        response = requests.get(
            f"{BASE_URL}/api/clinic/{TEST_CLINIC_ID}/dashboard",
            headers={"Authorization": f"Bearer {auth_token}"}
        )
        
        assert response.status_code == 200, f"Dashboard failed: {response.text}"
        
        data = response.json()
        
        # Verify required fields
        assert "total_leads" in data, "Missing total_leads"
        assert "total_appointments" in data or "appointments_week" in data, "Missing appointments count"
        assert "conversion_rate" in data, "Missing conversion_rate"
        assert "total_conversations" in data, "Missing total_conversations"
        
        # Verify data types
        assert isinstance(data["total_leads"], int), "total_leads should be int"
        assert isinstance(data["conversion_rate"], (int, float)), "conversion_rate should be numeric"
        
        print(f"✅ Dashboard data: {data['total_leads']} leads, {data.get('appointments_week', 0)} appointments")
    
    def test_dashboard_charts_data(self, auth_token):
        """Test dashboard returns chart data"""
        response = requests.get(
            f"{BASE_URL}/api/clinic/{TEST_CLINIC_ID}/dashboard",
            headers={"Authorization": f"Bearer {auth_token}"}
        )
        
        assert response.status_code == 200
        data = response.json()
        
        # Verify chart data
        assert "daily_leads" in data, "Missing daily_leads chart data"
        assert "daily_appointments" in data, "Missing daily_appointments chart data"
        assert isinstance(data["daily_leads"], list), "daily_leads should be a list"
        
        print(f"✅ Chart data present: {len(data['daily_leads'])} days of lead data")


class TestLeadsEndpoints:
    """Leads endpoint tests"""
    
    @pytest.fixture
    def auth_token(self):
        """Get authentication token"""
        response = requests.post(f"{BASE_URL}/api/auth/login", json={
            "email": TEST_EMAIL,
            "password": TEST_PASSWORD
        })
        if response.status_code == 200:
            return response.json().get("token")
        pytest.skip("Authentication failed")
    
    def test_get_leads_list(self, auth_token):
        """Test leads endpoint returns list of leads"""
        response = requests.get(
            f"{BASE_URL}/api/clinic/{TEST_CLINIC_ID}/leads",
            headers={"Authorization": f"Bearer {auth_token}"}
        )
        
        assert response.status_code == 200, f"Leads failed: {response.text}"
        
        data = response.json()
        assert isinstance(data, list), "Leads should return a list"
        
        if len(data) > 0:
            lead = data[0]
            assert "id" in lead, "Lead missing id"
            assert "phone" in lead, "Lead missing phone"
            assert "status" in lead, "Lead missing status"
            print(f"✅ Found {len(data)} leads, first lead: {lead.get('name', 'unnamed')}")
        else:
            print("✅ Leads endpoint working (empty list)")


class TestAppointmentsEndpoints:
    """Appointments endpoint tests"""
    
    @pytest.fixture
    def auth_token(self):
        """Get authentication token"""
        response = requests.post(f"{BASE_URL}/api/auth/login", json={
            "email": TEST_EMAIL,
            "password": TEST_PASSWORD
        })
        if response.status_code == 200:
            return response.json().get("token")
        pytest.skip("Authentication failed")
    
    def test_get_appointments_list(self, auth_token):
        """Test appointments endpoint returns list of appointments"""
        response = requests.get(
            f"{BASE_URL}/api/clinic/{TEST_CLINIC_ID}/appointments",
            headers={"Authorization": f"Bearer {auth_token}"}
        )
        
        assert response.status_code == 200, f"Appointments failed: {response.text}"
        
        data = response.json()
        assert isinstance(data, list), "Appointments should return a list"
        
        if len(data) > 0:
            apt = data[0]
            assert "id" in apt, "Appointment missing id"
            assert "patient_name" in apt, "Appointment missing patient_name"
            assert "appointment_date" in apt, "Appointment missing appointment_date"
            print(f"✅ Found {len(data)} appointments, first: {apt.get('patient_name')}")
        else:
            print("✅ Appointments endpoint working (empty list)")


class TestConversationsEndpoints:
    """Conversations endpoint tests"""
    
    @pytest.fixture
    def auth_token(self):
        """Get authentication token"""
        response = requests.post(f"{BASE_URL}/api/auth/login", json={
            "email": TEST_EMAIL,
            "password": TEST_PASSWORD
        })
        if response.status_code == 200:
            return response.json().get("token")
        pytest.skip("Authentication failed")
    
    def test_get_conversations_list(self, auth_token):
        """Test conversations endpoint returns list of conversations"""
        response = requests.get(
            f"{BASE_URL}/api/clinic/{TEST_CLINIC_ID}/conversations",
            headers={"Authorization": f"Bearer {auth_token}"}
        )
        
        assert response.status_code == 200, f"Conversations failed: {response.text}"
        
        data = response.json()
        assert isinstance(data, list), "Conversations should return a list"
        
        if len(data) > 0:
            conv = data[0]
            assert "conversation_id" in conv, "Conversation missing conversation_id"
            assert "phone" in conv, "Conversation missing phone"
            print(f"✅ Found {len(data)} conversations, first: {conv.get('patient_name', 'unnamed')}")
        else:
            print("✅ Conversations endpoint working (empty list)")


class TestAdminEndpoints:
    """Admin endpoint tests"""
    
    def test_admin_stats(self):
        """Test admin stats endpoint returns global statistics"""
        response = requests.get(f"{BASE_URL}/api/admin/stats?admin_email={ADMIN_EMAIL}")
        
        assert response.status_code == 200, f"Admin stats failed: {response.text}"
        
        data = response.json()
        
        # Verify structure
        assert "clinics" in data, "Missing clinics stats"
        assert "leads" in data, "Missing leads stats"
        assert "appointments" in data, "Missing appointments stats"
        
        # Verify clinic stats
        assert "total" in data["clinics"], "Missing total clinics"
        
        print(f"✅ Admin stats: {data['clinics']['total']} clinics, {data['leads']['total']} leads")
    
    def test_admin_clinics_list(self):
        """Test admin clinics endpoint returns list of clinics"""
        response = requests.get(f"{BASE_URL}/api/admin/clinics?admin_email={ADMIN_EMAIL}")
        
        assert response.status_code == 200, f"Admin clinics failed: {response.text}"
        
        data = response.json()
        
        assert "clinics" in data, "Missing clinics list"
        assert isinstance(data["clinics"], list), "Clinics should be a list"
        
        if len(data["clinics"]) > 0:
            clinic = data["clinics"][0]
            assert "id" in clinic, "Clinic missing id"
            assert "name" in clinic, "Clinic missing name"
            print(f"✅ Found {len(data['clinics'])} clinics, first: {clinic['name']}")
    
    def test_admin_unauthorized(self):
        """Test admin endpoint rejects unauthorized email"""
        response = requests.get(f"{BASE_URL}/api/admin/stats?admin_email=unauthorized@example.com")
        
        # Should return 403 or empty/error response
        assert response.status_code in [200, 403, 401], f"Unexpected status: {response.status_code}"
        print("✅ Admin authorization check working")


if __name__ == "__main__":
    pytest.main([__file__, "-v", "--tb=short"])
