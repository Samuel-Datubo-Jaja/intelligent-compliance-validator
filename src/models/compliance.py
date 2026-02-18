"""Compliance decision models."""

from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Optional


class ComplianceDecision(Enum):
    """Final compliance decision."""
    APPROVE = "approve"
    HOLD = "hold"
    REJECT = "reject"
    MANUAL_REVIEW = "manual_review"


class RegulatoryFramework(Enum):
    """Applicable regulatory frameworks."""
    BSA = "Bank Secrecy Act"
    PATRIOT_ACT = "USA PATRIOT Act"
    OFAC = "OFAC Sanctions"
    AML = "Anti-Money Laundering"
    KYC = "Know Your Customer"
    GDPR = "General Data Protection Regulation"
    FINCEN = "Financial Crimes Enforcement Network"


@dataclass
class AgentResponse:
    """Individual agent's response."""
    agent_name: str
    decision: str
    confidence: float  # 0-1
    flags: list[str]
    reasoning: str
    processing_time_ms: int
    cost_usd: float


@dataclass
class ComplianceResult:
    """Final compliance validation result."""
    
    # Core decision
    transaction_id: str
    decision: ComplianceDecision
    risk_score: float  # 0-10
    confidence: float  # 0-1
    
    # Detailed findings
    flags: list[str] = field(default_factory=list)
    regulations_triggered: list[RegulatoryFramework] = field(default_factory=list)
    recommended_actions: list[str] = field(default_factory=list)
    
    # Agent outputs
    agent_responses: list[AgentResponse] = field(default_factory=list)
    
    # Audit trail
    audit_trail_id: str = ""
    requires_human_review: bool = False
    assigned_to: Optional[str] = None
    
    # Performance metrics
    total_processing_time_ms: int = 0
    total_cost_usd: float = 0.0
    
    # Metadata
    timestamp: datetime = field(default_factory=datetime.utcnow)
    system_version: str = "0.1.0"
    
    def to_dict(self) -> dict:
        """Convert to dictionary for JSON serialization."""
        return {
            "transaction_id": self.transaction_id,
            "decision": self.decision.value,
            "risk_score": round(self.risk_score, 2),
            "confidence": round(self.confidence, 2),
            "flags": self.flags,
            "regulations": [r.value for r in self.regulations_triggered],
            "recommended_actions": self.recommended_actions,
            "requires_human_review": self.requires_human_review,
            "audit_trail_id": self.audit_trail_id,
            "performance": {
                "processing_time_ms": self.total_processing_time_ms,
                "cost_usd": round(self.total_cost_usd, 4),
            },
            "timestamp": self.timestamp.isoformat(),
        }
    
    @property
    def should_hold(self) -> bool:
        """Determine if transaction should be held for review."""
        return (
            self.risk_score >= 7.0 or
            self.confidence < 0.7 or
            self.requires_human_review or
            len(self.flags) >= 3
        )