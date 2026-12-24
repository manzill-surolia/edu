"""What the API answers when something goes wrong. The three fields are the ones in docs/error-contract.md."""

from dataclasses import dataclass


@dataclass(frozen=True)
class ErrorReply:
    status: int  # the HTTP status
    kind: str  # one fixed word per problem, for code: "invalid_request", "payment_unknown"
    tried: str  # what the API was doing, for people
    next_step: str  # what to do now, for people
