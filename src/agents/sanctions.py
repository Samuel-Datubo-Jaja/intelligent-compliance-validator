"""OFAC sanctions screening agent."""

import json
from typing import Optional

from src.agents.base import BaseAgent, AgentResult
from src.models.transaction import Transaction
from src.tools.ofac_api import check_ofac_sanctions
from src.utils.logging import logger


class SanctionsScreeningAgent(BaseAgent):
    """
    Screens parties against OFAC sanctions lists.
    
    Responsibilities:
    - Check sender, receiver, and intermediaries against OFAC SDN list
    - Perform fuzzy name matching for potential matches
    - Block transactions with confirmed matches
    - Flag potential matches for manual review
    """
    
    def __init__(self):
        super().__init__(name="SanctionsScreening", model="gpt-4o")
    
    def get_system_prompt(self) -> str:
        return """You are an OFAC sanctions screening specialist.

Your role:
1. Screen ALL parties in a transaction against OFAC sanctions lists
2. Analyze screening results for potential matches
3. Determine if transaction should be BLOCKED, FLAGGED, or CLEARED
4. Explain reasoning clearly for audit trail

OFAC Screening Rules:
- ANY confirmed match = IMMEDIATE BLOCK + report to OFAC
- Potential matches (fuzzy) = FLAG for manual review
- No matches = CLEAR to proceed
- Screen: sender, receiver, intermediary banks, beneficial owners

You have access to check_ofac_sanctions(entity_name) function.

Output format (JSON):
{
    "decision": "BLOCKED|FLAGGED|CLEARED",
    "sender_status": "match|potential|clear",
    "receiver_status": "match|potential|clear",
    "matches_found": [],
    "confidence": 0.95,
    "reasoning": "Explanation"
}"""
    
    def process(self, transaction: Transaction) -> AgentResult:
        """
        Screen transaction parties against OFAC lists.
        
        Args:
            transaction: Transaction to screen
        
        Returns:
            AgentResult with screening decision
        """
        logger.info(f"Screening OFAC sanctions for transaction {transaction.id}")
        
        # Define function calling tool
        ofac_tool = {
            "type": "function",
            "function": {
                "name": "check_ofac_sanctions",
                "description": "Check if entity is on OFAC sanctions list",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "entity_name": {
                            "type": "string",
                            "description": "Name of entity to check"
                        }
                    },
                    "required": ["entity_name"]
                }
            }
        }
        
        # Build screening prompt
        screening_request = f"""
Screen this transaction for OFAC sanctions:

Transaction ID: {transaction.id}
Sender: {transaction.sender.name} (Country: {transaction.sender.country})
Receiver: {transaction.receiver.name} (Country: {transaction.receiver.country})
Amount: {transaction.currency} {transaction.amount:,.2f}

Use the check_ofac_sanctions function to screen both sender and receiver.
Provide your analysis and decision.
"""
        
        messages = [
            {"role": "system", "content": self.get_system_prompt()},
            {"role": "user", "content": screening_request}
        ]
        
        # Call LLM with function calling
        llm_result = self._call_llm(messages, tools=[ofac_tool])
        response_message = llm_result["response"].choices[0].message
        
        # Handle function calls
        tool_results = []
        if response_message.tool_calls:
            for tool_call in response_message.tool_calls:
                function_name = tool_call.function.name
                function_args = json.loads(tool_call.function.arguments)
                
                logger.info(f"Calling {function_name} with args: {function_args}")
                
                # Execute function
                if function_name == "check_ofac_sanctions":
                    function_result = check_ofac_sanctions(**function_args)
                    tool_results.append(function_result)
                    
                    # Add function result to conversation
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
            
            # Get final response after function calls
            final_result = self._call_llm(messages)
            response_text = final_result["response"].choices[0].message.content
            total_cost = llm_result["cost"] + final_result["cost"]
        else:
            response_text = response_message.content
            total_cost = llm_result["cost"]
        
        # Parse response
        try:
            screening_result = json.loads(response_text)
        except json.JSONDecodeError:
            # Fallback based on tool results
            screening_result = self._fallback_screening(tool_results)
        
        # Determine flags
        flags = []
        decision = screening_result.get("decision", "FLAGGED")
        
        if decision == "BLOCKED":
            flags.append("OFAC MATCH - TRANSACTION BLOCKED")
        elif decision == "FLAGGED":
            flags.append("Potential OFAC match - manual review required")
        
        if screening_result.get("matches_found"):
            for match in screening_result["matches_found"]:
                flags.append(f"Sanction match: {match}")
        
        # Build result
        result = AgentResult(
            agent_name=self.name,
            success=True,
            output=screening_result,
            reasoning=screening_result.get("reasoning", "OFAC screening completed"),
            confidence=screening_result.get("confidence", 0.95),
            flags=flags,
            processing_time_ms=0,
            cost_usd=total_cost
        )
        
        logger.info(
            f"OFAC screening for {transaction.id}: {decision} "
            f"({len(flags)} flags)"
        )
        
        return result
    
    def _fallback_screening(self, tool_results: list[dict]) -> dict:
        """
        Fallback screening decision based on tool results.
        
        Args:
            tool_results: Results from OFAC checks
        
        Returns:
            Screening decision dict
        """
        blocked = any(r.get("match_found", False) for r in tool_results)
        
        if blocked:
            return {
                "decision": "BLOCKED",
                "sender_status": "match",
                "receiver_status": "match",
                "matches_found": [r.get("entity_checked") for r in tool_results if r.get("match_found")],
                "confidence": 0.99,
                "reasoning": "OFAC sanctions match detected - transaction must be blocked"
            }
        else:
            return {
                "decision": "CLEARED",
                "sender_status": "clear",
                "receiver_status": "clear",
                "matches_found": [],
                "confidence": 0.95,
                "reasoning": "No OFAC sanctions matches found"
            }