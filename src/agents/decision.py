"""Decision synthesis agent - final compliance decision maker."""

import json
from typing import Optional

from src.agents.base import BaseAgent, AgentResult
from src.models.transaction import Transaction
from src.models.compliance import ComplianceDecision
from src.utils.logging import logger


class DecisionSynthesisAgent(BaseAgent):
    """
    Synthesizes all agent outputs into final compliance decision.
    
    Responsibilities:
    - Aggregate findings from all agents
    - Calculate composite risk score
    - Make final APPROVE/HOLD/REJECT decision
    - Generate comprehensive compliance report
    - Determine if human review required
    """
    
    def __init__(self):
        super().__init__(name="DecisionSynthesis", model="gpt-4o")
    
    def get_system_prompt(self) -> str:
        return """You are the senior compliance decision maker with authority to approve, hold, or reject transactions.

Your role:
1. Synthesize findings from all compliance agents (Classification, OFAC, AML, Rules)
2. Calculate composite risk score (0-10)
3. Make final decision: APPROVE, HOLD, REJECT, or MANUAL_REVIEW
4. Generate comprehensive audit trail
5. Provide clear, actionable recommendations

Decision Criteria:
- APPROVE: Risk score <3.0, no red flags, all checks clear
- HOLD: Risk score 3.0-6.9, some concerns, requires senior review
- REJECT: Risk score >=7.0, OFAC match, or critical violation
- MANUAL_REVIEW: Ambiguous cases, conflicting signals, edge cases

Consider:
- OFAC matches = IMMEDIATE BLOCK (no exceptions)
- High AML risk + high-risk country = HOLD minimum
- Multiple red flags = escalate to human review
- Regulatory violations = must address before approval

Output format (JSON):
{
    "decision": "APPROVE|HOLD|REJECT|MANUAL_REVIEW",
    "composite_risk_score": 7.5,
    "confidence": 0.85,
    "key_findings": ["Critical finding 1", "Finding 2"],
    "recommended_actions": ["Action 1", "Action 2"],
    "requires_human_review": true,
    "reasoning": "Comprehensive decision rationale"
}"""
    
    def process(
        self,
        transaction: Transaction,
        classification_result: AgentResult,
        sanctions_result: AgentResult,
        aml_result: AgentResult,
        rules_result: AgentResult
    ) -> AgentResult:
        """
        Synthesize all agent results into final decision.
        
        Args:
            transaction: Transaction being evaluated
            classification_result: Output from classifier agent
            sanctions_result: Output from sanctions agent
            aml_result: Output from AML agent
            rules_result: Output from rules agent
        
        Returns:
            AgentResult with final compliance decision
        """
        logger.info(f"Synthesizing final decision for transaction {transaction.id}")
        
        # Aggregate all findings
        synthesis_request = f"""
Synthesize final compliance decision for this transaction:

Transaction: {transaction.id} - {transaction.currency} {transaction.amount:,.2f}
From: {transaction.sender.name} ({transaction.sender.country})
To: {transaction.receiver.name} ({transaction.receiver.country})

AGENT FINDINGS:

1. CLASSIFICATION:
Risk Tier: {classification_result.output.get('risk_tier')}
Red Flags: {classification_result.flags}
Reasoning: {classification_result.reasoning}

2. OFAC SANCTIONS SCREENING:
Decision: {sanctions_result.output.get('decision')}
Flags: {sanctions_result.flags}
Confidence: {sanctions_result.confidence:.2f}
Reasoning: {sanctions_result.reasoning}

3. AML PATTERN DETECTION:
Risk Score: {aml_result.output.get('aml_risk_score', 0):.1f}/10
Risk Level: {aml_result.output.get('risk_level')}
Red Flags: {aml_result.flags}
Reasoning: {aml_result.reasoning}

4. REGULATORY RULES:
Applicable Rules: {rules_result.output.get('applicable_rules', [])}
Required Actions: {rules_result.output.get('required_actions', [])}
Severity: {rules_result.output.get('compliance_severity')}
Reasoning: {rules_result.reasoning}

Provide your final compliance decision with comprehensive reasoning.
"""
        
        messages = [
            {"role": "system", "content": self.get_system_prompt()},
            {"role": "user", "content": synthesis_request}
        ]
        
        # Call LLM for synthesis
        llm_result = self._call_llm(messages, temperature=0.2)
        response_text = llm_result["response"].choices[0].message.content
        
        # Parse response
        try:
            decision_result = json.loads(response_text)
        except json.JSONDecodeError:
            # Fallback decision based on agent outputs
            decision_result = self._fallback_decision(
                classification_result,
                sanctions_result,
                aml_result,
                rules_result
            )
        
        # Aggregate all flags
        all_flags = []
        all_flags.extend(classification_result.flags)
        all_flags.extend(sanctions_result.flags)
        all_flags.extend(aml_result.flags)
        all_flags.extend(rules_result.flags)
        
        # Add decision-specific flags
        decision = decision_result.get("decision", "HOLD")
        if decision == "REJECT":
            all_flags.append("🚫 TRANSACTION REJECTED")
        elif decision == "HOLD":
            all_flags.append("⏸️ TRANSACTION ON HOLD")
        elif decision == "MANUAL_REVIEW":
            all_flags.append("👤 MANUAL REVIEW REQUIRED")
        
        # Calculate total cost
        total_cost = (
            classification_result.cost_usd +
            sanctions_result.cost_usd +
            aml_result.cost_usd +
            rules_result.cost_usd +
            llm_result["cost"]
        )
        
        # Build result
        result = AgentResult(
            agent_name=self.name,
            success=True,
            output=decision_result,
            reasoning=decision_result.get("reasoning", "Final compliance decision"),
            confidence=decision_result.get("confidence", 0.85),
            flags=all_flags,
            processing_time_ms=0,
            cost_usd=total_cost
        )
        
        logger.info(
            f"Final decision for {transaction.id}: {decision} "
            f"(risk score: {decision_result.get('composite_risk_score', 0):.1f})"
        )
        
        return result
    
    def _fallback_decision(
        self,
        classification: AgentResult,
        sanctions: AgentResult,
        aml: AgentResult,
        rules: AgentResult
    ) -> dict:
        """
        Rule-based fallback decision if LLM synthesis fails.
        
        Args:
            classification, sanctions, aml, rules: Agent results
        
        Returns:
            Decision dict
        """
        # Check for automatic rejection conditions
        if sanctions.output.get("decision") == "BLOCKED":
            return {
                "decision": "REJECT",
                "composite_risk_score": 10.0,
                "confidence": 0.99,
                "key_findings": ["OFAC sanctions match - immediate block required"],
                "recommended_actions": ["Block transaction", "Report to OFAC", "File SAR"],
                "requires_human_review": False,
                "reasoning": "Automatic rejection due to OFAC sanctions match"
            }
        
        # Calculate composite risk score
        risk_tier_scores = {"LOW": 2.0, "MEDIUM": 4.0, "HIGH": 7.0, "CRITICAL": 9.0}
        classification_score = risk_tier_scores.get(
            classification.output.get("risk_tier", "MEDIUM"),
            5.0
        )
        aml_score = aml.output.get("aml_risk_score", 5.0)
        
        # Weight: 40% classification, 60% AML
        composite_score = (0.4 * classification_score) + (0.6 * aml_score)
        
        # Determine decision
        if composite_score >= 7.0:
            decision = "HOLD"
            requires_review = True
        elif composite_score >= 3.0:
            decision = "HOLD"
            requires_review = True
        else:
            decision = "APPROVE"
            requires_review = False
        
        # Override if too many flags
        total_flags = len(classification.flags) + len(sanctions.flags) + len(aml.flags)
        if total_flags >= 5:
            decision = "HOLD"
            requires_review = True
        
        return {
            "decision": decision,
            "composite_risk_score": round(composite_score, 1),
            "confidence": 0.80,
            "key_findings": classification.flags + aml.flags,
            "recommended_actions": rules.output.get("required_actions", []),
            "requires_human_review": requires_review,
            "reasoning": f"Rule-based decision: Composite risk score {composite_score:.1f}"
        }