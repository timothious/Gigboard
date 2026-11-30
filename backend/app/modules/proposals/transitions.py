"""BR-14 proposal status transitions as pure data and functions (no I/O)."""

STATUSES = (
    "draft", "submitted", "viewed", "interviewing", "negotiating",
    "accepted", "rejected", "withdrawn", "expired",
)  # fmt: skip
ACTIVE = ("submitted", "viewed", "interviewing", "negotiating")
TERMINAL = ("accepted", "rejected", "withdrawn")
# Statuses that can be reopened by the explicit, logged Reopen action.
REOPENABLE = (*TERMINAL, "expired")

_ONGOING_OUTCOMES = frozenset({"accepted", "rejected", "withdrawn", "expired"})

ALLOWED: dict[str, frozenset[str]] = {
    "draft": frozenset({"submitted"}),
    "submitted": frozenset({"viewed", "interviewing", "negotiating"}) | _ONGOING_OUTCOMES,
    "viewed": frozenset({"interviewing", "negotiating"}) | _ONGOING_OUTCOMES,
    "interviewing": frozenset({"negotiating"}) | _ONGOING_OUTCOMES,
    "negotiating": _ONGOING_OUTCOMES,
    # Expired proposals revive only on new evidence of a later stage.
    "expired": frozenset({"interviewing", "negotiating", "accepted"}),
    "accepted": frozenset(),
    "rejected": frozenset(),
    "withdrawn": frozenset(),
}


def can_transition(from_status: str, to_status: str) -> bool:
    return to_status in ALLOWED.get(from_status, frozenset())


def can_reopen(from_status: str, to_status: str) -> bool:
    return from_status in REOPENABLE and to_status in ACTIVE
