"""Transaction data models."""

from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Optional


class TransactionType(Enum):
    """Type of financial transaction."""
    WIRE = "wire_transfer"
    ACH = "ach"
    CHECK = "check"
    CARD = "card_payment"
    CRYPTO = "cryptocurrency"


class RiskTier(Enum):
    """Transaction risk classification."""
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


@dataclass
class Entity:
    """Represents a party in a transaction."""
    name: str
    account_id: str
    country: str
    entity_type: str = "individual"  # individual, corporation, government
    customer_since: Optional[datetime] = None


@dataclass
class Transaction:
    """Complete transaction representation."""
    
    # Core transaction data
    id: str
    amount: float
    currency: str
    transaction_type: TransactionType
    timestamp: datetime
    
    # Parties involved
    sender: Entity
    receiver: Entity
    
    # Additional context
    description: Optional[str] = None
    reference_number: Optional[str] = None
    purpose_code: Optional[str] = None
    
    # Metadata
    source_system: str = "demo"
    created_at: datetime = field(default_factory=datetime.utcnow)
    
    def __post_init__(self) -> None:
        """Validate transaction data."""
        if self.amount <= 0:
            raise ValueError(f"Transaction amount must be positive: {self.amount}")
        
        if not self.currency:
            raise ValueError("Currency code is required")
    
    @property
    def is_international(self) -> bool:
        """Check if transaction crosses borders."""
        return self.sender.country != self.receiver.country
    
    @property
    def is_high_value(self) -> bool:
        """Check if transaction exceeds reporting threshold."""
        # $10,000 is BSA threshold for CTR filing
        return self.amount >= 10000
    
    def to_dict(self) -> dict:
        """Convert to dictionary for JSON serialization."""
        return {
            "id": self.id,
            "amount": self.amount,
            "currency": self.currency,
            "type": self.transaction_type.value,
            "timestamp": self.timestamp.isoformat(),
            "sender": {
                "name": self.sender.name,
                "account": self.sender.account_id,
                "country": self.sender.country,
            },
            "receiver": {
                "name": self.receiver.name,
                "account": self.receiver.account_id,
                "country": self.receiver.country,
            },
            "description": self.description,
        }