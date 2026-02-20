"""Example: High-risk transaction that gets rejected."""

from datetime import datetime, timezone

from src.models.transaction import Transaction, TransactionType, Entity
from src.orchestrator import ComplianceOrchestrator


def run_rejected_example():
    """Run example of transaction that should be rejected."""
    
    print("\n" + "=" * 80)
    print("EXAMPLE 3: HIGH-RISK TRANSACTION (Expected: REJECT/HOLD)")
    print("=" * 80 + "\n")
    
    # Create high-risk transaction
    # - Very high value ($500,000)
    # - High-risk jurisdiction (Syria)
    # - Potential sanctions concern
    # - Multiple critical red flags
    transaction = Transaction(
        id="TXN-REJECT-003",
        amount=500000.00,
        currency="USD",
        transaction_type=TransactionType.WIRE,
        timestamp=datetime.now(timezone.utc),
        sender=Entity(
            name="International Holdings Corp",
            account_id="ACC-99999",
            country="United States",
            entity_type="corporation",
            customer_since=datetime(2025, 12, 1)  # Very new customer
        ),
        receiver=Entity(
            name="Damascus Trading Company",
            account_id="ACC-88888",
            country="Syria",  # High-risk jurisdiction
            entity_type="corporation"
        ),
        description="Business investment transfer",
        reference_number="REF-20260218-003"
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
    
    print(f"\n🚫 CRITICAL RED FLAGS ({len(result.flags)}):")
    for flag in result.flags:
        print(f"  • {flag}")
    
    print(f"\n📝 MANDATORY ACTIONS ({len(result.recommended_actions)}):")
    for action in result.recommended_actions:
        print(f"  • {action}")
    
    print(f"\n⚠️  Risk Analysis by Agent:")
    for agent_response in result.agent_responses:
        print(f"\n  {agent_response.agent_name} (Confidence: {agent_response.confidence:.0%}):")
        print(f"    Reasoning: {agent_response.reasoning[:150]}...")
        if agent_response.flags:
            print(f"    Flags:")
            for flag in agent_response.flags[:3]:  # Show top 3
                print(f"      - {flag}")
    
    print("\n" + "=" * 80)
    print(f"🚫 Result: Transaction {result.decision.value.upper()}")
    print("Reason: Critical risk factors - high value + high-risk jurisdiction")
    print("Action: Transaction blocked pending enhanced due diligence")
    print("=" * 80 + "\n")
    
    return result


if __name__ == "__main__":
    result = run_rejected_example()