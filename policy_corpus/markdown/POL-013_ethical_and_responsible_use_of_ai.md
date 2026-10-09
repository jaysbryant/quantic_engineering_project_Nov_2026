---
doc_id: POL-013
title: Ethical and Responsible Use of AI
version: "2026.3"
effective_date: 2026-01-01
last_reviewed: 2026-09-30
owner: AI Governance Council
applies_to: All employees and independent contractors
related: [POL-006, POL-009, POL-010, POL-011, POL-012, POL-014, POL-015, POL-016]
---

# POL-013 Ethical and Responsible Use of AI

> Synthetic policy document created for an academic project. Geddes and Company is a fictional company. Tool names in this policy are fictional. This document is not legal advice.

## 1. Purpose

AI is the core of our business. Geddes and Company helps clients use AI safely, so we must use AI safely ourselves. This policy sets rules for how workers use AI tools in their own work, and how they build AI systems for clients.

## 2. Scope

This policy applies to all employees and independent contractors. It covers:

- AI tools that workers use to help with their work (for example, chat assistants, coding assistants, and meeting note-takers), and
- AI systems that Geddes designs, builds, tests, or deploys for clients.

## 3. Our AI principles

| Principle | What it means in practice |
|---|---|
| **Human accountability** | A named person is responsible for every AI output that Geddes uses or delivers. AI does not make final decisions about people. |
| **Transparency** | We tell clients and colleagues when AI materially contributes to our work. |
| **Privacy and security** | We put data into AI tools only when the tool is approved for that data level. |
| **Fairness** | We test AI systems for bias and unequal outcomes before deployment. |
| **Accuracy** | We check AI outputs against sources before we rely on them. |
| **Respect for rights** | We respect intellectual property, consent, and the dignity of the people affected by AI. |

## 4. Approved AI tools

### 4.1 The Approved AI Tools List

The AI Governance Council keeps the **Approved AI Tools List** on the intranet. Use only tools on the list for Geddes work. The list shows the highest data level each tool may receive.

| Tool (fictional names) | Purpose | Highest data level allowed |
|---|---|---|
| Geddes AI Workspace (Company tenant of an enterprise large language model) | Writing, analysis, research, summarizing | Restricted, **only** when the EDHP allows AI processing |
| CodePilot Enterprise | Coding assistant in approved development environments | Confidential (source code). Restricted only in client environments that the EDHP names. |
| NoteTaker Pro (Company license) | Meeting transcription and summaries | Confidential. Not for meetings that discuss Restricted data. |
| Public AI chatbots and image generators (consumer accounts) | General questions, public research | **Public data only** |

### 4.2 Requesting a new tool

Open an IT Service Desk request with the category **AI Tool Request**. The AI Governance Council and Information Security review the tool's data use terms, security, and model training practices within 10 business days. Do not buy or install a tool before approval. Personal AI subscriptions are not reimbursed (POL-006 Section 10).

### 4.3 Personal accounts

Do not use a personal AI account (free or paid) for Geddes or client work with any data above Public. Independent contractors must use Geddes-provided AI tools for client work. They must not use their own AI accounts with client data.

## 5. Client data and AI

### 5.1 Three checks before you use client data in AI

Before you put any client data into an AI tool, all three checks must pass:

1. **The client allows it.** The EDHP states that the client allows AI processing of its data (POL-010 Section 5).
2. **The tool is approved for the data level.** The tool is on the Approved AI Tools List for that data level (Section 4.1).
3. **The data is the minimum needed.** Remove names and personal details that the task does not need.

If any check fails, do not use the AI tool with that data. Ask the Engagement Manager.

### 5.2 Special data

- **Protected health information (PHI):** Only in tools that the client's Business Associate Agreement and the EDHP allow.
- **Material nonpublic information (MNPI):** Only in Geddes AI Workspace and only when the EDHP allows it. See POL-012 Section 8.
- **Credentials, keys, and passwords:** Never enter them into any AI tool.

## 6. Using AI outputs

### 6.1 Human review

- Review every AI output before you use it. Check facts, numbers, citations, and code.
- AI-generated code must pass the same code review and security tests as other code.
- Do not present AI output as a verified fact when you have not checked it.

### 6.2 Disclosure to clients

- Tell the client when AI materially contributed to a deliverable, for example when AI drafted a large part of a report or generated an analysis. The Engagement Manager decides the wording, following the client contract.
- When a client contract prohibits the use of AI on its deliverables, do not use AI for those deliverables.
- Label synthetic data and AI-generated images as AI-generated.

