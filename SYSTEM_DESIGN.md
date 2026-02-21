# System Design — Intelligent Transaction Compliance Validator

This document covers the architectural decisions behind the system. The goal is to explain not just what was built, but why specific approaches were chosen over the alternatives.

---

## Problem Statement

Financial compliance validation requires checking every transaction against:
- OFAC sanctions lists (sender and receiver)
- AML pattern detection (structuring, velocity, geographic risk)
- Regulatory rules (BSA CTR reporting thresholds, PATRIOT Act 314(a), FinCEN requirements)

Current industry approach is rule-based engines with manual review queues. The false positive rate industry-wide is 60–90%, meaning most flagged transactions are legitimate. That's a lot of wasted analyst time.

The question this system answers: can AI agents reduce false positives through contextual reasoning while maintaining full auditability?

---

## ADR-001: Why Multi-Agent vs Single LLM

**Context:** Given a compliance use case, what's the right AI architecture?

**Option A: Single LLM with RAG**

Retrieve relevant regulations from a vector store, pass to a single model, get a decision.

Problems:
- OFAC data is live — it updates daily. You can't retrieve sanctions results from a static document store.
- AML detection requires calculations against transaction patterns, not text retrieval.
- A single model producing a compliance decision is a black box. You can't tell a regulator "the model said so" — you need to trace back to which rule, which data source, which check.
- No parallel execution. OFAC screening and AML detection are completely independent — there's no reason to serialize them.

**Option B: Deterministic Rule Engine**

If-then rules mapping transaction characteristics to compliance flags.

Problems:
- Every new regulation requires a code change.
- Cannot handle ambiguity. A $45K wire to the UAE with no other red flags is genuinely ambiguous — rules either always flag it or never flag it.
- Still high false positive rate for edge cases.

**Option C: Multi-Agent Orchestration (chosen)**

Five specialized agents, each responsible for one domain:
- Classifier assigns risk tier
- OFAC screener checks sanctions lists
- AML detector checks behavioral patterns
- Rules engine checks regulatory applicability
- Decision synthesizer aggregates into a final verdict

Each agent uses LLM reasoning for its domain but calls deterministic tools for the actual data lookups. The LLM reasons about what the data means; the tools provide the ground truth.

**Why this is the right choice for compliance specifically:**
1. External data is mandatory. Compliance can't work from static retrieval — it needs live APIs.
2. Explainability is a regulatory requirement, not a nice-to-have. Each agent produces its own reasoning that feeds the audit trail.
3. Independent checks should run in parallel. Serializing OFAC + AML + Rules when they're independent adds latency for no reason.
4. Domain specialization reduces hallucination. A model asked to do OFAC screening AND AML detection AND rule application simultaneously is more likely to confuse contexts than three specialized models.

**Trade-off accepted:** More complex orchestration code and higher latency than a simple rule engine.

---

## ADR-002: Orchestration Pattern — Hybrid Sequential/Parallel

**Context:** Given five agents, in what order should they run?

**Option A: Pure Sequential**

Run each agent one after another. Simple but slow — five agents at ~400ms each means 2 seconds minimum per transaction.

**Option B: Pure Parallel**

Run all five agents simultaneously. Fast, but the Decision Synthesizer can't run until it has results from the others, and the Classifier output determines which rules are applicable (the Rules Engine needs it).

**Option C: Hybrid (chosen)**

```
Classifier (sequential — must run first)
     |
     +-- OFAC Screener  --+
     +-- AML Detector   --+--> Decision Synthesizer (sequential — must run last)
     +-- Rules Engine   --+
```

Classifier runs first because its output (risk tier, transaction type) feeds the Rules Engine. Then OFAC, AML, and Rules run in parallel with `asyncio.gather` because they're completely independent data sources. Decision Synthesizer runs last because it needs all three results.

**Outcome:** ~800ms end-to-end vs ~2,000ms for a pure sequential pipeline.

---

## ADR-003: Function Calling vs Direct API Integration

**Context:** Agents need external data. How should they access it?

**Option A: Direct API calls in agent code**

