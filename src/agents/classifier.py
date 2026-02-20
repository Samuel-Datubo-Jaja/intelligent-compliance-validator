"""Transaction classification agent."""

import json
from typing import Optional

from src.agents.base import BaseAgent, AgentResult
from src.models.transaction import Transaction, RiskTier
from src.utils.logging import logger


class TransactionClassifierAgent(BaseAgent):
    """
    Classifies transactions by type and risk tier.
    
    Responsibilities:
    - Determine transaction type and characteristics
    - Assign initial risk tier (LOW/MEDIUM/HIGH/CRITICAL)
    - Identify which other agents should be invoked
    - Flag obvious high-risk indicators
    """
    
    def __init__(self):
        super().__init__(name="TransactionClassifier", model="gpt-4o-mini")  # Cheaper model for classification
    
    def get_system_prompt(self) -> str:
        return """You are a financial transaction classifier specializing in compliance risk assessment.

Your role:
1. Analyze transaction details (amount, parties, countries, type)
2. Classify risk tier: LOW, MEDIUM, HIGH, or CRITICAL
3. Identify red flags that require additional scrutiny
4. Recommend which compliance checks are needed

Risk tier guidelines:
- LOW: Domestic, <$1,000, established customers, low-risk countries
- MEDIUM: Domestic, $1,000-$10,000, or international <$5,000
- HIGH: >$10,000, international, or involving sensitive jurisdictions
- CRITICAL: >$100,000, high-risk countries, or multiple red flags

Output format (JSON):
{
    "risk_tier": "LOW|MEDIUM|HIGH|CRITICAL",
    "transaction_type": "wire|ach|check|card",
    "red_flags": ["list", "of", "concerns"],
    "required_checks": ["OFAC", "AML", "RULES"],
    "reasoning": "Explanation of classification"
}"""
    
    def process(self, transaction: Transaction) -> AgentResult:
        """
        Classify transaction and determine required checks.
        
        Args:
            transaction: Transaction to classify
        
        Returns:
            AgentResult with classification details
        """
        logger.info(f"Classifying transaction {transaction.id}")
        
        # Build classification prompt
        transaction_summary = f"""
Transaction Details:
- ID: {transaction.id}
- Amount: {transaction.currency} {transaction.amount:,.2f}
- Type: {transaction.transaction_type.value}
- From: {transaction.sender.name} ({transaction.sender.country})
- To: {transaction.receiver.name} ({transaction.receiver.country})
- Description: {transaction.description or 'N/A'}
- International: {transaction.is_international}
- High Value: {transaction.is_high_value}

Classify this transaction's risk tier and identify required compliance checks.
"""
        
        messages = [
            {"role": "system", "content": self.get_system_prompt()},
            {"role": "user", "content": transaction_summary}
        ]
        
        # Call LLM
        llm_result = self._call_llm(messages, temperature=0.2)
        response_text = llm_result["response"].choices[0].message.content
        
        # Parse JSON response (strip markdown code blocks if present)
        try:
            if "```" in response_text:
                response_text = response_text.split("```")[1]
                if response_text.startswith("json"):
                    response_text = response_text[4:]
                response_text = response_text.strip()
            classification = json.loads(response_text)
        except json.JSONDecodeError:
            # Fallback if JSON parsing fails
            logger.warning(f"Failed to parse classification JSON, using fallback")
            classification = self._fallback_classification(transaction)
        
        # Extract flags
        flags = classification.get("red_flags", [])
        
        # Calculate confidence based on clarity of classification
        confidence = 0.9 if len(flags) <= 2 else 0.7
        
        # Build result
        result = AgentResult(
            agent_name=self.name,
            success=True,
            output=classification,
            reasoning=classification.get("reasoning", "Transaction classified"),
            confidence=confidence,
            flags=flags,
            processing_time_ms=0,  # Will be set by base class
            cost_usd=llm_result["cost"]
        )
        
        logger.info(
            f"Transaction {transaction.id} classified as "
            f"{classification.get('risk_tier', 'UNKNOWN')} "
            f"with {len(flags)} red flags"
        )
        
        return result
    
    def _fallback_classification(self, transaction: Transaction) -> dict:
        """
        Rule-based fallback classification if LLM fails.
        
        Args:
            transaction: Transaction to classify
        
        Returns:
            Classification dict
        """
        red_flags = []
        
        # Determine risk tier using rules
        if transaction.amount > 100000:
            risk_tier = "CRITICAL"
            red_flags.append("Very high value transaction (>$100K)")
        elif transaction.amount >= 10000:
            risk_tier = "HIGH"
            red_flags.append("High value transaction (BSA threshold)")
        elif transaction.amount >= 1000 or transaction.is_international:
            risk_tier = "MEDIUM"
        else:
            risk_tier = "LOW"
        
        if transaction.is_international:
            red_flags.append("Cross-border transaction")
        
        # High-risk countries
        high_risk = ["Syria", "Iran", "North Korea", "Cuba", "Venezuela"]
        if (transaction.sender.country in high_risk or 
            transaction.receiver.country in high_risk):
            risk_tier = "CRITICAL"
            red_flags.append(f"High-risk jurisdiction involved")
        
        return {
            "risk_tier": risk_tier,
            "transaction_type": transaction.transaction_type.value,
            "red_flags": red_flags,
            "required_checks": ["OFAC", "AML", "RULES"],
            "reasoning": "Fallback rule-based classification"
        }