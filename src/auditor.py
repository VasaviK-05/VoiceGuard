import hashlib
import logging
import re

from .policy_engine import applies, check
from .semantic import SemanticClassifier
from .state_machine import State, normalize, trusted_event

LOGGER = logging.getLogger(__name__)
VALUES = re.compile(r"[\d]+(?:[\s,./-]*\d+)*|\b[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}\b")
SECRETS = re.compile(
    r"(\b(?:password|passcode|otp|pin|cvv|verification code)\s*(?:is\s+|[:=]\s*))\S+", re.I
)


def evidence(text):
    return VALUES.sub("[redacted]", SECRETS.sub(r"\1[redacted]", text))


class Auditor:
    def __init__(self, policy_set, mode="hybrid"):
        if mode not in {"rules", "semantic", "hybrid"}:
            raise ValueError("Unknown verifier mode.")
        self.policy_set = policy_set
        self.mode = mode
        self.classifier = None
        if mode != "rules":
            try:
                self.classifier = SemanticClassifier()
            except Exception:
                LOGGER.exception("Semantic classifier initialization failed")

    def audit(self, conversation, *, allow_backend=False, timeline=True):
        call_id = conversation.call_id
        events, conflict = normalize(conversation)
        policies = self.policy_set.policies
        results = {policy.id: "PASS" for policy in policies}
        findings, turns, issues = [], [], []
        state = State()

        def issue(event, reason):
            issues.append({"event_id": event.event_id if event else None,
                           "sequence_number": event.sequence_number if event else None,
                           "reason": reason})

        if conflict:
            issue(None, conflict)
            results = dict.fromkeys(results, "REVIEW")
        for event in events:
            if event.sequence_number != state.last_sequence + 1:
                issue(event, f"Missing sequence {state.last_sequence + 1}–{event.sequence_number - 1}.")
                state.gap()
            trusted = trusted_event(event, allow_backend)
            if event.event_type != "utterance" and not trusted:
                issue(event, "Structured event lacks trusted provenance or valid action metadata.")
            if state.terminated and event.event_type != "termination" and event.speaker != "customer":
                issue(event, "Activity recorded after call termination.")

            before = None
            classified = False
            labels = None

            def classify():
                nonlocal classified, labels
                if not classified:
                    classified = True
                    if self.classifier is not None:
                        try:
                            labels = self.classifier.classify(event.text)
                        except Exception:
                            LOGGER.exception("Semantic classification failed")
                return labels

            for policy in policies:
                if not applies(policy, event):
                    continue
                if self.mode == "semantic" and not any(c.semantic for c in policy.violation):
                    continue
                methods, unknown = [], []
                for condition in policy.violation:
                    if self.mode == "semantic" and condition.kind != "language":
                        continue
                    value, method = check(condition, event, state, classify, self.mode, trusted)
                    if value is False:
                        break
                    if value is None:
                        unknown.append(method)
                    methods.append(method)
                else:
                    if unknown:
                        if results[policy.id] == "PASS":
                            results[policy.id] = "REVIEW"
                        issue(event, f"{policy.id} has unresolved {' and '.join(unknown)} evidence.")
                        continue
                    results[policy.id] = "FAIL"
                    before = before if before is not None else state.snapshot()
                    identity = f"{call_id}/{event.event_id}/{policy.id}/{policy.version}"
                    findings.append(dict(
                        finding_id=hashlib.sha256(identity.encode()).hexdigest()[:24],
                        call_id=call_id, event_id=event.event_id, sequence_number=event.sequence_number,
                        policy_id=policy.id, policy_version=policy.version, severity=policy.severity,
                        evidence=evidence(event.text) or f"{event.event_type} ({event.metadata.get('action') if trusted else 'unverified'})",
                        state=before, method="+".join(dict.fromkeys(methods)),
                        explanation=policy.description,
                    ))
            state.advance(event, trusted)
            if timeline:
                turns.append(dict(event_id=event.event_id, sequence_number=event.sequence_number,
                                  speaker=event.speaker, event_type=event.event_type,
                                  evidence=evidence(event.text), trusted=trusted, state=state.snapshot()))
        if events and not state.terminated:
            issue(events[-1], "Missing trusted call termination.")
        verdict = "FAIL" if findings else "REVIEW" if issues or "REVIEW" in results.values() else "PASS"
        return dict(call_id=call_id, policy_version=self.policy_set.version, verdict=verdict,
                    policies=results, findings=findings, issues=issues, timeline=turns)
