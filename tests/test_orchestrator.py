"""Integration tests for orchestrator."""

import pytest
from datetime import datetime, timezone

from src.orchestrator import ComplianceOrchestrator
from src.models.transaction import Transaction, TransactionType, Entity
from src.models.compliance import ComplianceDecision


@pytest.fixture
def orchestrator():
    """Create orchestrator instance."""
    return ComplianceOrchestrator()


@pytest.fixture
def simple_transaction():
    """Create a simple transaction for testing."""
    return Transaction(
        id="TEST-SIMPLE",
        amount=5000.00,
        currency="USD",
        transaction_type=TransactionType.WIRE,
        timestamp=datetime.now(timezone.utc),
        sender=Entity(
            name="Simple Sender",
            account_id="ACC-SIMPLE-1",
            country="United States",
            entity_type="individual"
        ),
        receiver=Entity(
            name="Simple Receiver",
            account_id="ACC-SIMPLE-2",
            country="United States",
            entity_type="individual"
        )
    )


class TestOrchestrator:
    """Tests for ComplianceOrchestrator."""
    
    def test_orchestrator_initializes(self, orchestrator):
        """Test that orchestrator initializes all agents."""
        assert orchestrator.classifier is not None
        assert orchestrator.sanctions_screener is not None
        assert orchestrator.aml_detector is not None
        assert orchestrator.rules_engine is not None
        assert orchestrator.decision_maker is not None
    
    def test_end_to_end_validation(self, orchestrator, simple_transaction):
        """Test complete end-to-end validation."""
        result = orchestrator.validate(simple_transaction)
        
        # Check result structure
        assert result.transaction_id == simple_transaction.id
        assert result.decision in [
            ComplianceDecision.APPROVE,
            ComplianceDecision.HOLD,
            ComplianceDecision.REJECT,
            ComplianceDecision.MANUAL_REVIEW
        ]
        assert 0 <= result.risk_score <= 10
        assert 0 <= result.confidence <= 1
        assert result.total_processing_time_ms > 0
        assert result.total_cost_usd >= 0
        
        # Check agent responses
        assert len(result.agent_responses) == 5  # All 5 agents
        
        # Verify each agent ran
        agent_names = [r.agent_name for r in result.agent_responses]
        assert "TransactionClassifier" in agent_names
        assert "SanctionsScreening" in agent_names
        assert "AMLDetection" in agent_names
        assert "RulesEngine" in agent_names
        assert "DecisionSynthesis" in agent_names
    
    def test_high_risk_transaction(self, orchestrator):
        """Test validation of high-risk transaction."""
        transaction = Transaction(
            id="TEST-HIGH-RISK",
            amount=100000.00,
            currency="USD",
            transaction_type=TransactionType.WIRE,
            timestamp=datetime.now(timezone.utc),
            sender=Entity(
                name="Test Sender",
                account_id="ACC-HR-1",
                country="United States",
                entity_type="corporation"
            ),
            receiver=Entity(
                name="High Risk Entity",
                account_id="ACC-HR-2",
                country="Syria",
                entity_type="corporation"
            )
        )
        
        result = orchestrator.validate(transaction)
        
        # High-risk should not be auto-approved
        assert result.decision in [
            ComplianceDecision.HOLD,
            ComplianceDecision.REJECT,
            ComplianceDecision.MANUAL_REVIEW
        ]
        assert result.risk_score >= 6.0
        assert len(result.flags) > 0
        assert result.requires_human_review is True