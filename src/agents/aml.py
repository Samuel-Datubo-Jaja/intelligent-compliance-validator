"""AML pattern detection agent."""

import json
from typing import Optional

from src.agents.base import BaseAgent, AgentResult
from src.models.transaction import Transaction
from src.tools.aml_patterns import analyze_aml_patterns
from src.utils.logging import logger


class AMLDetectionAgent(BaseAgent):
    """
    Detects Anti-Money Laundering (AML) red flags.
    
    Responsibilities:
    - Identify structuring patterns (transactions just under $10K threshold)
    - Detect unusual transaction velocity
    - Flag high-risk jurisdiction involvement
    - Calculate composite AML risk score
    """
    
    def __init__(self):
        super().__init__(name="AMLDetection", model="gpt-4o")
    
    def get_system_prompt(self) -> str:
        return """You are an Anti-Money Laundering (AML) compliance specialist.

Your role:
1. Analyze transactions for money laundering red flags
2. Detect structuring (breaking large amounts into smaller transactions)
3. Identify unusual transaction patterns and velocity
4. Assess geographic risk (high-risk jurisdictions)
5. Calculate AML risk score (0-10 scale)

Key AML Red Flags:
- Structuring: Multiple transactions just under $10,000 threshold
- High velocity: Unusual volume/frequency for customer profile
- High-risk countries: Syria, Iran, North Korea, Cuba, Venezuela, etc.
- Round-number amounts: $9,000, $9,500 (avoiding CTR)
- No clear business purpose
- Complex transaction chains

You have access to analyze_aml_patterns(transaction_dict) function.

Output format (JSON):
{
    "aml_risk_score": 7.5,
    "risk_level": "HIGH",
    "red_flags": ["list", "of", "concerns"],
    "structuring_suspected": true,
    "recommended_action": "HOLD|SAR_FILING|PROCEED",
    "reasoning": "Detailed explanation"
}"""
    
    def process(self, transaction: Transaction) -> AgentResult:
        """
        Analyze transaction for AML red flags.
        
        Args:
            transaction: Transaction to analyze
        
        Returns:
            AgentResult with AML assessment
        """
        logger.info(f"Running AML analysis for transaction {transaction.id}")
        
        # Define function calling tool
        aml_tool = {
            "type": "function",
            "function": {
                "name": "analyze_aml_patterns",
                "description": "Analyze transaction for AML patterns and red flags",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "transaction_dict": {
                            "type": "object",
                            "description": "Transaction data as dictionary",
                            "properties": {
                                "amount": {"type": "number"},
                                "currency": {"type": "string"},
                                "sender_country": {"type": "string"},
                                "receiver_country": {"type": "string"},
                                "is_international": {"type": "boolean"}
                            }
                        }
                    },
                    "required": ["transaction_dict"]
                }
            }
        }
        
        # Build analysis prompt
        analysis_request = f"""
Analyze this transaction for AML red flags:

Transaction ID: {transaction.id}
Amount: {transaction.currency} {transaction.amount:,.2f}
Type: {transaction.transaction_type.value}

Sender:
- Name: {transaction.sender.name}
- Country: {transaction.sender.country}
- Account: {transaction.sender.account_id}

Receiver:
- Name: {transaction.receiver.name}
- Country: {transaction.receiver.country}
- Account: {transaction.receiver.account_id}

Transaction Characteristics:
- International: {transaction.is_international}
- High Value (>$10K): {transaction.is_high_value}
- Description: {transaction.description or 'Not provided'}

Use the analyze_aml_patterns function to check for suspicious patterns.
Provide comprehensive AML risk assessment.
"""
        
        messages = [
            {"role": "system", "content": self.get_system_prompt()},
            {"role": "user", "content": analysis_request}
        ]
        
        # Call LLM with function calling
        llm_result = self._call_llm(messages, tools=[aml_tool])
        response_message = llm_result["response"].choices[0].message
        
        # Handle function calls
        if response_message.tool_calls:
            for tool_call in response_message.tool_calls:
                function_name = tool_call.function.name
                function_args = json.loads(tool_call.function.arguments)
                
                logger.info(f"Calling {function_name}")
                
                # Execute function
                if function_name == "analyze_aml_patterns":
                    # Prepare transaction dict
                    transaction_dict = {
                        "amount": transaction.amount,
                        "currency": transaction.currency,
                        "sender_country": transaction.sender.country,
                        "receiver_country": transaction.receiver.country,
                        "is_international": transaction.is_international
                    }
                    function_result = analyze_aml_patterns(transaction_dict)
                    
                    # Add to conversation
                    messages.append({
                        "role": "assistant",
                        "content": None,
                        "tool_calls": [tool_call]
                    })
                    
                    messages.append({
                        "role": "tool",
                        "tool_call_id": tool_call.id,
                        "content": json.dumps(function_result)
                    })
            
            # Get final response
            final_result = self._call_llm(messages)
            response_text = final_result["response"].choices[0].message.content
            total_cost = llm_result["cost"] + final_result["cost"]
        else:
            response_text = response_message.content
            total_cost = llm_result["cost"]
        
        # Parse response
        try:
            aml_result = json.loads(response_text)
        except json.JSONDecodeError:
            # Fallback
            aml_result = self._fallback_aml_analysis(transaction)
        
        # Extract flags
        flags = aml_result.get("red_flags", [])
        risk_score = aml_result.get("aml_risk_score", 5.0)
        
        # Calculate confidence
        confidence = 0.85 if risk_score < 7.0 else 0.75
        
        # Build result
        result = AgentResult(
            agent_name=self.name,
            success=True,
            output=aml_result,
            reasoning=aml_result.get("reasoning", "AML analysis completed"),
            confidence=confidence,
            flags=flags,
            processing_time_ms=0,
            cost_usd=total_cost
        )
        
        logger.info(
            f"AML analysis for {transaction.id}: "
            f"Risk score {risk_score:.1f}, {len(flags)} red flags"
        )
        
        return result
    
    def _fallback_aml_analysis(self, transaction: Transaction) -> dict:
        """
        Rule-based fallback AML analysis.
        
        Args:
            transaction: Transaction to analyze
        
        Returns:
            AML analysis dict
        """
        risk_score = 0.0
        red_flags = []
        
        # Check structuring
        if 9000 <= transaction.amount < 10000:
            risk_score += 3.0
            red_flags.append("Amount near $10K CTR threshold - possible structuring")
        
        # Check high value
        if transaction.amount >= 10000:
            risk_score += 1.5
            red_flags.append("High-value transaction (>$10K)")
        
        # Check geography
        high_risk_countries = ["Syria", "Iran", "North Korea", "Cuba", "Venezuela"]
        if (transaction.sender.country in high_risk_countries or 
            transaction.receiver.country in high_risk_countries):
            risk_score += 3.5
            red_flags.append("High-risk jurisdiction involved")
        
        # Determine risk level
        if risk_score >= 7.0:
            risk_level = "HIGH"
            action = "HOLD"
        elif risk_score >= 4.0:
            risk_level = "MEDIUM"
            action = "REVIEW"
        else:
            risk_level = "LOW"
            action = "PROCEED"
        
        return {
            "aml_risk_score": min(risk_score, 10.0),
            "risk_level": risk_level,
            "red_flags": red_flags,
            "structuring_suspected": 9000 <= transaction.amount < 10000,
            "recommended_action": action,
            "reasoning": "Rule-based AML analysis"
        }