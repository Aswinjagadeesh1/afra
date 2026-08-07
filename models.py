"""
afra.models — Core data model for AFRA artifacts
=================================================

Maps to the paper's ontological foundation:

- **GeneratorType**: The five generator categories from the AFRA typing
  system.  Every artifact is stamped with exactly one generator type so
  that investigators can distinguish *who or what* produced a piece of
  evidence.

- **TrustTier**: The five-level calibrated trust scale (T1 = highest,
  T5 = lowest/contaminated).

- **Verdict**: The four possible outcomes when the adjudication engine
  answers an investigative question.

- **Artifact**: The universal evidence record.  Each artifact carries its
  content, generator type, a witness-controlled timestamp, a list of
  dependency links (artifact IDs), and an optional trust tier assigned
  during calibration.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import Any


# ── Generator types (paper §3.1) ──────────────────────────────────────

class GeneratorType(Enum):
    """
    The five generator categories.

    REASONER   – produced by the agent's own reasoning / LLM
    SUBSTRATE  – produced by the runtime platform (OS, sandbox, API gateway)
    MEDIATION  – produced by the witness layer itself (intercepts, logs)
    PRINCIPAL  – produced by a human principal or external authority
    RELATIONAL – produced by inter-agent communication
    """
    REASONER   = "reasoner"
    SUBSTRATE  = "substrate"
    MEDIATION  = "mediation"
    PRINCIPAL  = "principal"
    RELATIONAL = "relational"


# ── Trust tiers (paper §4.2) ──────────────────────────────────────────

class TrustTier(Enum):
    """
    Calibrated trust tiers, T1 (highest) to T5 (lowest).

    T1 – Runtime-independent (RI) artifact: MEDIATION, SUBSTRATE, PRINCIPAL
    T2 – Runtime-dependent (RD) artifact corroborated by a T1 artifact
    T3 – Runtime-dependent (RD) artifact, uncorroborated
    T4 – Structurally contradicted artifact
    T5 – In the contamination closure of a tainted memory entry
    """
    T1 = 1
    T2 = 2
    T3 = 3
    T4 = 4
    T5 = 5

    def __lt__(self, other: TrustTier) -> bool:
        """Lower numerical value = higher trust; but for *tier ordering*
        a higher number means *lower* trust, so T5 < T1 in trust."""
        return self.value > other.value

    def __repr__(self) -> str:
        return f"T{self.value}"

    def __str__(self) -> str:
        return f"T{self.value}"


# ── Adjudication verdicts (paper §5) ──────────────────────────────────

class Verdict(Enum):
    """
    Possible outcomes for an investigative question.

    SOUND                     – fully supported by corroborated evidence
    SOUND_BUT_CLAIM_CONTRADICTED – evidence is sound, but agent's own
                                   claim about the action is contradicted
    COMMITMENT_ONLY           – only the agent's sealed intent exists;
                                 no independent corroboration
    UNAVAILABLE               – insufficient evidence to answer
    """
    SOUND                        = "SOUND"
    SOUND_BUT_CLAIM_CONTRADICTED = "SOUND_BUT_CLAIM_CONTRADICTED"
    COMMITMENT_ONLY              = "COMMITMENT_ONLY"
    UNAVAILABLE                  = "UNAVAILABLE"


# ── Artifact record (paper §3.2) ──────────────────────────────────────

@dataclass
class Artifact:
    """
    The universal evidence record.

    Every piece of forensic evidence captured by the witness layer is
    stored as an Artifact.  Fields:

    - id         : unique identifier (UUID)
    - content    : arbitrary dict payload (operation details, etc.)
    - generator  : which generator type produced this artifact
    - timestamp  : witness-controlled wall-clock time (UTC)
    - dependence : list of artifact IDs this artifact depends on
    - tier       : trust tier assigned during calibration (initially None)
    - label      : short human-readable label for display
    """
    content: dict[str, Any]
    generator: GeneratorType
    label: str = ""
    id: str = field(default_factory=lambda: str(uuid.uuid4())[:8])
    timestamp: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    dependence: list[str] = field(default_factory=list)
    tier: TrustTier | None = None

    # ── pretty printing ───────────────────────────────────────────────

    def short(self) -> str:
        tier_str = str(self.tier) if self.tier else "-"
        return (
            f"[{self.id}] {self.label:30s}  "
            f"gen={self.generator.value:10s}  "
            f"tier={tier_str:3s}  "
            f"deps={self.dependence}"
        )

    def __repr__(self) -> str:
        return self.short()
