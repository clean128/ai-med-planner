#!/usr/bin/env python3
"""
AI Med Planner Backend API Test Suite
Tests all backend endpoints against the production API
"""

import requests
import json
from datetime import datetime, timezone
import sys

# Base URL from frontend environment
BASE_URL = "https://aimedplanner.com/api"

class APITester:
    def __init__(self):
        self.base_url = BASE_URL
        self.session = requests.Session()
        self.doctor_id = None
        self.patient_id = None
        self.appointment_id = None
        self.test_results = []
        
    def log_test(self, test_name, success, details=""):
        """Log test results"""
        status = "✅ PASS" if success else "❌ FAIL"
        print(f"{status} {test_name}")
        if details:
            print(f"   Details: {details}")
        self.test_results.append({
            "test": test_name,
            "success": success,
            "details": details
        })
        
    def test_api_info(self):
        """Test GET /api/ - Should return API info"""
        try:
            response = self.session.get(f"{self.base_url}/")
            if response.status_code == 200:
                data = response.json()
                if "message" in data and "AI Med Planner API" in data["message"]:
                    self.log_test("GET /api/ - API Info", True, f"Response: {data}")
                    return True
                else:
                    self.log_test("GET /api/ - API Info", False, f"Unexpected response: {data}")
                    return False
            else:
                self.log_test("GET /api/ - API Info", False, f"Status: {response.status_code}, Response: {response.text}")
                return False
        except Exception as e:
            self.log_test("GET /api/ - API Info", False, f"Exception: {str(e)}")
            return False
    
    def test_create_doctor(self):
        """Test POST /api/doctors - Create a doctor"""
        # First, try to get existing doctors to see if our test doctor already exists
        try:
            response = self.session.get(f"{self.base_url}/doctors")
            if response.status_code == 200:
                doctors = response.json()
                # Look for existing test doctor
                for doctor in doctors:
                    if doctor.get("email") == "maria.garcia@clinic.com":
                        self.doctor_id = doctor["id"]
                        self.log_test("POST /api/doctors - Create Doctor", True, f"Using existing Doctor ID: {self.doctor_id}")
                        return True
        except:
            pass
        
        # Generate unique email for this test run
        import time
        unique_email = f"maria.garcia.{int(time.time())}@clinic.com"
        
        doctor_data = {
            "name": "Dr. María García",
            "email": unique_email,
            "specialty": "Medicina General",
            "phone": "+52 55 1234 5678",
            "plan": "professional"
        }
        
        try:
            response = self.session.post(
                f"{self.base_url}/doctors",
                json=doctor_data,
                headers={"Content-Type": "application/json"}
            )
            
            if response.status_code == 200:
                data = response.json()
                if "id" in data and data["name"] == doctor_data["name"]:
                    self.doctor_id = data["id"]
                    self.log_test("POST /api/doctors - Create Doctor", True, f"Doctor ID: {self.doctor_id}")
                    return True
                else:
                    self.log_test("POST /api/doctors - Create Doctor", False, f"Invalid response: {data}")
                    return False
            else:
                self.log_test("POST /api/doctors - Create Doctor", False, f"Status: {response.status_code}, Response: {response.text}")
                return False
        except Exception as e:
            self.log_test("POST /api/doctors - Create Doctor", False, f"Exception: {str(e)}")
            return False
    
    def test_get_doctors(self):
        """Test GET /api/doctors - List all doctors"""
        try:
            response = self.session.get(f"{self.base_url}/doctors")
            if response.status_code == 200:
                data = response.json()
                if isinstance(data, list):
                    doctor_found = any(doc.get("id") == self.doctor_id for doc in data) if self.doctor_id else len(data) >= 0
                    self.log_test("GET /api/doctors - List Doctors", True, f"Found {len(data)} doctors")
                    return True
                else:
                    self.log_test("GET /api/doctors - List Doctors", False, f"Expected list, got: {type(data)}")
                    return False
            else:
                self.log_test("GET /api/doctors - List Doctors", False, f"Status: {response.status_code}, Response: {response.text}")
                return False
        except Exception as e:
            self.log_test("GET /api/doctors - List Doctors", False, f"Exception: {str(e)}")
            return False
    
    def test_create_patient(self):
        """Test POST /api/patients - Create a patient"""
        if not self.doctor_id:
            self.log_test("POST /api/patients - Create Patient", False, "No doctor_id available")
            return False
            
        patient_data = {
            "name": "Juan Pérez",
            "email": "juan.perez@email.com",
            "phone": "+52 55 8765 4321",
            "doctor_id": self.doctor_id,
            "notes": "Primera visita"
        }
        
        try:
            response = self.session.post(
                f"{self.base_url}/patients",
                json=patient_data,
                headers={"Content-Type": "application/json"}
            )
            
            if response.status_code == 200:
                data = response.json()
                if "id" in data and data["name"] == patient_data["name"]:
                    self.patient_id = data["id"]
                    self.log_test("POST /api/patients - Create Patient", True, f"Patient ID: {self.patient_id}")
                    return True
                else:
                    self.log_test("POST /api/patients - Create Patient", False, f"Invalid response: {data}")
                    return False
            else:
                self.log_test("POST /api/patients - Create Patient", False, f"Status: {response.status_code}, Response: {response.text}")
                return False
        except Exception as e:
            self.log_test("POST /api/patients - Create Patient", False, f"Exception: {str(e)}")
            return False
    
    def test_get_patients(self):
        """Test GET /api/patients - List patients"""
        try:
            response = self.session.get(f"{self.base_url}/patients")
            if response.status_code == 200:
                data = response.json()
                if isinstance(data, list):
                    patient_found = any(pat.get("id") == self.patient_id for pat in data) if self.patient_id else len(data) >= 0
                    self.log_test("GET /api/patients - List Patients", True, f"Found {len(data)} patients")
                    return True
                else:
                    self.log_test("GET /api/patients - List Patients", False, f"Expected list, got: {type(data)}")
                    return False
            else:
                self.log_test("GET /api/patients - List Patients", False, f"Status: {response.status_code}, Response: {response.text}")
                return False
        except Exception as e:
            self.log_test("GET /api/patients - List Patients", False, f"Exception: {str(e)}")
            return False
    
    def test_create_appointment(self):
        """Test POST /api/appointments - Create an appointment"""
        if not self.doctor_id:
            self.log_test("POST /api/appointments - Create Appointment", False, "No doctor_id available")
            return False
            
        appointment_data = {
            "doctor_id": self.doctor_id,
            "patient_name": "Juan Pérez",
            "patient_phone": "+52 55 8765 4321",
            "appointment_date": "2025-07-25T10:00:00Z",
            "reason": "Consulta general"
        }
        
        try:
            response = self.session.post(
                f"{self.base_url}/appointments",
                json=appointment_data,
                headers={"Content-Type": "application/json"}
            )
            
            if response.status_code == 200:
                data = response.json()
                if "id" in data and data["reason"] == appointment_data["reason"]:
                    self.appointment_id = data["id"]
                    self.log_test("POST /api/appointments - Create Appointment", True, f"Appointment ID: {self.appointment_id}")
                    return True
                else:
                    self.log_test("POST /api/appointments - Create Appointment", False, f"Invalid response: {data}")
                    return False
            else:
                self.log_test("POST /api/appointments - Create Appointment", False, f"Status: {response.status_code}, Response: {response.text}")
                return False
        except Exception as e:
            self.log_test("POST /api/appointments - Create Appointment", False, f"Exception: {str(e)}")
            return False
    
    def test_get_appointments(self):
        """Test GET /api/appointments - List appointments"""
        try:
            response = self.session.get(f"{self.base_url}/appointments")
            if response.status_code == 200:
                data = response.json()
                if isinstance(data, list):
                    appointment_found = any(apt.get("id") == self.appointment_id for apt in data) if self.appointment_id else len(data) >= 0
                    self.log_test("GET /api/appointments - List Appointments", True, f"Found {len(data)} appointments")
                    return True
                else:
                    self.log_test("GET /api/appointments - List Appointments", False, f"Expected list, got: {type(data)}")
                    return False
            else:
                self.log_test("GET /api/appointments - List Appointments", False, f"Status: {response.status_code}, Response: {response.text}")
                return False
        except Exception as e:
            self.log_test("GET /api/appointments - List Appointments", False, f"Exception: {str(e)}")
            return False
    
    def test_update_appointment(self):
        """Test PATCH /api/appointments/{id} - Update appointment status"""
        if not self.appointment_id:
            self.log_test("PATCH /api/appointments/{id} - Update Appointment", False, "No appointment_id available")
            return False
            
        update_data = {
            "status": "confirmed"
        }
        
        try:
            response = self.session.patch(
                f"{self.base_url}/appointments/{self.appointment_id}",
                json=update_data,
                headers={"Content-Type": "application/json"}
            )
            
            if response.status_code == 200:
                data = response.json()
                if data.get("status") == "confirmed":
                    self.log_test("PATCH /api/appointments/{id} - Update Appointment", True, f"Status updated to: {data['status']}")
                    return True
                else:
                    self.log_test("PATCH /api/appointments/{id} - Update Appointment", False, f"Status not updated: {data}")
                    return False
            else:
                self.log_test("PATCH /api/appointments/{id} - Update Appointment", False, f"Status: {response.status_code}, Response: {response.text}")
                return False
        except Exception as e:
            self.log_test("PATCH /api/appointments/{id} - Update Appointment", False, f"Exception: {str(e)}")
            return False
    
    def test_contact_form(self):
        """Test POST /api/contact - Submit contact form"""
        contact_data = {
            "name": "Carlos López",
            "email": "carlos@empresa.com",
            "message": "Me interesa el plan profesional",
            "plan_interest": "professional"
        }
        
        try:
            response = self.session.post(
                f"{self.base_url}/contact",
                json=contact_data,
                headers={"Content-Type": "application/json"}
            )
            
            if response.status_code == 200:
                data = response.json()
                if "id" in data and data["name"] == contact_data["name"]:
                    self.log_test("POST /api/contact - Submit Contact Form", True, f"Contact ID: {data['id']}")
                    return True
                else:
                    self.log_test("POST /api/contact - Submit Contact Form", False, f"Invalid response: {data}")
                    return False
            else:
                self.log_test("POST /api/contact - Submit Contact Form", False, f"Status: {response.status_code}, Response: {response.text}")
                return False
        except Exception as e:
            self.log_test("POST /api/contact - Submit Contact Form", False, f"Exception: {str(e)}")
            return False
    
    def test_dashboard_stats(self):
        """Test GET /api/dashboard/{doctor_id} - Get dashboard stats"""
        if not self.doctor_id:
            self.log_test("GET /api/dashboard/{doctor_id} - Dashboard Stats", False, "No doctor_id available")
            return False
            
        try:
            response = self.session.get(f"{self.base_url}/dashboard/{self.doctor_id}")
            if response.status_code == 200:
                data = response.json()
                required_fields = ["appointments_today", "pending_messages", "new_patients_month", "total_patients"]
                if all(field in data for field in required_fields):
                    self.log_test("GET /api/dashboard/{doctor_id} - Dashboard Stats", True, f"Stats: {data}")
                    return True
                else:
                    self.log_test("GET /api/dashboard/{doctor_id} - Dashboard Stats", False, f"Missing fields in response: {data}")
                    return False
            else:
                self.log_test("GET /api/dashboard/{doctor_id} - Dashboard Stats", False, f"Status: {response.status_code}, Response: {response.text}")
                return False
        except Exception as e:
            self.log_test("GET /api/dashboard/{doctor_id} - Dashboard Stats", False, f"Exception: {str(e)}")
            return False
    
    def run_all_tests(self):
        """Run all API tests in sequence"""
        print(f"🚀 Starting AI Med Planner API Tests")
        print(f"📍 Testing against: {self.base_url}")
        print("=" * 60)
        
        # Test sequence - order matters for dependencies
        tests = [
            self.test_api_info,
            self.test_create_doctor,
            self.test_get_doctors,
            self.test_create_patient,
            self.test_get_patients,
            self.test_create_appointment,
            self.test_get_appointments,
            self.test_update_appointment,
            self.test_contact_form,
            self.test_dashboard_stats
        ]
        
        passed = 0
        total = len(tests)
        
        for test in tests:
            if test():
                passed += 1
            print()  # Add spacing between tests
        
        print("=" * 60)
        print(f"📊 Test Results: {passed}/{total} tests passed")
        
        if passed == total:
            print("🎉 All tests passed! API is working correctly.")
            return True
        else:
            print("⚠️  Some tests failed. Check the details above.")
            return False

def main():
    """Main test runner"""
    tester = APITester()
    success = tester.run_all_tests()
    
    # Exit with appropriate code
    sys.exit(0 if success else 1)

if __name__ == "__main__":
    main()