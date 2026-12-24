# SPDX-License-Identifier: MIT
"""Retainer scope-creep audit: promised deliverables vs work actually done.

Offline and deterministic. All prices, fees and revision limits come from the
agency's own scope sheet; nothing is invented or fetched.
"""
from __future__ import annotations

import calendar
import csv
import io
import json
from dataclasses import asdict, dataclass, field
from datetime import date
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Tuple

COUNTED_STATUSES = {"delivered", "completed", "done", "shipped", ""}
TRUTHY = {"yes", "y", "true", "1", "approved"}


def _f(value: object, default: float = 0.0) -> float:
    try:
        return float(str(value).replace(",", "").strip() or default)
    except (TypeError, ValueError):
        return default


def _norm(text: object) -> str:
    return " ".join(str(text or "").strip().lower().split())


@dataclass
class ScopeItem:
    client: str
    deliverable: str
    quantity_per_month: float
    revision_rounds_included: float = 0.0
    unit_hours: float = 0.0
    unit_price: float = 0.0
    revision_price: Optional[float] = None
    monthly_fee: float = 0.0

    @property
    def excluded(self) -> bool:
        return self.quantity_per_month <= 0

    @property
    def effective_revision_price(self) -> float:
        if self.revision_price is not None:
            return self.revision_price
        return round(self.unit_price * 0.25, 2)


@dataclass
class WorkItem:
    day: date
    client: str
    deliverable: str
    quantity: float = 1.0
    revision_rounds: float = 0.0  # rounds per unit in this row
    hours: float = 0.0
    status: str = "delivered"
    approved_change_order: bool = False
    reference: str = ""

    @property
    def counted(self) -> bool:
        return _norm(self.status) in COUNTED_STATUSES


@dataclass
class DeliverableAudit:
    client: str
    deliverable: str
    scoped_quantity: float
    delivered_quantity: float
    extra_quantity: float
    excess_revision_rounds: float
    scoped_hours: float
    actual_hours: float
    creep_value: float
    excluded: bool


@dataclass
class ClientAudit:
    client: str
    month: str
    monthly_fee: float
    scope_value: float
    delivered_value: float
    creep_value: float
    unapproved_extra_value: float
    approved_extra_value: float
    total_extra_value: float
    creep_pct_of_fee: float
    scoped_hours: float
    actual_hours: float
    planned_hourly_rate: Optional[float]
    effective_hourly_rate: Optional[float]
    delivery_ratio: Optional[float]
    verdict: str
    flags: List[str] = field(default_factory=list)
    deliverables: List[DeliverableAudit] = field(default_factory=list)
    draft_en: str = ""
    draft_bn: str = ""


@dataclass
class AuditReport:
    month: str
    as_of: str
    clients: List[ClientAudit]
    duplicates: List[str]
    ignored_rows: int
    totals: Dict[str, float]

    def to_dict(self) -> dict:
        return asdict(self)


def read_scope_csv(path: str | Path) -> List[ScopeItem]:
    items: List[ScopeItem] = []
    with open(path, newline="", encoding="utf-8-sig") as fh:
        for row in csv.DictReader(fh):
            if not (row.get("client") and row.get("deliverable")):
                continue
            rev_price = row.get("revision_price")
            items.append(ScopeItem(
                client=row["client"].strip(),
                deliverable=row["deliverable"].strip(),
                quantity_per_month=_f(row.get("quantity_per_month")),
                revision_rounds_included=_f(row.get("revision_rounds_included")),
                unit_hours=_f(row.get("unit_hours")),
                unit_price=_f(row.get("unit_price")),
                revision_price=_f(rev_price) if str(rev_price or "").strip() else None,
                monthly_fee=_f(row.get("monthly_fee")),
            ))
    return items


