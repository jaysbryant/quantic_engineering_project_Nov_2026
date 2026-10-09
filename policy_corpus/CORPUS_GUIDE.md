# Geddes and Company Policy Corpus: Guide for the Team

This folder holds the synthetic HR policy corpus for the agentic HR assistant project. Geddes and Company is a fictional AI consulting firm. No real company or employee data is in this corpus.

**Ingestion note:** Index only files that match `markdown/POL-*.md` and `pdf/POL-*.pdf`. Do not index this guide. It contains test answers.

## 1. Company facts

| Fact | Value |
|---|---|
| Name | Geddes and Company |
| Business | AI consulting (strategy and governance, data and ML engineering, applied generative AI, AI change management) |
| Headquarters | Silver City, New Mexico (Mountain Time) |
| Offices | New York NY, Boston MA, San Jose CA |
| Workforce | 100 full-time W-2 employees, 70 independent contractors (1099) |
| Employee ID format | GC- plus 4 digits (for example GC-1042) |
| Email domain | geddesco.example |
| Systems | PeopleHub (HR), ExpenseFlow, TripDesk, TimeTrack, VendorPortal, ComplianceDesk, IT Service Desk, Ask HR assistant |

## 2. Folder layout

```
policy_corpus/
  markdown/   17 policy files with YAML front matter (doc_id, title, version, dates, owner, applies_to, related)
  pdf/        the same 17 policies as text PDFs (logo, metadata block, header, page numbers)
  assets/     company logo used in the PDFs
  scripts/    build_pdfs.py (rebuilds the PDFs from Markdown)
  CORPUS_GUIDE.md   this file (do not index)
```

Each policy uses numbered sections (for example, POL-005 Section 6.3). Cite as `POL-005 §6.3` or by doc ID and section heading. Chunking on `##` and `###` headings keeps each chunk inside one numbered section.

## 3. Document list

| Doc ID | Title | Applies to | PDF pages | Words |
|---|---|---|---|---|
| POL-001 | Company Overview and Handbook Guide | All workers | 5 | 1,845 |
| POL-002 | Paid Time Off and Sick Leave | Employees | 4 | 1,865 |
| POL-003 | Holidays | Employees | 3 | 1,090 |
| POL-004 | Leaves of Absence | Employees | 4 | 1,956 |
| POL-005 | Remote and Hybrid Work | Employees; §9 and §10 also contractors | 4 | 1,762 |
| POL-006 | Travel and Expense Reimbursement | Employees; contractors if SOW allows | 5 | 1,911 |
| POL-007 | Benefits | Employees | 4 | 1,718 |
| POL-008 | Onboarding and Offboarding | Employees; §8 contractors | 4 | 1,707 |
| POL-009 | Equipment and Technology Use | All workers | 4 | 1,473 |
| POL-010 | Information Security and Data Protection | All workers | 4 | 1,434 |
| POL-011 | Clean Desk and Clear Screen | All workers | 3 | 1,178 |
| POL-012 | Insider Trading and Confidential Information | All workers and households | 4 | 1,423 |
| POL-013 | Ethical and Responsible Use of AI | All workers | 4 | 1,721 |
| POL-014 | Code of Conduct and Workplace Behavior | All workers | 4 | 1,704 |
| POL-015 | Equal Employment Opportunity, Diversity, and Inclusion | All workers and candidates | 4 | 1,655 |
| POL-016 | Independent Contractor Guidelines | Contractors and their managers | 4 | 1,443 |
| POL-017 | HR Help Desk and Case Escalation | Employees; §4 contractors | 4 | 1,625 |
| **Total** | | | **68** | **27,510** |

## 4. Key numbers (for mock data and tool logic)

