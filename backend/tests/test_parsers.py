"""Rule-based classification (FR-131) against fixture subjects, including a template change."""

import pytest

from app.modules.integrations import parsers

UPWORK = "Upwork <donotreply@upwork.com>"
FIVERR = "Fiverr <noreply@fiverr.com>"


@pytest.mark.parametrize(
    ("sender", "subject", "expected"),
    [
        (UPWORK, 'You have a new invitation to interview for "React dashboard"', "invite"),
        (UPWORK, 'Your proposal for "React dashboard" was viewed', "proposal_viewed"),
        (UPWORK, 'Your proposal for "React dashboard" was declined', "declined"),
        (UPWORK, "You've been hired: React dashboard", "hired"),
        (UPWORK, 'New offer: "React dashboard"', "offer"),
        (UPWORK, "Payment received for React dashboard", "payment"),
        (UPWORK, "New message from Acme", "message"),
        (UPWORK, "New jobs matching your profile", "new_enquiry"),
        (FIVERR, "You have a new order from acme_buyer", "hired"),
        (FIVERR, "Your custom offer was declined", "declined"),
        (FIVERR, "New buyer request: logo design", "new_enquiry"),
        (FIVERR, "Funds are available for withdrawal", "payment"),
        (FIVERR, "acme_buyer sent you a message", "message"),
    ],
)
def test_templates_map_to_event_types(sender: str, subject: str, expected: str) -> None:
    parsed = parsers.classify(sender, subject, "")
    assert parsed.event_type == expected
    assert parsed.confidence >= 0.85  # above the review threshold floor


def test_changed_template_falls_back_to_unknown() -> None:
    parsed = parsers.classify(UPWORK, "Something completely different happened", "")
    assert (parsed.event_type, parsed.confidence) == ("unknown", 0.0)
    assert (
        parsers.classify("friend@example.com", "You have a new order", "").event_type == "unknown"
    )  # other senders


def test_fields_are_extracted_from_the_body() -> None:
    body = (
        "Congratulations from Acme Corp. The fixed price is $1,250.50.\n"
        "Open the contract: https://www.upwork.com/jobs/~01abcdef0123456789."
    )
    parsed = parsers.classify(UPWORK, 'You\'ve been hired: "React dashboard rebuild"', body)
    assert parsed.extracted == {
        "url": "https://www.upwork.com/jobs/~01abcdef0123456789",
        "external_id": "~01abcdef0123456789",
        "job_title": "React dashboard rebuild",
        "amount": "1250.50",
        "currency": "USD",
        "client_name": "Acme Corp",
    }
    order = parsers.classify(
        FIVERR, "You have a new order", "See https://www.fiverr.com/orders/FO123ABC456/activities"
    )
    assert order.extracted["external_id"] == "FO123ABC456"


def test_a_message_without_a_sender_is_malformed() -> None:
    with pytest.raises(parsers.ParseError):
        parsers.classify("", "You have a new order", "")
