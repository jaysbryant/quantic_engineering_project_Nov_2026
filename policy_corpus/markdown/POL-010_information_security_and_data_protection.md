---
doc_id: POL-010
title: Information Security and Data Protection
version: "2026.2"
effective_date: 2026-01-01
last_reviewed: 2026-09-15
owner: Information Security (Chief Information Security Officer)
applies_to: All employees and independent contractors
related: [POL-004, POL-005, POL-009, POL-011, POL-012, POL-013, POL-014, POL-016]
---

# POL-010 Information Security and Data Protection

> Synthetic policy document created for an academic project. Geddes and Company is a fictional company. This document is not legal advice.

## 1. Purpose

Clients trust Geddes and Company with their most sensitive data. This policy sets the rules that protect Company data, client data, and personal information. Every worker is responsible for following these rules.

## 2. Scope

This policy applies to all employees and independent contractors. It covers all data in any form (electronic, paper, or spoken), on any device, in any location.

## 3. Data classification

### 3.1 Classification levels

Every piece of data belongs to one of four levels. When you are not sure, treat the data as the higher level and ask Information Security.

| Level | Meaning | Examples |
|---|---|---|
| **Public** | Approved for release to anyone. | Published website content, press releases, public marketing materials. |
| **Internal** | For Geddes workers only. Low harm if disclosed. | Internal announcements, the policy handbook, the org chart, training materials. |
| **Confidential** | Harm to Geddes or a client if disclosed. | Client deliverables, proposals, pricing, client names on active engagements, source code, financial reports. |
| **Restricted** | Severe harm if disclosed. Laws or contracts often apply. | Client data sets, personal information (PII), protected health information (PHI), employee medical and leave records, background check results, credentials and keys, material nonpublic information (MNPI, see POL-012). |

### 3.2 Client data

All data that a client gives Geddes, or that Geddes creates from client data, is **Confidential** at minimum. Client data sets that contain personal information, health information, financial account data, or MNPI are **Restricted**.

## 4. Handling rules by level

| Rule | Public | Internal | Confidential | Restricted |
|---|---|---|---|---|
| Share outside Geddes | Yes | Only with manager approval | Only with an NDA or client contract in place | Only as the EDHP or a contract allows |
| Store in Company cloud storage | Yes | Yes | Yes, in an access-controlled folder | Only in the approved client environment named in the EDHP |
| Email outside Geddes | Yes | Yes | Encrypted email or secure share link only | Not allowed. Use the approved secure transfer method in the EDHP. |
| Use in AI tools | Any tool | Approved AI tools only | Approved AI tools only, if the EDHP allows | Only tools that the EDHP and the Approved AI Tools List allow for Restricted data (POL-013 Section 5) |
| Print | Yes | Yes | Office printers with secure release only | Not allowed, unless the Engagement Manager approves in writing |
| Store on removable media (USB) | Yes | No | No | No |
| Disposal of paper | Recycle | Recycle | Locked shred bin or cross-cut shredder | Locked shred bin or cross-cut shredder |

## 5. Engagement Data Handling Plan (EDHP)

### 5.1 What it is

Each client engagement that uses client data must have an **Engagement Data Handling Plan (EDHP)**. The Engagement Manager writes the EDHP before the team receives client data. Information Security approves it. The EDHP states:

- the data types and classification for the engagement,
- the approved environment where the data must stay (for example, the client's cloud tenant or a Geddes secure enclave),
- who can access the data,
- if access from outside the United States is allowed (POL-005 Section 9.3),
- if the client allows AI processing of its data, and which AI tools (POL-013 Section 5),
- how and when data will be returned or deleted.

### 5.2 Worker duties

Read the EDHP for each engagement before you access client data. Follow the EDHP when it is stricter than this policy. If the EDHP does not answer a question, ask the Engagement Manager before you act.

## 6. Access control and authentication

- Use multi-factor authentication (MFA) on every Company and client system that supports it. Security keys or passkeys are preferred.
- Use the Company password manager. Passwords must have at least 14 characters and must be unique for each system.
- Never share accounts, passwords, or MFA devices.
- Access is based on least privilege: workers receive only the access they need for their role.
- Managers review the access of their team members every quarter. Engagement Managers remove a worker's access to a client environment within 1 business day after the worker leaves the engagement.

## 7. Personal and health information

- Collect and use personal information only for the purpose stated in the client contract or EDHP.
- For engagements with protected health information (PHI), Geddes must have a Business Associate Agreement with the client. Workers must complete HIPAA training before access (POL-008 Section 5).
- Employee medical and leave information is Restricted. Only the Leave Administrator and Benefits staff can access it (POL-004 Section 11.2).
- Do not put personal information in tickets, chat messages, or meeting notes unless necessary.

## 8. Security incidents

### 8.1 What to report

Report any event that might expose Company or client data, including:

- a lost or stolen device (POL-009 Section 11),
- an email sent to the wrong person with Confidential or Restricted data,
- a suspicious email that you clicked or replied to,
- client data placed in a tool that is not approved for it, including a public AI tool (POL-013 Section 9),
- unusual account activity, or
- a request for data from someone who says they are an executive or a client and asks you to hurry.

### 8.2 How and when to report

- Report **within 1 hour** of when you notice the event.
- Contact Information Security at security@geddesco.example or the Security Hotline at 1-505-555-0199 (24 hours).
- Use the **Report Phish** button in email for suspicious messages that you did not click.
- Do not try to investigate the event yourself. Do not delete evidence.

Geddes does not discipline workers who report their own honest mistakes promptly. Late reporting or hiding an incident is a policy violation.

### 8.3 Client notification

Only Information Security and Legal decide if and how to tell a client or a regulator about an incident. Engagement teams must not contact the client about an incident before Legal approves.

## 9. Working away from the office

- Use the Company VPN on any network you do not control (POL-005 Section 10).
- Use a privacy filter on your screen in public places.
- Follow POL-005 Section 9 for work outside the United States. Do not access Restricted data from outside the United States unless the EDHP allows it in writing.
- Complete the travel briefing for international trips. Information Security can require a loaner laptop (POL-009 Section 8).

## 10. Data retention and deletion

- Delete or return client data within **30 calendar days** after the engagement ends, unless the client contract states a different period.
- The Engagement Manager confirms deletion in the engagement closeout checklist.
- Keep Company records for the periods in the Records Retention Schedule maintained by Legal. Do not delete records that are under a legal hold.

## 11. Independent contractors

All rules in this policy apply to contractors. Contractors must also:

- access Company and client data only through VDI or a Company laptop (POL-009 Section 9),
- not use subcontractors or assistants without written approval from Geddes, and
- confirm deletion of all client data at the end of the SOW in VendorPortal.

## 12. Monitoring and violations

Information Security monitors systems as described in POL-009 Section 12. Violations of this policy can lead to discipline up to and including termination of employment or of the contractor agreement (POL-014 Section 10). Some violations can also break the law or a client contract.

## 13. Frequently asked questions

**I emailed a client file to the wrong person. What do I do?** This is a security incident. Report it to Information Security within 1 hour. Do not contact the client yourself.

**Can I put a client data set into a public AI chatbot to summarize it?** No. Client data can go only into approved AI tools that the EDHP allows. See POL-013 Section 5.

**Is my coworker's leave of absence information Restricted?** Yes. Employee medical and leave records are Restricted data.
