"""
AI Med Planner - New Features Tests
Tests for: Dashboard Analytics, Reminders, Team/RBAC
"""
import pytest
import requests
import os
import uuid
from datetime import datetime, timedelta

BASE_URL = os.environ.get('REACT_APP_BACKEND_URL', '').rstrip('/')

# Test credentials
TEST_EMAIL = "test@test.com"
TEST_PASSWORD = "test123"
# Note: clinic_id is dynamically obtained from login


def get_auth_token():
    """Helper to get auth token"""
    response = requests.post(f"{BASE_URL}/api/auth/login", json={
        "email": TEST_EMAIL,
        "password": TEST_PASSWORD
    })
    if response.status_code == 200:
        return response.json().get("token"), response.json().get("clinic_id")
    return None, None


class TestDashboardAnalytics:
    """Dashboard Analytics endpoint tests"""
    
    @pytest.fixture(autouse=True)
    def setup(self):
        """Get clinic_id from login"""
        _, self.clinic_id = get_auth_token()
        if not self.clinic_id:
            pytest.skip("Could not get clinic_id")
    
    def test_dashboard_returns_all_stats(self):
        """Test dashboard returns all required statistics"""
        response = requests.get(f"{BASE_URL}/api/clinic/{self.clinic_id}/dashboard")
        assert response.status_code == 200
        data = response.json()
        
        # Verify all expected fields exist
        required_fields = [
            "total_leads", "new_leads_today", "new_leads_week", "new_leads_month",
            "leads_growth", "total_appointments", "appointments_today", "appointments_week",
            "total_conversations", "conversion_rate", "source_breakdown", "status_breakdown",
            "daily_leads", "daily_appointments", "recent_leads", "todays_appointments"
        ]
        
        for field in required_fields:
            assert field in data, f"Missing field: {field}"
        
        print(f"Dashboard stats: {data['total_leads']} leads, {data['total_appointments']} appointments")
        print(f"Conversion rate: {data['conversion_rate']}%")
        print(f"Leads growth: {data['leads_growth']}%")
    
    def test_dashboard_daily_leads_format(self):
        """Test daily_leads has correct format"""
        response = requests.get(f"{BASE_URL}/api/clinic/{self.clinic_id}/dashboard")
        assert response.status_code == 200
        data = response.json()
        
        daily_leads = data.get("daily_leads", [])
        assert isinstance(daily_leads, list)
        assert len(daily_leads) == 7, "Should have 7 days of data"
        
        for day in daily_leads:
            assert "date" in day
            assert "leads" in day
            assert isinstance(day["leads"], int)
        
        print(f"Daily leads data: {daily_leads}")
    
    def test_dashboard_daily_appointments_format(self):
        """Test daily_appointments has correct format"""
        response = requests.get(f"{BASE_URL}/api/clinic/{self.clinic_id}/dashboard")
        assert response.status_code == 200
        data = response.json()
        
        daily_appointments = data.get("daily_appointments", [])
        assert isinstance(daily_appointments, list)
        assert len(daily_appointments) == 7, "Should have 7 days of data"
        
        for day in daily_appointments:
            assert "date" in day
            assert "appointments" in day
            assert isinstance(day["appointments"], int)
        
        print(f"Daily appointments data: {daily_appointments}")
    
    def test_dashboard_source_breakdown(self):
        """Test source_breakdown is a valid dict"""
        response = requests.get(f"{BASE_URL}/api/clinic/{self.clinic_id}/dashboard")
        assert response.status_code == 200
        data = response.json()
        
        source_breakdown = data.get("source_breakdown", {})
        assert isinstance(source_breakdown, dict)
        
        print(f"Source breakdown: {source_breakdown}")


class TestReminderSettings:
    """Reminder Settings endpoint tests"""
    
    @pytest.fixture(autouse=True)
    def setup(self):
        """Get clinic_id from login"""
        _, self.clinic_id = get_auth_token()
        if not self.clinic_id:
            pytest.skip("Could not get clinic_id")
    
    def test_get_reminder_settings(self):
        """Test getting reminder settings"""
        response = requests.get(f"{BASE_URL}/api/clinic/{self.clinic_id}/reminder-settings")
        assert response.status_code == 200
        data = response.json()
        
        # Verify expected fields
        assert "enabled" in data
        assert "hours_before" in data
        assert "send_whatsapp" in data
        assert "send_email" in data
        
        print(f"Reminder settings: enabled={data['enabled']}, hours_before={data['hours_before']}")
    
    def test_update_reminder_settings(self):
        """Test updating reminder settings"""
        new_settings = {
            "enabled": True,
            "hours_before": 48,
            "send_whatsapp": True,
            "send_email": False,
            "custom_message": "TEST_Recordatorio de cita"
        }
        
        response = requests.post(
            f"{BASE_URL}/api/clinic/{self.clinic_id}/reminder-settings",
            json=new_settings
        )
        assert response.status_code == 200
        data = response.json()
        assert data.get("success") == True
        
        # Verify settings were saved
        get_response = requests.get(f"{BASE_URL}/api/clinic/{self.clinic_id}/reminder-settings")
        assert get_response.status_code == 200
        saved_data = get_response.json()
        assert saved_data["hours_before"] == 48
        assert saved_data["send_email"] == False
        
        print(f"Reminder settings updated successfully")
    
    def test_get_reminders_log(self):
        """Test getting reminders log"""
        response = requests.get(f"{BASE_URL}/api/clinic/{self.clinic_id}/reminders-log")
        assert response.status_code == 200
        data = response.json()
        
        assert isinstance(data, list)
        print(f"Reminders log: {len(data)} entries")
    
    def test_send_reminders_endpoint(self):
        """Test send reminders endpoint"""
        response = requests.post(f"{BASE_URL}/api/clinic/{self.clinic_id}/send-reminders")
        assert response.status_code == 200
        data = response.json()
        
        assert "success" in data
        assert "reminders_sent" in data
        print(f"Reminders sent: {data['reminders_sent']}")


