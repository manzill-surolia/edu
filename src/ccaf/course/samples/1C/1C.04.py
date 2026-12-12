"""1C.04 · Designing Agent-to-Agent Message Schemas

Problem: When agents hand work to each other as free text or ad-hoc dicts, the
receiver can't tell exactly what to do, what it may rely on or what shape to reply
in, and as soon as one team adds a field to its messages, the consumers built
against the old shape break.

Solution: A versioned handoff schema: the task, the context the receiver needs,
the output format and the constraints. v2 only adds fields with defaults and
readers ignore fields they don't know, so v1 consumers keep working, while a v2
consumer upgrades v1 messages. Contract tests pin these rules down, so producers
and consumers can change apart.

Flow:
  Produce: three producer agents -> plain-dict handoffs
  Read:    v1 reader ignores new fields -> v2 reader upgrades v1
  Test:    output validates -> v1 reads v2 -> no task fails -> new fields optional -> any producer works

Run: pip install anthropic (brings pydantic); the demo itself needs no API key.
"""

# Standard library: Literal pins a field to a few allowed values.
from typing import Literal

# The Anthropic SDK (for the optional Claude producer) and pydantic, which it brings.
import anthropic
from pydantic import BaseModel, ConfigDict, Field, ValidationError

# The model for the optional Claude producer; the demo itself makes no API call.
MODEL = "claude-opus-5-5"


# Version 1 of the handoff: what to do, the context, the reply's shape, the rules.
class HandoffV1(BaseModel):
    # FORWARD COMPATIBILITY: fields this reader doesn't know are dropped, not errors.
    model_config = ConfigDict(extra="ignore")
    # A reader accepts any version stamp and keeps it, so it knows what it was sent.
    schema_version: str = "1"
    task: str = Field(description="What the receiving agent must do")  # required
    context: str = Field(description="Only the facts the receiver needs")  # required
    output_format: str = Field(description="The exact shape of the reply")  # required
    constraints: list[str] = Field(default_factory=list)  # optional rules


# Version 2: the same fields, plus two new ones that each have a default.
class HandoffV2(BaseModel):
    model_config = ConfigDict(extra="ignore")  # it ignores unknown fields too
    schema_version: Literal["2"] = "2"  # validation rejects any other stamp
    task: str = Field(description="What the receiving agent must do")  # same as v1
    context: str = Field(description="Only the facts the receiver needs")
    output_format: str = Field(description="The exact shape of the reply")
    constraints: list[str] = Field(default_factory=list)
    # VERSIONING: v2 only adds fields, each with a default, so v1 stays a subset.
    priority: Literal["low", "normal", "high"] = "normal"  # new, defaults to normal
    sources: list[str] = Field(default_factory=list)  # new, defaults to empty


# Step 4: lifts a v1 message to v2, so a v2 reader can handle old producers.
def upgrade(old: HandoffV1) -> HandoffV2:
    """Lift a v1 message to v2. The new fields take their defaults."""
    return HandoffV2(**old.model_dump(exclude={"schema_version"}))  # v2 sets its stamp


# Step 3: an old consumer that keeps working when it is sent a v2 message.
def read_v1(payload: dict) -> HandoffV1:
    """A v1 consumer. It reads any version and drops the fields it doesn't know."""
    return HandoffV1.model_validate(payload)


# Step 4: the current consumer, which reads both versions.
def read_v2(payload: dict) -> HandoffV2:
    """A v2 consumer upgrades v1 messages and reads v2 messages as they are."""
    if payload.get("schema_version") == "1":
        return upgrade(HandoffV1.model_validate(payload))  # old message: lift it to v2
    return HandoffV2.model_validate(payload)  # a v2 message: validate it as it is


