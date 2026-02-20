"""Example: Low-risk transaction that gets approved."""

from datetime import datetime, timezone

from src.models.transaction import Transaction, TransactionType, Entity
from src.orchestrator import ComplianceOrchestrator
from src.utils.logging import logger


def run_approved_example():
    """Run example of transaction that should be approved."""
    
    print("\n" + "=" * 80)
    print("EXAMPLE 1: LOW-RISK TRANSACTION (Expected: APPROVE)")
    print("=" * 80 + "\n")
    
    # Create low-risk transaction
    # - Domestic (US to US)
    # - Low amount ($2,500)
    # - Established business entities
    # - No red flags
    transaction = Transaction(
        id="TXN-APPROVE-001",
        amount=2500.00,
        currency="USD",
        transaction_type=TransactionType.WIRE,
        timestamp=datetime.now(timezone.utc),
        sender=Entity(
            name="Smith & Associates LLC",
            account_id="ACC-12345",
            country="United States",
            entity_type="corporation",
            customer_since=datetime(2020, 1, 15)
        ),
        receiver=Entity(
            name="Johnson Consulting Inc",
            account_id="ACC-67890",
            country="United States",
            entity_type="corporation",
            customer_since=datetime(2019, 6, 10)
        ),
        description="Professional services payment - Invoice #INV-2024-0156",
        reference_number="REF-20260218-001"
    )
    
    # Run validation
    orchestrator = ComplianceOrchestrator()
    result = orchestrator.validate(transaction)
    
    # Print detailed result
    print("\n" + "-" * 80)
    print("VALIDATION RESULT")
    print("-" * 80)
    print(f"Decision: {result.decision.value.upper()}")
    print(f"Risk Score: {result.risk_score:.1f}/10")
    print(f"Confidence: {result.confidence:.0%}")
    print(f"Human Review Required: {result.requires_human_review}")
    print(f"\nProcessing Time: {result.total_processing_time_ms}ms")
    print(f"Total Cost: ${result.total_cost_usd:.4f}")
    
    print(f"\n📋 Flags ({len(result.flags)}):")
    for flag in result.flags:
        print(f"  • {flag}")
    
    print(f"\n📝 Recommended Actions ({len(result.recommended_actions)}):")
    for action in result.recommended_actions:
        print(f"  • {action}")
    
    print(f"\n🤖 Agent Performance:")
    for agent_response in result.agent_responses:
        print(f"  • {agent_response.agent_name}: "
              f"{agent_response.processing_time_ms}ms "
              f"(confidence: {agent_response.confidence:.0%}, "
              f"cost: ${agent_response.cost_usd:.4f})")
    
    print("\n" + "=" * 80)
    print(f"✅ Result: Transaction {result.decision.value.upper()}")
    print("=" * 80 + "\n")
    
    return result


if __name__ == "__main__":
    result = run_approved_example()