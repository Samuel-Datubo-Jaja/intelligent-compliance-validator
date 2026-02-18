"""AML pattern detection tools."""

from datetime import datetime, timedelta
from typing import Optional
import random

from src.models.transaction import Transaction
from src.utils.logging import logger


class AMLPatternDetector:
    """Detect suspicious transaction patterns for AML compliance."""
    
    def __init__(self):
        """Initialize pattern detector."""
        self.structuring_threshold = 10000  # BSA threshold
        self.structuring_window_days = 7
        self.velocity_threshold_daily = 50000
        self.high_risk_countries = [
            "Syria", "Iran", "North Korea", "Cuba", "Venezuela",
            "Afghanistan", "Yemen", "Somalia", "Sudan"
        ]
    
    def check_structuring(self, transaction: Transaction) -> dict:
        """
        Check for structuring (breaking large transaction into smaller ones).
        
        Structuring = Multiple transactions just under $10K threshold
        to avoid Currency Transaction Report (CTR) filing.
        
        Args:
            transaction: Current transaction
        
        Returns:
            Structuring analysis result
        """
        # Mock: In production, query transaction history database
        # For demo, simulate pattern based on transaction characteristics
        
        # Check if transaction is suspiciously close to threshold
        is_near_threshold = (
            9000 <= transaction.amount < self.structuring_threshold
        )
        
        # Simulate historical pattern check (mock)
        # In production: SELECT COUNT(*) FROM transactions WHERE ...
        simulated_recent_count = random.randint(0, 5) if is_near_threshold else 0
        
        is_structuring_suspected = is_near_threshold and simulated_recent_count >= 2
        
        result = {
            "structuring_suspected": is_structuring_suspected,
            "amount": transaction.amount,
            "threshold": self.structuring_threshold,
            "recent_similar_transactions": simulated_recent_count,
            "reasoning": ""
        }
        
        if is_structuring_suspected:
            result["reasoning"] = (
                f"Transaction amount ${transaction.amount:,.2f} is close to "
                f"${self.structuring_threshold:,.2f} CTR threshold. "
                f"Detected {simulated_recent_count} similar transactions in past "
                f"{self.structuring_window_days} days. Possible structuring."
            )
            logger.warning(f"⚠️  Structuring suspected: {result['reasoning']}")
        else:
            result["reasoning"] = "No structuring pattern detected"
        
        return result
    
    def check_velocity(self, transaction: Transaction) -> dict:
        """
        Check transaction velocity (unusual volume/frequency).
        
        Args:
            transaction: Current transaction
        
        Returns:
            Velocity analysis result
        """
        # Mock: In production, calculate actual velocity from transaction history
        # For demo, flag high-value transactions as higher velocity risk
        
        simulated_daily_volume = transaction.amount * random.uniform(1.2, 3.0)
        
        is_high_velocity = simulated_daily_volume > self.velocity_threshold_daily
        
        result = {
            "high_velocity": is_high_velocity,
            "estimated_daily_volume": round(simulated_daily_volume, 2),
            "threshold": self.velocity_threshold_daily,
            "reasoning": ""
        }
        
        if is_high_velocity:
            result["reasoning"] = (
                f"Estimated daily volume ${simulated_daily_volume:,.2f} exceeds "
                f"threshold ${self.velocity_threshold_daily:,.2f}. "
                f"Unusual transaction velocity detected."
            )
            logger.warning(f"⚠️  High velocity: {result['reasoning']}")
        else:
            result["reasoning"] = "Transaction velocity within normal range"
        
        return result
    
    def check_geographic_risk(self, transaction: Transaction) -> dict:
        """
        Check geographic risk based on country exposure.
        
        Args:
            transaction: Current transaction
        
        Returns:
            Geographic risk analysis
        """
        sender_high_risk = transaction.sender.country in self.high_risk_countries
        receiver_high_risk = transaction.receiver.country in self.high_risk_countries
        
        is_high_risk = sender_high_risk or receiver_high_risk
        
        result = {
            "high_risk_geography": is_high_risk,
            "sender_country": transaction.sender.country,
            "receiver_country": transaction.receiver.country,
            "sender_high_risk": sender_high_risk,
            "receiver_high_risk": receiver_high_risk,
            "reasoning": ""
        }
        
        if is_high_risk:
            risk_countries = []
            if sender_high_risk:
                risk_countries.append(f"sender: {transaction.sender.country}")
            if receiver_high_risk:
                risk_countries.append(f"receiver: {transaction.receiver.country}")
            
            result["reasoning"] = (
                f"High-risk jurisdiction detected ({', '.join(risk_countries)}). "
                f"Enhanced due diligence required."
            )
            logger.warning(f"⚠️  Geographic risk: {result['reasoning']}")
        else:
            result["reasoning"] = "No high-risk jurisdictions involved"
        
        return result
    
    def analyze_patterns(self, transaction: Transaction) -> dict:
        """
        Comprehensive AML pattern analysis.
        
        Args:
            transaction: Transaction to analyze
        
        Returns:
            Complete AML pattern analysis
        """
        logger.info(f"Running AML pattern analysis for transaction {transaction.id}")
        
        structuring = self.check_structuring(transaction)
        velocity = self.check_velocity(transaction)
        geographic = self.check_geographic_risk(transaction)
        
        # Calculate composite risk score
        risk_score = 0.0
        
        if structuring["structuring_suspected"]:
            risk_score += 3.0
        if velocity["high_velocity"]:
            risk_score += 2.5
        if geographic["high_risk_geography"]:
            risk_score += 3.5
        
        # Additional risk factors
        if transaction.is_high_value:
            risk_score += 1.0
        if transaction.is_international:
            risk_score += 0.5
        
        flags = []
        if structuring["structuring_suspected"]:
            flags.append("Potential structuring detected")
        if velocity["high_velocity"]:
            flags.append("High transaction velocity")
        if geographic["high_risk_geography"]:
            flags.append("High-risk jurisdiction involved")
        
        return {
            "risk_score": min(risk_score, 10.0),  # Cap at 10
            "flags": flags,
            "structuring_analysis": structuring,
            "velocity_analysis": velocity,
            "geographic_analysis": geographic,
            "transaction_id": transaction.id
        }


# Global instance
aml_detector = AMLPatternDetector()


# Function callable by agents
def analyze_aml_patterns(transaction_dict: dict) -> dict:
    """
    Analyze transaction for AML red flags.
    
    This function is exposed to agents via function calling.
    
    Args:
        transaction_dict: Transaction data as dictionary
    
    Returns:
        AML pattern analysis results
    """
    # Note: In production with MCP, you'd deserialize transaction properly
    # For demo, we'll work with the dict directly
    
    # This is a simplified mock - in production you'd have full Transaction object
    result = {
        "risk_score": random.uniform(2.0, 8.0),
        "flags": [],
        "analysis": "AML pattern check completed"
    }
    
    amount = transaction_dict.get("amount", 0)
    
    if amount > 10000:
        result["flags"].append("High-value transaction")
        result["risk_score"] += 1.5
    
    if amount >= 9000 and amount < 10000:
        result["flags"].append("Amount near CTR threshold - possible structuring")
        result["risk_score"] += 2.0
    
    return result