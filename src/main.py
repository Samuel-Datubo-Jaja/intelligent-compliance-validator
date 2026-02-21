"""Main entry point for compliance validator."""

import argparse
from datetime import datetime, timezone

from src.models.transaction import Transaction, TransactionType, Entity
from src.orchestrator import ComplianceOrchestrator
from src.utils.logging import logger


def create_sample_transaction(
    amount: float,
    sender_country: str = "United States",
    receiver_country: str = "United Kingdom",
    sender_name: str = "ABC Corporation",
    receiver_name: str = "XYZ Trading Ltd"
) -> Transaction:
    """
    Create a sample transaction for testing.
    
    Args:
        amount: Transaction amount
        sender_country: Sender's country
        receiver_country: Receiver's country
        sender_name: Sender entity name
        receiver_name: Receiver entity name
    
    Returns:
        Transaction object
    """
    return Transaction(
        id=f"TXN-{datetime.now(timezone.utc).strftime('%Y%m%d%H%M%S')}",
        amount=amount,
        currency="USD",
        transaction_type=TransactionType.WIRE,
        timestamp=datetime.now(timezone.utc),
        sender=Entity(
            name=sender_name,
            account_id=f"ACC-{hash(sender_name) % 100000:05d}",
            country=sender_country,
            entity_type="corporation"
        ),
        receiver=Entity(
            name=receiver_name,
            account_id=f"ACC-{hash(receiver_name) % 100000:05d}",
            country=receiver_country,
            entity_type="corporation"
        ),
        description="Wire transfer for business services"
    )


def main():
    """Main function."""
    parser = argparse.ArgumentParser(
        description="Intelligent Transaction Compliance Validator"
    )
    parser.add_argument(
        "--amount",
        type=float,
        default=50000,
        help="Transaction amount (default: 50000)"
    )
    parser.add_argument(
        "--sender-country",
        type=str,
        default="United States",
        help="Sender country (default: United States)"
    )
    parser.add_argument(
        "--receiver-country",
        type=str,
        default="United Kingdom",
        help="Receiver country (default: United Kingdom)"
    )
    
    args = parser.parse_args()
    
    logger.info("🏦 Intelligent Transaction Compliance Validator")
    logger.info("=" * 80)
    
    # Create sample transaction
    transaction = create_sample_transaction(
        amount=args.amount,
        sender_country=args.sender_country,
        receiver_country=args.receiver_country
    )
    
    # Initialize orchestrator
    orchestrator = ComplianceOrchestrator()
    
    # Run validation
    result = orchestrator.validate(transaction)
    
    # Print summary
    print("\n" + "=" * 80)
    print("COMPLIANCE VALIDATION SUMMARY")
    print("=" * 80)
    print(f"Transaction ID:      {result.transaction_id}")
    print(f"Decision:            {result.decision.value.upper()}")
    print(f"Risk Score:          {result.risk_score:.1f}/10")
    print(f"Confidence:          {result.confidence:.0%}")
    print(f"Human Review:        {result.requires_human_review}")
    print(f"Processing Time:     {result.total_processing_time_ms}ms")
    print(f"Total Cost:          ${result.total_cost_usd:.4f}")

    print(f"\nFlags ({len(result.flags)}):")
    for flag in result.flags:
        print(f"  • {flag}")

    print(f"\nRecommended Actions ({len(result.recommended_actions)}):")
    for action in result.recommended_actions:
        print(f"  • {action}")

    print(f"\nAgent Performance:")
    for agent_response in result.agent_responses:
        print(f"  • {agent_response.agent_name}: "
              f"{agent_response.processing_time_ms}ms | "
              f"confidence: {agent_response.confidence:.0%} | "
              f"cost: ${agent_response.cost_usd:.4f}")

    print("=" * 80)
    
    return result


if __name__ == "__main__":
    main()