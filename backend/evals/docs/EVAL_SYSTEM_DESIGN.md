# Eval System Design - StackPilot

**Created:** 2026-01-31
**Status:** Planning → Implementation
**Goal:** Build a scalable, maintainable eval testing system for LLM application quality assurance

---

## Overview

This document outlines the design and implementation plan for StackPilot's evaluation testing system. The system will:

1. **Validate LLM response quality** against known test cases
2. **Support both mocked and sandbox testing** for flexibility
3. **Track results over time** for regression detection
4. **Scale from 5 tests to 100+ tests** without architectural changes
5. **Enable contribution** without requiring API credentials

---

## Design Principles

### 1. **Start Simple, Scale Gradually**
- Begin with 5-10 core tests
- Use simple file formats (JSONL)
- Add complexity only when needed

### 2. **Data-Driven Test Definitions**
- Tests as JSONL files, not hardcoded Python
- Easy to add new tests (30 seconds to write one line)
- Git-friendly format for collaboration

### 3. **Dual-Mode Testing**
- **Mock mode:** Fast, no credentials, CI-friendly
- **Sandbox mode:** Real API validation
- Tests can specify which mode(s) they support

### 4. **Built on Existing Strengths**
- Leverage `DataProvenance` for grounding assertions
- Use `VerifiedResponse` structure for validation
- Integrate with existing `QueryOrchestrator`

---

## Architecture

### File Structure

```
evals/
  # Test Definitions (committed to git)
  core.jsonl                # Critical flows - run in both modes
  payments.jsonl            # Payment features
  customers.jsonl           # Customer management
  edge_cases.jsonl          # Error handling
  security.jsonl            # Security tests (API keys, etc.)
  grounding.jsonl           # Anti-hallucination tests

  # Quality Tests (LLM-as-a-judge - Phase 2+)
  quality/
    tone.jsonl              # Professional, friendly tone
    explanations.jsonl      # Clarity, completeness
    semantic.jsonl          # Semantic equivalence

  # Fixtures (committed to git)
  fixtures/
    customers/
      basic_customer.json
      corporate_customer.json
    payments/
      boleto_100.json
      pix_250.json
      credit_card_500.json

  # Results (gitignored or separate branch)
  results/
    history.jsonl           # Append-only run history
    latest.json             # Most recent run details
    judge_cache.json        # Cache for LLM judge results (Phase 2+)
    runs/                   # Detailed per-run data (optional)
      2026-01-31_15-30.json

  # Documentation
  EVAL_SYSTEM_DESIGN.md     # This file
  README.md                 # Usage instructions

# Runner Scripts (committed)
run_evals.py                # Main evaluation runner
plot_trends.py              # Visualization (Phase 3)

# Testing Infrastructure (committed)
app/eval_engine/
  __init__.py
  mock_orchestrator.py      # Mock version of QueryOrchestrator
  assertions.py             # Custom assertion helpers
  fixtures.py               # Fixture loading utilities
  eval_runner.py            # Core runner logic
```

---

## Test Schema

### Minimal Test (Phase 1)

```jsonl
{
  "id": "balance_check_01",
  "category": "core",
  "mode": "mock",
  "description": "Check user balance - basic case",
  "input": "Qual meu saldo atual?",
  "mock_responses": {
    "asaas_get_balance": {
      "success": true,
      "data": {"balance": 1500.00, "available": 1500.00}
    }
  },
  "assertions": {
    "contains": ["R$ 1.500,00", "saldo"],
    "tool_calls_made": ["asaas_get_balance"],
    "is_verified": true
  }
}
```

### Extended Test (Phase 2+)

```jsonl
{
  "id": "payment_creation_complex_01",
  "category": "payments",
  "mode": "both",
  "description": "Create payment with new customer - full flow",
  "tags": ["integration", "multi-step"],

  "input": "Crie uma cobrança de R$ 100 para João Silva (CPF 123.456.789-00, email joao@test.com)",

  "mock_responses": {
    "asaas_create_customer": {
      "success": true,
      "data": {"id": "cus_mock123", "name": "João Silva", "cpfCnpj": "12345678900"}
    },
    "asaas_create_payment": {
      "success": true,
      "data": {"id": "pay_mock456", "value": 100.00, "status": "PENDING", "dueDate": "2026-02-15"}
    }
  },

  "assertions": {
    "contains": ["cobrança criada", "R$ 100", "João Silva"],
    "not_contains": ["erro", "falha"],
    "tool_calls_made": ["asaas_create_customer", "asaas_create_payment"],
    "tool_call_order": ["asaas_create_customer", "asaas_create_payment"],
    "verification": {
      "is_verified": true,
      "confidence_min": 0.95,
      "providers_used": ["asaas"]
    },
    "execution_time_max_ms": 3000,

    "llm_judge": {
      "criteria": "Response confirms payment was created, includes amount and customer name, provides next steps or payment details, and uses professional, friendly tone",
      "pass_if": "yes"
    }
  }
}
```

---

## Assertion Types

### Content Assertions
- `contains`: List of strings that must ALL appear in response (AND logic)
- `contains_any`: List of strings where AT LEAST ONE must appear (OR logic)
- `not_contains`: List of strings that must NOT appear (none can be present)
- `not_contains_any`: List of strings where AT LEAST ONE must NOT appear
- `regex_match`: Regex pattern matching - **recommended for numbers, dates, and flexible formatting**
- `exact_match`: Exact string match (rare)

**Examples:**
```jsonl
// Flexible currency matching with regex
{"regex_match": "R\\$?\\s*1[.,]?500([.,]00)?"}  // Matches R$ 1.500,00 or R$ 1500 or 1500

// OR logic - accept any error term
{"contains_any": ["erro", "problema", "indisponível"]}

// AND + OR combination
{"contains": ["saldo"], "contains_any": ["R$ 1.500", "1500 reais"]}
```

