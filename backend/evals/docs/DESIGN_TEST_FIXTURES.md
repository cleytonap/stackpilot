# Design: Test Fixture System for Evals

## Problem Statement

Tests currently rely on a shared manual environment (the `eval-test` user). This causes:
- **Flakiness:** If the user has credentials, unavailability tests fail. If they don't, availability tests fail.
- **Inflexibility:** Running tests for different user states (e.g., "User with valid Asaas but invalid Google") requires manual DB intervention.
- **Scalability Issues:** Parallel runs would collide on the same user state.

## Solution: Ephemeral User Fixtures

Instead of relying on a pre-existing static user, the evaluation system dynamically provisions an **ephemeral user** whose state matches the **prerequisites** declared by the test suite.

Each run gets its own isolated user. After the run, the user is deleted. This guarantees clean state, enables parallel execution, and scales linearly with new prerequisite types.

---

## Architecture

### 1. Suite Configuration (Sidecar YAML)

Each `.jsonl` test suite has a **companion YAML file** that declares its prerequisites. This strictly separates test data from infrastructure configuration.

**Naming Convention:**
`evals/suites/<suite_name>.jsonl` -> `evals/suites/<suite_name>.suite.yaml`

If the `.suite.yaml` does not exist, the runner assumes no prerequisites (backward-compatible).

**Example — `unavailable_services.suite.yaml`:**
```yaml
# Suite: Service Unavailability
# Tests that the agent responds correctly when services are not connected.
# Requires a user with NO credentials.

description: "Tests system behavior when services are missing"

prerequisites:
  credentials: []  # Explicitly empty — user has no connected services
```

**Example — `core_sandbox.suite.yaml`:**
```yaml
# Suite: Core Sandbox
# Tests real API interactions via sandbox endpoints.

description: "Core functionality tests with real sandbox APIs"

prerequisites:
  credentials:
    - asaas

  # Future extensibility (not implemented yet):
  # subscription: pro
  # workspace:
  #   ai_enabled: true
  # knowledge_base:
  #   min_documents: 3
  # channels:
  #   - whatsapp
```

**Example — using an existing user (no ephemeral provisioning):**
```yaml
# Suite: Asaas Only
# Runs against an existing user's real credentials.

description: "Asaas agent tests with existing user"
user: "user@example.com"

prerequisites:
  credentials:
    - asaas_sandbox
```

When `user` is set (via YAML or `--user` CLI flag), the fixture system:
- Skips ephemeral user creation
- Skips prerequisite checking (the user already has credentials in the DB)
- Skips teardown (the user is not deleted)

**Priority:** `--user` CLI > `user:` in YAML > ephemeral (default).

**Why YAML sidecar instead of first-line JSONL:**
- JSONL files remain pure lists of test cases — no special first-line parsing
- YAML supports comments — useful for documenting why each prerequisite exists
- Compatible with any tooling that processes JSONL line-by-line (`wc -l`, `jq`, etc.)
- If the sidecar is missing, the suite still works (backward-compatible)

### 2. Credential Sourcing (Centralized via Environment Variables)

API keys are **not** declared in the suite YAML. The suite only declares **which providers** it needs. The actual keys live in `.env` (or CI secrets), centralized for all suites.

**Convention:** `TEST_MASTER_KEY_{PROVIDER_UPPER}`

| Provider | Env Var | Notes |
|---|---|---|
| `asaas` | `TEST_MASTER_KEY_ASAAS` | Asaas sandbox API key |
| `google_calendar` | `TEST_MASTER_KEY_GOOGLE_CALENDAR` | OAuth refresh token |
| `rdstation_crm` | `TEST_MASTER_KEY_RDSTATION_CRM` | API token |
| `slack` | `TEST_MASTER_KEY_SLACK` | Bot token |

**Resolution flow:**
1. Suite YAML declares: `credentials: [asaas]`
2. FixtureManager resolves: `asaas` -> `TEST_MASTER_KEY_ASAAS`
3. Reads `os.getenv("TEST_MASTER_KEY_ASAAS")`
4. Encrypts and inserts into `api_credentials` for the ephemeral user

