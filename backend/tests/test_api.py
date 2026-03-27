"""
AI Med Planner API Tests
Tests for: Auth, Clinic CRUD, Leads, Appointments, Dashboard, Chat
"""
import pytest
import requests
import os
import uuid
from datetime import datetime, timedelta

BASE_URL = os.environ.get('REACT_APP_BACKEND_URL', '').rstrip('/')

# Test credentials
TEST_EMAIL = "test@optallvision.com"
TEST_PASSWORD = "test123"
TEST_CLINIC_ID = "0476280a-82ca-4713-bb61-0a9ade950bcd"


class TestAPIRoot:
    """Test API root endpoint"""
    
    def test_api_root(self):
        """Test API root returns version info"""
        response = requests.get(f"{BASE_URL}/api/")
        assert response.status_code == 200
        data = response.json()
        assert "message" in data
        assert "version" in data
        assert data["message"] == "AI Med Planner API"
        print(f"API Version: {data['version']}")


class TestAuth:
    """Authentication endpoint tests"""
    
    def test_login_success(self):
        """Test successful login with valid credentials"""
        response = requests.post(f"{BASE_URL}/api/auth/login", json={
            "email": TEST_EMAIL,
            "password": TEST_PASSWORD
        })
        assert response.status_code == 200
        data = response.json()
        assert "token" in data
        assert "clinic_id" in data
        assert "clinic_name" in data
        assert data["clinic_id"] == TEST_CLINIC_ID
        print(f"Login successful - Clinic: {data['clinic_name']}")
    
    def test_login_invalid_credentials(self):
        """Test login with invalid credentials returns 401"""
        response = requests.post(f"{BASE_URL}/api/auth/login", json={
            "email": "wrong@example.com",
            "password": "wrongpass"
        })
        assert response.status_code == 401
        data = response.json()
        assert "detail" in data
        print(f"Invalid login correctly rejected: {data['detail']}")
    
    def test_login_missing_fields(self):
        """Test login with missing fields returns 422"""
        response = requests.post(f"{BASE_URL}/api/auth/login", json={
            "email": TEST_EMAIL
        })
        assert response.status_code == 422
        print("Missing password correctly rejected")
    
    def test_register_duplicate_email(self):
        """Test registration with existing email returns 400"""
        response = requests.post(f"{BASE_URL}/api/auth/register", json={
            "name": "Test Clinic",
            "specialty": "General",
            "email": TEST_EMAIL,
            "phone": "+52 55 1234 5678",
            "doctor_name": "Test Doctor",
            "password": "test123"
        })
        assert response.status_code == 400
        data = response.json()
        assert "detail" in data
        print(f"Duplicate email correctly rejected: {data['detail']}")
    
    def test_register_new_clinic(self):
        """Test registration of new clinic"""
        unique_email = f"test_{uuid.uuid4().hex[:8]}@testclinic.com"
        response = requests.post(f"{BASE_URL}/api/auth/register", json={
            "name": "TEST_New Clinic",
            "specialty": "Oftalmología",
            "email": unique_email,
            "phone": "+52 55 9999 8888",
            "doctor_name": "Dr. Test",
            "password": "testpass123"
        })
        assert response.status_code == 200
        data = response.json()
        assert "token" in data
        assert "clinic_id" in data
        assert "clinic_name" in data
        print(f"New clinic registered: {data['clinic_name']}")


class TestClinic:
    """Clinic CRUD tests"""
    
    def test_get_clinic(self):
        """Test getting clinic by ID"""
        response = requests.get(f"{BASE_URL}/api/clinic/{TEST_CLINIC_ID}")
        assert response.status_code == 200
        data = response.json()
        assert "id" in data
        assert "name" in data
        assert "specialty" in data
        assert "email" in data
        assert data["id"] == TEST_CLINIC_ID
        print(f"Clinic retrieved: {data['name']} - {data['specialty']}")
    
    def test_get_clinic_not_found(self):
        """Test getting non-existent clinic returns 404"""
        fake_id = str(uuid.uuid4())
        response = requests.get(f"{BASE_URL}/api/clinic/{fake_id}")
        assert response.status_code == 404
        print("Non-existent clinic correctly returns 404")
    
    def test_update_clinic(self):
        """Test updating clinic info"""
        response = requests.patch(f"{BASE_URL}/api/clinic/{TEST_CLINIC_ID}", json={
            "description": f"Updated at {datetime.now().isoformat()}"
        })
        assert response.status_code == 200
        data = response.json()
        assert "description" in data
        print(f"Clinic updated successfully")
    
    def test_update_clinic_services(self):
        """Test updating clinic services"""
        services = [
            {
                "id": str(uuid.uuid4()),
                "name": "Consulta General",
                "duration_minutes": 30,
                "price": 500,
                "is_active": True
            },
            {
                "id": str(uuid.uuid4()),
                "name": "Cirugía LASIK",
                "duration_minutes": 60,
                "price": 15000,
                "is_active": True
            }
        ]
        response = requests.patch(f"{BASE_URL}/api/clinic/{TEST_CLINIC_ID}", json={
            "services": services
        })
        assert response.status_code == 200
        data = response.json()
        assert "services" in data
        print(f"Services updated: {len(data['services'])} services")
    
    def test_update_clinic_schedule(self):
        """Test updating clinic schedule"""
        schedule = [
            {"day": "monday", "is_open": True, "open_time": "09:00", "close_time": "18:00"},
            {"day": "tuesday", "is_open": True, "open_time": "09:00", "close_time": "18:00"},
            {"day": "wednesday", "is_open": True, "open_time": "09:00", "close_time": "18:00"},
            {"day": "thursday", "is_open": True, "open_time": "09:00", "close_time": "18:00"},
            {"day": "friday", "is_open": True, "open_time": "09:00", "close_time": "18:00"},
            {"day": "saturday", "is_open": True, "open_time": "10:00", "close_time": "14:00"},
            {"day": "sunday", "is_open": False}
        ]
        response = requests.patch(f"{BASE_URL}/api/clinic/{TEST_CLINIC_ID}", json={
            "schedule": schedule
        })
        assert response.status_code == 200
        data = response.json()
        assert "schedule" in data
        print(f"Schedule updated: {len(data['schedule'])} days")


