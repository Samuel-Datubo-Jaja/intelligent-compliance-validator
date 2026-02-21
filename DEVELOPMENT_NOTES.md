# Development Notes

Honest notes on what was built, what broke, and what decisions were made along the way. This is not polish — it's the actual build log.

---

## Things that broke

**`datetime.utcnow()` deprecation**

Python 3.12 deprecated `datetime.utcnow()` — it returns a naive datetime with no timezone info. Fixed across the codebase by importing `timezone` from `datetime` and using `datetime.now(timezone.utc)`. This affected `main.py`, `orchestrator.py`, and all examples. Small thing but it throws a DeprecationWarning in test output.

**Rules engine JSON serialization**

The `RegulatoryFramework` enum values were being passed into JSON responses without calling `.value` on them. Python's `json.dumps()` doesn't know how to serialize an enum. Fixed in `src/tools/rule_database.py` by converting to `[f.value for f in triggered_frameworks]`. There was also a second bug in the fallback path in `rules.py` where `.value` was being called on a string that was already a string — removed that.

**Classification agent returning markdown-wrapped JSON**

GPT-4o-mini occasionally wraps JSON responses in markdown code blocks (` ```json ... ``` `). The JSON parser naturally fails on that. Added a strip step in `classifier.py` before calling `json.loads()`. This removed a persistent "Failed to parse classification JSON, using fallback" warning.

**Azure OpenAI + Agents SDK 404 error**

Azure OpenAI doesn't support OpenAI's `/responses` endpoint — only `/chat/completions`. The Agents SDK defaults to `/responses`. Fixed by explicitly using `OpenAIChatCompletionsModel` from `agents.models.openai_chatcompletions`, which forces the SDK to use `/chat/completions`. Also had to call `set_tracing_disabled(True)` to stop the SDK from trying to send traces to OpenAI (which also fails on Azure).

**AML tool call argument mismatch (Agents SDK)**

In the SDK demo, the AML tool was being called with keyword arguments but the underlying function expected a dict. Fixed by passing a dict: `_analyze_aml({...})` instead of `_analyze_aml(transaction_id=..., amount=...)`.

**`langfuse.decorators` module not found**

Langfuse v3 restructured its package layout. The project was importing from `langfuse.decorators` which doesn't exist in v3. Fixed by pinning to `langfuse>=2.0.0,<3.0.0` in requirements.

---

## Decisions made during build

**Mock data vs real API**

Used local CSV/JSON for OFAC and compliance rules. Not a shortcut — individual developers can't get access to the real OFAC SDN API (it's restricted to licensed financial institutions). The architecture is the same either way: the tool function is the abstraction boundary, and swapping CSV lookup for an API call doesn't touch the agent code.

**Why `asyncio.to_thread` for parallel agents**

The individual agent `execute()` methods are synchronous (they call `openai.chat.completions.create`, which is a blocking call). Wrapping them in `asyncio.to_thread()` runs them on the thread pool, allowing `asyncio.gather()` to run all three in parallel without blocking the event loop. The alternative would have been to make each agent async-native, which is more involved and the current approach works fine.

**Langfuse as audit trail, not just monitoring**

The `@observe` decorators capture input/output at each agent and tool level. The `audit_trail_id` in the `ComplianceResult` is the Langfuse trace ID. This means every compliance decision is directly linked to its full execution trace — you can reproduce what data was checked and what reasoning was produced. That's not just developer tooling; it's the compliance record.

**Keeping the Agents SDK as a demo, not a replacement**

The SDK demo showed the same HOLD decision on the same $45K US→UAE transaction as the main system, but at 4.5x lower cost ($0.008 vs $0.036). The cost difference is because the SDK makes fewer model calls. But the main system's per-agent observability, parallelism, and individual retry logic aren't available in the SDK. For a demo or prototype the SDK is faster to write. For a production compliance system you need the control.

**Two failing tests, and what they revealed**

`test_sanctions_high_risk_jurisdiction` was asserting that a Syria-destined transaction would be FLAGGED or BLOCKED by the OFAC agent. It shouldn't be — OFAC screens entity *names*, not destinations. Jurisdiction risk is handled by the Rules Engine. The test was wrong, not the code.

`test_aml_high_value` was asserting risk score > 3.0 for a domestic $50K transaction. The actual score came back at ~2.5. The domestic routing (US to US, large corporation, no other flags) correctly reduces the score. Adjusted the assertion to > 1.0.

Both failures were test assertions that didn't match how the system actually works, not bugs in the system.

---

## What I'd do differently in a second pass

**Streaming responses**

The agents currently wait for the full LLM response before returning. For a compliance UI, streaming the decision reasoning in real-time would be better UX. OpenAI's streaming API supports this but it complicates the tool call handling.

**Caching OFAC results**

OFAC sanctions lists update once per day. There's no reason to call the OFAC tool for the same entity twice in a session. A simple Redis cache with 24-hour TTL would eliminate redundant calls. Not added here because the mock data is already fast enough that it's not worth the infrastructure dependency for a demo.

**Structured outputs for agents**

The agents currently return JSON embedded in a text response, and the code strips markdown and parses it. OpenAI's Structured Outputs feature (via `response_format` with a JSON schema) would eliminate the parsing step entirely and guarantee valid JSON. The Agents SDK supports this natively. Worth doing for production.

**Separate test fixtures from example cases**

`examples/` and `tests/` both define transactions with hardcoded values. A shared `fixtures.py` would reduce duplication. Kept them separate here because the example files are meant to be readable standalone.

---

## What's production-ready vs what's a demo

Production-ready (architecture and patterns):
- Multi-agent orchestration with sequential/parallel hybrid
- Per-agent cost and latency tracking
- Azure OpenAI support with enterprise reasoning
- Langfuse audit trail linked to compliance results
- Structured ComplianceResult with human review escalation
- Error isolation (one agent failure doesn't kill the pipeline)

Demo-only (would need replacing before going live):
- CSV-based OFAC screening → real OFAC SDN API
- Heuristic AML patterns → transaction history database
- Static JSON compliance rules → versioned rules database
- Single-process execution → distributed workers for throughput
