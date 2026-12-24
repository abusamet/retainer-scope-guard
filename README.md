<p align="center"><img src="assets/banner.svg" alt="Retainer Scope Guard" width="100%"></p>

# Retainer Scope Guard

**See the free work hiding inside every agency retainer — before it becomes the baseline.**

![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)
![CI](https://github.com/abusamet/retainer-scope-guard/actions/workflows/ci.yml/badge.svg)
![Version](https://img.shields.io/badge/version-0.1.0-blue.svg)
![Python](https://img.shields.io/badge/python-3.9%2B-blue.svg)
![PRs Welcome](https://img.shields.io/badge/PRs-welcome-brightgreen.svg)

## Why This Exists

Scope creep on a retainer rarely arrives as one big request. It arrives as "just
four more posts", "one more revision round", "a quick landing page" — each
reasonable, none recorded. By month seven the team is delivering far more than
the fee covers, the effective hourly rate has quietly collapsed, and nobody can
prove when it happened.

Retainer Scope Guard compares two CSVs you already have — what the retainer
promises each month, and what the team actually delivered — and prices the gap:
extra quantities, excess revision rounds, and unapproved out-of-scope work. It
is offline, deterministic, and dependency-free, so it can run inside an agency
workflow or as a guardrail step for an AI account-management agent.

## Key Features

- **Deliverable creep** — delivered vs scoped quantity per client and deliverable, priced from your own rate card.
- **Revision creep** — rounds beyond the included limit, priced per unit (explicit `revision_price`, or 25% of unit price by default).
- **Unapproved extras** — work outside scope, including explicitly excluded deliverables (quantity `0`), split into approved change orders vs unapproved.
- **Unpriced work is flagged, never invented** — if an out-of-scope item has no price in your sheet, it is reported with hours and left unvalued.
- **Effective hourly rate** — monthly fee divided by actual hours, next to the planned rate, so margin leak is one number.
- **Under-delivery check** — delivery ratio vs how much of the month has elapsed, so the audit is fair in both directions.
- **Verdicts** — `HEALTHY`, `WATCH`, `CREEP`, `UNAPPROVED_EXTRA`, `UNDER_DELIVERED`, with a configurable creep threshold.
- **Client-ready drafts** — English and Bangla messages offering price, trade, or defer options, using only audited figures.
- **Duplicate protection** — repeated work references are excluded and reported.
- **Text, JSON, and CSV output**, plus a `--strict` exit code for CI/automation.

## Architecture

<p align="center"><img src="assets/architecture.svg" alt="Architecture" width="100%"></p>

1. `scope.csv` — the retainer promise: deliverables, quantities, revision limits, prices, monthly fee.
2. `work.csv` — the delivery log for the month.
3. The audit engine joins them per client, prices every gap, and assigns a verdict.
4. Output is a report plus a price/trade/defer draft for human approval. Nothing is sent automatically.

## Quick Start

```bash
git clone https://github.com/abusamet/retainer-scope-guard.git
cd retainer-scope-guard
python -m retainer_scope_guard demo --month 2026-12 --as-of 2026-12-24
```

Verified output on the bundled fictional demo data:

```text
[UNAPPROVED_EXTRA] Demo Retail Ltd: fee 60,000, extra 41,800 (69.7% of fee), unapproved 25,000, hours 62/37 scoped
  effective rate 967.74/h (planned 1,621.62/h)
```

Audit your own sheets:

```bash
python -m retainer_scope_guard audit \
  --scope examples/scope.csv --work examples/work.csv \
  --month 2026-12 --as-of 2026-12-24 --format text --lang en
python -m retainer_scope_guard audit --scope scope.csv --work work.csv \
  --month 2026-12 --format json --strict   # exit 2 on CREEP / UNAPPROVED_EXTRA
```

### Input format

`scope.csv` columns: `client, deliverable, quantity_per_month,
revision_rounds_included, unit_hours, unit_price, revision_price, monthly_fee`
(use quantity `0` for explicitly excluded deliverables so they can be priced
when they sneak in).

`work.csv` columns: `date, client, deliverable, quantity, revision_rounds,
hours, status, approved_change_order, reference` (`revision_rounds` is rounds
per unit in that row; only delivered/completed rows count).

As a library:

```python
from retainer_scope_guard import audit, read_scope_csv, read_work_csv

report = audit(read_scope_csv("scope.csv"), read_work_csv("work.csv"), "2026-12")
for client in report.clients:
    print(client.client, client.verdict, client.total_extra_value)
```

## Agentic Prompts & Automation

- [`prompts/system_agent.md`](prompts/system_agent.md) — system prompt for an AI scope analyst that consumes the JSON report without inventing figures.
- [`prompts/automation_workflow.md`](prompts/automation_workflow.md) — monthly review workflow: export, audit with `--strict`, route to the account lead, log approved change orders back.

## Honest Limitations

- It audits what is logged; unlogged favours stay invisible until someone records them.
- Prices and fees come only from your scope sheet — the tool never benchmarks or invents rates.
- One currency per run; amounts are plain numbers.
- It is an audit and drafting aid, not a CRM, invoicing system, or contract tool.

## Roadmap

- Multi-month trend report (creep percentage per client over time).
- Channel/location creep tags (new platform added to an existing service).
- Optional Google Sheets export format matching common agency trackers.

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md). Keep it offline, deterministic, and
dependency-free; fictional data only in examples and tests.

## License

MIT — Copyright (c) 2026 Abu Samet Ibna Haque. See [LICENSE](LICENSE).
