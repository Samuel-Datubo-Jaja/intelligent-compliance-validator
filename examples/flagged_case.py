"""Example: Medium-risk transaction that gets flagged for review."""

from datetime import datetime, timezone

from src.models.transaction import Transaction, TransactionType, Entity
from src.orchestrator import ComplianceOrchestrator


def run_flagged_example():
    """Run example of transaction that should be held for review."""
    
    print("\n" + "=" * 80)
    print("EXAMPLE 2: MEDIUM-RISK TRANSACTION (Expected: HOLD)")
    print("=" * 80 + "\n")
    
    # Create medium-risk transaction
    # - International (US to Cyprus)
    # - Just under CTR threshold ($9,500 - structuring red flag)
    # - Cyprus is higher-risk jurisdiction
    # - Multiple compliance flags
    transaction = Transaction(
        id="TXN-HOLD-002",
        amount=9500.00,
        currency="USD",
        transaction_type=TransactionType.WIRE,
        timestamp=datetime.now(timezone.utc),
        sender=Entity(
            name="Global Ventures LLC",
            account_id="ACC-24680",
            country="United States",
            entity_type="corporation",
            customer_since=datetime(2024, 1, 10)  # Recent customer
        ),
        receiver=Entity(
            name="Cyprus Trading Ltd",
            account_id="ACC-13579",
            country="Cyprus",
            entity_type="corporation"
        ),
        description="Trade settlement payment",
        reference_number="REF-20260218-002"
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
    
    print(f"\n⚠️  Red Flags ({len(result.flags)}):")
    for flag in result.flags:
        print(f"  • {flag}")
    
    print(f"\n📝 Required Actions ({len(result.recommended_actions)}):")
    for action in result.recommended_actions:
        print(f"  • {action}")
    
    print(f"\n🔍 Key Risk Factors:")
    for agent_response in result.agent_responses:
        if agent_response.flags:
            print(f"  {agent_response.agent_name}:")
            for flag in agent_response.flags:
                print(f"    - {flag}")
    
    print("\n" + "=" * 80)
    print(f"⏸️  Result: Transaction {result.decision.value.upper()}")
    print("Reason: Multiple risk factors require senior compliance officer review")
    print("=" * 80 + "\n")
    
    return result


if __name__ == "__main__":
    result = run_flagged_example()