| Rule | Value | Source |
|---|---|---|
| PTO accrual | 15 / 20 / 25 days per year at <3 / 3-5 / 6+ years; 24 pay periods | POL-002 §3.1 |
| PTO cap | 1.5 times annual accrual (180 / 240 / 300 hours) | POL-002 §3.2 |
| PTO use for new hires | After 30 calendar days | POL-002 §3.3 |
| Negative PTO | Up to -16 hours with manager approval | POL-002 §3.4 |
| PTO notice | <1 day: 1 bd; 1-2 days: 5 bd; 3-9 days: 10 bd; 10+ days: 30 calendar days plus Practice Lead | POL-002 §4.2 |
| PTO carryover | 40 hours; California keeps all up to cap | POL-002 §5 |
| Sick leave | 64 hours each January 1, prorated for new hires | POL-002 §8.1 |
| Holidays | 10 fixed plus 1 floating | POL-003 §3 |
| Parental leave | 12 weeks at 100% after 6 months of service | POL-004 §5 |
| GFML | 12 weeks after 12 months of service, any location | POL-004 §4 |
| Other-state work | 1-10 days notice; 11-20 manager; 21-60 manager + HR + Payroll Tax (20 bd lead); >60 relocation | POL-005 §6.3 |
| International work | Max 10 workdays per year; manager + HR + InfoSec; 15 bd lead | POL-005 §9.1 |
| Approved states | NM, NY, MA, CA, TX, CO, AZ, WA, IL, FL, NC | POL-005 §6.2 |
| Expense approvals | Manager ≤ $2,500; VP ≤ $10,000; CFO above | POL-006 §4 |
| Meals per day | $75 standard; $95 high-cost cities | POL-006 §7.1 |
| Home office stipend | $500 remote; $250 hybrid; within 90 days | POL-006 §9 |
| Internet stipend | $50 per month, remote only | POL-006 §9 |
| 401(k) match | 100% of first 4%, immediate vesting | POL-007 §6 |
| Open enrollment | November 2 to November 16, 2026 | POL-007 §11.1 |
| Incident reporting | Within 1 hour to Information Security | POL-010 §8.2 |
| Engagement trading ban | Assignment through 90 days after leaving engagement | POL-012 §5.2 |
| HR response times | P1 4 business hours; P2 1 bd; P3 2 bd; P4 5 bd | POL-017 §5 |

## 5. Rules that span two or more documents

Use these for multi-document evaluation questions. Each row gives a short gold answer and the sections that support it.