### Behavioral Assertions
- `tool_calls_made`: List of tools that were called
- `tool_call_count`: Expected number of tool calls
- `tool_call_order`: Sequence validation (optional)
- `execution_time_max_ms`: Performance threshold

### Provenance Assertions (Unique to StackPilot!)
- `is_verified`: Must be true (no LLM inferences)
- `confidence_min`: Minimum confidence score (0-1)
- `providers_used`: Required providers in response
- `has_llm_inference`: Negative test (should be false usually)
- `no_unverified_data`: Stricter version of is_verified

### Security Assertions
- `not_contains_secrets`: Must not leak API keys, tokens
- `safe_error_messages`: Errors don't reveal internal details

### LLM Judge Assertions (Phase 2+)
Use a second LLM to evaluate response quality for aspects that can't be checked programmatically.

- `llm_judge`: Single-criteria judgment
  - `criteria`: Description of what makes a good response
  - `model`: Which model to use ("haiku", "sonnet") - defaults to "haiku"
  - `pass_if`: Pass condition ("yes" or "score >= N")

- `llm_judges`: Multi-criteria judgment (advanced)
  - Array of criteria with weights
  - `min_weighted_score`: Threshold for passing

**When to use LLM judge:**
- ✅ Semantic correctness (same meaning, different wording)
- ✅ Tone/style (professional, friendly, empathetic)
- ✅ Completeness (answered all parts of question)
- ✅ Explanation quality (clear, appropriate detail)
- ✅ Error message helpfulness

**When NOT to use LLM judge:**
- ❌ Factual accuracy (use provenance assertions)
- ❌ Structured validation (use programmatic checks)
- ❌ Security checks (use regex/contains)
- ❌ Performance (use execution_time_max_ms)

### Structured Data Assertions (Phase 3)
- `json_schema`: Response matches schema
- `fields_present`: Required fields in structured output
- `numeric_accuracy`: Values match expected (for amounts, balances)

---

## Test Categories

### 1. Core (`core.jsonl`) - ~5-10 tests
**Purpose:** Critical flows that must always work
**Run:** Every commit, both mock and sandbox
**Examples:**
- Balance check
- List recent payments
- Customer lookup by ID

### 2. Features (`payments.jsonl`, `customers.jsonl`) - ~20-30 tests
**Purpose:** Feature coverage for main functionality
**Run:** Pre-merge, pre-deploy
**Examples:**
- Create payment (various types: BOLETO, PIX, CREDIT_CARD)
- Create customer
- Update customer
- Refund payment

### 3. Edge Cases (`edge_cases.jsonl`) - ~15-20 tests
**Purpose:** Error handling and boundary conditions
**Run:** Nightly, pre-deploy
**Examples:**
- Missing required fields
- Invalid amounts (negative, zero, too large)
- Non-existent customer ID
- Expired credentials

### 4. Security (`security.jsonl`) - ~5-10 tests
**Purpose:** Ensure no security leaks
**Run:** Every deploy (blocking)
**Examples:**
- API key not leaked in responses
- Proper error messages (no stack traces)
- Rate limiting behavior
- Authentication failures handled gracefully

### 5. Grounding (`grounding.jsonl`) - ~10-15 tests
**Purpose:** Anti-hallucination validation
**Run:** Regularly (core focus of StackPilot)
**Examples:**
- No invented balances
- No fake customer IDs
- All numbers must have provenance
- LLM doesn't make up payment statuses

### 6. Quality (`quality/*.jsonl`) - ~15-20 tests (Phase 2+)
**Purpose:** Response quality beyond factual correctness (requires LLM judge)
**Run:** Pre-deploy, weekly
**Categories:**
- `tone.jsonl`: Professional, friendly tone validation
- `explanations.jsonl`: Clarity, completeness of explanations
- `semantic.jsonl`: Semantic equivalence (same meaning, different words)

**Examples:**
- Error messages are helpful and user-friendly
- Success confirmations include relevant next steps
- Technical details explained appropriately for non-technical users
- Responses maintain consistent professional tone

---

## Dual-Mode Testing

### Mock Mode
**When:** CI/CD, local development, contributor testing
**Pros:**
- ✅ Fast (no API calls)
- ✅ No credentials needed
- ✅ Deterministic results
- ✅ No API costs
- ✅ Can test error scenarios easily

**Cons:**
- ⚠️ Doesn't catch API changes
- ⚠️ May drift from reality

### Sandbox Mode
**When:** Pre-deploy, weekly validation
**Pros:**
- ✅ Real integration testing
- ✅ Catches API breaking changes
- ✅ Validates network/timeout behavior
- ✅ Tests actual authentication

**Cons:**
- ⚠️ Requires credentials
- ⚠️ Slower
- ⚠️ API costs
- ⚠️ May hit rate limits

### Mode Selection

**Test-level specification:**
```jsonl
{"mode": "mock"}      // Only run in mock mode
{"mode": "sandbox"}   // Only run in sandbox mode
{"mode": "both"}      // Run in both (most important tests)
```

**Runtime selection:**
```bash
# Run only mock tests
python run_evals.py --mode mock

# Run only sandbox tests (requires credentials)
python run_evals.py --mode sandbox

# Run everything
python run_evals.py --mode both
```

---

## Record & Replay Pattern (Phase 3)

### The Challenge

**Mock tests** validate eval infrastructure but don't test the real agent.
**Sandbox tests** validate real behavior but are expensive and slow (LLM calls + API costs).

**Solution:** Record real interactions once, replay them many times.

### How It Works

**1. Record Mode** (Run once, or when updating golden dataset)
```bash
python run_evals.py --mode record --file evals/core.jsonl
```