def read_work_csv(path: str | Path) -> List[WorkItem]:
    items: List[WorkItem] = []
    with open(path, newline="", encoding="utf-8-sig") as fh:
        for row in csv.DictReader(fh):
            if not (row.get("client") and row.get("deliverable") and row.get("date")):
                continue
            items.append(WorkItem(
                day=date.fromisoformat(row["date"].strip()),
                client=row["client"].strip(),
                deliverable=row["deliverable"].strip(),
                quantity=_f(row.get("quantity"), 1.0),
                revision_rounds=_f(row.get("revision_rounds")),
                hours=_f(row.get("hours")),
                status=(row.get("status") or "delivered").strip(),
                approved_change_order=_norm(row.get("approved_change_order")) in TRUTHY,
                reference=(row.get("reference") or "").strip(),
            ))
    return items


def _money(value: float) -> str:
    return f"{value:,.0f}" if float(value).is_integer() else f"{value:,.2f}"


def audit(scope: Iterable[ScopeItem], work: Iterable[WorkItem], month: str,
          as_of: Optional[date] = None, creep_warn_pct: float = 15.0) -> AuditReport:
    year, mon = (int(part) for part in month.split("-"))
    days_in_month = calendar.monthrange(year, mon)[1]
    as_of = as_of or date(year, mon, days_in_month)
    scope_list = list(scope)
    scope_by_key: Dict[Tuple[str, str], ScopeItem] = {}
    clients_seen: Dict[str, str] = {}
    fees: Dict[str, set] = {}
    for item in scope_list:
        scope_by_key[(_norm(item.client), _norm(item.deliverable))] = item
        clients_seen[_norm(item.client)] = item.client
        if item.monthly_fee:
            fees.setdefault(_norm(item.client), set()).add(item.monthly_fee)

    month_work = [w for w in work if w.day.year == year and w.day.month == mon]
    ignored = sum(1 for w in month_work if not w.counted)
    counted: List[WorkItem] = []
    duplicates: List[str] = []
    seen_keys = set()
    for w in month_work:
        if not w.counted:
            continue
        clients_seen.setdefault(_norm(w.client), w.client)
        key = (_norm(w.client), _norm(w.deliverable), _norm(w.reference))
        if w.reference and key in seen_keys:
            duplicates.append(f"{w.client} / {w.deliverable} / {w.reference} on {w.day}")
            continue
        seen_keys.add(key)
        counted.append(w)

    clients: List[ClientAudit] = []
    for client_key in sorted(clients_seen):
        client_name = clients_seen[client_key]
        client_scope = [s for s in scope_list if _norm(s.client) == client_key]
        client_work = [w for w in counted if _norm(w.client) == client_key]
        fee_values = fees.get(client_key, set())
        fee = max(fee_values) if fee_values else 0.0
        flags: List[str] = []
        if len(fee_values) > 1:
            flags.append("monthly_fee differs between scope rows; highest used")

        deliverables: List[DeliverableAudit] = []
        scope_value = delivered_value = creep_value = 0.0
        scoped_hours = actual_hours = 0.0
        scoped_qty_total = delivered_in_scope_qty = 0.0
        for item in client_scope:
            rows = [w for w in client_work
                     if _norm(w.deliverable) == _norm(item.deliverable)]
            delivered = sum(w.quantity for w in rows)
            hours = sum(w.hours for w in rows)
            excess_rev = sum(
                max(0.0, w.revision_rounds - item.revision_rounds_included) * w.quantity
                for w in rows)
            extra_qty = max(0.0, delivered - item.quantity_per_month)
            item_creep = 0.0
            if not item.excluded:
                item_creep = (extra_qty * item.unit_price
                              + excess_rev * item.effective_revision_price)
                scope_value += item.quantity_per_month * item.unit_price
                delivered_value += min(delivered, item.quantity_per_month) * item.unit_price
                scoped_qty_total += item.quantity_per_month
                delivered_in_scope_qty += min(delivered, item.quantity_per_month)
            creep_value += item_creep
            scoped_hours += item.quantity_per_month * item.unit_hours
            actual_hours += hours
            if item.excluded and delivered:
                flags.append(f"excluded deliverable delivered: {item.deliverable}")
            deliverables.append(DeliverableAudit(
                client=client_name, deliverable=item.deliverable,
                scoped_quantity=item.quantity_per_month, delivered_quantity=delivered,
                extra_quantity=extra_qty, excess_revision_rounds=excess_rev,
                scoped_hours=round(item.quantity_per_month * item.unit_hours, 2),
                actual_hours=round(hours, 2), creep_value=round(item_creep, 2),
                excluded=item.excluded))

        unapproved = approved = 0.0
        for w in client_work:
            item = scope_by_key.get((client_key, _norm(w.deliverable)))
            if item is not None and not item.excluded:
                continue
            # Out-of-scope or explicitly excluded: price from its scope row if
            # present, otherwise it is unpriced and flagged, never invented.
            unit_price = item.unit_price if item else 0.0
            value = w.quantity * unit_price
            if not unit_price:
                flags.append(f"unpriced out-of-scope work: {w.deliverable} "
                             f"({w.quantity:g} x, {w.hours:g}h) - set a price to value it")
            if w.approved_change_order:
                approved += value
            else:
                unapproved += value
                if unit_price:
                    flags.append(f"unapproved extra: {w.deliverable} "
                                 f"({w.quantity:g} x {_money(unit_price)})")
            if item is None:
                actual_hours += w.hours

        total_extra = creep_value + unapproved
        base = fee or scope_value
        creep_pct = round(100.0 * total_extra / base, 1) if base else 0.0
        delivery_ratio = (round(delivered_in_scope_qty / scoped_qty_total, 3)
                          if scoped_qty_total else None)
        expected_ratio = min(1.0, as_of.day / days_in_month) \
            if (as_of.year, as_of.month) == (year, mon) else 1.0
        under_delivered = (delivery_ratio is not None
                           and delivery_ratio < expected_ratio - 0.25)
        if unapproved > 0:
            verdict = "UNAPPROVED_EXTRA"
        elif creep_pct >= creep_warn_pct and total_extra > 0:
            verdict = "CREEP"
        elif total_extra > 0 or (scoped_hours and actual_hours > scoped_hours * 1.10):
            verdict = "WATCH"
        elif under_delivered:
            verdict = "UNDER_DELIVERED"
        else:
            verdict = "HEALTHY"
        if under_delivered:
            flags.append(f"delivery {delivery_ratio:.0%} vs {expected_ratio:.0%} "
                         "of month elapsed")

        client_audit = ClientAudit(
            client=client_name, month=month, monthly_fee=fee,
            scope_value=round(scope_value, 2), delivered_value=round(delivered_value, 2),
            creep_value=round(creep_value, 2),
            unapproved_extra_value=round(unapproved, 2),
            approved_extra_value=round(approved, 2),
            total_extra_value=round(total_extra, 2),
            creep_pct_of_fee=creep_pct,
            scoped_hours=round(scoped_hours, 2), actual_hours=round(actual_hours, 2),
            planned_hourly_rate=round(fee / scoped_hours, 2) if fee and scoped_hours else None,
            effective_hourly_rate=round(fee / actual_hours, 2) if fee and actual_hours else None,
            delivery_ratio=delivery_ratio, verdict=verdict, flags=flags,
            deliverables=deliverables)
        client_audit.draft_en, client_audit.draft_bn = _drafts(client_audit)
        clients.append(client_audit)

    totals = {
        "monthly_fees": round(sum(c.monthly_fee for c in clients), 2),
        "creep_value": round(sum(c.creep_value for c in clients), 2),
        "unapproved_extra_value": round(sum(c.unapproved_extra_value for c in clients), 2),
        "approved_extra_value": round(sum(c.approved_extra_value for c in clients), 2),
        "total_extra_value": round(sum(c.total_extra_value for c in clients), 2),
        "actual_hours": round(sum(c.actual_hours for c in clients), 2),
        "scoped_hours": round(sum(c.scoped_hours for c in clients), 2),
    }
    return AuditReport(month=month, as_of=as_of.isoformat(), clients=clients,
                       duplicates=duplicates, ignored_rows=ignored, totals=totals)


