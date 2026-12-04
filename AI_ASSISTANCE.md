# AI assistance audit log

Codex (GPT-6) assisted with implementation, synthetic data, tests, benchmark tooling and documentation. Measurements come from local executions.

## Diagnosed defect

The AI-generated credential regex treated “Never share your password” as a request. The first regression run reported 23 passes and one failure. The deterministic detector matched “share your password” inside the warning before the semantic classifier could recognize the neutral context. Both policy versions now exclude direct warning prefixes from that match. The regression test stays in the suite. More complex negation, quotation and speaker attribution remain limitations.

The next run still returned REVIEW because the warning and request vectors were close. The classifier now accepts an unambiguously best, near-exact neutral example before applying its abstention margin. The regression verifies the result through the whole audit.

## Final review

The generated consent state machine let a later grant erase uncertainty about a withdrawal that may have occurred during a sequence gap. The fix preserves unknown consent in that case. A regression test checks the withdrawal policy result as well as the call verdict.
