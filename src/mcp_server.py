"""
MCP (Model Context Protocol) Server — Compliance Tools

Exposes the compliance tools as a standardised MCP server so that any
MCP-compatible agent or framework can call them without knowing the
implementation details.

WHY MCP HERE?
In a real BNY Mellon environment, compliance tools (OFAC, AML, rules)
are maintained by separate teams and must be:
- Independently deployable and versioned
- Callable from any agent framework (LangChain, AutoGen, custom)
- Auditable at the tool boundary, not just the agent level
- Reusable across multiple AI systems in the organisation

MCP provides a standardised protocol for this. Instead of importing
Python functions directly (as in the main system), agents connect to
this server over a standard interface.

WHEN TO USE MCP vs DIRECT FUNCTION CALLING:
- Direct function calling (main system): Same codebase, full control,
  lower latency. Best for tightly coupled agent + tool code.
- MCP (this server): Tools live in separate services, multiple agents
  from different systems share the same tools, organisational boundaries
  exist between teams. Best for enterprise, multi-team environments.

HOW TO RUN:
    python -m src.mcp_server

HOW TO CONNECT:
    Any MCP client can connect via stdio transport.
    For example, from the OpenAI Agents SDK:

        from agents.mcp import MCPServerStdio
        server = MCPServerStdio(["python", "-m", "src.mcp_server"])
        async with server:
            tools = await server.list_tools()
"""

from mcp.server.fastmcp import FastMCP

from src.tools.ofac_api import check_ofac_sanctions as _check_ofac
from src.tools.aml_patterns import analyze_aml_patterns as _analyze_aml
from src.tools.rule_database import query_compliance_rules as _query_rules
from src.utils.observability import observe, langfuse_context
from src.utils.logging import logger


# Initialise the MCP server
mcp = FastMCP(
    name="compliance-tools",
    instructions=(
        "Compliance tools server for financial transaction screening. "
        "Provides OFAC sanctions checking, AML pattern detection, "
        "and regulatory rules querying."
    ),
)


# ─────────────────────────────────────────────
# Tool 1: OFAC Sanctions Screening
# ─────────────────────────────────────────────

@mcp.tool()
@observe(name="mcp-tool:check_ofac_sanctions")
def check_ofac_sanctions(entity_name: str) -> dict:
    """
    Screen an entity against the OFAC Specially Designated Nationals (SDN) list.

    Uses fuzzy matching to catch name variations and aliases. In production
    this would connect to the real OFAC SDN API — currently uses a mock
    dataset for demonstration (individual developers cannot access the
    real OFAC API; only licensed financial institutions can).

    Args:
        entity_name: Full legal name of the individual or organisation

    Returns:
        Dictionary with match_found, matches, confidence score, and check type
    """
    logger.info(f"[MCP] OFAC check requested for: {entity_name}")
    result = _check_ofac(entity_name)
    logger.info(f"[MCP] OFAC result: match_found={result.get('match_found')}")
    langfuse_context.update_current_observation(
        output=result,
        metadata={"entity": entity_name, "match_found": result.get("match_found")}
    )
    return result


# ─────────────────────────────────────────────
# Tool 2: AML Pattern Detection
# ─────────────────────────────────────────────

@mcp.tool()
@observe(name="mcp-tool:analyze_aml_patterns")
def analyze_aml_patterns(
    transaction_id: str,
    amount: float,
    sender_country: str,
    receiver_country: str,
    transaction_type: str,
) -> dict:
    """
    Analyse a financial transaction for Anti-Money Laundering patterns.

    Detects common laundering typologies including:
    - Structuring (breaking amounts to stay below $10K reporting threshold)
    - High-risk jurisdiction routing
    - Transaction velocity anomalies
    - Geographic risk combinations

    In production this would integrate with the bank's transaction
    monitoring system (e.g. Actimize, NICE). Currently uses mock
    historical data for demonstration.

    Args:
        transaction_id: Unique identifier for the transaction
        amount: Transaction amount in USD
        sender_country: Country of the sending party
        receiver_country: Country of the receiving party
        transaction_type: Transaction type (wire, ach, check, card, crypto)

    Returns:
        Dictionary with aml_risk_score (0-10), detected patterns, and flags
    """
    logger.info(f"[MCP] AML analysis requested for transaction: {transaction_id}")
    result = _analyze_aml({
        "transaction_id": transaction_id,
        "amount": amount,
        "sender_country": sender_country,
        "receiver_country": receiver_country,
        "transaction_type": transaction_type,
    })
    logger.info(f"[MCP] AML result: risk_score={result.get('risk_score')}")
    langfuse_context.update_current_observation(
        output=result,
        metadata={"risk_score": result.get("risk_score"), "flags": result.get("flags", [])}
    )
    return result


# ─────────────────────────────────────────────
# Tool 3: Compliance Rules Database
# ─────────────────────────────────────────────

@mcp.tool()
@observe(name="mcp-tool:query_compliance_rules")
def query_compliance_rules(
    amount: float,
    is_international: bool,
    sender_country: str,
    receiver_country: str,
) -> dict:
    """
    Query which regulatory compliance rules apply to a transaction.

    Evaluates the transaction against all applicable US financial regulations:
    - BSA CTR: Currency Transaction Report required for transactions over $10,000
    - BSA SAR: Suspicious Activity Report for suspicious patterns
    - OFAC: All parties must be screened regardless of amount
    - PATRIOT Act 314(a): Law enforcement information sharing requirements
    - Cross-border: Enhanced reporting for international transfers over $3,000
    - High-risk jurisdiction: Enhanced due diligence for sanctioned countries

    Args:
        amount: Transaction amount in USD
        is_international: True if sender and receiver are in different countries
        sender_country: Country of the sending party
        receiver_country: Country of the receiving party

    Returns:
        Dictionary with applicable_rules, required_actions, and severity
    """
    logger.info(f"[MCP] Rules query for amount={amount}, international={is_international}")
    result = _query_rules({
        "amount": amount,
        "is_international": is_international,
        "sender_country": sender_country,
        "receiver_country": receiver_country,
    })
    logger.info(f"[MCP] Rules result: {len(result.get('applicable_rules', []))} rules triggered")
    langfuse_context.update_current_observation(
        output=result,
        metadata={"rules": result.get("applicable_rules", [])}
    )
    return result


# ─────────────────────────────────────────────
# Entry point
# ─────────────────────────────────────────────

if __name__ == "__main__":
    logger.info("Starting Compliance Tools MCP Server...")
    logger.info("Tools available: check_ofac_sanctions, analyze_aml_patterns, query_compliance_rules")
    mcp.run()