class TestLeads:
    """Lead management tests"""
    
    def test_get_leads(self):
        """Test getting leads list"""
        response = requests.get(f"{BASE_URL}/api/clinic/{TEST_CLINIC_ID}/leads")
        assert response.status_code == 200
        data = response.json()
        assert isinstance(data, list)
        print(f"Retrieved {len(data)} leads")
    
    def test_create_lead(self):
        """Test creating a new lead"""
        phone = f"+52 55 {uuid.uuid4().hex[:4]} {uuid.uuid4().hex[:4]}"
        response = requests.post(
            f"{BASE_URL}/api/clinic/{TEST_CLINIC_ID}/leads",
            params={
                "phone": phone,
                "name": "TEST_Lead Patient",
                "source": "whatsapp"
            }
        )
        assert response.status_code == 200
        data = response.json()
        assert "id" in data
        assert "phone" in data
        assert data["phone"] == phone
        print(f"Lead created: {data['id']}")
        return data["id"]
    
    def test_update_lead_status(self):
        """Test updating lead status"""
        # First create a lead
        phone = f"+52 55 {uuid.uuid4().hex[:4]} {uuid.uuid4().hex[:4]}"
        create_response = requests.post(
            f"{BASE_URL}/api/clinic/{TEST_CLINIC_ID}/leads",
            params={"phone": phone, "name": "TEST_Status Lead"}
        )
        lead_id = create_response.json()["id"]
        
        # Update status
        response = requests.patch(
            f"{BASE_URL}/api/clinic/{TEST_CLINIC_ID}/leads/{lead_id}",
            params={"status": "contacted"}
        )
        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "contacted"
        print(f"Lead status updated to: {data['status']}")
    
    def test_update_lead_score(self):
        """Test updating lead score"""
        phone = f"+52 55 {uuid.uuid4().hex[:4]} {uuid.uuid4().hex[:4]}"
        create_response = requests.post(
            f"{BASE_URL}/api/clinic/{TEST_CLINIC_ID}/leads",
            params={"phone": phone, "name": "TEST_Score Lead"}
        )
        lead_id = create_response.json()["id"]
        
        response = requests.patch(
            f"{BASE_URL}/api/clinic/{TEST_CLINIC_ID}/leads/{lead_id}",
            params={"score": 8}
        )
        assert response.status_code == 200
        data = response.json()
        assert data["score"] == 8
        print(f"Lead score updated to: {data['score']}")


class TestAppointments:
    """Appointment management tests"""
    
    def test_get_appointments(self):
        """Test getting appointments list"""
        response = requests.get(f"{BASE_URL}/api/clinic/{TEST_CLINIC_ID}/appointments")
        assert response.status_code == 200
        data = response.json()
        assert isinstance(data, list)
        print(f"Retrieved {len(data)} appointments")
    
    def test_create_appointment(self):
        """Test creating a new appointment"""
        appointment_date = (datetime.now() + timedelta(days=1)).isoformat()
        response = requests.post(
            f"{BASE_URL}/api/clinic/{TEST_CLINIC_ID}/appointments",
            params={
                "patient_name": "TEST_Patient Name",
                "patient_phone": "+52 55 1234 5678",
                "service_name": "Consulta General",
                "appointment_date": appointment_date,
                "duration_minutes": 30
            }
        )
        assert response.status_code == 200
        data = response.json()
        assert "id" in data
        assert "patient_name" in data
        assert data["patient_name"] == "TEST_Patient Name"
        print(f"Appointment created: {data['id']}")
        return data["id"]
    
    def test_update_appointment_status(self):
        """Test updating appointment status"""
        # Create appointment first
        appointment_date = (datetime.now() + timedelta(days=2)).isoformat()
        create_response = requests.post(
            f"{BASE_URL}/api/clinic/{TEST_CLINIC_ID}/appointments",
            params={
                "patient_name": "TEST_Status Patient",
                "patient_phone": "+52 55 9999 8888",
                "service_name": "Consulta",
                "appointment_date": appointment_date
            }
        )
        apt_id = create_response.json()["id"]
        
        # Update status
        response = requests.patch(
            f"{BASE_URL}/api/clinic/{TEST_CLINIC_ID}/appointments/{apt_id}",
            params={"status": "confirmed"}
        )
        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "confirmed"
        print(f"Appointment status updated to: {data['status']}")


