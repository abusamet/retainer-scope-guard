# Automation workflow: monthly retainer scope review

1. Export the month's scope sheet and delivered-work log to CSV with the
   columns documented in the README.
2. Run: `python -m retainer_scope_guard audit --scope scope.csv --work work.csv --month YYYY-MM --format json --strict`
3. Exit code 2 means at least one client is CREEP or UNAPPROVED_EXTRA; route
   the JSON to the account lead the same day.
4. The account lead picks price, trade, or defer per client and sends the
   EN/BN draft after human approval. Nothing is sent automatically.
5. Log approved change orders back into the work sheet
   (`approved_change_order=yes`) so next month's audit starts clean.
6. Review creep percentage per client quarterly; a client above the warn
   threshold two months running is a re-scope conversation, not a discount.
