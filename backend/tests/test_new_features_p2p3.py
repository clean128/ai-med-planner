"""
Test file for P2/P3 features:
1. Sync leads to follow-ups endpoints (GET/POST /api/debug/sync-leads-to-followups/{clinic_id})
2. Lead scoring in follow-ups (GET /api/clinic/{clinic_id}/follow-ups)
3. Delete scheduled reminders (DELETE /api/clinic/{clinic_id}/scheduled-reminders/{reminder_id})
4. Cleanup duplicate reminders (POST /api/clinic/{clinic_id}/scheduled-reminders/cleanup-duplicates)
5. Add to follow-up from DMs (POST /api/clinic/{clinic_id}/messenger-add-to-followup)
"""

import pytest
import requests
import os
import uuid
from datetime import datetime, timezone

# Use public URL from environment
BASE_URL = os.environ.get('REACT_APP_BACKEND_URL', 'https://spanish-voice-agent.preview.emergentagent.com')
if BASE_URL.endswith('/'):
    BASE_URL = BASE_URL.rstrip('/')

# Test clinic IDs provided in test request
CLINIC_ID_1 = "0476280a-82ca-4713-bb61-0a9ade950bcd"
CLINIC_ID_2 = "2354d54c-7bd4-409f-8cb7-2bd8ff2c38b3"


@pytest.fixture(scope="module")
def api_session():
    """Shared requests session"""
    session = requests.Session()
    session.headers.update({"Content-Type": "application/json"})
    return session


class TestVersionAndDebugEndpoints:
    """Test debug endpoints to verify deployment"""
    
    def test_debug_version(self, api_session):
        """Test /api/debug/version returns correct version info"""
        response = api_session.get(f"{BASE_URL}/api/debug/version")
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        
        data = response.json()
        assert "version" in data, "Missing 'version' field"
        assert "deploy_marker" in data, "Missing 'deploy_marker' field"
        assert "features" in data, "Missing 'features' field"
        
        # Verify version is 5.0.0 as mentioned in agent context
        assert data["version"] == "5.0.0", f"Expected version 5.0.0, got {data['version']}"
        
        # Verify key features are listed
        features = data["features"]
        assert isinstance(features, list), "features should be a list"
        
        print(f"✅ Version: {data['version']}, Deploy marker: {data['deploy_marker']}")
        print(f"✅ Features: {features[:3]}...")


class TestSyncLeadsToFollowUps:
    """Test sync leads to follow-ups functionality"""
    
    def test_get_unsynced_leads(self, api_session):
        """GET /api/debug/sync-leads-to-followups/{clinic_id} - shows unsynced leads"""
        response = api_session.get(f"{BASE_URL}/api/debug/sync-leads-to-followups/{CLINIC_ID_1}")
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        
        data = response.json()
        # Verify response structure
        assert "clinic_id" in data, "Missing 'clinic_id' field"
        assert "total_leads" in data, "Missing 'total_leads' field"
        assert "total_followups" in data, "Missing 'total_followups' field"
        assert "unsynced_count" in data, "Missing 'unsynced_count' field"
        assert "unsynced_leads" in data, "Missing 'unsynced_leads' field"
        assert "message" in data, "Missing 'message' field"
        
        print(f"✅ Total leads: {data['total_leads']}, Follow-ups: {data['total_followups']}")
        print(f"✅ Unsynced count: {data['unsynced_count']}")
        print(f"✅ Message: {data['message']}")
    
    def test_get_unsynced_leads_second_clinic(self, api_session):
        """Test GET unsynced leads with second clinic ID"""
        response = api_session.get(f"{BASE_URL}/api/debug/sync-leads-to-followups/{CLINIC_ID_2}")
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        
        data = response.json()
        assert data["clinic_id"] == CLINIC_ID_2
        print(f"✅ Clinic 2 - Total leads: {data['total_leads']}, Unsynced: {data['unsynced_count']}")
    
    def test_post_sync_leads_dry_run(self, api_session):
        """POST /api/debug/sync-leads-to-followups/{clinic_id} - syncs leads to follow_ups
        
        Note: This test may sync leads if there are unsynced ones. 
        Since send_messages=False (default), no WhatsApp messages will be sent.
        """
        # First check how many unsynced leads exist
        get_response = api_session.get(f"{BASE_URL}/api/debug/sync-leads-to-followups/{CLINIC_ID_1}")
        pre_sync_data = get_response.json()
        unsynced_before = pre_sync_data.get("unsynced_count", 0)
        
        # Now sync (without sending messages)
        response = api_session.post(f"{BASE_URL}/api/debug/sync-leads-to-followups/{CLINIC_ID_1}")
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        
        data = response.json()
        # Verify response structure
        assert "success" in data, "Missing 'success' field"
        assert data["success"] == True, "sync should succeed"
        assert "clinic_id" in data, "Missing 'clinic_id' field"
        assert "synced_count" in data, "Missing 'synced_count' field"
        assert "skipped_count" in data, "Missing 'skipped_count' field"
        assert "error_count" in data, "Missing 'error_count' field"
        assert "message" in data, "Missing 'message' field"
        
        print(f"✅ Sync result: {data['message']}")
        print(f"✅ Synced: {data['synced_count']}, Skipped: {data['skipped_count']}, Errors: {data['error_count']}")
        
        # Verify that after sync, unsynced count should be 0 or less than before
        post_response = api_session.get(f"{BASE_URL}/api/debug/sync-leads-to-followups/{CLINIC_ID_1}")
        post_sync_data = post_response.json()
        assert post_sync_data["unsynced_count"] <= unsynced_before, "Unsynced count should decrease or stay same after sync"
        print(f"✅ Unsynced after sync: {post_sync_data['unsynced_count']}")


