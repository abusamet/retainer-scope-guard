# SPDX-License-Identifier: MIT
from datetime import date

from retainer_scope_guard.cli import main
from retainer_scope_guard.core import ScopeItem, WorkItem, audit, render_csv, render_json, render_text


def scope():
    return [
        ScopeItem("Acme", "Social post", 10, 2, 1.0, 1000, 200, 20000),
        ScopeItem("Acme", "Landing page", 0, 0, 8, 20000, 4000, 20000),
    ]


def work(**kw):
    base = dict(day=date(2026, 12, 10), client="Acme", deliverable="Social post",
                quantity=10, revision_rounds=2, hours=10, reference="R1")
    base.update(kw)
    return WorkItem(**base)


def run(items, **kw):
    return audit(scope(), items, "2026-12", as_of=date(2026, 12, 31), **kw).clients[0]


def test_healthy_when_exactly_in_scope():
    c = run([work()])
    assert c.verdict == "HEALTHY" and c.total_extra_value == 0


def test_extra_quantity_is_creep_value():
    c = run([work(quantity=12, hours=12)])
    assert c.creep_value == 2000 and c.verdict == "WATCH"


def test_excess_revisions_priced_per_unit():
    c = run([work(revision_rounds=4)])
    assert c.deliverables[0].excess_revision_rounds == 20
    assert c.creep_value == 4000


def test_revision_price_defaults_to_quarter_unit_price():
    s = [ScopeItem("Acme", "Post", 1, 1, 1, 1000, None, 5000)]
    c = audit(s, [WorkItem(date(2026,12,1), "Acme", "Post", 1, 3, 2)], "2026-12").clients[0]
    assert c.creep_value == 500


def test_excluded_unapproved_extra():
    c = run([work(), work(deliverable="Landing page", quantity=1, revision_rounds=1,
                          hours=9, reference="R2")])
    assert c.verdict == "UNAPPROVED_EXTRA" and c.unapproved_extra_value == 20000


def test_approved_change_order_not_unapproved():
    c = run([work(), work(deliverable="Landing page", quantity=1, revision_rounds=1,
                          hours=9, reference="R2", approved_change_order=True)])
    assert c.approved_extra_value == 20000 and c.unapproved_extra_value == 0


def test_unpriced_out_of_scope_flagged_not_invented():
    c = run([work(), work(deliverable="Drone shoot", quantity=1, hours=3, reference="R3")])
    assert c.unapproved_extra_value == 0
    assert any("unpriced out-of-scope" in f for f in c.flags)


def test_creep_verdict_at_threshold():
    c = run([work(quantity=14, hours=14)])
    assert c.creep_pct_of_fee == 20.0 and c.verdict == "CREEP"


def test_under_delivered_late_in_month():
    c = run([work(quantity=2, hours=2)])
    assert c.verdict == "UNDER_DELIVERED"


def test_effective_hourly_rate_falls_with_creep():
    c = run([work(quantity=20, hours=40)])
    assert c.planned_hourly_rate == 2000
    assert c.effective_hourly_rate == 500


def test_duplicate_reference_excluded():
    report = audit(scope(), [work(), work(day=date(2026, 12, 11))], "2026-12")
    assert len(report.duplicates) == 1
    assert report.clients[0].deliverables[0].delivered_quantity == 10


def test_other_month_and_pending_ignored():
    report = audit(scope(), [work(day=date(2026, 11, 10)),
                             work(status="pending", reference="R9")], "2026-12")
    assert report.ignored_rows == 1
    assert report.clients[0].actual_hours == 0


def test_fee_inconsistency_flagged():
    s = scope() + [ScopeItem("Acme", "Reel", 1, 1, 2, 5000, 1000, 25000)]
    c = audit(s, [work()], "2026-12").clients[0]
    assert c.monthly_fee == 25000 and any("monthly_fee differs" in f for f in c.flags)


def test_drafts_offer_price_trade_or_next_month():
    c = run([work(quantity=13, hours=13)])
    assert "change order" in c.draft_en and "swap" in c.draft_en
    assert "change order" in c.draft_bn


def test_no_draft_when_healthy():
    assert run([work()]).draft_en == ""


def test_renderers():
    report = audit(scope(), [work(quantity=13, hours=13)], "2026-12")
    assert "Acme" in render_text(report)
    assert "আসসালামু" in render_text(report, lang="bn")
    assert '"client": "Acme"' in render_json(report)
    assert render_csv(report).splitlines()[1].startswith("Acme,2026-12")


def test_totals():
    report = audit(scope(), [work(quantity=13, hours=13)], "2026-12")
    assert report.totals["total_extra_value"] == 3000
    assert report.totals["monthly_fees"] == 20000


def test_cli_demo_and_strict(capsys):
    assert main(["demo", "--month", "2026-12", "--as-of", "2026-12-24"]) == 0
    assert "UNAPPROVED_EXTRA" in capsys.readouterr().out
    assert main(["demo", "--month", "2026-12", "--strict"]) == 2


def test_cli_missing_file_returns_1(capsys):
    assert main(["audit", "--scope", "nope.csv", "--work", "nope2.csv"]) == 1
    assert "error:" in capsys.readouterr().err


def test_case_insensitive_matching():
    c = run([work(client="acme", deliverable="social POST")])
    assert c.verdict == "HEALTHY"