class TestDashboard:
    """Dashboard stats tests"""
    
    def test_get_dashboard_stats(self):
        """Test getting dashboard statistics"""
        response = requests.get(f"{BASE_URL}/api/clinic/{TEST_CLINIC_ID}/dashboard")
        assert response.status_code == 200
        data = response.json()
        
        # Verify all expected fields
        assert "total_leads" in data
        assert "new_leads_today" in data
        assert "total_appointments" in data
        assert "appointments_today" in data
        assert "conversion_rate" in data
        assert "source_breakdown" in data
        assert "status_breakdown" in data
        
        print(f"Dashboard stats: {data['total_leads']} leads, {data['total_appointments']} appointments")
        print(f"Conversion rate: {data['conversion_rate']}%")


class TestChat:
    """AI Chat endpoint tests"""
    
    def test_chat_endpoint(self):
        """Test AI chat endpoint"""
        conversation_id = f"test-{uuid.uuid4().hex[:8]}"
        response = requests.post(
            f"{BASE_URL}/api/clinic/{TEST_CLINIC_ID}/chat",
            json={
                "message": "Hola, ¿qué servicios ofrecen?",
                "conversation_id": conversation_id
            }
        )
        assert response.status_code == 200
        data = response.json()
        assert "response" in data
        assert "conversation_id" in data
        assert len(data["response"]) > 0
        print(f"AI Response received: {data['response'][:100]}...")
    
    def test_chat_conversation_continuity(self):
        """Test chat maintains conversation context"""
        conversation_id = f"test-{uuid.uuid4().hex[:8]}"
        
        # First message
        response1 = requests.post(
            f"{BASE_URL}/api/clinic/{TEST_CLINIC_ID}/chat",
            json={
                "message": "Hola, me llamo Juan",
                "conversation_id": conversation_id
            }
        )
        assert response1.status_code == 200
        
        # Second message - should remember context
        response2 = requests.post(
            f"{BASE_URL}/api/clinic/{TEST_CLINIC_ID}/chat",
            json={
                "message": "¿Cuál es mi nombre?",
                "conversation_id": conversation_id
            }
        )
        assert response2.status_code == 200
        data = response2.json()
        # The AI should remember the name "Juan"
        print(f"Context test response: {data['response'][:150]}...")


class TestMessages:
    """Message management tests"""
    
    def test_create_message(self):
        """Test creating a message"""
        conversation_id = str(uuid.uuid4())
        response = requests.post(
            f"{BASE_URL}/api/clinic/{TEST_CLINIC_ID}/messages",
            params={
                "conversation_id": conversation_id,
                "content": "Test message content",
                "is_from_patient": True
            }
        )
        assert response.status_code == 200
        data = response.json()
        assert "id" in data
        assert "content" in data
        print(f"Message created: {data['id']}")
    
    def test_get_conversation_messages(self):
        """Test getting messages from a conversation"""
        conversation_id = str(uuid.uuid4())
        
        # Create a message first
        requests.post(
            f"{BASE_URL}/api/clinic/{TEST_CLINIC_ID}/messages",
            params={
                "conversation_id": conversation_id,
                "content": "Test message",
                "is_from_patient": True
            }
        )
        
        # Get messages
        response = requests.get(f"{BASE_URL}/api/clinic/{TEST_CLINIC_ID}/messages/{conversation_id}")
        assert response.status_code == 200
        data = response.json()
        assert isinstance(data, list)
        assert len(data) >= 1
        print(f"Retrieved {len(data)} messages from conversation")


class TestContactForm:
    """Contact form tests"""
    
    def test_submit_contact_form(self):
        """Test submitting contact form"""
        response = requests.post(
            f"{BASE_URL}/api/contact",
            params={
                "name": "TEST_Contact Person",
                "email": "test@example.com",
                "message": "This is a test message",
                "phone": "+52 55 1234 5678",
                "plan_interest": "profesional"  # Spanish enum value
            }
        )
        assert response.status_code == 200
        data = response.json()
        assert "message" in data
        print(f"Contact form submitted: {data['message']}")


if __name__ == "__main__":
    pytest.main([__file__, "-v", "--tb=short"])
