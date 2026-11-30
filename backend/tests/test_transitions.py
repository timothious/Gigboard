from itertools import product

from app.modules.proposals.transitions import STATUSES, can_reopen, can_transition

# BR-14, written out independently of the implementation.
EXPECTED = {
    ("draft", "submitted"),
    *product(
        ["submitted"],
        ["viewed", "interviewing", "negotiating", "accepted", "rejected", "withdrawn", "expired"],
    ),
    *product(["viewed"], ["interviewing", "negotiating", "accepted", "rejected", "withdrawn", "expired"]),
    *product(["interviewing"], ["negotiating", "accepted", "rejected", "withdrawn", "expired"]),
    *product(["negotiating"], ["accepted", "rejected", "withdrawn", "expired"]),
    *product(["expired"], ["interviewing", "negotiating", "accepted"]),
}


def test_every_status_pair_matches_br14() -> None:
    for pair in product(STATUSES, STATUSES):
        assert can_transition(*pair) == (pair in EXPECTED), pair


def test_unknown_status_has_no_transitions() -> None:
    assert not can_transition("bogus", "submitted")


def test_reopen_rules() -> None:
    for source in ("accepted", "rejected", "withdrawn", "expired"):
        assert can_reopen(source, "submitted")
    for source in ("draft", "submitted", "viewed", "interviewing", "negotiating"):
        assert not can_reopen(source, "submitted")
    assert not can_reopen("rejected", "accepted")
