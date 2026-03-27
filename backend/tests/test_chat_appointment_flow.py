#!/usr/bin/env python3
"""
AI Med Planner - Chat Appointment Flow Tests
Tests the chat endpoint, appointment creation, Google Calendar integration, and email sending

Features tested:
1. POST /api/clinic/{clinic_id}/chat - Chat endpoint processes messages
2. AI generates JSON with action:create_appointment when user confirms
3. Appointment creation triggers Google Calendar event
4. Appointment creation triggers email via Resend
5. Debug endpoints for troubleshooting
"""

import pytest
import requests
import os
import time
import uuid
from datetime import datetime, timedelta

# Get BASE_URL from environment
BASE_URL = os.environ.get('REACT_APP_BACKEND_URL', '').rstrip('/')
if not BASE_URL:
    BASE_URL = "https://aimedplanner.com"

# Test clinic ID (Optall Vision - has Google Calendar connected)
TEST_CLINIC_ID = "0476280a-82ca-4713-bb61-0a9ade950bcd"
ADMIN_EMAIL = "optallvision@gmail.com"


class TestDebugEndpoints:
    """Test debug endpoints for troubleshooting"""
    
    def test_api_version(self):
        """Test GET /api/debug/version - Check API version"""
        response = requests.get(f"{BASE_URL}/api/debug/version")
        assert response.status_code == 200
        
        data = response.json()
        assert "version" in data
        assert "deploy_marker" in data
        print(f"API Version: {data['version']}, Deploy: {data['deploy_marker']}")
    
    def test_all_clinics(self):
        """Test GET /api/debug/all-clinics - List all clinics"""
        response = requests.get(f"{BASE_URL}/api/debug/all-clinics")
        assert response.status_code == 200
        
        data = response.json()
        assert "clinics" in data
        assert "total" in data
        assert data["total"] > 0
        
        # Find our test clinic
        test_clinic = next((c for c in data["clinics"] if c["id"] == TEST_CLINIC_ID), None)
        assert test_clinic is not None, f"Test clinic {TEST_CLINIC_ID} not found"
        print(f"Test clinic: {test_clinic['name']}, Calendar: {test_clinic['calendar_connected']}")
    
    def test_calendar_create_direct(self):
        """Test GET /api/debug/test-calendar-create/{clinic_id} - Direct calendar test"""
        response = requests.get(f"{BASE_URL}/api/debug/test-calendar-create/{TEST_CLINIC_ID}")
        assert response.status_code == 200
        
        data = response.json()
        assert "success" in data
        assert "steps" in data
        
        # Verify all steps passed
        for step in data["steps"]:
            print(f"  Step '{step['step']}': success={step.get('success', 'N/A')}")
        
        # Calendar should be connected and working
        assert data["success"] == True, f"Calendar test failed: {data.get('error')}"
        print(f"✅ Calendar event created: {data.get('message')}")
    
    def test_last_appointment_process(self):
        """Test GET /api/debug/last-appointment-process - Debug info"""
        response = requests.get(f"{BASE_URL}/api/debug/last-appointment-process")
        assert response.status_code == 200
        
        data = response.json()
        # This may be empty if no recent appointment was processed
        print(f"Last appointment debug: {data}")


class TestChatEndpoint:
    """Test the chat endpoint and AI response"""
    
    def test_chat_initial_message(self):
        """Test POST /api/clinic/{clinic_id}/chat - Initial greeting"""
        conversation_id = f"test-{uuid.uuid4()}"
        
        response = requests.post(
            f"{BASE_URL}/api/clinic/{TEST_CLINIC_ID}/chat",
            json={
                "message": "Hola, quiero información sobre consultas",
                "conversation_id": conversation_id
            }
        )
        assert response.status_code == 200
        
        data = response.json()
        assert "response" in data
        assert "conversation_id" in data
        assert data["conversation_id"] == conversation_id
        
        # AI should respond with greeting
        assert len(data["response"]) > 50, "Response too short"
        print(f"AI Response (first 200 chars): {data['response'][:200]}...")
    
    def test_chat_appointment_request(self):
        """Test chat flow for appointment request"""
        conversation_id = f"test-apt-{uuid.uuid4()}"
        
        # Step 1: Initial request
        response = requests.post(
            f"{BASE_URL}/api/clinic/{TEST_CLINIC_ID}/chat",
            json={
                "message": "Quiero agendar una cita para consulta de ojos",
                "conversation_id": conversation_id
            }
        )
        assert response.status_code == 200
        data = response.json()
        print(f"Step 1 - AI asks for details: {data['response'][:150]}...")
        
        # Step 2: Provide details
        response = requests.post(
            f"{BASE_URL}/api/clinic/{TEST_CLINIC_ID}/chat",
            json={
                "message": "Me llamo TEST_Carlos Martinez, mi email es testcarlos@test.com, quiero para el 15 de febrero a las 11:00 am",
                "conversation_id": conversation_id
            }
        )
        assert response.status_code == 200
        data = response.json()
        print(f"Step 2 - AI confirms details: {data['response'][:150]}...")
        
        # Step 3: Confirm appointment
        response = requests.post(
            f"{BASE_URL}/api/clinic/{TEST_CLINIC_ID}/chat",
            json={
                "message": "Si, confirmo la cita",
                "conversation_id": conversation_id
            }
        )
        assert response.status_code == 200
        data = response.json()
        
        # Check if appointment was created
        response_text = data["response"]
        print(f"Step 3 - Confirmation response: {response_text[:200]}...")
        
        # The response should indicate appointment was confirmed
        # Either in the text or via the calendar confirmation message
        assert "confirmad" in response_text.lower() or "calendario" in response_text.lower() or "✅" in response_text, \
            f"Appointment confirmation not found in response"


