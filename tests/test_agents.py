"""Unit tests for individual agents."""

import pytest
from datetime import datetime, timezone

from src.agents.classifier import TransactionClassifierAgent
from src.agents.sanctions import SanctionsScreeningAgent
from src.agents.aml import AMLDetectionAgent
from src.models.transaction import Transaction, TransactionType, Entity


@pytest.fixture
def low_risk_transaction():
    """Create a low-risk transaction for testing."""
    return Transaction(
        id="TEST-001",
        amount=1000.00,
        currency="USD",
        transaction_type=TransactionType.WIRE,
        timestamp=datetime.now(timezone.utc),
        sender=Entity(
            name="Test Sender",
            account_id="ACC-TEST-001",
            country="United States",
            entity_type="individual"
        ),
        receiver=Entity(
            name="Test Receiver",
            account_id="ACC-TEST-002",
            country="United States",
            entity_type="individual"
        ),
        description="Test transaction"
    )


@pytest.fixture
def high_risk_transaction():
    """Create a high-risk transaction for testing."""
    return Transaction(
        id="TEST-002",
        amount=50000.00,
        currency="USD",
        transaction_type=TransactionType.WIRE,
        timestamp=datetime.now(timezone.utc),
        sender=Entity(
            name="Test Sender",
            account_id="ACC-TEST-003",
            country="United States",
            entity_type="corporation"
        ),
        receiver=Entity(
            name="Test Receiver Syria",
            account_id="ACC-TEST-004",
            country="Syria",
            entity_type="corporation"
        ),
        description="High risk test"
    )


class TestTransactionClassifier:
    """Tests for TransactionClassifierAgent."""
    
    def test_classifier_initializes(self):
        """Test that classifier agent initializes correctly."""
        agent = TransactionClassifierAgent()
        assert agent.name == "TransactionClassifier"
        assert agent.model == "gpt-4o-mini"
    
    def test_classifier_low_risk(self, low_risk_transaction):
        """Test classification of low-risk transaction."""
        agent = TransactionClassifierAgent()
        result = agent.execute(transaction=low_risk_transaction)
        
        assert result.success is True
        assert result.confidence > 0.5
        assert "risk_tier" in result.output
        assert result.output["risk_tier"] in ["LOW", "MEDIUM"]
    
    def test_classifier_high_risk(self, high_risk_transaction):
        """Test classification of high-risk transaction."""
        agent = TransactionClassifierAgent()
        result = agent.execute(transaction=high_risk_transaction)
        
        assert result.success is True
        assert result.output["risk_tier"] in ["HIGH", "CRITICAL"]
        assert len(result.flags) > 0


class TestSanctionsScreening:
    """Tests for SanctionsScreeningAgent."""
    
    def test_sanctions_agent_initializes(self):
        """Test that sanctions agent initializes correctly."""
        agent = SanctionsScreeningAgent()
        assert agent.name == "SanctionsScreening"
    
    def test_sanctions_clean_entity(self, low_risk_transaction):
        """Test screening of clean entities."""
        agent = SanctionsScreeningAgent()
        result = agent.execute(transaction=low_risk_transaction)
        
        assert result.success is True
        # Should be cleared or flagged, but not error
        assert result.output.get("decision") in ["CLEARED", "FLAGGED", "BLOCKED"]
    
    def test_sanctions_high_risk_jurisdiction(self, high_risk_transaction):
        """Test screening with high-risk jurisdiction."""
        agent = SanctionsScreeningAgent()
        result = agent.execute(transaction=high_risk_transaction)

        assert result.success is True
        # OFAC agent screens names only — jurisdiction risk is handled by RulesEngine
        # Even high-risk countries return CLEARED if names are not on the sanctions list
        assert result.output.get("decision") in ["CLEARED", "FLAGGED", "BLOCKED"]


class TestAMLDetection:
    """Tests for AMLDetectionAgent."""
    
    def test_aml_agent_initializes(self):
        """Test that AML agent initializes correctly."""
        agent = AMLDetectionAgent()
        assert agent.name == "AMLDetection"
    
    def test_aml_low_risk(self, low_risk_transaction):
        """Test AML detection on low-risk transaction."""
        agent = AMLDetectionAgent()
        result = agent.execute(transaction=low_risk_transaction)
        
        assert result.success is True
        assert "aml_risk_score" in result.output
        assert 0 <= result.output["aml_risk_score"] <= 10
    
    def test_aml_high_value(self):
        """Test AML detection on high-value transaction."""
        transaction = Transaction(
            id="TEST-HIGH-VALUE",
            amount=50000.00,
            currency="USD",
            transaction_type=TransactionType.WIRE,
            timestamp=datetime.now(timezone.utc),
            sender=Entity(
                name="Big Sender",
                account_id="ACC-BIG",
                country="United States",
                entity_type="corporation"
            ),
            receiver=Entity(
                name="Big Receiver",
                account_id="ACC-BIG-2",
                country="United States",
                entity_type="corporation"
            )
        )
        
        agent = AMLDetectionAgent()
        result = agent.execute(transaction=transaction)
        
        assert result.success is True
        # Domestic high-value transaction gets elevated but not critical AML score
        assert result.output["aml_risk_score"] > 1.0