### 6.3 Intellectual property

- Do not ask AI tools to copy copyrighted content, such as full articles, books, or song lyrics.
- Do not enter a client's or a third party's proprietary content into a tool that uses inputs to train its models.
- Check the license of any AI-generated code that resembles open-source code before you use it.

## 7. AI meeting assistants and recordings

- Use only approved note-taking tools (Section 4.1).
- At the start of every meeting, **tell all participants** that a note-taker or recording is on and **get their consent**. Some states, including California and Massachusetts, require the consent of all parties to record a conversation. Geddes requires all-party consent in every location.
- If any participant objects, turn the tool off.
- Do not use note-takers in meetings about HR matters, health information, investigations, or legal advice.
- Do not use note-takers in client meetings unless the client agrees in writing or the EDHP allows it.
- Review and correct AI meeting summaries before you share them.

## 8. Prohibited uses

Workers must not use AI to:

1. Make or materially decide **employment decisions** about workers or candidates (hiring, promotion, pay, discipline, or termination) without an HR-approved process, a bias review, and a final human decision. See POL-015 Section 7.
2. Infer a person's emotions, health, sexual orientation, religion, or other protected characteristics from images, voice, or text.
3. Create **deepfakes** or realistic images, voice, or video of a real person without that person's written consent.
4. Impersonate a client, a colleague, or any other person in messages or documents.
5. Monitor workers in ways not allowed by POL-009 Section 12.
6. Scrape websites or data sources in a way that breaks their terms of use or the law.
7. Create content that is harassing, discriminatory, or misleading (POL-014).
8. Get around a security control or the guardrails of an AI tool.

## 9. AI incidents

An AI incident is an event in which an AI tool or system causes, or could cause, harm. Examples include:

- client data put into a tool that is not approved for it,
- a materially wrong AI output in a delivered client document,
- an AI system that gives biased or unsafe results, or
- an AI agent that takes an action that no one approved.

| Type of incident | Report to | Deadline |
|---|---|---|
| Any incident that involves Confidential or Restricted data | Information Security (POL-010 Section 8) | **Within 1 hour** |
| Any other AI incident | AI Governance Council, ai-governance@geddesco.example | Within **2 business days** |

## 10. Building AI systems for clients

### 10.1 AI risk assessment

Every client AI system needs an **AI Risk Assessment** before development starts. The Engagement Manager completes it, and the AI Governance Practice reviews it. Systems in these areas are **high-risk** and need a full review by the AI Governance Council:

- hiring, promotion, or other employment decisions,
- credit, lending, insurance, or housing decisions,
- health care diagnosis or treatment,
- education access, and
- any system that makes decisions about individuals without human review.

### 10.2 Required controls for client AI systems

| Control | All systems | High-risk systems |
|---|---|---|
| Documented purpose and limits (model card or system card) | Required | Required |
| Data sources and lineage documented | Required | Required |
| Accuracy evaluation with a test set | Required | Required |
| Bias and fairness testing across relevant groups | Recommended | Required |
| Human review of outputs before action | Recommended | Required |
| Logging of AI agent actions and tool calls | Required for agents | Required |
| Confirmation step before an agent takes an irreversible action | Required for agents | Required |
| Review against applicable AI laws (for example, state AI laws and the EU AI Act) | As needed | Required, with Legal |

### 10.3 Client AI agents

AI agents that Geddes builds must not take irreversible actions, such as sending messages to customers, changing records, or making payments, without a human confirmation step, unless the client approves the risk in writing.

## 11. Training

All workers complete Ethical and Responsible Use of AI training before client access and every year after (POL-008 Section 5).

## 12. Violations

Violations of this policy can lead to discipline up to termination of employment or of the contractor agreement (POL-014 Section 10). Report concerns to the AI Governance Council, your manager, or the Ethics Hotline.

## 13. Frequently asked questions

**Can I paste client meeting notes into a public chatbot to write a summary?** No. Public AI tools can receive Public data only. Use Geddes AI Workspace if the EDHP allows AI processing.

**Can I use an AI note-taker on a team call?** Yes, if it is NoteTaker Pro, you tell everyone at the start, and everyone consents. Do not use it in HR or legal meetings.

**Can I use AI to rank job candidates?** Not without an HR-approved process, a bias review, and a final human decision.

**I am a 1099 contractor with my own paid AI account. Can I use it for client work?** No. Contractors must use Geddes-provided AI tools for client work.