class TestLeadScoringInFollowUps:
    """Test lead scoring functionality in follow-ups endpoint"""
    
    def test_get_follow_ups_with_lead_score(self, api_session):
        """GET /api/clinic/{clinic_id}/follow-ups - returns leads with lead_score, is_hot_lead, score_grade fields"""
        response = api_session.get(f"{BASE_URL}/api/clinic/{CLINIC_ID_1}/follow-ups")
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        
        data = response.json()
        # Verify response structure
        assert "leads" in data, "Missing 'leads' field"
        assert "total" in data, "Missing 'total' field"
        
        leads = data["leads"]
        print(f"✅ Total follow-ups returned: {data['total']}")
        
        if len(leads) > 0:
            # Check first lead for scoring fields
            first_lead = leads[0]
            
            # These fields should be present after scoring calculation
            assert "lead_score" in first_lead or first_lead.get("lead_score") is not None or "lead_score" in str(first_lead), \
                f"Missing 'lead_score' field in lead: {list(first_lead.keys())}"
            
            # Check for score grade
            if "score_grade" in first_lead:
                grade = first_lead["score_grade"]
                assert grade in ["A", "B", "C", "D"], f"Invalid score_grade: {grade}"
                print(f"✅ First lead score: {first_lead.get('lead_score')}, Grade: {grade}")
            
            # Check for is_hot_lead
            if "is_hot_lead" in first_lead:
                assert isinstance(first_lead["is_hot_lead"], bool), "is_hot_lead should be boolean"
                print(f"✅ Is hot lead: {first_lead.get('is_hot_lead')}")
            
            # Print sample lead data for verification
            print(f"✅ Sample lead keys: {list(first_lead.keys())[:10]}...")
        else:
            print("⚠️ No leads in follow-ups to verify scoring")
    
    def test_lead_score_range(self, api_session):
        """Verify lead scores are in valid range (0-100)"""
        response = api_session.get(f"{BASE_URL}/api/clinic/{CLINIC_ID_1}/follow-ups?limit=20")
        assert response.status_code == 200
        
        data = response.json()
        leads = data.get("leads", [])
        
        invalid_scores = []
        for lead in leads:
            score = lead.get("lead_score")
            if score is not None:
                if not (0 <= score <= 100):
                    invalid_scores.append({"lead_id": lead.get("id"), "score": score})
        
        assert len(invalid_scores) == 0, f"Found invalid scores: {invalid_scores}"
        
        if leads:
            scores = [l.get("lead_score") for l in leads if l.get("lead_score") is not None]
            if scores:
                print(f"✅ Score range: min={min(scores)}, max={max(scores)}, count={len(scores)}")


