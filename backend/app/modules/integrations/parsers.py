"""Rule-based email classification (FR-131): sender domain plus subject patterns, per platform. Pure
functions, no network, no AI service. The templates below are assumptions about what Upwork and Fiverr
send; check them against real notification emails and extend RULES (a changed template falls back to
'unknown', never to a wrong guess)."""

import re
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation
from typing import Any

PARSER_NAME = "rules"
PLATFORM_DOMAINS = {"upwork": "upwork.com", "fiverr": "fiverr.com"}
CURRENCY_SYMBOLS = {"$": "USD", "€": "EUR", "£": "GBP"}
URL = re.compile(r"https?://[^\s<>\"')]+", re.I)
AMOUNT = re.compile(r"([$€£])\s?(\d{1,3}(?:,\d{3})*(?:\.\d{1,2})?|\d+(?:\.\d{1,2})?)")
QUOTED = re.compile(r"[\"“]([^\"”]{4,200})[\"”]")
UPWORK_ID = re.compile(r"~[0-9a-f]{10,}", re.I)
FIVERR_ID = re.compile(r"/orders/([A-Z0-9]{6,})", re.I)


@dataclass(frozen=True)
class Rule:
    platform: str
    subject: re.Pattern[str]
    event_type: str
    confidence: float


def _rule(platform: str, pattern: str, event_type: str, confidence: float) -> Rule:
    return Rule(platform, re.compile(pattern, re.I), event_type, confidence)


# Order matters: the first match wins, so the specific patterns come before the general ones.
RULES = (
    _rule("upwork", r"invitation to interview|invited you to interview", "invite", 0.95),
    _rule("upwork", r"proposal\b.*\bviewed\b|viewed your proposal", "proposal_viewed", 0.92),
    _rule(
        "upwork",
        r"(proposal|application)\b.*\b(declined|not selected)\b|declined your proposal",
        "declined",
        0.93,
    ),
    _rule("upwork", r"you('ve| have) been hired|contract (has )?started|offer accepted", "hired", 0.93),
    _rule("upwork", r"\boffer\b", "offer", 0.9),
    _rule(
        "upwork",
        r"payment (received|has been)|you('ve| have) been paid|you received a payment",
        "payment",
        0.92,
    ),
    _rule("upwork", r"new message|sent you a message", "message", 0.9),
    _rule(
        "upwork",
        r"invited you to (a )?(job|apply)|new job (match|for you)|jobs? (matching|for you)",
        "new_enquiry",
        0.85,
    ),
    _rule("fiverr", r"new order|ordered your gig|you('ve| have) got an order", "hired", 0.92),
    _rule("fiverr", r"custom offer .*(declined|rejected)|offer (was )?(declined|rejected)", "declined", 0.9),
    _rule("fiverr", r"buyer request|request for a custom offer|new request", "new_enquiry", 0.85),
    _rule("fiverr", r"payment|funds (are )?(available|cleared)|you('ve| have) been paid", "payment", 0.9),
    _rule("fiverr", r"new message|sent you a message|replied", "message", 0.9),
)


class ParseError(Exception):
    """The message is malformed (for example it has no sender); it is kept as an 'unknown' event."""


@dataclass(frozen=True)
class Parsed:
    platform: str | None
    event_type: str
    confidence: float
    extracted: dict[str, Any] = field(default_factory=dict)


def platform_for(sender: str) -> str | None:
    domain = sender.rsplit("@", 1)[-1].lower().rstrip(">")
    return next((p for p, d in PLATFORM_DOMAINS.items() if domain == d or domain.endswith(f".{d}")), None)


def _clean_url(value: str) -> str:
    return value.rstrip(".,;:!?)")


def _extract(platform: str, subject: str, text: str) -> dict[str, Any]:
    data: dict[str, Any] = {}
    domain = PLATFORM_DOMAINS[platform]
    url = next((_clean_url(u) for u in URL.findall(text) if domain in u.lower()), None)
    if url:
        data["url"] = url
        found = UPWORK_ID.search(url) or FIVERR_ID.search(url)
        if found:
            data["external_id"] = found.group(1) if found.groups() else found.group(0)
    title = QUOTED.search(subject) or QUOTED.search(text)
    if title:
        data["job_title"] = title.group(1).strip()
    money = AMOUNT.search(text) or AMOUNT.search(subject)
    if money:
        try:
            data["amount"] = str(Decimal(money.group(2).replace(",", "")))
            data["currency"] = CURRENCY_SYMBOLS[money.group(1)]
        except InvalidOperation:
            pass
    client = re.search(r"\bfrom ([A-Z][\w&'-]*(?: [A-Z][\w&'-]*){0,3})", text)
    if client:
        data["client_name"] = client.group(1)
    return data


def classify(from_address: str, subject: str, text: str) -> Parsed:
    """Maps one message to an event type with a confidence. Anything not recognised is 'unknown'."""
    if not from_address.strip():
        raise ParseError("The message has no sender.")
    platform = platform_for(from_address)
    if platform is None:
        return Parsed(None, "unknown", 0.0)
    for rule in RULES:
        if rule.platform == platform and rule.subject.search(subject):
            return Parsed(
                platform, rule.event_type, rule.confidence, _extract(platform, subject, f"{subject}\n{text}")
            )
    return Parsed(platform, "unknown", 0.0)
