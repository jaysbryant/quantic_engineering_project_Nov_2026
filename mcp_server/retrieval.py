"""Retriever PORT — the boundary between the agent layer (Tanu) and the RAG layer
(Peter).

My three RAG-backed MCP tools depend only on `retrieve(query, k, doc_filter)`
returning a list of `Chunk`. Peter owns the real implementation (ingestion, index,
embeddings) and hands it over by Oct 20. Until then, a self-contained **stub**
returns canned Geddes policy snippets so my tools and the two demo workflows run and
are testable without the vector index.

To swap in Peter's retriever (once his signature is final), call:
    from mcp_server.retrieval import set_retriever
    set_retriever(peters_retrieve_fn)   # must match the RetrieverPort signature
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Callable, List, Optional


@dataclass
class Chunk:
    text: str
    doc_id: str          # e.g. "POL-005"
    title: str           # e.g. "Remote and Hybrid Work"
    section: str         # e.g. "6.3 Working from another state"
    snippet: str         # short quotable snippet for UI/citation
    score: float         # similarity in [0,1]
    citation: str        # preformatted, e.g. "POL-005 §6.3"

    def to_dict(self) -> dict:
        return asdict(self)


# Signature Peter must match. (query, k, doc_filter) -> list[Chunk]
RetrieverPort = Callable[[str, int, Optional[str]], List[Chunk]]


# --------------------------------------------------------------------------- #
# Stub corpus — a handful of real Geddes sections, enough for the demo workflows
# and smoke tests. NOT a substitute for the real index; keywords only.
# --------------------------------------------------------------------------- #
_STUB_CHUNKS: List[Chunk] = [
    Chunk(
        text="Employees accrue PTO each pay period over 24 pay periods. Annual "
             "accrual is 15 days (120 hours) with under 3 years of service, 20 days "
             "(160 hours) at 3 to 5 years, and 25 days (200 hours) at 6 or more "
             "years.",
        doc_id="POL-002", title="Paid Time Off and Sick Leave",
        section="3.1 Accrual", snippet="15/20/25 days per year by tenure; 24 pay periods.",
        score=0.0, citation="POL-002 §3.1",
    ),
    Chunk(
        text="New hires begin accruing PTO on their start date but may not use PTO "
             "until 30 calendar days after their hire date, except in an emergency "
             "approved by their manager.",
        doc_id="POL-002", title="Paid Time Off and Sick Leave",
        section="3.3 Use by new hires", snippet="No PTO use in first 30 calendar days.",
        score=0.0, citation="POL-002 §3.3",
    ),
    Chunk(
        text="PTO requests require manager approval and advance notice: under 1 day "
             "needs 1 business day; 1 to 2 days needs 5 business days; 3 to 9 days "
             "needs 10 business days; 10 or more days needs 30 calendar days and "
             "Practice Lead approval.",
        doc_id="POL-002", title="Paid Time Off and Sick Leave",
        section="4.2 Notice and approval", snippet="Notice tiers; manager approval required.",
        score=0.0, citation="POL-002 §4.2",
    ),
    Chunk(
        text="Approved work-from states are NM, NY, MA, CA, TX, CO, AZ, WA, IL, FL, "
             "and NC. Working from a state not on this list requires HR review before "
             "approval.",
        doc_id="POL-005", title="Remote and Hybrid Work",
        section="6.2 Approved states", snippet="11 approved states; others need HR review.",
        score=0.0, citation="POL-005 §6.2",
    ),
    Chunk(
        text="Working from another approved U.S. state: 1 to 10 days needs manager "
             "notice; 11 to 20 days needs manager approval; 21 to 60 days needs "
             "manager, HR, and Payroll Tax approval with 20 business days' lead; more "
             "than 60 days is treated as a relocation.",
        doc_id="POL-005", title="Remote and Hybrid Work",
        section="6.3 Working from another state",
        snippet="Out-of-state tiers; 21-60 days needs HR + Payroll Tax.",
        score=0.0, citation="POL-005 §6.3",
    ),
    Chunk(
        text="International remote work is limited to a maximum of 10 workdays per "
             "calendar year and requires manager, HR, and Information Security "
             "approval with 15 business days' lead time.",
        doc_id="POL-005", title="Remote and Hybrid Work",
        section="9.1 International work",
        snippet="Max 10 intl workdays/yr; manager + HR + InfoSec, 15 bd lead.",
        score=0.0, citation="POL-005 §9.1",
    ),
    Chunk(
        text="All remote work must use a company-managed, encrypted device over the "
             "company VPN. Security incidents must be reported to Information Security "
             "within 1 hour.",
        doc_id="POL-010", title="Information Security and Data Protection",
        section="8.2 Incident reporting", snippet="Company device + VPN; report incidents within 1 hour.",
        score=0.0, citation="POL-010 §8.2",
    ),
    Chunk(
        text="The company matches 100% of the first 4% of eligible pay contributed "
             "to the 401(k), with immediate vesting.",
        doc_id="POL-007", title="Benefits",
        section="6 Retirement", snippet="401(k) match 100% of first 4%, immediate vesting.",
        score=0.0, citation="POL-007 §6",
    ),
    Chunk(
        text="Sensitive matters, including harassment, discrimination, and safety "
             "concerns, are escalated to a human HR representative through the HR Help "
             "Desk and are not resolved by automated tools.",
        doc_id="POL-017", title="HR Help Desk and Case Escalation",
        section="4 Escalation", snippet="Sensitive issues escalate to human HR.",
        score=0.0, citation="POL-017 §4",
    ),
]


def _stub_retrieve(query: str, k: int = 5, doc_filter: Optional[str] = None) -> List[Chunk]:
    """Keyword-overlap ranking over the stub corpus. Deterministic."""
    pool = [c for c in _STUB_CHUNKS if (doc_filter is None or c.doc_id == doc_filter)]
    q = set(w for w in query.lower().replace(".", " ").split() if len(w) > 2)

    def overlap(c: Chunk) -> int:
        hay = f"{c.title} {c.section} {c.text}".lower()
        return sum(1 for w in q if w in hay)

    ranked = sorted(pool, key=overlap, reverse=True)
    top = ranked[:k]
    # Fill a simple score in (0,1] by rank so outputs look retrieval-like.
    out: List[Chunk] = []
    for i, c in enumerate(top):
        out.append(Chunk(**{**c.to_dict(), "score": round(1.0 - i * 0.1, 3)}))
    return out


# Active retriever (Peter overrides this via set_retriever).
_active: Optional[RetrieverPort] = None


def set_retriever(fn: RetrieverPort) -> None:
    """Install the real RAG-layer retriever (Peter's)."""
    global _active
    _active = fn


def using_stub() -> bool:
    return _active is None


def retrieve(query: str, k: int = 5, doc_filter: Optional[str] = None) -> List[Chunk]:
    fn = _active or _stub_retrieve
    return fn(query, k, doc_filter)


# --- Integration: auto-wire the real RAG retriever (Peter's) when rag/ exists ---
# Falls back to the stub above when the rag package is not yet in the repo.
try:  # pragma: no cover - import side effect
    from rag.retrieve import retrieve as _rag_retrieve  # type: ignore

    set_retriever(lambda query, k=5, doc_filter=None: _rag_retrieve(query, k, doc_filter))
except Exception:
    pass