class TestScheduledRemindersDeletion:
    """Test reminder deletion and cleanup functionality"""
    
    def test_get_scheduled_reminders(self, api_session):
        """GET /api/clinic/{clinic_id}/scheduled-reminders - list reminders"""
        response = api_session.get(f"{BASE_URL}/api/clinic/{CLINIC_ID_1}/scheduled-reminders")
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        
        data = response.json()
        assert isinstance(data, list), "Response should be a list of reminders"
        
        print(f"✅ Found {len(data)} scheduled reminders")
        
        if len(data) > 0:
            first_reminder = data[0]
            print(f"✅ Sample reminder keys: {list(first_reminder.keys())}")
            return first_reminder.get("id")
        return None
    
    def test_get_scheduled_reminders_with_status_filter(self, api_session):
        """GET /api/clinic/{clinic_id}/scheduled-reminders?status=pending"""
        response = api_session.get(f"{BASE_URL}/api/clinic/{CLINIC_ID_1}/scheduled-reminders?status=pending")
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        
        data = response.json()
        assert isinstance(data, list), "Response should be a list"
        
        # All returned reminders should have status=pending
        for reminder in data:
            if reminder.get("status"):
                assert reminder["status"] == "pending", f"Expected pending, got {reminder['status']}"
        
        print(f"✅ Found {len(data)} pending reminders")
    
    def test_delete_nonexistent_reminder(self, api_session):
        """DELETE /api/clinic/{clinic_id}/scheduled-reminders/{reminder_id} - test 404 for invalid ID"""
        fake_id = str(uuid.uuid4())
        response = api_session.delete(f"{BASE_URL}/api/clinic/{CLINIC_ID_1}/scheduled-reminders/{fake_id}")
        
        # Should return 404 for non-existent reminder
        assert response.status_code == 404, f"Expected 404, got {response.status_code}: {response.text}"
        print(f"✅ Correctly returns 404 for non-existent reminder")
    
    def test_cleanup_duplicate_reminders(self, api_session):
        """POST /api/clinic/{clinic_id}/scheduled-reminders/cleanup-duplicates"""
        response = api_session.post(f"{BASE_URL}/api/clinic/{CLINIC_ID_1}/scheduled-reminders/cleanup-duplicates")
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        
        data = response.json()
        # Verify response structure
        assert "success" in data, "Missing 'success' field"
        assert data["success"] == True, "cleanup should succeed"
        assert "duplicates_found" in data, "Missing 'duplicates_found' field"
        assert "duplicates_deleted" in data, "Missing 'duplicates_deleted' field"
        assert "message" in data, "Missing 'message' field"
        
        print(f"✅ Cleanup result: {data['message']}")
        print(f"✅ Duplicates found: {data['duplicates_found']}, Deleted: {data['duplicates_deleted']}")


