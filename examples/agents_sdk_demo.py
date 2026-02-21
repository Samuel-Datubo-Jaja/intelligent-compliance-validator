"""
OpenAI Agents SDK Demo — Compliance Validation

This demonstrates the same compliance use case using the OpenAI Agents SDK
instead of the raw OpenAI SDK used in the main system.

ARCHITECTURAL DIFFERENCE:
- Main system (src/orchestrator.py): 5 specialised agents, custom parallel
  orchestration, manual tool call handling, full cost/timing control.
- This demo: SDK manages the agent loop automatically. Simpler to write,
  but less control over parallelism, cost tracking, and observability.

WHEN TO USE THE SDK:
- Rapid prototyping
- Single-agent workflows
- When you don't need custom parallel execution

WHEN TO USE RAW SDK (like our main system):
- Multi-agent parallel orchestration
- Fine-grained cost and latency tracking
- Enterprise observability requirements (Langfuse integration)
- Production compliance systems where auditability is mandatory
"""

import asyncio
import json
import os
from datetime import datetime, timezone

from dotenv import load_dotenv
from openai import AsyncAzureOpenAI, AsyncOpenAI

from agents import Agent, Runner, function_tool, set_tracing_disabled
from agents.models.openai_chatcompletions import OpenAIChatCompletionsModel

from src.tools.ofac_api import check_ofac_sanctions as _check_ofac
from src.tools.aml_patterns import analyze_aml_patterns as _analyze_aml
from src.tools.rule_database import query_compliance_rules as _query_rules
from src.utils.observability import observe, langfuse_context
from src.utils.logging import logger

load_dotenv()


# ─────────────────────────────────────────────
# Configure LLM client (Azure or OpenAI)
# ─────────────────────────────────────────────

def _setup_model() -> OpenAIChatCompletionsModel:
    """
    Configure the LLM model for the Agents SDK.

    The SDK defaults to OpenAI's /responses endpoint which Azure does not
    support yet. We explicitly use OpenAIChatCompletionsModel to force
    the SDK to use the standard /chat/completions endpoint compatible
    with Azure OpenAI.

    We also disable SDK tracing since we use Langfuse for observability.
    """
    set_tracing_disabled(True)  # Use Langfuse instead of OpenAI tracing

    provider = os.getenv("LLM_PROVIDER", "openai")

    if provider == "azure":
        client = AsyncAzureOpenAI(
            api_key=os.getenv("AZURE_OPENAI_API_KEY"),
            azure_endpoint=os.getenv("AZURE_OPENAI_ENDPOINT"),
            api_version=os.getenv("AZURE_OPENAI_API_VERSION", "2024-02-01"),
        )
        deployment = os.getenv("AZURE_OPENAI_DEPLOYMENT", "gpt-4o")
        print(f"Using Azure OpenAI — deployment: {deployment}")
    else:
        client = AsyncOpenAI(api_key=os.getenv("OPENAI_API_KEY"))
        deployment = "gpt-4o"
        print("Using OpenAI directly")

    return OpenAIChatCompletionsModel(model=deployment, openai_client=client)


# ─────────────────────────────────────────────
# Tools — reuse existing tool functions
# ─────────────────────────────────────────────

@function_tool
@observe(name="sdk-tool:check_ofac_sanctions")
def check_ofac_sanctions(entity_name: str) -> str:
    """
    Check an entity name against the OFAC sanctions list.
    Returns match status and any sanctions matches found.

    Args:
        entity_name: Full name of the individual or organisation to check
    """
    logger.info(f"[SDK] OFAC check: {entity_name}")
    result = _check_ofac(entity_name)
    langfuse_context.update_current_observation(
        output=result,
        metadata={"entity": entity_name, "match_found": result.get("match_found")}
    )
    return json.dumps(result)


@function_tool
@observe(name="sdk-tool:analyze_aml_patterns")
def analyze_aml_patterns(
    transaction_id: str,
    amount: float,
    sender_country: str,
    receiver_country: str,
    transaction_type: str
) -> str:
    """
    Analyse a transaction for Anti-Money Laundering patterns.
    Detects structuring, high-risk jurisdictions, and velocity anomalies.

    Args:
        transaction_id: Unique transaction identifier
        amount: Transaction amount in USD
        sender_country: Country of the sending party
        receiver_country: Country of the receiving party
        transaction_type: Type of transaction (wire, ach, etc.)
    """
    result = _analyze_aml({
        "transaction_id": transaction_id,
        "amount": amount,
        "sender_country": sender_country,
        "receiver_country": receiver_country,
        "transaction_type": transaction_type,
    })
    logger.info(f"[SDK] AML risk score: {result.get('risk_score')}")
    langfuse_context.update_current_observation(
        output=result,
        metadata={"risk_score": result.get("risk_score"), "flags": result.get("flags", [])}
    )
    return json.dumps(result)