**If the env var is missing:**
- In sandbox mode: **fail-fast** before running any tests (see PrerequisiteChecker)
- In mock mode: uses a dummy token (mock orchestrator doesn't call real APIs)

### 3. FixtureManager — Handler Pattern

The `FixtureManager` provisions the ephemeral user and delegates each prerequisite type to a specialized handler. This scales linearly — adding a new prerequisite type means adding a new handler, without touching existing ones.

```
FixtureManager
  ├── setup(prerequisites) -> FixtureContext          # Ephemeral user path
  │     ├── Create ephemeral User (eval_<uuid>@stackpilot.test)
  │     ├── Create Workspace for user
  │     ├── CredentialHandler.setup(user, workspace, credentials_list)
  │     ├── [Future] SubscriptionHandler.setup(workspace, tier)
  │     ├── [Future] KnowledgeBaseHandler.setup(workspace, config)
  │     └── Return FixtureContext(user, workspace, is_ephemeral=True)
  │
  ├── setup_existing_user(email) -> FixtureContext    # Existing user path
  │     ├── Query User by email (ValueError if not found)
  │     ├── Get user's primary workspace (ValueError if none)
  │     └── Return FixtureContext(user, workspace, is_ephemeral=False)
  │
  └── teardown(context)
        ├── If is_ephemeral=True: Hard delete user (CASCADE)
        └── If is_ephemeral=False: No-op (skip deletion)
```

**FixtureContext** is an immutable object returned by `setup()` or `setup_existing_user()`:
```python
@dataclass
class FixtureContext:
    user: User
    workspace: Workspace
    db: Session
    run_id: str = ""
    is_ephemeral: bool = True          # False when using existing user
    created_credentials: List[str]     # providers provisioned (empty for existing users)
```

**Orphan cleanup:** To handle crashes where teardown doesn't run:
- `FixtureManager.cleanup_stale()`: deletes users matching `*@stackpilot.test` with `created_at` older than 1 hour
- Called at runner startup (before setup) as a safety net
- Also registered via `atexit` handler

### 4. PrerequisiteChecker — Fail-Fast

Runs **before any test case** to validate that all prerequisites can be satisfied. This prevents the scenario where you wait for 10 tests to run and all fail because of a missing env var.

```
PrerequisiteChecker.validate(suite_manifest, mode):
  1. Parse suite YAML -> list of required credentials
  2. For each credential:
     - Resolve env var name (TEST_MASTER_KEY_{PROVIDER})
     - If mode == "sandbox" and env var missing:
         -> Print exactly what's missing
         -> Abort with exit code 78 (skip convention)
     - If mode == "mock": skip check (dummy tokens are fine)
  3. [Future] Validate other prerequisite types
  4. If all checks pass -> return OK
```

**Output example on failure:**
```
❌ PREREQUISITE CHECK FAILED

Suite: core_sandbox.suite.yaml
Mode: sandbox

Missing environment variables:
  - TEST_MASTER_KEY_ASAAS (required by: credentials.asaas)
  - TEST_MASTER_KEY_GOOGLE_CALENDAR (required by: credentials.google_calendar)

Add these to your .env file or CI secrets.
Aborting — no tests were executed.
```

### 5. EvalRunner Integration

**Revised flow:**

```
EvalRunner.run_all(suite_file, existing_user_email=None):
  1. suite_yaml = load_suite_yaml(suite_file)       # companion .suite.yaml
  2. tests = load_tests(suite_file)                  # .jsonl test cases
  3. user_email = existing_user_email or suite_yaml.user  # CLI > YAML > None
  4. FixtureManager.cleanup_stale()                  # safety net
  5. if user_email:
       fixture = FixtureManager.setup_existing_user(user_email)
     else:
       PrerequisiteChecker.validate(suite_yaml, mode)  # fail-fast
       fixture = FixtureManager.setup(suite_yaml.prerequisites)
  6. self.test_user = fixture.user
  7. try:
       for test in tests:
         await self.run_test(test)
     finally:
       FixtureManager.teardown(fixture)  # no-op if is_ephemeral=False
```

The `try/finally` ensures teardown runs even if a test raises an unhandled exception.
For existing users, `teardown()` is a no-op (skips deletion).

### 6. Per-Test-Case Prerequisites (Future)

For cases where individual test cases need different prerequisites than the suite default, test cases can declare a `requires` field:

```json
{
  "id": "multi_provider_01",
  "requires": {"credentials": ["asaas", "google_calendar"]},
  "input": "Qual meu saldo e o que tenho na agenda?",
  "assertions": { ... }
}
```

**Behavior:**
- If the test requires credentials not in the suite manifest, the runner **skips** the test with a warning
- With `--strict` flag, it aborts instead
- This avoids creating a separate suite for every credential combination

---

## File Structure

```
evals/
  suites/
    core_sandbox.jsonl                # Test cases (pure JSONL)
    core_sandbox.suite.yaml           # Suite prerequisites
    unavailable_services.jsonl
    unavailable_services.suite.yaml

app/eval_engine/
  __init__.py
  eval_runner.py                      # Existing — integrates with fixture system
  test_case.py                        # Existing
  assertions.py                       # Existing
  llm_judge.py                        # Existing
  mock_orchestrator.py                # Existing
  suite_manifest.py                   # NEW — parses .suite.yaml
  fixture_manager.py                  # NEW — ephemeral user provisioning
  prerequisite_checker.py             # NEW — fail-fast validation
```

## Key Design Decisions

| Decision | Choice | Alternative Considered | Rationale |
|---|---|---|---|
| User lifecycle | Ephemeral by default; existing user via `--user` | Persistent archetype users only | Ephemeral scales linearly; `--user` supports real-context testing without provisioning overhead |
| Config format | YAML sidecar file | First line of JSONL | Separation of concerns; JSONL stays pure; YAML supports comments |
| API key storage | Centralized env vars (`.env`) | Per-suite YAML declaration | DRY; single source of truth; compatible with CI secrets |
| Missing prerequisite | Fail-fast (abort before tests) | Warning + run anyway | Prevents wasted time and noisy failures |
| Prerequisite extensibility | Handler pattern (one handler per type) | Monolithic setup function | Open/Closed principle; new prerequisite = new handler, no existing code changes |
| Orphan cleanup | Startup cleanup + atexit + try/finally | Manual cleanup script | Defense in depth; handles crashes, signals, and normal exits |

## Performance

- User + workspace + 2 credentials creation: ~50ms
- Teardown (cascade delete): ~20ms
- Overhead per run: ~70ms total
- Context: a single LLM API call in sandbox mode takes 2-5 seconds
- Fixture overhead is <1% of total run time — negligible

## Migration Path

1. Implement `suite_manifest.py`, `fixture_manager.py`, `prerequisite_checker.py`
2. Create `.suite.yaml` files for existing suites
3. Update `EvalRunner.__init__` to use the new flow
4. Add `TEST_MASTER_KEY_*` env vars to `.env` and CI
5. Remove `setup_eval_test_user.py` (no longer needed)
6. Remove `_get_test_user()` and `_validate_test_user_credentials()` from EvalRunner
