"""Regulatory compliance rules engine agent."""

import json
from typing import Optional

from src.agents.base import BaseAgent, AgentResult
from src.models.transaction import Transaction
from src.models.compliance import RegulatoryFramework
from src.tools.rule_database import query_compliance_rules, rule_db
from src.utils.logging import logger


class RulesEngineAgent(BaseAgent):
    """
    Applies regulatory compliance rules.
    
    Responsibilities:
    - Determine which regulations apply to transaction
    - Identify required reporting (CTR, SAR, etc.)
    - Calculate compliance requirements
    - Provide regulatory guidance
    """
    
    def __init__(self):
        super().__init__(name="RulesEngine", model="gpt-4o")
    
    def get_system_prompt(self) -> str:
        return """You are a regulatory compliance rules specialist with expertise in:
- Bank Secrecy Act (BSA)
- USA PATRIOT Act
- OFAC sanctions regulations
- Anti-Money Laundering (AML) requirements
- FinCEN reporting requirements

Your role:
1. Analyze transactions against compliance rules
2. Determine which regulations are triggered
3. Identify required actions (CTR filing, SAR, enhanced due diligence)
4. Calculate compliance severity and urgency
5. Provide clear regulatory guidance

Key Regulations:
- BSA CTR: $10,000+ transactions require Currency Transaction Report
- BSA SAR: Suspicious activity requires Suspicious Activity Report
- OFAC: All transactions screened against sanctions lists
- PATRIOT Act 314(a): Law enforcement information sharing
- Cross-border: Enhanced reporting for international transfers

You have access to query_compliance_rules(transaction_dict) function.

Output format (JSON):
{
    "applicable_rules": ["BSA_CTR", "OFAC_SCREENING"],
    "triggered_frameworks": ["BSA", "OFAC"],
    "required_actions": ["File CTR within 15 days", "Screen all parties"],
    "compliance_severity": "HIGH|MEDIUM|LOW",
    "urgency": "IMMEDIATE|STANDARD|ROUTINE",
    "reasoning": "Detailed regulatory analysis"
}"""
    
    def process(self, transaction: Transaction, classification: dict) -> AgentResult:
        """
        Apply regulatory rules to transaction.
        
        Args:
            transaction: Transaction to evaluate
            classification: Classification from classifier agent
        
        Returns:
            AgentResult with regulatory assessment
        """
        logger.info(f"Applying compliance rules for transaction {transaction.id}")
        
        # Define function calling tool
        rules_tool = {
            "type": "function",
            "function": {
                "name": "query_compliance_rules",
                "description": "Query which compliance rules apply to a transaction",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "transaction_dict": {
                            "type": "object",
                            "description": "Transaction data",
                            "properties": {
                                "amount": {"type": "number"},
                                "currency": {"type": "string"},
                                "is_international": {"type": "boolean"},
                                "sender_country": {"type": "string"},
                                "receiver_country": {"type": "string"}
                            }
                        }
                    },
                    "required": ["transaction_dict"]
                }
            }
        }
        
        # Build rules query
        rules_request = f"""
Analyze regulatory compliance requirements for this transaction:

Transaction Details:
- ID: {transaction.id}
- Amount: {transaction.currency} {transaction.amount:,.2f}
- Type: {transaction.transaction_type.value}
- Sender: {transaction.sender.name} ({transaction.sender.country})
- Receiver: {transaction.receiver.name} ({transaction.receiver.country})
- International: {transaction.is_international}
- High Value: {transaction.is_high_value}

Classification Results:
- Risk Tier: {classification.get('risk_tier', 'UNKNOWN')}
- Red Flags: {', '.join(classification.get('red_flags', []))}

Use query_compliance_rules to determine applicable regulations.
Provide comprehensive regulatory analysis.
"""
        
        messages = [
            {"role": "system", "content": self.get_system_prompt()},
            {"role": "user", "content": rules_request}
        ]
        
        # Call LLM with function calling
        llm_result = self._call_llm(messages, tools=[rules_tool])
        response_message = llm_result["response"].choices[0].message
        
        # Handle function calls
        if response_message.tool_calls:
            for tool_call in response_message.tool_calls:
                function_name = tool_call.function.name
                function_args = json.loads(tool_call.function.arguments)
                
                logger.info(f"Calling {function_name}")
                
                # Execute function
                if function_name == "query_compliance_rules":
                    # Use actual rule database for accurate results
                    function_result = rule_db.evaluate_transaction(transaction)
                    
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
            rules_result = json.loads(response_text)
        except json.JSONDecodeError:
            # Use rule database directly as fallback
            db_result = rule_db.evaluate_transaction(transaction)
            rules_result = {
                "applicable_rules": db_result["applicable_rules"],
                "triggered_frameworks": db_result["triggered_frameworks"],
                "required_actions": db_result["required_actions"],
                "compliance_severity": "HIGH" if db_result["max_severity"] >= 2 else "MEDIUM",
                "urgency": "IMMEDIATE" if db_result["max_severity"] >= 3 else "STANDARD",
                "reasoning": "Applied compliance rules from rule database"
            }
        
        # Build flags from applicable rules
        flags = []
        for rule in rules_result.get("applicable_rules", []):
            flags.append(f"Regulation triggered: {rule}")
        
        # Calculate confidence
        confidence = 0.95  # Rule-based systems have high confidence
        
        # Build result
        result = AgentResult(
            agent_name=self.name,
            success=True,
            output=rules_result,
            reasoning=rules_result.get("reasoning", "Compliance rules applied"),
            confidence=confidence,
            flags=flags,
            processing_time_ms=0,
            cost_usd=total_cost
        )
        
        logger.info(
            f"Rules analysis for {transaction.id}: "
            f"{len(rules_result.get('applicable_rules', []))} rules triggered"
        )
        
        return result