def _drafts(c: ClientAudit) -> Tuple[str, str]:
    if c.total_extra_value <= 0:
        return ("", "")
    en = (f"Hi {c.client} team, quick scope note for {c.month}: work beyond the "
          f"agreed retainer totals {_money(c.total_extra_value)} "
          f"({c.creep_pct_of_fee:g}% of the monthly fee). Happy to (1) add it as a "
          f"change order, (2) swap it against a scoped deliverable, or (3) move it "
          f"into next month's scope - whichever suits you best.")
    bn = (f"আসসালামু আলাইকুম {c.client} টিম, {c.month} মাসের scope নিয়ে ছোট্ট নোট: "
          f"চুক্তির বাইরের কাজের মূল্য {_money(c.total_extra_value)} "
          f"(মাসিক ফি-এর {c.creep_pct_of_fee:g}%)। আপনারা চাইলে (১) change order হিসেবে "
          f"যোগ করা, (২) scope-এর অন্য deliverable-এর সাথে swap, অথবা (৩) আগামী মাসের "
          f"scope-এ নেওয়া যেতে পারে - যেটা সুবিধাজনক।")
    return en, bn


def render_text(report: AuditReport, lang: str = "en") -> str:
    lines = [f"Retainer scope audit {report.month} (as of {report.as_of})"]
    for c in report.clients:
        lines.append(
            f"\n[{c.verdict}] {c.client}: fee {_money(c.monthly_fee)}, "
            f"extra {_money(c.total_extra_value)} ({c.creep_pct_of_fee:g}% of fee), "
            f"unapproved {_money(c.unapproved_extra_value)}, "
            f"hours {c.actual_hours:g}/{c.scoped_hours:g} scoped")
        if c.effective_hourly_rate is not None:
            lines.append(f"  effective rate {_money(c.effective_hourly_rate)}/h "
                         f"(planned {_money(c.planned_hourly_rate or 0)}/h)")
        for d in c.deliverables:
            if d.extra_quantity or d.excess_revision_rounds or d.excluded:
                lines.append(
                    f"  - {d.deliverable}: {d.delivered_quantity:g}/"
                    f"{d.scoped_quantity:g} delivered, "
                    f"+{d.extra_quantity:g} extra, "
                    f"+{d.excess_revision_rounds:g} excess revision rounds, "
                    f"creep {_money(d.creep_value)}")
        for flag in c.flags:
            lines.append(f"  ! {flag}")
        draft = c.draft_bn if lang == "bn" else c.draft_en
        if draft:
            lines.append(f"  draft: {draft}")
    if report.duplicates:
        lines.append("\nDuplicate work rows excluded:")
        lines.extend(f"  ! {d}" for d in report.duplicates)
    t = report.totals
    lines.append(f"\nTotals: fees {_money(t['monthly_fees'])}, "
                 f"extra {_money(t['total_extra_value'])} "
                 f"(unapproved {_money(t['unapproved_extra_value'])}), "
                 f"hours {t['actual_hours']:g}/{t['scoped_hours']:g}")
    return "\n".join(lines)


def render_csv(report: AuditReport) -> str:
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["client", "month", "verdict", "monthly_fee", "scope_value",
                     "delivered_value", "creep_value", "unapproved_extra_value",
                     "approved_extra_value", "total_extra_value", "creep_pct_of_fee",
                     "scoped_hours", "actual_hours", "effective_hourly_rate"])
    for c in report.clients:
        writer.writerow([c.client, c.month, c.verdict, c.monthly_fee, c.scope_value,
                         c.delivered_value, c.creep_value, c.unapproved_extra_value,
                         c.approved_extra_value, c.total_extra_value, c.creep_pct_of_fee,
                         c.scoped_hours, c.actual_hours, c.effective_hourly_rate or ""])
    return buf.getvalue()


def render_json(report: AuditReport) -> str:
    return json.dumps(report.to_dict(), ensure_ascii=False, indent=2)
