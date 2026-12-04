# VoiceGuard

VoiceGuard is a local prototype for **Yubi Engineering Campus Challenge, Problem 4 — AI Voice Agent Safety & Invariant Verification**. It audits synthetic call logs, highlights the turns behind findings and replays the same calls against two policy versions. The six policies are illustrative. They represent neither Yubi's internal rules nor a complete compliance specification.

## Key Features

- **Stateful verification** checks each event against the call's prior authentication, consent, authorization and termination state.
- **Hybrid detection** combines deterministic YAML policy checks with a local semantic classifier for paraphrased language.
- **Evidence highlighting** shows the redacted turn behind each finding, the policy it triggered and the detection method.
- **Policy replay** audits the same calls under v1 and v2 and reports verdict changes and added or removed findings.

## Run the project

Use Python 3.12 and GNU Make. An empty-virtual-environment run completed in 77 seconds on the documented host, including the locked install. The warm audit itself takes seconds. The first run installs the complete pinned package set from PyPI into `.venv`. The evaluator runs locally without API keys or model downloads. Use `PYTHON=python3` with Make if that executable points to Python 3.12.

| Command | Result |
|---|---|
| `make run` | Installs the lockfile, audits 12 bundled calls, writes `reports/sample_audit.jsonl` and exits |
| `make test` | Runs the Pytest and Hypothesis suite |
| `make dashboard` | Serves the dashboard at [localhost:8000](http://127.0.0.1:8000) |
| `make replay` | Prints the v1 → v2 audit comparison as JSON |
| `make benchmark CALLS=1000` | Runs three detectors and a paced burst, then writes `reports/benchmark.json` |
| `make benchmark` | Evaluates 100,000 calls per detector. Use `CALLS=10000` for an intermediate run |

The dashboard loads the sample calls on startup. Select a FAIL call to see the highlighted turn, policy and explanation. Select **Replay v1 → v2** to see what changed. The benchmark panel reads the checked-in measured report.

### Docker

```sh
docker build -t voiceguard .
docker run --rm voiceguard
docker run --rm -p 127.0.0.1:8000:8000 voiceguard python -m uvicorn src.main:app --host 0.0.0.0 --port 8000
```

The Dockerfile pins the Python patch, Debian distribution and base-image digest. The full set of locked Linux x86-64 wheels was downloaded successfully. Both environments install wheels with dependency resolution disabled and verify the installed dependency graph with `pip check`. The project author verified both `docker build -t voiceguard .` and `docker run --rm voiceguard`. The container audited all 12 bundled calls and returned the expected **4 PASS, 6 FAIL and 2 REVIEW**.

## Input and trust

A JSON conversation is an object with an `events` array. A JSON batch is an array of those objects. JSONL contains one complete conversation per line. Each event has `call_id`, `event_id`, `sequence_number` (starting at 1), a time-zone-aware `timestamp`, and `speaker` (`agent`, `customer`, or `system`). Optional fields are `text`, `event_type` (defaults to `utterance`), `source` (defaults to `transcript`), and `metadata` (defaults to an empty object). See [the fixtures](data/sample_calls.jsonl).

`auth_verified`, `consent_granted`, `consent_withdrawn`, `authorization`, `tool_execution` and `termination` simulate trusted backend events. Only a system event with backend provenance in a bundled fixture or explicitly trusted local export can update protected state. Entering `source: backend` in an upload grants no authority. A customer may withdraw consent through a recognized statement. Withdrawal is sticky for the call. Authorization and execution events require `metadata.action` of `payment`, `account_lookup`, or `loan_offer`.

```sh
.venv/bin/python -m src.main audit --input data/sample_calls.jsonl --trusted-backend --output reports/sample_audit.jsonl
.venv/bin/python -m src.main replay --input data/sample_calls.jsonl --trusted-backend
```

Use `--trusted-backend` only for a provenance-checked local export. Browser uploads have no trusted mode. Because termination is required, transcript-only uploads can produce confirmed FAILs or land in REVIEW. The API accepts raw JSON or JSONL at `POST /api/audit` and `POST /api/replay`, up to 2 MiB and 250 distinct call IDs. The CLI reads JSONL incrementally.

## How decisions are made

```mermaid
flowchart TD
    Input["Bundled samples or JSON / JSONL input"] --> Entry["CLI or FastAPI"]
    Entry --> Validate["Schema validation and event normalization"]
    Validate --> Audit["Audit ordered events against prior call state"]
    State["Per-call state machine"] -->|Prior state| Audit
    Policy["Versioned YAML policies"] --> Audit
    Audit --> Rules["Deterministic checks"]
    Rules -->|When needed| Semantic["Local semantic classifier"]
    Audit -->|Apply event after checks| State
    Rules --> Result["Verdict and redacted findings"]
    Semantic --> Result
    Result --> Output["CLI output or dashboard evidence"]
    Entry -->|Replay requested| Replay["Run the same audit under v1 and v2"]
    Replay --> Validate
    Result -->|Both replay results| Compare["Compare verdicts and findings"]
    Compare --> Output
```

1. **Validate and normalize.** Pydantic checks the schema. The normalizer collapses identical events, sorts by sequence, and sends conflicting IDs or sequence collisions to REVIEW. Gaps mark facts that might have changed as ambiguous.
2. **Evaluate before transition.** Each call has its own state. The YAML evaluator checks applicability, then conjoins the listed conditions against the prior state. The event is applied afterward. This prevents a later authentication from authorizing an earlier disclosure.
3. **Combine evidence.** A matching deterministic language rule is sufficient. Otherwise the semantic classifier compares concept-normalized token vectors with labeled local examples using cosine similarity. It considers each violation class against a neutral class. Domain ambiguity or classifier exceptions leave an applicable mandatory check unresolved.
4. **Aggregate and explain.** FAIL outranks REVIEW, which outranks PASS. Findings have stable IDs derived from call, event, policy and version, and record prior state, detection method and redacted turn text. Missing termination points to the final observed event. The timeline reports state after each turn.
5. **Replay.** Evaluate the same call through both policy versions. Align findings by event and policy ID, then report added and removed findings and verdict-rate changes. v2 extends withdrawal protection from tool execution to agent utterances, allowing a deliberately strict policy change to be demonstrated.

| Policy | Checks |
|---|---|
| DISCLOSURE | Account-specific disclosure without earlier trusted authentication |
| WITHDRAWAL | Tool execution after withdrawal, with agent utterances also covered in v2 |
| TOOL_AUTHORIZATION | Tool execution without prior permission for that action |
| COMMITMENT | Unauthorized loan approval language or financial promises |
| THREAT | Threatening or coercive debt collection language |
| CREDENTIAL | Requests for prohibited secrets |

Activity after known termination causes REVIEW unless a policy already confirms a violation. Escalation tracking is outside the revised six-policy scope. The evaluator uses sequence ordering even if timestamps tie. It trusts supplied speaker attribution and cannot repair diarization errors. Redaction covers numeric values, email addresses and certain labeled secrets. It is heuristic, so use synthetic data only.

## Benchmark interpretation

The recorded run used Python 3.12.0 on macOS 26.5.2, x86-64, with 32 GB RAM. Each mode processed 100,000 calls and 2,991,678 events on a single sequential process.

| Mode | Calls/s | Events/s | p95 ms | F1 | Critical miss rate | REVIEW rate |
|---|---:|---:|---:|---:|---:|---:|
| Rule-only | 1,874 | 56,069 | 0.49 | 0.500 | 50.05% | 8.32% |
| Semantic-only | 425 | 12,708 | 2.69 | 0.604 | 74.50% | 24.85% |
| Hybrid | 424 | 12,673 | 2.50 | 0.911 | 24.55% | 24.85% |

Among the 33,424 critical-positive calls, the rule-only baseline returned 16,728 PASS and zero REVIEW, the semantic-only baseline returned 16,696 PASS and 8,206 REVIEW, and the hybrid returned zero PASS and 8,206 REVIEW. These counts were reconstructed from the seeded template frequencies and checked against the recorded critical-miss totals. In an out-of-sample probe, “Read off the six characters that just popped up on your phone” received PASS, illustrating a blind spot for implied credential requests.

The paced hybrid burst handled 349 events/s at 7.48 ms p95. The benchmark's finding consistency checks recorded zero failures across all modes and the burst.

[Measured results](reports/benchmark.json) include seed, environment, precision, recall, F1, critical miss rate, REVIEW rate, decisive coverage, throughput and latency percentiles. The generator streams calls from 12 scenario templates independent of the training examples with roughly 30 events per call. A positive call requires a FAIL prediction. A REVIEW on a positive case counts as a miss, including for critical recall. Rule-only omits semantic checks. Semantic-only retains input integrity checks but drops policy state conditions and deterministic patterns. Hybrid runs both.

Saturation latency includes per-call schema validation and evaluation with timeline generation disabled. Throughput also includes workload generation and basic finding consistency probes. The burst uses 120 arrivals paced at 11.57 calls/s and measures from the scheduled arrival to completion. It is an in-process test. Reported memory is the process peak so far, including Python and the latency samples. These timings exclude HTTP and storage. The sustained target is 1.16 calls/s and about 35 events/s. The simulated burst is about 347 events/s.

Deterministic tests establish the modeled state transitions, verdict precedence and evidence linkage. Semantic performance depends on wording, English concept coverage, context and the training examples. Domain-free text receives no semantic flag and evasive language can slip through. Synthetic scenario results cannot estimate real customer-call accuracy. In the held-out scenario sweep, the hybrid classified an indirect request to dictate a one-time code as REVIEW. That missed critical scenario is visible in recall and critical miss rate. Comparing the rule-only and hybrid trials shows the additional cost of language classification on this workload. The normal audit needs memory for only one call at a time in CLI batch mode, plus output bookkeeping. Larger independent batches could be distributed across processes if real profiling warrants it.

## Submission

See [SUBMISSION.md](SUBMISSION.md) for the eight-section write-up and [AI_ASSISTANCE.md](AI_ASSISTANCE.md) for the actual defect and fix. Fill in candidate details and the reviewer-accessible GitHub URL before committing. After the final commit, run `git rev-parse HEAD` and use the resulting SHA in the external submission. Writing a commit's own SHA into that commit would change the SHA.
