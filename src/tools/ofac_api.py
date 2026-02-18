"""OFAC sanctions screening tool (Mock implementation for demo)."""

import csv
import os
from difflib import SequenceMatcher
from pathlib import Path
from typing import Optional
from circuitbreaker import circuit

from src.utils.logging import logger


class OFACSanctionsChecker:
    """Mock OFAC sanctions list checker."""
    
    def __init__(self, sanctions_file: str = "data/sanctions_list.csv"):
        """Initialize with sanctions list."""
        self.sanctions_file = Path(sanctions_file)
        self.sanctions_cache: list[dict] = []
        self._load_sanctions()
    
    def _load_sanctions(self) -> None:
        """Load sanctions list from CSV."""
        if not self.sanctions_file.exists():
            logger.warning(f"Sanctions file not found: {self.sanctions_file}")
            self._create_mock_sanctions()
        
        with open(self.sanctions_file, 'r') as f:
            reader = csv.DictReader(f)
            self.sanctions_cache = list(reader)
        
        logger.info(f"Loaded {len(self.sanctions_cache)} sanctioned entities")
    
    def _create_mock_sanctions(self) -> None:
        """Create mock sanctions list for demo."""
        os.makedirs("data", exist_ok=True)
        
        mock_data = [
            {"entity_name": "Sanctioned Corp Ltd", "list_type": "OFAC-SDN", "country": "Syria", "date_added": "2024-01-15"},
            {"entity_name": "Bad Actor Trading", "list_type": "OFAC-SDN", "country": "Iran", "date_added": "2023-11-20"},
            {"entity_name": "Blocked Entity Inc", "list_type": "UN-1267", "country": "North Korea", "date_added": "2023-08-10"},
            {"entity_name": "Prohibited Services", "list_type": "OFAC-SDN", "country": "Syria", "date_added": "2024-02-01"},
            {"entity_name": "Cyprus Suspicious Ltd", "list_type": "EU-Sanctions", "country": "Cyprus", "date_added": "2023-12-05"},
            {"entity_name": "Shell Company Group", "list_type": "OFAC-SDN", "country": "Russia", "date_added": "2024-01-20"},
            {"entity_name": "Money Laundering Co", "list_type": "OFAC-SDN", "country": "Venezuela", "date_added": "2023-09-15"},
            {"entity_name": "Terrorist Finance Ltd", "list_type": "UN-1267", "country": "Afghanistan", "date_added": "2023-10-12"},
        ]
        
        with open(self.sanctions_file, 'w', newline='') as f:
            writer = csv.DictWriter(f, fieldnames=["entity_name", "list_type", "country", "date_added"])
            writer.writeheader()
            writer.writerows(mock_data)
        
        logger.info(f"Created mock sanctions list at {self.sanctions_file}")
        self.sanctions_cache = mock_data
    
    def _fuzzy_match(self, name1: str, name2: str, threshold: float = 0.85) -> bool:
        """Check if two entity names match with fuzzy logic."""
        similarity = SequenceMatcher(None, name1.lower(), name2.lower()).ratio()
        return similarity >= threshold
    
    @circuit(failure_threshold=5, recovery_timeout=60, expected_exception=Exception)
    def check_entity(self, entity_name: str, fuzzy: bool = True) -> dict:
        """
        Check if entity is on sanctions list.
        
        Args:
            entity_name: Name of entity to check
            fuzzy: Use fuzzy matching (default True)
        
        Returns:
            dict with match status and details
        """
        logger.info(f"Checking OFAC sanctions for: {entity_name}")
        
        matches = []
        
        for sanctioned in self.sanctions_cache:
            is_match = False
            
            if fuzzy:
                is_match = self._fuzzy_match(entity_name, sanctioned["entity_name"])
            else:
                is_match = entity_name.lower() in sanctioned["entity_name"].lower()
            
            if is_match:
                matches.append(sanctioned)
        
        result = {
            "entity_checked": entity_name,
            "match_found": len(matches) > 0,
            "num_matches": len(matches),
            "matches": matches,
            "check_type": "fuzzy" if fuzzy else "exact"
        }
        
        if matches:
            logger.warning(f"⚠️  OFAC match found for {entity_name}: {matches}")
        else:
            logger.info(f"✅ No OFAC match for {entity_name}")
        
        return result


# Global instance
ofac_checker = OFACSanctionsChecker()


# Function callable by agents via MCP
def check_ofac_sanctions(entity_name: str) -> dict:
    """
    Check if entity is on OFAC sanctions list.
    
    This function is exposed to agents via function calling.
    
    Args:
        entity_name: Name of entity to check
    
    Returns:
        Dictionary with match status and details
    """
    return ofac_checker.check_entity(entity_name, fuzzy=True)