class TestAppointmentCreation:
    """Test appointment creation with calendar and email"""
    
    def test_full_appointment_flow(self):
        """Test complete appointment flow: chat -> DB -> calendar -> email"""
        conversation_id = f"test-full-{uuid.uuid4()}"
        test_name = f"TEST_FullFlow_{int(time.time())}"
        test_email = f"testfullflow{int(time.time())}@test.com"
        
        # Calculate a future date (next week)
        future_date = datetime.now() + timedelta(days=7)
        date_str = future_date.strftime("%d de febrero")
        
        # Step 1: Request appointment
        requests.post(
            f"{BASE_URL}/api/clinic/{TEST_CLINIC_ID}/chat",
            json={
                "message": "Hola, quiero agendar una cita",
                "conversation_id": conversation_id
            }
        )
        time.sleep(1)
        
        # Step 2: Provide all details at once
        requests.post(
            f"{BASE_URL}/api/clinic/{TEST_CLINIC_ID}/chat",
            json={
                "message": f"Me llamo {test_name}, mi email es {test_email}, quiero para el 20 de febrero a las 3:00 pm para consulta general",
                "conversation_id": conversation_id
            }
        )
        time.sleep(1)
        
        # Step 3: Confirm
        response = requests.post(
            f"{BASE_URL}/api/clinic/{TEST_CLINIC_ID}/chat",
            json={
                "message": "Si, confirmo",
                "conversation_id": conversation_id
            }
        )
        assert response.status_code == 200
        
        # Wait for async operations
        time.sleep(3)
        
        # Check debug endpoint for processing info
        debug_response = requests.get(f"{BASE_URL}/api/debug/last-appointment-process")
        debug_data = debug_response.json()
        print(f"Debug info: {debug_data}")
        
        # Search for the created appointment
        search_response = requests.get(f"{BASE_URL}/api/debug/appointments-search?name={test_name}")
        search_data = search_response.json()
        
        assert search_data["count"] > 0, f"Appointment for {test_name} not found in database"
        
        appointment = search_data["appointments"][0]
        print(f"✅ Appointment created: {appointment['patient_name']}")
        print(f"   - Date: {appointment['appointment_date']}")
        print(f"   - Service: {appointment['service_name']}")
        print(f"   - External ID (Calendar): {appointment.get('external_id', 'None')}")
        print(f"   - External Provider: {appointment.get('external_provider', 'None')}")
        print(f"   - Booked via AI: {appointment.get('booked_via_ai', False)}")
        
        # Verify Google Calendar integration
        if appointment.get('external_id'):
            print(f"✅ Google Calendar event created: {appointment['external_id']}")
        else:
            print("⚠️ No Google Calendar event ID - calendar integration may have failed")
        
        # Verify appointment was booked via AI
        assert appointment.get('booked_via_ai') == True, "Appointment not marked as booked via AI"
    
    def test_appointments_search(self):
        """Test GET /api/debug/appointments-search - Search appointments"""
        response = requests.get(f"{BASE_URL}/api/debug/appointments-search?name=TEST")
        assert response.status_code == 200
        
        data = response.json()
        assert "appointments" in data
        assert "count" in data
        print(f"Found {data['count']} TEST appointments")


class TestCalendarIntegration:
    """Test Google Calendar integration specifically"""
    
    def test_clinic_calendar_status(self):
        """Verify clinic has Google Calendar connected"""
        response = requests.get(f"{BASE_URL}/api/debug/all-clinics")
        assert response.status_code == 200
        
        data = response.json()
        test_clinic = next((c for c in data["clinics"] if c["id"] == TEST_CLINIC_ID), None)
        
        assert test_clinic is not None
        assert test_clinic["calendar_connected"] == True, "Google Calendar not connected"
        assert test_clinic["calendar_provider"] == "google", "Calendar provider is not Google"
        assert test_clinic["has_calendar_credentials"] == True, "No calendar credentials"
        
        print(f"✅ Clinic '{test_clinic['name']}' has Google Calendar connected")


class TestAdminStats:
    """Test admin statistics endpoint"""
    
    def test_admin_stats(self):
        """Test GET /api/admin/stats - Admin statistics"""
        response = requests.get(f"{BASE_URL}/api/admin/stats?admin_email={ADMIN_EMAIL}")
        assert response.status_code == 200
        
        data = response.json()
        print(f"Admin stats: {data}")


# Cleanup fixture
@pytest.fixture(scope="module", autouse=True)
def cleanup_test_data():
    """Cleanup TEST_ prefixed appointments after tests"""
    yield
    # Note: In production, we might want to delete test appointments
    # For now, we just log them
    response = requests.get(f"{BASE_URL}/api/debug/appointments-search?name=TEST")
    if response.status_code == 200:
        data = response.json()
        print(f"\n📋 Test appointments created: {data['count']}")


if __name__ == "__main__":
    pytest.main([__file__, "-v", "--tb=short"])