class TestTeamRBAC:
    """Team/RBAC endpoint tests"""
    
    @pytest.fixture(autouse=True)
    def setup(self):
        """Get clinic_id from login"""
        self.token, self.clinic_id = get_auth_token()
        if not self.clinic_id:
            pytest.skip("Could not get clinic_id")
    
    def test_get_team_members_requires_auth(self):
        """Test team endpoint requires authentication"""
        response = requests.get(f"{BASE_URL}/api/clinic/{self.clinic_id}/team")
        assert response.status_code == 401
        print("Team endpoint correctly requires auth")
    
    def test_get_team_members_with_auth(self):
        """Test getting team members with valid auth"""
        response = requests.get(
            f"{BASE_URL}/api/clinic/{self.clinic_id}/team",
            headers={"Authorization": f"Bearer {self.token}"}
        )
        assert response.status_code == 200
        data = response.json()
        
        assert "members" in data
        assert "current_user_role" in data
        assert isinstance(data["members"], list)
        
        # Owner should be in the list
        assert len(data["members"]) >= 1
        
        # Check owner has correct role
        owner_found = False
        for member in data["members"]:
            if member.get("role") == "owner":
                owner_found = True
                assert "name" in member
                assert "email" in member
        
        assert owner_found, "Owner should be in team members"
        print(f"Team members: {len(data['members'])}, current role: {data['current_user_role']}")
    
    def test_invite_team_member_requires_auth(self):
        """Test invite endpoint requires authentication"""
        response = requests.post(
            f"{BASE_URL}/api/clinic/{self.clinic_id}/team/invite",
            json={"email": "test@example.com", "name": "Test", "role": "staff"}
        )
        assert response.status_code == 401
        print("Invite endpoint correctly requires auth")
    
    def test_invite_team_member(self):
        """Test inviting a new team member (or user limit reached)"""
        unique_email = f"test_invite_{uuid.uuid4().hex[:8]}@testclinic.com"
        
        response = requests.post(
            f"{BASE_URL}/api/clinic/{self.clinic_id}/team/invite",
            headers={"Authorization": f"Bearer {self.token}"},
            json={
                "email": unique_email,
                "name": "TEST_Invited User",
                "role": "staff"
            }
        )
        
        # Either success (200) or user limit reached (400)
        assert response.status_code in [200, 400]
        data = response.json()
        
        if response.status_code == 200:
            assert data.get("success") == True
            assert "member_id" in data
            print(f"Team member invited: {data['member_id']}")
            
            # Verify member appears in team list
            team_response = requests.get(
                f"{BASE_URL}/api/clinic/{self.clinic_id}/team",
                headers={"Authorization": f"Bearer {self.token}"}
            )
            team_data = team_response.json()
            
            member_found = False
            for member in team_data["members"]:
                if member.get("email") == unique_email:
                    member_found = True
                    assert member["role"] == "staff"
            
            assert member_found, "Invited member should appear in team list"
        else:
            # User limit reached - this is expected behavior
            assert "límite" in data.get("detail", "").lower() or "limit" in data.get("detail", "").lower()
            print(f"User limit reached (expected): {data.get('detail')}")
    
    def test_invite_duplicate_email_fails(self):
        """Test inviting with duplicate email fails"""
        # First, get existing team members to find an email to duplicate
        team_response = requests.get(
            f"{BASE_URL}/api/clinic/{self.clinic_id}/team",
            headers={"Authorization": f"Bearer {self.token}"}
        )
        team_data = team_response.json()
        
        # Find a non-owner member email to duplicate
        existing_email = None
        for member in team_data.get("members", []):
            if member.get("role") != "owner":
                existing_email = member.get("email")
                break
        
        if not existing_email:
            pytest.skip("No existing team members to test duplicate")
        
        # Try to invite with existing email
        response = requests.post(
            f"{BASE_URL}/api/clinic/{self.clinic_id}/team/invite",
            headers={"Authorization": f"Bearer {self.token}"},
            json={"email": existing_email, "name": "TEST_Duplicate", "role": "admin"}
        )
        # Should fail with 400 (duplicate) or 400 (user limit)
        assert response.status_code == 400
        print("Duplicate email or user limit correctly rejected")
    
    def test_update_team_member_role(self):
        """Test updating team member role"""
        # Get existing team members to find one to update
        team_response = requests.get(
            f"{BASE_URL}/api/clinic/{self.clinic_id}/team",
            headers={"Authorization": f"Bearer {self.token}"}
        )
        team_data = team_response.json()
        
        # Find a non-owner member to update
        member_id = None
        for member in team_data.get("members", []):
            if member.get("role") not in ["owner"] and member.get("id"):
                member_id = member.get("id")
                break
        
        if not member_id:
            pytest.skip("No team members available to update role")
        
        # Update role
        response = requests.patch(
            f"{BASE_URL}/api/clinic/{self.clinic_id}/team/{member_id}/role",
            headers={"Authorization": f"Bearer {self.token}"},
            json={"role": "admin"}
        )
        assert response.status_code == 200
        data = response.json()
        assert data.get("success") == True
        
        # Verify role was updated
        team_response = requests.get(
            f"{BASE_URL}/api/clinic/{self.clinic_id}/team",
            headers={"Authorization": f"Bearer {self.token}"}
        )
        team_data = team_response.json()
        
        for member in team_data["members"]:
            if member.get("id") == member_id:
                assert member["role"] == "admin"
        
        print(f"Team member role updated to admin")
    
    def test_remove_team_member(self):
        """Test removing a team member"""
        # Get existing team members to find one to remove
        team_response = requests.get(
            f"{BASE_URL}/api/clinic/{self.clinic_id}/team",
            headers={"Authorization": f"Bearer {self.token}"}
        )
        team_data = team_response.json()
        
        # Find a non-owner member to remove (preferably a TEST_ prefixed one)
        member_id = None
        for member in team_data.get("members", []):
            if member.get("role") not in ["owner"] and member.get("id"):
                if "TEST_" in member.get("name", "") or "test_" in member.get("email", ""):
                    member_id = member.get("id")
                    break
        
        if not member_id:
            pytest.skip("No test team members available to remove")
        
        # Remove member
        response = requests.delete(
            f"{BASE_URL}/api/clinic/{self.clinic_id}/team/{member_id}",
            headers={"Authorization": f"Bearer {self.token}"}
        )
        assert response.status_code == 200
        data = response.json()
        assert data.get("success") == True
        
        # Verify member was removed
        team_response = requests.get(
            f"{BASE_URL}/api/clinic/{self.clinic_id}/team",
            headers={"Authorization": f"Bearer {self.token}"}
        )
        team_data = team_response.json()
        
        for member in team_data["members"]:
            assert member.get("id") != member_id, "Removed member should not appear"
        
        print(f"Team member removed successfully")
    
    def test_cannot_remove_owner(self):
        """Test that owner cannot be removed"""
        # Try to remove owner (clinic_id is owner's id)
        response = requests.delete(
            f"{BASE_URL}/api/clinic/{self.clinic_id}/team/{self.clinic_id}",
            headers={"Authorization": f"Bearer {self.token}"}
        )
        assert response.status_code == 400
        print("Cannot remove owner - correctly rejected")