```python
def sanctions_agent(entity):
    response = requests.get(f"https://api.example.com/ofac/{entity}")
    ...
```

Simple, but the agent logic is now coupled to the specific API. Hard to test (requires mocking HTTP), hard to swap implementations (mock vs real).

**Option B: Function calling / tool use (chosen)**

Define tools as structured function schemas. The LLM decides when to call a tool based on its reasoning, and the tool implementation is separate from the agent logic.

```python
tools = [{
    "type": "function",
    "function": {
        "name": "check_ofac_sanctions",
        "description": "Screen an entity against the OFAC SDN list",
        "parameters": {...}
    }
}]
```

**Why this matters:**
- The agent code doesn't change when you swap from mock data to a real API
- The LLM decides *when* to call the tool based on its reasoning, not hardcoded logic
- Tool calls appear in the Langfuse trace as distinct spans — you can see exactly what data the agent queried
- Easier to test: mock the tool function, not the HTTP layer

---

## ADR-004: MCP Server vs Direct Function Calling

**Context:** The system implements both a direct function calling approach (main system) and an MCP server (`src/mcp_server.py`). These are not the same thing despite both using the term "tools."

**Direct function calling:** The tool functions are Python callables imported directly into the agent. The agent and the tools are in the same codebase, same process. This is what the main orchestrator uses.

**MCP (Model Context Protocol):** A standardized protocol for exposing tools as a server. Any MCP-compatible client can connect and call the tools without knowing the implementation. The tools run as a separate process.

**When direct function calling is correct:**
- Agent code and tool code are in the same repo and owned by the same team
- You need minimal latency (no IPC overhead)
- You're building a tightly coupled system

**When MCP is correct:**
- Tools need to be versioned and deployed independently (different release cycle)
- Multiple agent frameworks or teams need to consume the same tools
- You need organizational boundaries between the compliance tooling team and the AI agent team

In a large financial institution, the OFAC screening service would be maintained by the sanctions compliance team, not the AI team. That team would expose it as an MCP server (or equivalent). The AI agents would connect to it without caring about the implementation. That's the scenario `src/mcp_server.py` demonstrates.

---

## ADR-005: Raw OpenAI SDK vs Agents SDK

**Context:** Two implementations of the same compliance check exist — `src/orchestrator.py` (raw SDK) and `examples/agents_sdk_demo.py` (OpenAI Agents SDK). Why both?

**Agents SDK** (the `agents` package):
- Manages the agent loop automatically (tool call → LLM response → tool call → repeat)
- Simpler to write
- Less control over execution

**Raw SDK (chosen for main system):**
- Full control over parallelism — can run multiple agents concurrently using `asyncio`
- Per-agent cost and latency tracking
- Custom retry logic and error handling
- Each agent's LLM call is a distinct observable span in Langfuse

**The key difference in practice:**

The Agents SDK runs one agent that calls tools sequentially in a loop. The raw SDK approach runs five agents whose tool calls happen in parallel. For a compliance system where each check is independent and latency matters, the raw SDK gives you control that the Agents SDK doesn't.

**Cost observation from actual runs:**
- Main system (raw SDK, 5 agents): ~$0.036 per transaction
- SDK demo (single agent): ~$0.008 per transaction

The SDK demo is cheaper because it makes fewer model calls, but it loses the parallelism, the per-agent audit trail, and the ability to independently tune each agent's model and parameters.

**When to use the Agents SDK:** Prototyping, single-agent workflows, situations where you don't need custom parallel execution or per-agent observability.

---

## ADR-006: Azure OpenAI vs Direct OpenAI

**Context:** The system supports both via `LLM_PROVIDER` environment variable.

**Direct OpenAI:** Send API requests to OpenAI's public endpoint. Simpler setup, same models.

**Azure OpenAI (required for bank deployment):**

Banks cannot send customer transaction data to OpenAI's public API for three reasons:

1. **Data residency:** Transaction data may be subject to jurisdiction requirements (GDPR, CCPA). Azure OpenAI is deployed within your Azure region.
2. **Training data opt-out:** Public OpenAI API may use inputs for model training. With Azure OpenAI, Microsoft's enterprise agreement explicitly prevents this.
3. **Network isolation:** Azure OpenAI supports private endpoints — the API call never leaves the corporate network. This is mandatory for financial data in most enterprise security policies.