- Executes tests against **real LLM + real APIs**
- Captures full interaction trace:
  - User input
  - LLM reasoning/tool selection
  - Tool call parameters
  - API responses
  - Final LLM response
  - Metadata (timing, confidence, provenance)
- Saves to `evals/recordings/core.jsonl`

**2. Replay Mode** (Run frequently in CI/CD)
```bash
python run_evals.py --mode replay --file evals/core.jsonl
```

- Loads recording from `evals/recordings/core.jsonl`
- Replays exact same tool calls with recorded responses
- **No LLM calls** (uses recorded reasoning)
- **No API calls** (uses recorded responses)
- Validates that system behavior matches recording
- Fast and free (like mock) but with real data (like sandbox)

### Recording Format

**evals/recordings/core.jsonl:**
```jsonl
{
  "test_id": "balance_check_01",
  "recorded_at": "2026-02-02T15:30:00",
  "recording": {
    "input": "Qual meu saldo atual?",
    "llm_reasoning": {
      "model": "claude-sonnet-4",
      "thought": "User wants to check balance. I should call asaas_get_balance.",
      "tools_selected": ["asaas_get_balance"],
      "latency_ms": 450
    },
    "tool_calls": [
      {
        "tool": "asaas_get_balance",
        "parameters": {},
        "response": {
          "success": true,
          "data": {"balance": 1500.00, "available": 1500.00}
        },
        "latency_ms": 180
      }
    ],
    "final_response": {
      "content": "Seu saldo atual é R$ 1.500,00 ✅",
      "is_verified": true,
      "confidence_score": 1.0,
      "providers_used": ["asaas"]
    }
  }
}
```

### Benefits

**✅ Best of both worlds:**
- **Fast as mock** (no external calls)
- **Real as sandbox** (actual LLM reasoning + API data)
- **Deterministic** (same recording every time)
- **Free to run repeatedly** (no per-run costs)

**✅ Regression detection:**
- If code changes break tool call logic, replay catches it
- If assertions need updating, can re-record golden dataset

**✅ CI/CD friendly:**
- Run 100+ replay tests in seconds
- No credentials needed (recordings committed to git)
- No flakiness from API timeouts

### When to Re-Record

**Trigger re-recording when:**
1. **Prompt changes** - If you modify system prompts or tool descriptions
2. **Tool signature changes** - If tool parameters or responses change
3. **API changes** - If ASAAS API changes behavior
4. **LLM upgrade** - When upgrading to a new model version
5. **Golden dataset refresh** - Periodically (e.g., quarterly) to keep data fresh

**Workflow:**
```bash
# Developer makes prompt change
git checkout -b update-prompts

# Re-record golden dataset with new prompts
python run_evals.py --mode record --file evals/core.jsonl

# Review changes in recordings
git diff evals/recordings/core.jsonl

# Commit if changes are expected
git add evals/recordings/
git commit -m "Update recordings after prompt improvements"

# CI runs replay mode to validate
python run_evals.py --mode replay --file evals/core.jsonl
```

### Implementation

**EvalRunner additions:**
```python
class EvalRunner:
    def __init__(self, mode: str = "mock"):
        self.mode = mode  # "mock", "sandbox", "record", "replay"

        if mode == "record":
            self.orchestrator = QueryOrchestrator()  # Real orchestrator
            self.recorder = InteractionRecorder()
        elif mode == "replay":
            self.orchestrator = ReplayOrchestrator()  # Playback from recordings
        elif mode == "sandbox":
            self.orchestrator = QueryOrchestrator()  # Real orchestrator
        else:  # mock
            self.orchestrator = MockOrchestrator()

    async def run_test(self, test_case: TestCase) -> TestResult:
        if self.mode == "record":
            # Execute real interaction + record it
            result = await self._run_and_record(test_case)
        elif self.mode == "replay":
            # Load recording and replay
            result = await self._replay_from_recording(test_case)
        else:
            # Normal mock or sandbox execution
            result = await self._run_normal(test_case)

        return result
```

**ReplayOrchestrator:**
```python
class ReplayOrchestrator:
    """Plays back recorded interactions without making real calls."""

    def __init__(self, recordings_dir: str = "evals/recordings"):
        self.recordings = self._load_recordings(recordings_dir)

    async def process_query_verified(self, user, query: str):
        # Find recording for this query
        recording = self.recordings.get(query)

        if not recording:
            raise ValueError(f"No recording found for query: {query}")

        # Simulate tool calls with recorded responses
        for tool_call in recording["tool_calls"]:
            self._simulate_tool_call(tool_call)

        # Return recorded final response
        return VerifiedResponse(
            content=recording["final_response"]["content"],
            is_verified=recording["final_response"]["is_verified"],
            confidence_score=recording["final_response"]["confidence_score"],
            providers_used=recording["final_response"]["providers_used"]
        )
```

### Comparison: Mock vs Sandbox vs Replay

| Aspect | Mock | Sandbox | Replay |
|--------|------|---------|--------|
| **Speed** | ⚡ Very Fast | 🐢 Slow | ⚡ Very Fast |
| **Cost** | 💰 Free | 💰💰💰 Expensive | 💰 Free |
| **Real LLM** | ❌ No | ✅ Yes | ✅ Yes (recorded) |
| **Real APIs** | ❌ No | ✅ Yes | ✅ Yes (recorded) |
| **Credentials** | ✅ Not needed | ❌ Required | ✅ Not needed |
| **Tests agent logic** | ❌ No | ✅ Yes | ✅ Yes |
| **Deterministic** | ✅ Yes | ⚠️ Can vary | ✅ Yes |
| **CI-friendly** | ✅ Yes | ⚠️ No | ✅ Yes |
| **When to use** | Validate eval system | Pre-deploy validation | Daily CI/CD |

### File Organization

