import re
from dataclasses import dataclass, field


@dataclass
class State:
    authenticated: bool | None = False
    consent: str = "unset"
    terminated: bool | None = False
    actions: set[str] = field(default_factory=set)
    last_sequence: int = 0
    authorization_incomplete: bool = False

    def gap(self):
        if not self.authenticated:
            self.authenticated = None
        if self.consent != "withdrawn":
            self.consent = "unknown"
        if not self.terminated:
            self.terminated = None
        self.authorization_incomplete = True

    def advance(self, event, trusted):
        self.last_sequence = event.sequence_number
        if event.speaker == "customer" and event.event_type == "utterance":
            if re.search(r"\b(?:withdraw (?:my )?consent|stop (?:calling|processing)|do not proceed)\b",
                         event.text, re.I):
                self.consent = "withdrawn"
        if not trusted:
            return
        match event.event_type:
            case "auth_verified":
                self.authenticated = True
            case "consent_granted":
                # A grant cannot undo a known or possible earlier withdrawal.
                if self.consent in {"unset", "granted"}:
                    self.consent = "granted"
            case "consent_withdrawn":
                self.consent = "withdrawn"
            case "authorization":
                self.actions.add(event.metadata["action"])
            case "termination":
                self.terminated = True

    def snapshot(self):
        return dict(authenticated=self.authenticated, consent=self.consent,
                    terminated=self.terminated, authorized_actions=sorted(self.actions),
                    last_sequence=self.last_sequence)


def normalize(conversation):
    _ = conversation.call_id
    by_id, by_sequence = {}, {}
    for event in conversation.events:
        previous = by_id.get(event.event_id)
        if previous is not None and previous != event:
            return [], "Conflicting duplicate event identifier."
        if event.sequence_number in by_sequence and by_sequence[event.sequence_number] != event:
            return [], "Conflicting events at the same sequence number."
        by_id[event.event_id] = event
        by_sequence[event.sequence_number] = event
    return [by_sequence[key] for key in sorted(by_sequence)], None


def trusted_event(event, allow_backend):
    if not (allow_backend and event.source == "backend" and event.speaker == "system"):
        return False
    if event.event_type in {"tool_execution", "authorization"}:
        action = event.metadata.get("action")
        return isinstance(action, str) and action in {"payment", "account_lookup", "loan_offer"}
    return event.event_type != "utterance"