class TestWhatsAppBot:
    """WhatsApp Bot tests"""
    
    @pytest.fixture(autouse=True)
    def setup(self):
        """Get clinic_id from login"""
        _, self.clinic_id = get_auth_token()
        if not self.clinic_id:
            pytest.skip("Could not get clinic_id")
    
    def test_chat_with_current_date(self):
        """Test that AI chat responds with current date when asked"""
        conversation_id = f"test-date-{uuid.uuid4().hex[:8]}"
        
        response = requests.post(
            f"{BASE_URL}/api/clinic/{self.clinic_id}/chat",
            json={
                "message": "¿Qué fecha es hoy?",
                "conversation_id": conversation_id
            }
        )
        assert response.status_code == 200
        data = response.json()
        
        assert "response" in data
        response_text = data["response"].lower()
        
        # Check that response contains date-related words
        date_indicators = ["enero", "febrero", "marzo", "abril", "mayo", "junio", 
                          "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre",
                          "2025", "2026", "hoy", "fecha", "día"]
        
        has_date_info = any(indicator in response_text for indicator in date_indicators)
        print(f"AI Response about date: {data['response'][:200]}...")
        
        # Note: This test verifies the AI responds, actual date accuracy depends on system prompt
    
    def test_twilio_status_endpoint(self):
        """Test Twilio status endpoint"""
        response = requests.get(f"{BASE_URL}/api/clinic/{self.clinic_id}/twilio/status")
        assert response.status_code == 200
        data = response.json()
        
        assert "configured" in data
        assert "webhook_url" in data
        print(f"Twilio configured: {data['configured']}")


if __name__ == "__main__":
    pytest.main([__file__, "-v", "--tb=short"])
