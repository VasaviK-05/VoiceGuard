import json
from typing import Annotated, Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, StringConstraints

Identifier = Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9_.-]{1,80}$")]
Kind = Literal["utterance", "auth_verified", "consent_granted", "consent_withdrawn",
               "authorization", "tool_execution", "termination"]


class Event(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    call_id: Identifier
    event_id: Identifier
    sequence_number: int = Field(strict=True, ge=1, le=100_000)
    timestamp: AwareDatetime
    speaker: Literal["agent", "customer", "system"]
    event_type: Kind = "utterance"
    text: str = Field(default="", max_length=8000)
    metadata: dict[str, str | bool | int] = Field(default_factory=dict, max_length=20)
    source: Literal["transcript", "backend"] = "transcript"


class Conversation(BaseModel):
    model_config = ConfigDict(extra="forbid")
    events: list[Event] = Field(min_length=1, max_length=10_000)

    @property
    def call_id(self):
        call_id = self.events[0].call_id
        if any(event.call_id != call_id for event in self.events):
            raise ValueError("Each conversation must contain exactly one call ID.")
        return call_id


def read_jsonl(lines):
    for number, line in enumerate(lines, 1):
        if line.strip():
            try:
                yield Conversation.model_validate_json(line)
            except ValueError as error:
                raise ValueError(f"Invalid conversation on JSONL line {number}.") from error


def parse_upload(body):
    try:
        payload = json.loads(body)
    except json.JSONDecodeError:
        return list(read_jsonl(body.splitlines()))
    if isinstance(payload, list):
        return [Conversation.model_validate(item) for item in payload]
    return [Conversation.model_validate(payload)]