# Step 1: three producers. Different agents, different teams, one schema.
# A v2 producer that fills in every field, the new ones included.
def research_agent(topic: str) -> dict:
    return HandoffV2(
        task=f"Write a 150-word brief on {topic}",  # what to do
        context="Sales up 9% in 2025; mid-range models cost 2,000-3,500 EUR.",
        output_format="Markdown: one heading, one paragraph",  # the reply's shape
        constraints=["cite every number", "no forecasts"],
        priority="high",  # a v2 field
        sources=["notes/e-bikes.md"],  # a v2 field
    ).model_dump()  # Step 2: it travels as a plain dict


# A producer still on v1: no priority, no sources.
def legacy_agent(topic: str) -> dict:  # still on v1, writes a plain dict
    return {"schema_version": "1", "task": f"Summarise {topic}",
            "context": "No notes yet.", "output_format": "three bullet points"}


# A v2 producer that sends only the required fields.
def minimal_agent(topic: str) -> dict:  # v2, required fields only
    return {"schema_version": "2", "task": f"List rivals in {topic}",
            "context": "Germany only.", "output_format": "a table"}


# Optional: Claude itself writes a v2 handoff, parsed straight into the schema.
def produce_with_claude(task: str) -> HandoffV2:
    """Optional: Claude writes the handoff. The demo doesn't call it (needs a key)."""
    client = anthropic.Anthropic()  # created here, so the demo runs without a key
    response = client.messages.parse(  # parse() validates the reply against HandoffV2
        model=MODEL,
        max_tokens=16000,
        system="You hand work to a writer agent. Fill in every field of the handoff.",
        messages=[{"role": "user", "content": task}],  # what to hand off
        output_format=HandoffV2,  # the reply must fit the v2 schema
    )
    # A cut-off reply can't be a complete handoff, so stop.
    if response.stop_reason != "end_turn":
        raise RuntimeError(f"stopped early: {response.stop_reason}")
    return response.parsed_output  # a HandoffV2 instance


# CONTRACT TESTS: they pin the schema, so producers and consumers can change apart.
# Step 5: what the producer sends must validate as v2.
def test_producer_output_validates() -> None:
    HandoffV2.model_validate(research_agent("e-bikes"))  # raises if it doesn't fit


# Step 6: an old v1 reader still reads a v2 message, minus the new fields.
def test_v1_consumer_reads_v2_payload() -> None:
    msg = read_v1(research_agent("e-bikes"))  # a v2 payload, unchanged
    assert msg.schema_version == "2" and msg.task.startswith("Write")  # stamp + task kept
    assert "priority" not in msg.model_dump()  # the v2-only field was dropped


# Step 7: a handoff without its task must be rejected, not passed on.
def test_missing_required_field_fails() -> None:
    payload = research_agent("e-bikes")
    del payload["task"]  # break the contract on purpose
    try:
        read_v2(payload)
    except ValidationError:
        return  # rejected, as it should be
    raise AssertionError("a handoff without a task must be rejected")


# Step 8: v2 keeps every v1 field, and every new field has a default.
def test_v2_only_adds_optional_fields() -> None:
    old, new = HandoffV1.model_fields, HandoffV2.model_fields
    assert set(old) <= set(new)  # nothing removed or renamed
    assert not any(new[name].is_required() for name in set(new) - set(old))  # all optional


# Step 9: any producer will do, because the consumer depends only on the schema.
def test_substitutability() -> None:
    # SUBSTITUTABILITY: the consumer depends on the schema, not on the producer.
    for produce in (research_agent, legacy_agent, minimal_agent):
        msg = read_v2(produce("e-bikes"))
        assert msg.schema_version == "2" and msg.task  # every one reads as v2


# Run every contract test, then show a legacy v1 message as the v2 reader sees it.
if __name__ == "__main__":
    for test in (test_producer_output_validates, test_v1_consumer_reads_v2_payload,
                 test_missing_required_field_fails, test_v2_only_adds_optional_fields,
                 test_substitutability):  # Steps 5-9 in order
        test()  # a failed assert stops the run here
        print(f"PASS  {test.__name__}")
    print(read_v2(legacy_agent("e-bikes")).model_dump_json(indent=2))  # v1 in, v2 out
