# Mock Data — Geddes and Company (synthetic)

All data here is **synthetic**. No real people, employers, or private data. Built to
match the key numbers in `policy_corpus/CORPUS_GUIDE.md` so tool outputs are
consistent with the policy corpus.

## Files

| File | Keyed by | Used by tool |
|------|----------|--------------|
| `employees.json` | `GC-####` (employees), `GC-2###` (contractors) | `lookup_employee_profile` |
| `pto_balances.json` | employee ID (employees only) | `check_pto_balance` |
| `benefits.json` | employee ID (employees only) | `lookup_benefits_status` |
| `managers.json` | manager ID | approval-rule reasoning (support) |
| `hr_tickets.json` | — (list) | `create_mock_hr_ticket` (append) |

Keys beginning with `_meta` are documentation, not records — tools skip them.

## Modeling notes (why the numbers are what they are)

- **PTO is in hours**, accrued over 24 pay periods. Annual accrual by tenure:
  `<3y → 120h`, `3–5y → 160h`, `6+y → 200h`; cap = 1.5× annual (`180/240/300`).
  Carryover 40h (California uncapped). Negative PTO to −16h with manager approval.
  New hires cannot use PTO until 30 calendar days after hire. (POL-002)
- **Benefits:** employees only; contractors are not eligible (POL-016). 401(k)
  match = 100% of first 4%, immediate vesting (POL-007 §6). Open enrollment
  Nov 2–16, 2026.

## Roster designed to exercise the demo + eval scenarios

| ID | Who | Scenario it tests |
|----|-----|-------------------|
| `GC-1042` Dana | ML Engineer, NM, 4.4y | **PTO demo** — has 62h available, enough for a 3-day (24h) request |
| `GC-1071` Tomas | Strategy Consultant, NY, 2.9y | **Remote-work demo** — out-of-state / international eligibility |
| `GC-1067` Aisha | New hire, 2026-09-28 | Cannot use PTO yet (30-day rule); benefits election pending |
| `GC-1055` Leo | Senior Data Engineer, CA, 7.6y | California carryover exception |
| `GC-1088` Grace | Change Mgmt Lead, TX, remote | Low PTO balance (20h) edge case |
| `GC-2010` Ravi | 1099 contractor, AZ | Not eligible for PTO/benefits (contractor guardrail) |
| `GC-1001`/`GC-1002` | Priya / Marcus | People-managers (approval authority) |