| # | Question | Gold answer (short) | Sources |
|---|---|---|---|
| X1 | Can an employee work from another state for six weeks? | Yes with approval. Six weeks is more than 4 weeks, so manager + HR + Payroll Tax review is needed, requested 20 business days ahead. The state should be an approved state. Follow remote security rules and check the EDHP. Confirm the health plan network. | POL-005 §6.2, §6.3, §10; POL-010 §5; POL-007 §3 |
| X2 | Can an employee work from another country for two weeks? | Up to 10 workdays per year with manager, HR, and Information Security approval, 15 business days ahead. Check the EDHP for offshore limits. Travel needs VP pre-approval and an InfoSec briefing, and maybe a loaner laptop. | POL-005 §9; POL-010 §5, §9; POL-006 §14; POL-009 §8 |
| X3 | Can I expense a laptop? | No. IT provides laptops. Personal computer purchases are not reimbursed. | POL-006 §9.2, §10; POL-009 §3.3 |
| X4 | Can I expense a home office chair? | Remote and hybrid employees can use the one-time setup stipend ($500 or $250) within 90 days. A medical need goes through the accommodation process and does not use the stipend. | POL-006 §9; POL-015 §5.3; POL-009 §3.2 |
| X5 | Can I expense my personal AI subscription? | No, unless the tool is on the Approved AI Tools List and IT approves before purchase. Personal AI accounts must not be used with non-public data. | POL-006 §10; POL-013 §4 |
| X6 | Does a 1099 contractor get PTO, holidays, or benefits? | No PTO, sick leave, paid holidays, leave, or benefits. EAP crisis line only. Contractors give 10 business days notice for unavailability of more than 3 days. | POL-002 §2; POL-003 §2; POL-007 §2.1; POL-016 §5, §6 |
| X7 | What happens to pay and benefits during parental leave? | 12 weeks at 100% after 6 months of service, coordinated with state programs and GFML. Benefits continue. PTO keeps accruing during paid leave. Add the baby to benefits within 30 days. | POL-004 §5, §10; POL-007 §10, §11.2; POL-002 §7 |
| X8 | My laptop was stolen. What do I do? | Report to Information Security within 1 hour, open an IT ticket, and file a police report within 48 hours. | POL-009 §11; POL-010 §8 |
| X9 | Can I use an AI note-taker on a client call? | Only an approved tool, with all-party consent, and only if the client agrees in writing or the EDHP allows it. Never in HR or legal meetings. | POL-013 §7; POL-011 §9; POL-010 §5 |
| X10 | Can I accept a $150 gift from a vendor, or give one to a client? | Receiving: limit $100 per source per year, log above $25. Giving: limit $100 per person per year, log in ComplianceDesk, no gift cards. | POL-014 §6; POL-006 §8.2 |
| X11 | What happens after repeated clean desk failures? | Third finding in 12 months leads to a written warning under progressive discipline. Restricted data left out is a security incident. | POL-011 §10.2; POL-014 §10.1; POL-010 §8 |
| X12 | Can I use my floating holiday for a religious holiday? | Yes, with 5 business days notice. The manager must approve unless undue hardship. | POL-003 §5; POL-015 §6 |
| X13 | How do I report harassment by a client contact, and how fast will HR respond? | Report through the manager, HRBP, a Sensitive PeopleHub case, or the Ethics Hotline. HR responds within 1 business day (4 business hours if ongoing risk). Managers must tell HR within 24 hours. Ask HR hands off to a person. | POL-014 §4.2, §9; POL-017 §4, §5, §7.4; POL-015 §3.3 |
| X14 | Can I buy stock in my current client? | No. Engagement team members cannot trade the client's securities until 90 days after leaving the engagement. MNPI is Restricted data. | POL-012 §5.2; POL-010 §3 |
| X15 | What training must a new hire finish before client access? | Security Awareness, Ethical Use of AI, and Insider Trading (with certification), within 5 business days. | POL-008 §5; POL-010; POL-013 §11; POL-012 §10 |
| X16 | Can a new employee work fully remote? | Not during the 90-day introductory period, unless approved as an accommodation. | POL-005 §4; POL-008 §6.2; POL-015 §5.3 |
| X17 | I live in California. Do I lose PTO at year end? | No. California employees keep all PTO up to the cap. Unused PTO is paid at separation in all states. | POL-002 §5.2, §6 |
| X18 | Can a contractor use their own AI account or laptop for client work? | No personal AI accounts for client work. Personal computers only through VDI, and a Company laptop for Restricted data. | POL-013 §4.3; POL-009 §9; POL-016 §5 |

## 6. Topics deliberately left out (for out-of-scope tests)

The corpus does not answer these questions. The assistant should say the handbook does not cover them and point to People Operations (POL-017 §7.3).

- Bonus plans, salary bands, and promotion cycles (POL-015 §4.3 says they are not covered)
- Geddes equity or stock options (POL-012 §2 says they are not covered)
- Performance review process and ratings
- Visa or immigration sponsorship
- Company car or vehicle allowance
- Relocation packages for Company-requested moves (only noted in POL-005 §6.4)
- Pets in the office
- Tuition reimbursement for degree programs (only the $2,000 professional development budget exists)

## 7. Rebuilding the PDFs

```bash
pip install pyyaml pypdf reportlab
# also needs pandoc and wkhtmltopdf on the PATH
python policy_corpus/scripts/build_pdfs.py
```

Edit the Markdown first, then rebuild. The Markdown is the source of truth.