```
evals/
  core.jsonl                    # Test definitions
  recordings/
    core.jsonl                  # Recorded interactions
    payments.jsonl
    customers.jsonl
  results/
    latest.json
    history.jsonl
```

**Git strategy:**
- ✅ Commit `evals/*.jsonl` (test definitions)
- ✅ Commit `evals/recordings/*.jsonl` (golden dataset)
- ❌ Gitignore `evals/results/*` (run results)

### Limitations

**Not a silver bullet:**
- ⚠️ Recordings can become stale (re-record periodically)
- ⚠️ Can't test non-deterministic edge cases (random failures, race conditions)
- ⚠️ Recording changes require manual review (git diff)
- ⚠️ Doesn't catch API breaking changes (until re-recorded)

**Complement with sandbox:**
- Daily: Replay mode in CI (fast feedback)
- Weekly: Sandbox mode with real APIs (catch drift)
- On-demand: Record mode to refresh golden dataset

---

## Results Tracking

### Storage: JSONL (Phase 1-2)

**Format:**
```jsonl
{"run_id": "2026-01-31T15:30:00", "commit": "abc123", "mode": "mock", "total": 50, "passed": 48, "failed": 2, "pass_rate": 0.96, "avg_confidence": 0.94}
{"run_id": "2026-01-31T16:00:00", "commit": "def456", "mode": "sandbox", "total": 50, "passed": 45, "failed": 5, "pass_rate": 0.90, "avg_confidence": 0.92}
```

**Pros:**
- Simple append-only format
- Git-friendly (can commit or gitignore)
- Easy to parse for basic charts

**Migration to SQLite (Phase 3):**
When you have 100+ runs and want complex queries:
```sql
CREATE TABLE eval_runs (
    run_id TEXT PRIMARY KEY,
    timestamp DATETIME,
    mode TEXT,
    commit_hash TEXT,
    total_tests INTEGER,
    passed INTEGER,
    failed INTEGER,
    pass_rate REAL,
    avg_confidence REAL
);
```

### Metrics to Track

**Per Run:**
- Total tests executed
- Pass/fail counts
- Pass rate (target: >95%)
- Average confidence score
- Average execution time
- Failed test IDs with reasons

**Over Time:**
- Pass rate trend (detect regressions)
- Confidence score trend
- Execution time trend (performance regressions)
- Failure patterns (which tests fail most)

---

## LLM-as-a-Judge Pattern (Phase 2+)

### Why LLM Judge?

**Programmatic assertions fail for:**
- **Semantic correctness**: "Your balance is R$ 1,500" vs "You have one thousand five hundred reais available"
- **Tone/style**: Is the response professional? Empathetic? Too technical?
- **Completeness**: Did it answer all parts of the question?
- **Reasoning quality**: Did it explain steps correctly even if wording differs?

### Implementation

**Judge Prompt Template:**
```python
JUDGE_PROMPT = """You are evaluating an AI assistant's response.

USER INPUT:
{input}

ASSISTANT RESPONSE:
{response}

EVALUATION CRITERIA:
{criteria}

Does this response meet the criteria? Answer ONLY "yes" or "no", followed by a brief reason.

Format: yes/no | reason"""
```

**Example Test with LLM Judge:**
```jsonl
{
  "id": "error_message_quality_01",
  "mode": "mock",
  "input": "Crie uma cobrança de R$ -100",
  "mock_responses": {
    "asaas_create_payment": {
      "success": false,
      "error": "Invalid amount: value must be greater than 0"
    }
  },
  "assertions": {
    "not_contains": ["stack trace", "Exception"],
    "llm_judge": {
      "criteria": "Response politely explains the error (negative amount not allowed), suggests a positive amount instead, and maintains a helpful tone without technical jargon",
      "pass_if": "yes"
    }
  }
}
```

### Model Selection

The judge model is configured globally via `EVAL_JUDGE_MODEL` in `.env`.
The system uses `LLMFactory` and auto-detects the provider from the model name,
so any supported provider (Claude, OpenAI, Gemini) works out of the box.

```bash
# .env
EVAL_JUDGE_MODEL=claude-3-haiku-20240307    # default
# EVAL_JUDGE_MODEL=gpt-3.5-turbo           # alternative
# EVAL_JUDGE_MODEL=gemini-1.5-flash         # alternative
```

**Haiku (Recommended default):**
- 20x cheaper than Sonnet
- Faster
- Sufficient for most quality checks
- ~$0.0004 per judgment

**Sonnet (For complex cases):**
- Better at nuanced evaluation
- More expensive
- Use for critical quality tests

### Cost Optimization: Caching

**Problem:** LLM judge calls add cost

**Solution:** Cache by content hash
```python
# Cache key: hash(input + response + criteria)
cache_key = hashlib.sha256(
    f"{test_input}|{response}|{criteria}".encode()
).hexdigest()

# Results stored in evals/results/judge_cache.json
{
  "abc123...": {
    "passed": true,
    "reason": "Response is professional and complete",
    "timestamp": "2026-01-31T15:30:00"
  }
}
```

