# Problem 4 – AI Voice Agent Safety & Invariant Verification

Candidate Name: Vasavi Gayathri Kasina 
Institution & Roll Identifier: VIT-AP 23BCE9234 
GitHub Repository Link: https://github.com/VasaviK-05/VoiceGuard
Target Commit Hash: [Obtain the exact frozen SHA after the final commit with `git rev-parse HEAD` and provide it with the external submission.]

## 1. Problem Definition

Audit autonomous financial voice-agent logs at a target of 100,000 calls per day. Detect violations at the turn where they occur, route incomplete evidence to human review, and preserve enough context to explain each decision.

## 2. Solution Approach with usecase

1. Load a synthetic conversation or JSONL batch.
2. Audit ordered events against six YAML policies.
3. Inspect the triggering turn and its prior state.
4. Replay the conversation under v2 and compare changes.

For example, an agent who reveals a balance before verified authentication fails even if authentication happens later. The prototype uses a local language classifier for paraphrases and reserves REVIEW for unresolved evidence.

## 3. User Interface Design wherever applicable

The FastAPI dashboard shows verdict counts, violation categories and a call timeline. Highlighted turns show the violated policy, redacted text and the reason. Replay reports changed verdicts, added or removed findings and rate changes.

## 4. System Architecture & Technical Approach

Pydantic validates events. Dictionaries detect duplicate identities and sequence collisions, then the evaluator sorts each call by sequence. A per-call state machine tracks authentication, consent, authorization and termination. Each YAML rule is a conjunction evaluated on the state before its triggering event. Pattern matching and a cosine-similarity classifier provide complementary language signals. A confirmed violation takes precedence over an unresolved check. Stable finding IDs incorporate the call, event, policy and version.

## 5. Invariants, Concurrency & Edge Conditions

Only simulated trusted system events can establish authentication. Sequence gaps and conflicting event IDs require review unless trusted evidence independently confirms a violation. The 26-test suite includes property-based reordering and duplication, fake provenance, missing termination, state isolation across threads, policy version consistency, verifier failure and evidence linkage. Batch execution is sequential.

## 6. Empirical Benchmarks & Performance Metrics

Each mode evaluated the same 100,000 synthetic calls at about 30 events per call (seed 2025, Python 3.12.0, macOS 26.5.2, x86-64, 32 GB, one sequential process). Rule-only F1 was 0.500, semantic-only 0.604 and hybrid 0.911. Hybrid processed 424 calls/s and 12,673 events/s at 2.50 ms p95 and 35.36 MiB process peak. At a paced 10× burst it handled 349 events/s at 7.48 ms p95. Among 33,424 critical synthetic positives, hybrid returned FAIL for 25,218, REVIEW for 8,206 (24.55%), and PASS for zero. An additional implied credential request outside the benchmark returned PASS, so the benchmark does not establish zero unsafe passes on unseen input. No finding-consistency probe failed. Full metrics are in reports/benchmark.json.

## 7. Trade-Off Analysis & Scalability Limits

The local classifier keeps setup quick and removes external dependencies. Language coverage and speaker attribution limit accuracy. Similarity thresholds are heuristic and synthetic results cannot establish performance on real calls. At 10× average arrivals the language verifier accounts for most CPU time. If larger measured loads require more capacity, partition independent calls across processes and preserve sequence order within each call.

## 8. AI Assistance Audit Log (Mandatory)

Codex (GPT-6) assisted with implementation and verification. Its first credential regex flagged “Never share your password” as a request. A regression test isolated the pattern, which now excludes direct warnings. The classifier was also adjusted to accept a clearly best, near-exact neutral example when the warning and request scores are close. The test now passes. See AI_ASSISTANCE.md for the debugging record.
