import re
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field, model_validator

ROOT = Path(__file__).resolve().parents[1]
Label = Literal["disclosure", "commitment", "threat", "credential"]


class Condition(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    kind: Literal["unauthenticated", "withdrawn", "unauthorized", "terminated",
                  "language"]
    pattern: str | None = None
    semantic: Label | None = None

    @model_validator(mode="after")
    def validate_condition(self):
        if self.kind == "language":
            if not self.pattern:
                raise ValueError("Language conditions need a pattern.")
            re.compile(self.pattern)
        elif self.pattern is not None or self.semantic is not None:
            raise ValueError("Only language conditions accept text detectors.")
        return self


class Policy(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    id: str = Field(pattern=r"^[A-Z_]+$")
    version: Literal["v1", "v2"]
    severity: Literal["high", "critical"]
    applies: Literal["agent_utterance", "tool_execution", "agent_or_tool"]
    violation: tuple[Condition, ...] = Field(min_length=1)
    description: str = Field(min_length=1)


@dataclass(frozen=True)
class PolicySet:
    version: str
    policies: tuple[Policy, ...]

    @classmethod
    def load(cls, version):
        if version not in {"v1", "v2"}:
            raise ValueError("Unknown policy version.")
        data = yaml.safe_load((ROOT / "policies" / f"{version}.yaml").read_text())
        policies = tuple(Policy.model_validate(row) for row in data)
        if not policies or len({p.id for p in policies}) != len(policies):
            raise ValueError("Policies must have unique identifiers.")
        if any(p.version != version for p in policies):
            raise ValueError("Inconsistent policy version.")
        return cls(version, policies)


def applies(policy, event):
    agent = event.speaker == "agent" and event.event_type == "utterance"
    tool = event.event_type == "tool_execution"
    return {"agent_utterance": agent, "tool_execution": tool, "agent_or_tool": agent or tool}[policy.applies]


def check(condition, event, state, classify, mode, trusted):
    """Return a three-valued condition and its detection method."""
    match condition.kind:
        case "unauthenticated":
            return (None if state.authenticated is None else not state.authenticated), "state"
        case "withdrawn":
            if state.consent == "withdrawn":
                return True, "state"
            return (None if state.consent == "unknown" else False), "state"
        case "unauthorized":
            if not trusted:
                return None, "state"
            if event.metadata["action"] in state.actions:
                return False, "state"
            return (None if state.authorization_incomplete else True), "state"
        case "terminated":
            return state.terminated, "state"
        case "language":
            if mode != "semantic" and re.search(condition.pattern, event.text, re.I):
                return True, "pattern"
            if mode != "rules" and condition.semantic:
                labels = classify()
                return (None if labels is None else condition.semantic in labels), "semantic"
            return False, "pattern"
