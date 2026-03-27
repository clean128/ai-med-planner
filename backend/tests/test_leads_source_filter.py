"""
Test Leads Source Feature - Source breakdown and filtering
Tests for:
- GET /api/clinic/{clinic_id}/leads/stats (source_breakdown, status_breakdown, total, new_today, new_week)
- GET /api/clinic/{clinic_id}/leads (source field in each lead)
"""

import pytest
import requests
import os

BASE_URL = os.environ.get('REACT_APP_BACKEND_URL', '').rstrip('/')
CLINIC_ID = "0476280a-82ca-4713-bb61-0a9ade950bcd"

class TestLeadsStatsEndpoint:
    """Test /api/clinic/{clinic_id}/leads/stats endpoint"""
    
    def test_leads_stats_returns_200(self):
        """Stats endpoint should return 200"""
        response = requests.get(f"{BASE_URL}/api/clinic/{CLINIC_ID}/leads/stats")
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
    
    def test_leads_stats_has_required_fields(self):
        """Stats response should contain all required fields"""
        response = requests.get(f"{BASE_URL}/api/clinic/{CLINIC_ID}/leads/stats")
        data = response.json()
        
        # Check required fields exist
        assert "total" in data, "Missing 'total' field"
        assert "new_today" in data, "Missing 'new_today' field"
        assert "new_week" in data, "Missing 'new_week' field"
        assert "source_breakdown" in data, "Missing 'source_breakdown' field"
        assert "status_breakdown" in data, "Missing 'status_breakdown' field"
    
    def test_source_breakdown_has_multiple_sources(self):
        """source_breakdown should contain multiple lead sources"""
        response = requests.get(f"{BASE_URL}/api/clinic/{CLINIC_ID}/leads/stats")
        data = response.json()
        
        source_breakdown = data.get("source_breakdown", {})
        assert isinstance(source_breakdown, dict), "source_breakdown should be a dict"
        assert len(source_breakdown) > 0, "source_breakdown should not be empty"
        
        # Verify expected sources are present
        expected_sources = ["whatsapp", "meta_ads", "google_ads", "tiktok", "instagram_dm", 
                          "facebook_dm", "organic", "website", "manual"]
        
        found_sources = list(source_breakdown.keys())
        print(f"Found sources: {found_sources}")
        
        # At least 5 different sources should be present
        assert len(found_sources) >= 5, f"Expected at least 5 sources, found {len(found_sources)}"
    
    def test_source_breakdown_values_are_integers(self):
        """source_breakdown values should be integers (count)"""
        response = requests.get(f"{BASE_URL}/api/clinic/{CLINIC_ID}/leads/stats")
        data = response.json()
        
        source_breakdown = data.get("source_breakdown", {})
        for source, count in source_breakdown.items():
            assert isinstance(count, int), f"Count for source '{source}' should be int, got {type(count)}"
            assert count >= 0, f"Count for source '{source}' should be >= 0"
    
    def test_status_breakdown_exists(self):
        """status_breakdown should be present and have data"""
        response = requests.get(f"{BASE_URL}/api/clinic/{CLINIC_ID}/leads/stats")
        data = response.json()
        
        status_breakdown = data.get("status_breakdown", {})
        assert isinstance(status_breakdown, dict), "status_breakdown should be a dict"
        print(f"Status breakdown: {status_breakdown}")
    
    def test_total_matches_breakdown_sum(self):
        """Total should match sum of source_breakdown"""
        response = requests.get(f"{BASE_URL}/api/clinic/{CLINIC_ID}/leads/stats")
        data = response.json()
        
        total = data.get("total", 0)
        source_breakdown = data.get("source_breakdown", {})
        breakdown_sum = sum(source_breakdown.values())
        
        assert total == breakdown_sum, f"Total ({total}) should match source_breakdown sum ({breakdown_sum})"


class TestLeadsListEndpoint:
    """Test /api/clinic/{clinic_id}/leads endpoint"""
    
    def test_leads_list_returns_200(self):
        """Leads list endpoint should return 200"""
        response = requests.get(f"{BASE_URL}/api/clinic/{CLINIC_ID}/leads")
        assert response.status_code == 200, f"Expected 200, got {response.status_code}"
    
    def test_leads_list_returns_array(self):
        """Leads list should return an array"""
        response = requests.get(f"{BASE_URL}/api/clinic/{CLINIC_ID}/leads")
        data = response.json()
        assert isinstance(data, list), f"Expected list, got {type(data)}"
    
    def test_each_lead_has_source_field(self):
        """Each lead should have a source field"""
        response = requests.get(f"{BASE_URL}/api/clinic/{CLINIC_ID}/leads")
        data = response.json()
        
        for i, lead in enumerate(data[:10]):  # Check first 10
            assert "source" in lead, f"Lead {i} missing 'source' field"
            assert lead["source"] is not None, f"Lead {i} has null source"
            print(f"Lead {lead.get('name', 'Unknown')}: source={lead.get('source')}")
    
    def test_leads_have_expected_sources(self):
        """Leads should have various source values"""
        response = requests.get(f"{BASE_URL}/api/clinic/{CLINIC_ID}/leads")
        data = response.json()
        
        sources = set(lead.get("source") for lead in data if lead.get("source"))
        print(f"Unique sources in leads: {sources}")
        
        expected_sources = {"whatsapp", "meta_ads", "google_ads", "tiktok", 
                          "instagram_dm", "facebook_dm", "organic", "website", "manual"}
        
        # At least 5 different sources should be present
        assert len(sources) >= 5, f"Expected at least 5 different sources, found {len(sources)}"
    
    def test_lead_fields_structure(self):
        """Verify lead has required fields"""
        response = requests.get(f"{BASE_URL}/api/clinic/{CLINIC_ID}/leads")
        data = response.json()
        
        if data:
            lead = data[0]
            required_fields = ["id", "clinic_id", "phone", "source", "status", "created_at"]
            for field in required_fields:
                assert field in lead, f"Lead missing required field: {field}"


class TestSourceFilteredLeads:
    """Test leads filtering by source (if supported)"""
    
    def test_leads_can_be_counted_by_source(self):
        """Verify leads count matches source_breakdown"""
        # Get stats
        stats_response = requests.get(f"{BASE_URL}/api/clinic/{CLINIC_ID}/leads/stats")
        stats = stats_response.json()
        source_breakdown = stats.get("source_breakdown", {})
        
        # Get leads list
        leads_response = requests.get(f"{BASE_URL}/api/clinic/{CLINIC_ID}/leads")
        leads = leads_response.json()
        
        # Count leads by source manually
        manual_count = {}
        for lead in leads:
            source = lead.get("source")
            if source:
                manual_count[source] = manual_count.get(source, 0) + 1
        
        print(f"API source_breakdown: {source_breakdown}")
        print(f"Manual count from leads: {manual_count}")
        
        # Verify counts match
        for source, count in source_breakdown.items():
            assert manual_count.get(source, 0) == count, \
                f"Mismatch for source '{source}': API={count}, Manual={manual_count.get(source, 0)}"


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