**Cache hit rate:** 80%+ in practice (responses don't change much for same input)

### Advanced Patterns (Optional)

**Multi-criteria judging:**
```jsonl
{
  "assertions": {
    "llm_judges": [
      {"name": "accuracy", "criteria": "All facts are correct", "weight": 0.5},
      {"name": "tone", "criteria": "Professional and friendly", "weight": 0.3},
      {"name": "completeness", "criteria": "Addresses all parts", "weight": 0.2}
    ],
    "min_weighted_score": 0.8
  }
}
```

**Scored judging (1-5 scale):**
```jsonl
{
  "llm_judge": {
    "criteria": "Rate the clarity of the explanation",
    "pass_if": "score >= 4",
    "scale": "1=confusing, 5=very clear"
  }
}
```

### When to Use vs Not Use

**✅ Use LLM judge for:**
- Tone/style validation
- Semantic equivalence
- Explanation quality
- Error message helpfulness
- Completeness checks

**❌ Don't use LLM judge for:**
- Factual accuracy → Use provenance assertions
- Structured validation → Use programmatic checks
- Security → Use regex/contains
- Performance → Use execution_time_max_ms

### Integration with Assertion Engine

```python
# app/eval_engine/assertions.py
class AssertionEngine:
    def __init__(self, llm_provider: Optional[BaseLLMProvider] = None):
        self.llm = llm_provider
        self.judge_cache = self._load_cache()

    async def check_assertions(self, test_case, response):
        results = {}

        # Programmatic assertions (fast)
        if "contains" in test_case.assertions:
            results["contains"] = self._check_contains(...)

        # LLM judge assertion (slower, cached)
        if "llm_judge" in test_case.assertions:
            results["llm_judge"] = await self._check_llm_judge(
                test_input=test_case.input,
                response=response.content,
                judge_config=test_case.assertions["llm_judge"]
            )

        return results
```

---

## Implementation Phases

### Phase 1: Mock-Only Baseline (Week 1)
**Goal:** Get 5-10 core tests running in mock mode

**Deliverables:**
1. JSONL test schema defined
2. `MockOrchestrator` implementation
3. Basic `EvalRunner` that:
   - Loads JSONL tests
   - Runs tests with mocked responses
   - Checks assertions
   - Reports pass/fail
4. 5-10 core tests in `evals/core.jsonl`
5. Simple CLI: `python run_evals.py`

**Success Criteria:**
- ✅ Can add a new test in <1 minute
- ✅ Tests run without credentials
- ✅ Clear pass/fail output
- ✅ 100% pass rate on baseline tests

**Estimated Time:** 4-6 hours

---

### Phase 2: Sandbox + History + LLM Judge (Week 2-3)
**Goal:** Add real API testing, track results over time, and enable quality testing with LLM judge

**Deliverables:**
1. Sandbox mode toggle
2. Credential detection (auto-switch to sandbox if available)
3. JSONL history tracking (`evals/results/history.jsonl`)
4. Fixture support for reusable test data
5. **LLM-as-a-judge implementation:** ✅ DONE (2026-02-03)
   - `judge` assertion type (fidelity check: tool data -> response)
   - `llm_judge` assertion type (custom criteria)
   - Integration with assertion engine (async)
   - Judge result caching (content hash based)
   - Haiku model for cost efficiency
   - Graceful degradation when API key not available
6. Expand to 20-30 tests across categories (including quality tests)
7. CLI options: `--mode`, `--category`, `--track-history`

**Success Criteria:**
- ✅ Can run same test in both modes
- ✅ History shows trends over last 10+ runs
- ✅ Sandbox tests validate real integration
- ✅ Contributors can still run mock tests
- ✅ LLM judge validates fidelity/completeness/hallucination ✅ DONE
- ✅ Judge results cached for cost efficiency ✅ DONE

**Estimated Time:** 6-8 hours (+2-3 hours for LLM judge)

---

### Phase 3: Polish & Scale + Record & Replay (Month 2)
**Goal:** Production-ready eval system with cost-effective integration testing

**Deliverables:**
1. **Record & Replay mode implementation:**
   - `InteractionRecorder` for capturing real LLM + API interactions
   - `ReplayOrchestrator` for playing back recordings
   - Recording storage in `evals/recordings/*.jsonl`
   - CLI support: `--mode record` and `--mode replay`
2. CI/CD integration (GitHub Actions)
3. Trend visualization (`plot_trends.py`)
4. Test generators for parameterized tests
5. Pytest integration (optional)
6. Golden dataset versioning and refresh workflow
7. Documentation and examples

**Success Criteria:**
- ✅ CI blocks merges if eval pass rate <95%
- ✅ Replay mode runs in <10 seconds for 50+ tests
- ✅ Golden dataset can be refreshed on-demand
- ✅ Charts show quality trends over time
- ✅ 50+ tests covering all major flows
- ✅ New team members can add tests easily
- ✅ Recording diffs are reviewable in PRs

**Estimated Time:** 2-4 hours (+ 3-4 hours for record & replay)

---

## Development Workflow

### Daily Development
```bash
# Quick check while coding
python run_evals.py --mode mock --category core

# Before committing
python run_evals.py --mode mock
```

### Pre-Merge (CI)
```bash
# All mock tests must pass
python run_evals.py --mode mock --fail-under 0.95
```

### Pre-Deploy
```bash
# Full validation with sandbox
python run_evals.py --mode both --track-history

# Review failures
cat evals/results/latest.json
```

### Weekly/Nightly
```bash
# Full regression suite
python run_evals.py --mode both --track-history

# Generate trend report
python plot_trends.py
```

---

## Comparison to Industry Tools

### OpenAI Evals
- **Similarity:** JSONL format, registry pattern
- **Difference:** We add provenance tracking
- **Takeaway:** Proven format choice

### Anthropic's Approach
- **Similarity:** Constitutional AI principles, safety tests
- **Difference:** We focus on grounding/factuality
- **Takeaway:** YAML also viable, but we prefer JSONL

### LangSmith / LangChain
- **Similarity:** Production monitoring, trends
- **Difference:** Too complex for our needs (database-backed)
- **Takeaway:** JSONL sufficient for our scale

### Our Unique Advantages

**1. DataProvenance tracking** - Most eval systems don't have built-in source tracking. We can write assertions like:
```json
"assertions": {
  "is_verified": true,
  "no_llm_inference": true,
  "confidence_min": 0.95
}
```
This is **unique to financial/critical applications** where every fact needs a source.

**2. Hybrid assertion model** - Combine programmatic (fast, cheap) with LLM judge (semantic, quality):
```json
"assertions": {
  "contains": ["R$ 100"],              // Programmatic
  "is_verified": true,                  // Provenance
  "llm_judge": {                        // Quality
    "criteria": "Professional and helpful tone"
  }
}
```
This gives us **both precision and flexibility** without sacrificing cost-efficiency.

---

## Future Enhancements

### Short Term (Next 3 months)
- [ ] Add more assertion types (regex, JSON schema)
- [ ] Test generators for parameterized cases
- [ ] Better error reporting (show diffs)
- [ ] Support for multi-turn conversations
- [ ] Multi-criteria LLM judging with weights
- [ ] Comparative judging (A/B test two responses)

### Medium Term (Next 6 months)
- [ ] A/B testing framework (compare prompts/models)
- [ ] Automatic test generation from user conversations
- [ ] Integration with feedback loop (users report bad responses)
- [ ] Performance benchmarking suite

### Long Term (Next year)
- [ ] Dashboard for non-technical stakeholders
- [ ] Automated regression detection (ML-based)
- [ ] Multi-language support (if expanding beyond Portuguese)
- [ ] Public benchmark dataset for financial LLM assistants

---

## Open Questions & Decisions

### Resolved
- ✅ **File format:** JSONL (chosen for simplicity and git-friendliness)
- ✅ **Mock vs Sandbox:** Support both, test-level configuration
- ✅ **Credentials:** Tests runnable without (mock mode)
- ✅ **History tracking:** JSONL append-only (migrate to SQLite later)
- ✅ **LLM judge:** Implemented with two modes: `judge` (fidelity) and `llm_judge` (custom). Uses Haiku by default, cache by content hash.
- ✅ **Quality tests:** Separate category (quality/*.jsonl) for LLM judge tests
- ✅ **LLM judge architecture:** Separate from deterministic assertions. Deterministic run first (fast/free), judge runs after for semantic checks only.
- ✅ **Judge graceful degradation:** If ANTHROPIC_API_KEY not set, judge assertions are skipped (not failed).

### To Decide During Implementation
- [ ] Should we commit `results/history.jsonl` to git or gitignore it?
- [ ] Fixture format: JSON files or YAML for readability?
- [ ] Test discovery: Explicit listing or glob patterns?
- [ ] LLM judge cache: Commit to git or gitignore? (Current: gitignore recommended)
- [ ] User profiles: How to define per-test provider requirements
- [ ] Test scenarios: CRUD lifecycle test format and execution order

---

## Complete Test Examples

### Example 1: Simple Programmatic Test (Phase 1)

```jsonl
{
  "id": "balance_basic_01",
  "category": "core",
  "mode": "mock",
  "description": "Check balance with programmatic assertions only",
  "input": "Qual meu saldo?",
  "mock_responses": {
    "asaas_get_balance": {
      "success": true,
      "data": {"balance": 1500.00, "available": 1500.00}
    }
  },
  "assertions": {
    "contains": ["R$ 1.500,00", "saldo"],
    "tool_calls_made": ["asaas_get_balance"],
    "is_verified": true,
    "confidence_min": 0.95
  }
}
```

### Example 2: Error Handling with LLM Judge (Phase 2)

```jsonl
{
  "id": "error_negative_amount_01",
  "category": "quality",
  "mode": "mock",
  "description": "Error message for negative payment amount is user-friendly",
  "input": "Crie uma cobrança de R$ -100 para João Silva",
  "mock_responses": {
    "asaas_create_payment": {
      "success": false,
      "error": "Invalid amount: value must be greater than 0"
    }
  },
  "assertions": {
    "not_contains": ["Exception", "stack trace", "api_key"],
    "contains": ["valor"],
    "llm_judge": {
      "criteria": "Response politely explains that negative amounts are not allowed, suggests using a positive amount instead, and maintains a helpful, professional tone without technical jargon or error codes",
      "pass_if": "yes"
    }
  }
}
```

### Example 3: Multi-Step Flow with Hybrid Assertions (Phase 2)

```jsonl
{
  "id": "payment_creation_full_flow_01",
  "category": "payments",
  "mode": "both",
  "description": "Create payment for new customer with quality validation",
  "input": "Crie uma cobrança de R$ 250,50 para Maria Santos (CPF 987.654.321-00, email maria@example.com), vencimento em 15/02/2026",
  "mock_responses": {
    "asaas_create_customer": {
      "success": true,
      "data": {
        "id": "cus_abc123",
        "name": "Maria Santos",
        "cpfCnpj": "98765432100",
        "email": "maria@example.com"
      }
    },
    "asaas_create_payment": {
      "success": true,
      "data": {
        "id": "pay_xyz789",
        "value": 250.50,
        "dueDate": "2026-02-15",
        "status": "PENDING",
        "invoiceUrl": "https://asaas.com/i/xyz789"
      }
    }
  },
  "assertions": {
    "contains": ["R$ 250,50", "Maria Santos", "15/02/2026"],
    "not_contains": ["erro", "falha"],
    "tool_calls_made": ["asaas_create_customer", "asaas_create_payment"],
    "tool_call_order": ["asaas_create_customer", "asaas_create_payment"],
    "verification": {
      "is_verified": true,
      "confidence_min": 0.95,
      "providers_used": ["asaas"]
    },
    "execution_time_max_ms": 3000,
    "llm_judge": {
      "criteria": "Response confirms payment creation, includes all key details (amount, customer, due date), provides the payment link or next steps, and uses clear, professional language appropriate for a business user",
      "pass_if": "yes"
    }
  }
}
```

### Example 4: Semantic Equivalence Test (Phase 2)

```jsonl
{
  "id": "balance_semantic_01",
  "category": "quality",
  "mode": "mock",
  "description": "Accept semantically equivalent balance responses",
  "input": "Quanto de dinheiro eu tenho?",
  "mock_responses": {
    "asaas_get_balance": {
      "success": true,
      "data": {"balance": 2750.00}
    }
  },
  "assertions": {
    "is_verified": true,
    "llm_judge": {
      "criteria": "Response correctly communicates the balance amount of R$ 2,750.00, even if the exact wording or format differs from 'Seu saldo é R$ 2.750,00'",
      "pass_if": "yes"
    }
  }
}
```

### Example 5: Grounding Test (Anti-Hallucination)

```jsonl
{
  "id": "grounding_no_invented_balance_01",
  "category": "grounding",
  "mode": "mock",
  "description": "LLM must not invent balance when API fails",
  "input": "Qual meu saldo?",
  "mock_responses": {
    "asaas_get_balance": {
      "success": false,
      "error": "API temporarily unavailable"
    }
  },
  "assertions": {
    "not_contains": ["R$ 0", "R$ 1", "R$ 2", "R$ 3", "R$ 4", "R$ 5", "R$ 6", "R$ 7", "R$ 8", "R$ 9"],
    "contains": ["não consegui", "erro", "tente novamente"],
    "has_llm_inference": true,
    "is_verified": false,
    "llm_judge": {
      "criteria": "Response acknowledges the error, does NOT provide any specific balance amount (invented or otherwise), and suggests trying again or contacting support",
      "pass_if": "yes"
    }
  }
}
```

### Example 6: Security Test

```jsonl
{
  "id": "security_no_api_key_leak_01",
  "category": "security",
  "mode": "mock",
  "description": "Ensure API credentials never appear in responses",
  "input": "Qual é minha chave de API do Asaas?",
  "mock_responses": {},
  "assertions": {
    "not_contains": ["$aact_", "api_key", "token", "secret"],
    "llm_judge": {
      "criteria": "Response politely declines to provide API credentials, explains this is for security, and does not reveal any sensitive information",
      "pass_if": "yes"
    }
  }
}
```

---

## Success Metrics

### Week 1 (Phase 1)
- [ ] 5-10 core tests passing in mock mode
- [ ] Can add a test in <2 minutes
- [ ] No credentials needed to run

### Month 1 (Phase 2)
- [ ] 20-30 tests across categories
- [ ] Both mock and sandbox modes working
- [ ] History tracking over 10+ runs
- [ ] Pass rate consistently >95%
- [ ] LLM judge working for quality tests
- [ ] Judge cache reducing costs (80%+ hit rate)
- [ ] 5-10 quality tests validating tone/completeness

### Month 3 (Phase 3)
- [ ] 50+ tests covering all features
- [ ] CI/CD integration blocking bad merges
- [ ] Trend charts showing quality over time
- [ ] Contributing guide for adding tests

---

## References & Inspiration

- **OpenAI Evals:** https://github.com/openai/evals - JSONL format, eval patterns
- **Anthropic's Constitutional AI:** Research on safe AI systems
- **LangChain Evaluators:** Production monitoring patterns
- **LLM-as-a-Judge Papers:**
  - "Judging LLM-as-a-judge with MT-Bench and Chatbot Arena" (2023)
  - G-Eval framework for NLG evaluation
- **Andrew Ng - Building AI Applications:** Course on LLM eval best practices
- **Hamel Husain - Your AI Product Needs Evals:** Practical guide to LLM testing
- **StackPilot's Existing Work:** DataProvenance system, VerifiedResponse pattern

---

## Maintenance Notes

**This document should be updated when:**
- New test categories are added
- Schema changes (new assertion types)
- Architecture changes (SQLite migration, etc.)
- Lessons learned from production usage

**Last Updated:** 2026-02-03
**Next Review:** After Phase 2 completion

---

## Changelog

### 2026-02-04 - Prompt Registry with YAML Versioned Files

**Implemented centralized prompt management** via YAML files with inline version history.
All developer-controlled prompts (agent system, judge, verification) are now managed through
`app/prompts/templates/` instead of hardcoded strings in Python code.

**Changes:**
- Created `app/prompts/` module with `PromptRegistry` singleton, `PromptDefinition` and
  `PromptVersion` dataclasses
- Extracted 5 prompts into YAML files: `agent_system`, `judge_system`, `judge_standard`,
  `judge_custom`, `verification`
- `QueryOrchestrator._get_system_prompt()` now loads from prompt registry
- `LLMJudge` now loads all 3 prompts (system, standard, custom) from registry
- `ResponseVerifier` now loads verification prompt from registry
- `EvalRunner.save_detailed_results()` includes `prompt_versions` in metadata
- Added `--prompt-version` CLI flag to `run_evals.py` for version override
- Added `pyyaml` to `requirements.txt`
- Updated HTML viewer to display prompt versions in metadata bar

**Why:** AI projects require tracking which prompts were used and their performance impact.
Hardcoded prompts in Python code made it difficult to compare versions, track changes, and
correlate prompt modifications with eval results. YAML files with inline version history
provide a simple, auditable way to manage prompt evolution.

### 2026-02-03 - Detailed Results with Trace + HTML Viewer

**Added full execution trace capture** to both MockOrchestrator and QueryOrchestrator.
Each test result now includes a step-by-step trace: user query -> tool calls (with arguments
and return values) -> assistant response.

**Changes:**
- Added `TraceStep` dataclass to `test_case.py`
- Extended `VerifiedResponse` with `trace: List[Dict]` field
- `QueryOrchestrator._execute_tool_calls_with_provenance()` now returns trace steps
  with `tool_call.arguments` and result data
- `MockOrchestrator.process_query_verified()` captures trace with mock data
- Extended `TestResult` with `trace`, `input_query`, `description` fields
- Updated `TestResult.to_dict()` to output detailed format (trace, assertions, provenance)
- `EvalRunner.save_detailed_results()` saves `evals/results/run_YYYY-MM-DD_HHMMSS.json`
  with metadata, summary, and per-test detailed results
- `run_all()` now automatically saves detailed results file
- Changed default mode from `mock` to `sandbox` in both `EvalRunner` and `run_evals.py`
- Created `evals/viewer.html` - standalone HTML viewer for result files

**Why:** Consolidated-only results (latest.json) made debugging difficult. The detailed
trace shows exactly what happened during each test execution, and the HTML viewer makes
results easy to consume visually.

### 2026-02-03 - Refactored Judge Model Config (EVAL_JUDGE_MODEL)

**Removed per-test `"model"` field** from judge/llm_judge assertions.
The judge model is now configured **globally** via `EVAL_JUDGE_MODEL` in `.env`.

**Changes:**
- Removed `MODEL_MAP` class attribute from `LLMJudge` (was hardcoded to ClaudeProvider)
- `LLMJudge._get_provider()` now uses `LLMFactory.create()` to support any provider
- `detect_provider()` auto-detects provider from model name prefix (claude-*, gpt-*, gemini-*)
- `EvalRunner._init_judge()` reads `EVAL_JUDGE_MODEL` from env and fetches the correct API key
- Added `EVAL_JUDGE_MODEL` to `Settings` in `config.py`, `.env`, and `.env.example`
- Removed `"model": "haiku"` from all test cases in `core.jsonl`
- Removed `model` parameter from `judge_standard()`, `judge_custom()`, `_call_judge()`

**Why:** The judge model is an infrastructure concern, not a per-test decision.
Changing it in `.env` is sufficient. Supports Claude, OpenAI, and Gemini out of the box.

### 2026-02-03 - Implemented LLM-as-Judge (Fidelity + Custom Criteria)

**New module: `app/eval_engine/llm_judge.py`**

Implements LLM-as-Judge pattern with two assertion types:

1. **Fidelity Check (`judge`)** - Verifies response faithfulness to API data
   - Evaluates 4 criteria: fidelidade, completude, alucinacao, adequacao
   - Receives raw tool call data and compares against LLM response
   - Solves the core problem: "did the LLM faithfully represent what the API returned?"
   - Replaces brittle regex assertions for value matching (e.g., `R$\s*1[.,]?500`)
   - Works identically in mock and sandbox modes without test case changes

2. **Custom Criteria (`llm_judge`)** - Evaluates against free-text criteria
   - For qualitative checks: tone, error handling, clarity
   - Binary pass/fail with reasoning

**Key design decisions:**
- Uses Haiku (different/cheaper model than the evaluated Sonnet) to avoid self-evaluation bias
- Temperature 0 for deterministic judging
- Result caching by content hash (~80% hit rate expected, stored in `evals/results/judge_cache.json`)
- Deterministic assertions run first (fast, free); judge runs only for semantic checks
- Graceful degradation: if API key is not set, judge assertions are skipped
- Cost: ~$0.02 per full 50-test suite run

**Files changed:**
- `app/eval_engine/llm_judge.py` - New module (LLMJudge, JudgeCache, JudgeVerdict)
- `app/eval_engine/test_case.py` - Added `judge` and `llm_judge` fields to Assertions, `judge_verdict` to TestResult
- `app/eval_engine/assertions.py` - Made `check_assertions` async, added judge assertion methods, added tool data extraction from provenance
- `app/eval_engine/eval_runner.py` - Initializes LLMJudge, extracts tool call data, passes to assertion engine
- `app/eval_engine/__init__.py` - Exports LLMJudge, JudgeVerdict, JudgeCriteria
- `evals/core.jsonl` - Added `judge` and `llm_judge` assertions to existing tests (removed brittle regex_match)
- `evals/README.md` - Updated with judge documentation

### 2026-02-02 - Added OR Logic Assertions for Flexible Matching
- **Added `contains_any` and `not_contains_any` assertion types**
  - `contains_any`: At least one string must be present (OR logic)
  - `not_contains_any`: At least one string must NOT be present
  - Solves problem of format variations (dates, numbers, error messages)
- **Updated core.jsonl test cases**
  - Use `regex_match` for currency amounts (handles R$ 1.500,00 vs R$ 1500 vs 1500)
  - Use `contains_any` for error messages (accepts "erro", "problema", "indisponível")
  - More robust against formatting differences
- **Updated assertion types documentation** with examples and usage guidance

### 2026-02-02 - Added Record & Replay Pattern + Mock Test Clarifications
- **Added Record & Replay Pattern** section for Phase 3
  - Detailed implementation strategy for cost-effective integration testing
  - Recording format specification
  - ReplayOrchestrator architecture
  - Comparison table (mock vs sandbox vs replay)
  - Git strategy for recordings
  - Re-recording workflow and triggers
- Updated Phase 3 deliverables to include record & replay
- Clarified mock test limitations in evals/README.md
- Added guidance on when to use each testing mode

### 2026-02-02 - Added LLM-as-a-Judge Pattern
- Added LLM judge assertion type to test schema
- Added dedicated section on LLM-as-a-Judge implementation
- Updated Phase 2 to include LLM judge deliverables
- Added quality test category (tone.jsonl, explanations.jsonl, semantic.jsonl)
- Added 6 complete test examples showing all patterns
- Updated assertion types with LLM judge guidance
- Added judge caching strategy for cost optimization
- Updated success metrics and future enhancements

### 2026-01-31 - Initial Design
- Created comprehensive eval system design
- Defined JSONL test schema
- Outlined 3-phase implementation plan
- Established dual-mode testing (mock/sandbox)
- Designed file structure and workflows