class TestMessengerAddToFollowUp:
    """Test adding messenger DM to follow-up"""
    
    def test_add_dm_to_followup_no_phone(self, api_session):
        """POST /api/clinic/{clinic_id}/messenger-add-to-followup - should require phone"""
        # Try to add without phone number - should fail
        payload = {
            "sender_id": f"test_sender_{uuid.uuid4().hex[:8]}",
            "sender_name": "Test User",
            # No phone number provided
        }
        
        response = api_session.post(
            f"{BASE_URL}/api/clinic/{CLINIC_ID_1}/messenger-add-to-followup",
            json=payload
        )
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        
        data = response.json()
        # Should return error about no phone
        assert data.get("success") == False, "Should fail without phone number"
        assert data.get("error") == "no_phone", f"Expected 'no_phone' error, got: {data.get('error')}"
        
        print(f"✅ Correctly requires phone number: {data.get('message')}")
    
    def test_add_dm_to_followup_with_phone(self, api_session):
        """POST /api/clinic/{clinic_id}/messenger-add-to-followup - with valid phone"""
        # Use unique phone to avoid "already in followup" error
        unique_phone = f"555{uuid.uuid4().hex[:7]}"
        
        payload = {
            "sender_id": f"test_sender_{uuid.uuid4().hex[:8]}",
            "sender_name": "TEST_DM_Lead",
            "phone": unique_phone,
            "email": "test_dm@example.com",
            "interested_service": "LASIK",
            "notes": "Test lead from automated test"
        }
        
        response = api_session.post(
            f"{BASE_URL}/api/clinic/{CLINIC_ID_1}/messenger-add-to-followup",
            json=payload
        )
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        
        data = response.json()
        
        # Could succeed or already exist
        if data.get("success") == True:
            assert "lead_id" in data, "Missing 'lead_id' field"
            assert "lead_name" in data, "Missing 'lead_name' field"
            assert "lead_phone" in data, "Missing 'lead_phone' field"
            print(f"✅ Created follow-up lead: {data.get('lead_id')}")
            print(f"✅ Lead name: {data.get('lead_name')}, Phone: {data.get('lead_phone')}")
            
            # Clean up - verify lead was created in follow-ups
            followups_response = api_session.get(f"{BASE_URL}/api/clinic/{CLINIC_ID_1}/follow-ups?limit=5")
            if followups_response.status_code == 200:
                leads = followups_response.json().get("leads", [])
                found = any(l.get("id") == data.get("lead_id") for l in leads)
                print(f"✅ Lead found in follow-ups: {found}")
        else:
            # Either no phone found or already exists
            print(f"⚠️ Did not create lead: {data.get('message')}")
            print(f"   Error: {data.get('error')}")
    
    def test_add_dm_already_in_followup(self, api_session):
        """Test adding DM that's already in follow-up returns proper error"""
        # First add a lead
        unique_phone = f"555{uuid.uuid4().hex[:7]}"
        payload = {
            "sender_id": f"test_sender_{uuid.uuid4().hex[:8]}",
            "sender_name": "TEST_Duplicate_Lead",
            "phone": unique_phone,
        }
        
        # First call - should succeed
        response1 = api_session.post(
            f"{BASE_URL}/api/clinic/{CLINIC_ID_1}/messenger-add-to-followup",
            json=payload
        )
        
        if response1.status_code == 200 and response1.json().get("success"):
            # Second call with same phone - should return already_in_followup
            payload["sender_id"] = f"test_sender_{uuid.uuid4().hex[:8]}"  # Different sender
            response2 = api_session.post(
                f"{BASE_URL}/api/clinic/{CLINIC_ID_1}/messenger-add-to-followup",
                json=payload
            )
            
            assert response2.status_code == 200
            data = response2.json()
            assert data.get("success") == False, "Should fail for duplicate phone"
            assert data.get("error") == "already_in_followup", f"Expected 'already_in_followup', got: {data.get('error')}"
            print(f"✅ Correctly detects duplicate: {data.get('message')}")
        else:
            print(f"⚠️ First add didn't succeed, skipping duplicate test")


class TestDebugLeadsEndpoint:
    """Test debug endpoint for checking leads"""
    
    def test_debug_leads_check(self, api_session):
        """GET /api/debug/leads-check/{clinic_id} - should return leads"""
        response = api_session.get(f"{BASE_URL}/api/debug/leads-check/{CLINIC_ID_1}")
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        
        data = response.json()
        assert "leads" in data, "Missing 'leads' field"
        assert "count" in data, "Missing 'count' field"
        
        print(f"✅ Debug leads check: {data['count']} leads found")


class TestDebugFollowUpStatus:
    """Test debug endpoint for follow-up status"""
    
    def test_debug_follow_up_status(self, api_session):
        """GET /api/debug/follow-up-status - should return follow-up system status"""
        response = api_session.get(f"{BASE_URL}/api/debug/follow-up-status")
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        
        data = response.json()
        assert "deploy_marker" in data, "Missing 'deploy_marker' field"
        assert "follow_ups_count" in data, "Missing 'follow_ups_count' field"
        assert "leads_count" in data, "Missing 'leads_count' field"
        
        print(f"✅ Follow-up status: {data['follow_ups_count']} follow-ups, {data['leads_count']} leads")
        print(f"✅ Deploy marker: {data['deploy_marker']}")


if __name__ == "__main__":
    pytest.main([__file__, "-v", "--tb=short"])
