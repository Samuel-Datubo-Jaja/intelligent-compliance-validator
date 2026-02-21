# Intelligent Transaction Compliance Validator

A multi-agent AI system for real-time financial transaction compliance validation.

**Built for:** BNY Mellon GenAI Engineer Technical Assessment
**Author:** Samuel Jaja
**Date:** February 2026

---

## What This Is

Financial institutions run millions of transactions daily through compliance checks — OFAC sanctions screening, AML pattern detection, BSA regulatory rules. Most of this is still manual or deterministic rule-based engines with 60–90% false positive rates.

This system replaces that with a multi-agent pipeline where specialized AI agents run checks in parallel, synthesize findings, and produce an audited decision with full cost and latency tracking.

The goal was not to build a generalist AI assistant. It was to build something where multi-agent architecture is the *only* viable approach — not just a nice-to-have.

---

## Three Approaches, One Problem

The codebase demonstrates three different ways to build the same compliance system. This is intentional — each represents a different engineering decision with different trade-offs:

### 1. Main System (`src/orchestrator.py`)

Raw OpenAI SDK with custom parallel orchestration. Five specialized agents:

- **Classifier** — assigns risk tier, identifies transaction type
- **Sanctions Screener** — OFAC SDN list check via fuzzy matching
- **AML Detector** — structuring, velocity, geographic risk patterns
- **Rules Engine** — BSA/CTR/SAR/PATRIOT Act applicability
- **Decision Synthesizer** — aggregates agent outputs into final verdict

The classifier runs first (sequential), then OFAC + AML + Rules run in parallel using `asyncio.gather`, then the decision synthesizer runs last. This saves ~60% latency compared to sequential execution.

**When to use this approach:** When you need fine-grained cost tracking, per-agent observability, custom parallelism control, and enterprise auditability. This is what a compliance system in production should look like.

### 2. Agents SDK Demo (`examples/agents_sdk_demo.py`)

Same tools, same use case, using the OpenAI Agents SDK (`agents` package). Single agent that calls tools sequentially inside an SDK-managed loop.

**When to use this approach:** Rapid prototyping, single-agent workflows, when you don't need custom parallel execution. The SDK handles the agent loop automatically but gives you less control.

**Observed difference:** SDK demo costs ~$0.008 vs main system ~$0.036 per transaction because it runs fewer model calls. But it loses per-agent audit spans and can't be tuned to run checks in parallel.

### 3. MCP Server (`src/mcp_server.py`)

The same three compliance tools (OFAC, AML, rules) exposed as a standardized MCP (Model Context Protocol) server using FastMCP.

**When to use MCP vs direct function calling:** Direct function calling works when your agent and your tools live in the same codebase. MCP is for when tools need to be independently deployable, shared across multiple agent frameworks, or owned by different teams. In a bank like BNY Mellon, the OFAC screening tool would be maintained by the sanctions team and versioned separately — MCP is the right abstraction for that organizational boundary.

---

## Why Multi-Agent for This Problem

A single LLM with RAG wouldn't work here because:

1. The data sources are live APIs and databases, not static documents. You can't retrieve OFAC results from a vector store.
2. AML pattern detection requires calculations against transaction history — not an LLM strength.
3. Compliance decisions must trace back to a specific rule or data source. A monolithic model produces a black-box decision.
4. OFAC, AML, and rules checks are independent — there's no reason to serialize them.

The multi-agent approach solves all four problems and adds extensibility: you can add a new compliance check (e.g., PEP screening) without touching the existing agents.

---

## Azure OpenAI vs Direct OpenAI

The system supports both via `LLM_PROVIDER` environment variable. For a bank, Azure is not optional:

- Customer transaction data cannot leave the enterprise boundary
- OpenAI's public API may use your data for model training unless you opt out — that's a regulatory problem
- Azure OpenAI is hosted within your Azure tenant, covered by enterprise DPA agreements, and supports private endpoints

