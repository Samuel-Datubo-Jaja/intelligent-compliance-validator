"""Main orchestrator - coordinates all compliance agents."""

import asyncio
import time
from datetime import datetime, timezone
from typing import Optional

from src.agents.classifier import TransactionClassifierAgent
from src.agents.sanctions import SanctionsScreeningAgent
from src.agents.aml import AMLDetectionAgent
from src.agents.rules import RulesEngineAgent
from src.agents.decision import DecisionSynthesisAgent
from src.models.transaction import Transaction
from src.models.compliance import ComplianceResult, ComplianceDecision, AgentResponse
from src.utils.observability import observe, langfuse_context
from src.utils.logging import logger


class ComplianceOrchestrator:
    """
    Orchestrates multi-agent compliance validation workflow.
    
    Architecture:
    1. Classification (sequential) - determines transaction type and risk
    2. Parallel Checks (concurrent):
       - OFAC sanctions screening
       - AML pattern detection
       - Regulatory rules application
    3. Decision Synthesis (sequential) - final compliance decision
    
    This architecture balances:
    - Speed: Parallel execution of independent checks
    - Accuracy: Sequential steps where order matters
    - Explainability: Clear agent responsibilities
    """
    
    def __init__(self):
        """Initialize all agents."""
        logger.info("Initializing Compliance Orchestrator")
        
        # Initialize agents
        self.classifier = TransactionClassifierAgent()
        self.sanctions_screener = SanctionsScreeningAgent()
        self.aml_detector = AMLDetectionAgent()
        self.rules_engine = RulesEngineAgent()
        self.decision_maker = DecisionSynthesisAgent()
        
        logger.info("✅ All agents initialized")
    
    @observe(name="compliance_validation")
    async def validate_async(self, transaction: Transaction) -> ComplianceResult:
        """
        Async validation for concurrent agent execution.
        
        Args:
            transaction: Transaction to validate
        
        Returns:
            ComplianceResult with final decision
        """
        start_time = time.time()
        
        logger.info(f"🚀 Starting compliance validation for transaction {transaction.id}")
        logger.info(
            f"   Amount: {transaction.currency} {transaction.amount:,.2f} | "
            f"From: {transaction.sender.country} | To: {transaction.receiver.country}"
        )
        
        try:
            # STEP 1: Classification (Sequential)
            logger.info("📋 Step 1/4: Classifying transaction...")
            classification_result = self.classifier.execute(transaction=transaction)
            
            if not classification_result.success:
                raise Exception(f"Classification failed: {classification_result.error}")
            
            # STEP 2: Parallel Compliance Checks
            logger.info("🔍 Step 2/4: Running parallel compliance checks...")
            logger.info("   ├─ OFAC sanctions screening")
            logger.info("   ├─ AML pattern detection")
            logger.info("   └─ Regulatory rules application")
            
            # Execute agents in parallel
            sanctions_task = asyncio.create_task(
                asyncio.to_thread(
                    self.sanctions_screener.execute,
                    transaction=transaction
                )
            )
            
            aml_task = asyncio.create_task(
                asyncio.to_thread(
                    self.aml_detector.execute,
                    transaction=transaction
                )
            )
            
            rules_task = asyncio.create_task(
                asyncio.to_thread(
                    self.rules_engine.execute,
                    transaction=transaction,
                    classification=classification_result.output
                )
            )
            
            # Wait for all parallel tasks
            sanctions_result, aml_result, rules_result = await asyncio.gather(
                sanctions_task,
                aml_task,
                rules_task
            )
            
            # Check if any parallel task failed
            if not all([sanctions_result.success, aml_result.success, rules_result.success]):
                failed_agents = []
                if not sanctions_result.success:
                    failed_agents.append("SanctionsScreening")
                if not aml_result.success:
                    failed_agents.append("AMLDetection")
                if not rules_result.success:
                    failed_agents.append("RulesEngine")
                
                raise Exception(f"Agent(s) failed: {', '.join(failed_agents)}")
            
            # STEP 3: Decision Synthesis (Sequential)
            logger.info("⚖️  Step 3/4: Synthesizing final decision...")
            decision_result = self.decision_maker.execute(
                transaction=transaction,
                classification_result=classification_result,
                sanctions_result=sanctions_result,
                aml_result=aml_result,
                rules_result=rules_result
            )
            
            if not decision_result.success:
                raise Exception(f"Decision synthesis failed: {decision_result.error}")
            
            # STEP 4: Build Final Result
            logger.info("📊 Step 4/4: Building compliance result...")
            
            # Extract decision
            decision_output = decision_result.output
            decision_str = decision_output.get("decision", "HOLD")
            
            # Map to ComplianceDecision enum
            decision_map = {
                "APPROVE": ComplianceDecision.APPROVE,
                "HOLD": ComplianceDecision.HOLD,
                "REJECT": ComplianceDecision.REJECT,
                "MANUAL_REVIEW": ComplianceDecision.MANUAL_REVIEW
            }
            final_decision = decision_map.get(decision_str, ComplianceDecision.HOLD)
            
            # Aggregate all flags
            all_flags = list(set(decision_result.flags))  # Deduplicate
            
            # Calculate total processing time
            total_time_ms = int((time.time() - start_time) * 1000)
            
            # Build agent responses for audit trail
            agent_responses = [
                AgentResponse(
                    agent_name=r.agent_name,
                    decision=str(r.output.get("decision", "N/A")) if isinstance(r.output, dict) else "N/A",
                    confidence=r.confidence,
                    flags=r.flags,
                    reasoning=r.reasoning,
                    processing_time_ms=r.processing_time_ms,
                    cost_usd=r.cost_usd
                )
                for r in [classification_result, sanctions_result, aml_result, rules_result, decision_result]
            ]
            
            # Extract recommended actions
            recommended_actions = decision_output.get("recommended_actions", [])
            if rules_result.output.get("required_actions"):
                recommended_actions.extend(rules_result.output["required_actions"])
            recommended_actions = list(set(recommended_actions))  # Deduplicate
            
            # Build compliance result
            compliance_result = ComplianceResult(
                transaction_id=transaction.id,
                decision=final_decision,
                risk_score=decision_output.get("composite_risk_score", 5.0),
                confidence=decision_output.get("confidence", 0.85),
                flags=all_flags,
                regulations_triggered=[],  # Will be populated from rules_result
                recommended_actions=recommended_actions,
                agent_responses=agent_responses,
                audit_trail_id=langfuse_context.get_current_trace_id() or "",
                requires_human_review=decision_output.get("requires_human_review", False),
                total_processing_time_ms=total_time_ms,
                total_cost_usd=sum(r.cost_usd for r in agent_responses),
                timestamp=datetime.now(timezone.utc)
            )
            
            # Log final result
            decision_emoji = {
                ComplianceDecision.APPROVE: "✅",
                ComplianceDecision.HOLD: "⏸️",
                ComplianceDecision.REJECT: "🚫",
                ComplianceDecision.MANUAL_REVIEW: "👤"
            }
            
            logger.info("")
            logger.info("=" * 80)
            logger.info(f"{decision_emoji.get(final_decision, '❓')} COMPLIANCE VALIDATION COMPLETE")
            logger.info("=" * 80)
            logger.info(f"Transaction ID: {transaction.id}")
            logger.info(f"Decision: {final_decision.value.upper()}")
            logger.info(f"Risk Score: {compliance_result.risk_score:.1f}/10")
            logger.info(f"Confidence: {compliance_result.confidence:.0%}")
            logger.info(f"Flags: {len(all_flags)}")
            logger.info(f"Processing Time: {total_time_ms}ms")
            logger.info(f"Total Cost: ${compliance_result.total_cost_usd:.4f}")
            logger.info("=" * 80)
            logger.info("")
            
            return compliance_result
            
        except Exception as e:
            logger.error(f"❌ Compliance validation failed: {str(e)}")
            raise
    
    def validate(self, transaction: Transaction) -> ComplianceResult:
        """
        Synchronous validation wrapper.
        
        Args:
            transaction: Transaction to validate
        
        Returns:
            ComplianceResult
        """
        return asyncio.run(self.validate_async(transaction))