@function_tool
@observe(name="sdk-tool:query_compliance_rules")
def query_compliance_rules(
    amount: float,
    is_international: bool,
    sender_country: str,
    receiver_country: str
) -> str:
    """
    Query which regulatory compliance rules apply to a transaction.
    Covers BSA, OFAC, PATRIOT Act, and FinCEN requirements.

    Args:
        amount: Transaction amount in USD
        is_international: Whether the transaction crosses borders
        sender_country: Sender's country
        receiver_country: Receiver's country
    """
    result = _query_rules({
        "amount": amount,
        "is_international": is_international,
        "sender_country": sender_country,
        "receiver_country": receiver_country,
    })
    logger.info(f"[SDK] Rules triggered: {result.get('applicable_rules')}")
    langfuse_context.update_current_observation(
        output=result,
        metadata={"rules": result.get("applicable_rules", [])}
    )
    return json.dumps(result)


# ─────────────────────────────────────────────
# Agent Definition
# ─────────────────────────────────────────────

COMPLIANCE_INSTRUCTIONS = """You are a financial transaction compliance officer with expertise in:
- OFAC sanctions screening
- Anti-Money Laundering (AML) detection
- Bank Secrecy Act (BSA) regulations
- USA PATRIOT Act requirements

Your task:
1. Use check_ofac_sanctions to screen both sender and receiver
2. Use analyze_aml_patterns to detect money laundering indicators
3. Use query_compliance_rules to identify applicable regulations
4. Synthesise findings into a final compliance decision

Decision options:
- APPROVE: Low risk, no red flags
- HOLD: Moderate risk, requires human review
- REJECT: High risk or sanctions match, block transaction

Always explain your reasoning and list specific regulatory requirements triggered."""


@observe(name="sdk-compliance-validation")
async def run_compliance_check(transaction: dict) -> None:
    """Run compliance check using OpenAI Agents SDK with Langfuse observability."""

    langfuse_context.update_current_trace(
        name="sdk-compliance-validation",
        input=transaction,
        metadata={
            "approach": "openai-agents-sdk",
            "transaction_id": transaction["id"],
            "amount": transaction["amount"],
            "route": f"{transaction['sender_country']} → {transaction['receiver_country']}",
        }
    )

    model = _setup_model()

    # Create the compliance agent
    # NOTE: Unlike our main system which uses 5 specialised agents running in parallel,
    # the SDK uses a single agent that calls tools sequentially in a managed loop.
    agent = Agent(
        name="ComplianceOfficer",
        model=model,
        instructions=COMPLIANCE_INSTRUCTIONS,
        tools=[check_ofac_sanctions, analyze_aml_patterns, query_compliance_rules],
    )

    # Build the compliance request
    request = f"""
Please perform a full compliance check on this transaction:

Transaction ID: {transaction['id']}
Amount: USD {transaction['amount']:,.2f}
Type: {transaction['type']}
Sender: {transaction['sender_name']} ({transaction['sender_country']})
Receiver: {transaction['receiver_name']} ({transaction['receiver_country']})
Description: {transaction.get('description', 'N/A')}
International: {transaction['sender_country'] != transaction['receiver_country']}

Screen both parties against OFAC, run AML analysis, check applicable regulations,
then provide a final APPROVE / HOLD / REJECT decision with reasoning.
"""

    print("\n" + "=" * 70)
    print("OPENAI AGENTS SDK — COMPLIANCE VALIDATION DEMO")
    print("=" * 70)
    print(f"Transaction: {transaction['id']}")
    print(f"Amount: USD {transaction['amount']:,.2f}")
    print(f"Route: {transaction['sender_country']} → {transaction['receiver_country']}")
    print("=" * 70)
    print("\nRunning agent...\n")

    start = datetime.now(timezone.utc)

    # SDK manages the entire agent loop — tool calls, responses, follow-ups
    result = await Runner.run(agent, request)

    elapsed = (datetime.now(timezone.utc) - start).total_seconds() * 1000

    # Calculate cost from raw API responses
    # GPT-4o: $2.50/1M input tokens, $10/1M output tokens
    total_input_tokens = sum(
        r.usage.input_tokens for r in result.raw_responses if hasattr(r, "usage") and r.usage
    )
    total_output_tokens = sum(
        r.usage.output_tokens for r in result.raw_responses if hasattr(r, "usage") and r.usage
    )
    total_cost = (total_input_tokens * 0.0000025) + (total_output_tokens * 0.00001)

    langfuse_context.update_current_trace(
        output={"decision_summary": result.final_output[:200]},
        metadata={
            "processing_time_ms": int(elapsed),
            "total_cost_usd": round(total_cost, 4),
            "input_tokens": total_input_tokens,
            "output_tokens": total_output_tokens,
        }
    )

    print("\n" + "-" * 70)
    print("COMPLIANCE DECISION")
    print("-" * 70)
    print(result.final_output)
    print("-" * 70)
    print(f"\nProcessing Time: {elapsed:.0f}ms")
    print(f"Total Cost:      ${total_cost:.4f}")
    print(f"Tokens Used:     {total_input_tokens} input / {total_output_tokens} output")
    print("Langfuse trace:  cloud.langfuse.com")
    print("=" * 70)


def main():
    # Example: medium-risk international transaction
    transaction = {
        "id": "TXN-SDK-DEMO-001",
        "amount": 45000.00,
        "type": "wire_transfer",
        "sender_name": "Meridian Capital LLC",
        "sender_country": "United States",
        "receiver_name": "Atlas Trading Group",
        "receiver_country": "United Arab Emirates",
        "description": "Investment settlement payment",
    }

    asyncio.run(run_compliance_check(transaction))


if __name__ == "__main__":
    main()