The implementation is in `src/agents/base.py` — same `AsyncAzureOpenAI` vs `AsyncOpenAI` client switch based on config.

---

## Quick Start

### Prerequisites

- Python 3.10+
- OpenAI API key OR Azure OpenAI deployment
- Langfuse account (free tier sufficient for observability)

### Installation

```bash
git clone <repo-url>
cd intelligent-compliance-validator

pip install -e ".[dev]"

cp .env.example .env
# Edit .env — minimum required:
# For OpenAI: OPENAI_API_KEY
# For Azure: AZURE_OPENAI_API_KEY, AZURE_OPENAI_ENDPOINT, AZURE_OPENAI_DEPLOYMENT
# For observability: LANGFUSE_PUBLIC_KEY, LANGFUSE_SECRET_KEY
```

### Run

```bash
# Low-risk transaction (APPROVE)
python examples/approved_case.py

# Medium-risk transaction (HOLD)
python examples/flagged_case.py

# High-risk transaction (REJECT/HOLD)
python examples/rejected_case.py

# Run all three examples
make run-example

# Agents SDK demo (same result, different architecture)
python examples/agents_sdk_demo.py

# MCP server (exposes tools via stdio for any MCP client)
python -m src.mcp_server
```

### Tests

```bash
make test

# Or directly
pytest tests/ -v
```

16 tests passing. Tests cover individual agent logic and end-to-end orchestrator behavior.

---

## Observability

Every transaction run generates a Langfuse trace with per-agent spans, token usage, latency, and cost. This is a compliance requirement — you need an immutable audit trail showing which agent flagged what, on which data, at what time.

The `@observe` decorator on each agent and MCP tool automatically captures input, output, latency, and cost. Traces appear in the Langfuse dashboard with the full call tree.

---

## Mock Data

The system uses local CSV/JSON files for OFAC data and compliance rules. In production these would be live API calls. The mock data exists because:

- The real OFAC SDN API requires institutional access — individual developers can't get a key
- AML pattern detection would need access to internal transaction history databases
- The architecture works the same either way — swap the tool implementation, keep the agents

See `data/` for the mock datasets.

---

## Project Structure

```
intelligent-compliance-validator/
├── src/
│   ├── agents/
│   │   ├── base.py           # Base agent class, Azure/OpenAI client setup
│   │   ├── classifier.py     # Risk tier assignment
│   │   ├── sanctions.py      # OFAC screening
│   │   ├── aml.py            # AML pattern detection
│   │   ├── rules.py          # Regulatory rules engine
│   │   └── decision.py       # Decision synthesis
│   ├── tools/
│   │   ├── ofac_api.py       # OFAC tool (mock, swappable to real API)
│   │   ├── aml_patterns.py   # AML pattern analysis
│   │   └── rule_database.py  # Compliance rules lookup
│   ├── models/
│   │   ├── transaction.py    # Transaction and Entity schemas
│   │   └── compliance.py     # ComplianceResult schema
│   ├── utils/
│   │   ├── observability.py  # Langfuse @observe decorator setup
│   │   └── logging.py
│   ├── orchestrator.py       # Main coordination (parallel + sequential)
│   ├── mcp_server.py         # MCP server exposing tools via FastMCP
│   ├── config.py             # Config validation
│   └── main.py               # CLI entry point
├── examples/
│   ├── approved_case.py
│   ├── flagged_case.py
│   ├── rejected_case.py
│   └── agents_sdk_demo.py    # OpenAI Agents SDK comparison demo
├── tests/
│   ├── test_agents.py
│   └── test_orchestrator.py
├── data/
│   ├── sanctions_list.csv
│   └── compliance_rules.json
├── SYSTEM_DESIGN.md          # Architecture decisions (ADRs)
├── DEVELOPMENT_NOTES.md      # Build notes and honest trade-offs
└── .env.example
```

---

## Contact

**Samuel Jaja**
Email: samuel.jaja21@gmail.com

Built for BNY Mellon GenAI Engineer Technical Assessment, February 2026.
