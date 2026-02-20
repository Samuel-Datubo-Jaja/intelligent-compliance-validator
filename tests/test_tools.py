"""Tests for tool functions."""

import pytest
from src.tools.ofac_api import check_ofac_sanctions, ofac_checker


class TestOFACChecker:
    """Tests for OFAC sanctions checker."""
    
    def test_ofac_checker_loads(self):
        """Test that OFAC checker loads sanctions list."""
        assert len(ofac_checker.sanctions_cache) > 0
    
    def test_check_clean_entity(self):
        """Test checking a clean entity."""
        result = check_ofac_sanctions("ABC Corporation")
        
        assert "entity_checked" in result
        assert "match_found" in result
        assert result["match_found"] is False
    
    def test_check_sanctioned_entity(self):
        """Test checking a sanctioned entity."""
        result = check_ofac_sanctions("Sanctioned Corp")
        
        assert result["match_found"] is True
        assert len(result["matches"]) > 0
    
    def test_fuzzy_matching(self):
        """Test fuzzy name matching."""
        # Should match "Sanctioned Corp Ltd" in mock data
        result = check_ofac_sanctions("Sanctioned Corporation")
        
        # Fuzzy match should find similar names
        assert result["check_type"] == "fuzzy"