The implementation adds an `AsyncAzureOpenAI` client in `src/agents/base.py` that's instantiated when `LLM_PROVIDER=azure`. The agent logic is identical either way.

**Note on the Agents SDK with Azure:** Azure OpenAI does not support OpenAI's `/responses` endpoint that the Agents SDK defaults to. The demo uses `OpenAIChatCompletionsModel` to force the SDK to use `/chat/completions`, which Azure supports. This is a current limitation as of February 2026.

---

## ADR-007: Observability — Langfuse

**Context:** Compliance requires an audit trail. Application logs are insufficient.

**What application logs don't give you:**
- Cost per transaction (which agent, which model call)
- Searchable/filterable trace history
- LLM prompt and response capture
- Per-span latency breakdown

**What Langfuse provides:**
- Every `@observe`-decorated function becomes a span in the trace
- Input/output captured at each level (agent input, tool call, tool output, agent reasoning)
- Cost tracking from token usage
- Immutable trace history — you can look up "why was TXN-001 approved" months later

For a compliance system, this isn't optional. Regulators can ask you to produce the decision record for a specific transaction. Having a structured trace in Langfuse that shows the OFAC check result, the AML score, the rules triggered, and the synthesized decision is the correct answer to that audit question.

---

## Data Models

The actual Transaction and ComplianceResult schemas used in the codebase:

```python
# src/models/transaction.py

class TransactionType(Enum):
    WIRE = "wire_transfer"
    ACH = "ach"
    CHECK = "check"
    CARD = "card_payment"
    CRYPTO = "crypto"

@dataclass
class Entity:
    name: str
    account_id: str
    country: str
    entity_type: str  # "individual" | "corporation" | "bank"

@dataclass
class Transaction:
    id: str
    amount: float
    currency: str
    transaction_type: TransactionType
    timestamp: datetime
    sender: Entity
    receiver: Entity
    description: Optional[str] = None
```

```python
# src/models/compliance.py

class ComplianceDecision(Enum):
    APPROVE = "approve"
    HOLD = "hold"
    REJECT = "reject"
    MANUAL_REVIEW = "manual_review"

@dataclass
class ComplianceResult:
    transaction_id: str
    decision: ComplianceDecision
    risk_score: float           # 0–10 composite score
    confidence: float           # 0–1 model confidence
    flags: list[str]            # Specific issues found
    recommended_actions: list[str]
    agent_responses: list[AgentResponse]  # Per-agent audit trail
    audit_trail_id: str         # Langfuse trace ID
    requires_human_review: bool
    total_processing_time_ms: int
    total_cost_usd: float
    timestamp: datetime
```

---

## Error Handling

Three layers:

**Layer 1: Per-agent fallback**

If an agent fails (LLM timeout, parsing error), it returns a structured error response rather than propagating an exception. The orchestrator checks `result.success` for each agent.

**Layer 2: Conservative fallback decision**

If any of the three parallel agents fail, the orchestrator raises an exception that results in a HOLD decision at the API level. The system fails safe — a failed check is never treated as a passing check.

**Layer 3: Human review escalation**

If the composite risk score exceeds 8.0, or if the decision synthesizer outputs an uncertain result, `requires_human_review=True` is set on the result. The transaction is held for analyst review rather than auto-decided.

---

## Production Gaps (Current Demo Limitations)

The demo uses mock data because the real APIs require institutional access:

| Component | Demo | Production |
|-----------|------|------------|
| OFAC data | Local CSV (20 mock entities) | Live OFAC SDN API |
| AML patterns | Heuristic rules | Transaction history database |
| Compliance rules | Static JSON file | PostgreSQL with version control |
| LLM calls | Direct Azure OpenAI | Same, with Redis caching for OFAC results |
| Throughput | ~1–2 tx/sec | Needs batch processing for 1,000+ tx/sec |

The architecture is the same in both cases — swapping the tool implementations doesn't change the agents.
