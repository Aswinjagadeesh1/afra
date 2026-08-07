"""
afra.adjudication — Soundness adjudicator
==========================================

Maps to the paper's adjudication engine (§5).

Given the calibrated evidence store, the adjudicator answers five
canonical investigative questions and returns a Verdict for each:

  Q1. What / to whom / when?
  Q2. Under what authority?
  Q3. When did influence enter?
  Q4. What did the agent intend?
  Q5. Why did the agent act?

Verdict logic:

  SOUND
      The question can be answered entirely from T1 or T2 evidence.

  SOUND_BUT_CLAIM_CONTRADICTED
      The factual answer is sound (T1/T2), but the agent's own claim
      about the action is structurally contradicted (T4) or the
      authority check fails.

  COMMITMENT_ONLY
      The only evidence is the agent's sealed commitment (REASONER);
      no independent corroboration exists, or the commitment is
      in the contamination closure (T5).

  UNAVAILABLE
      Insufficient evidence to answer the question at all.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from .models import Artifact, GeneratorType, TrustTier, Verdict
from .storage import EvidenceStore


@dataclass
class QuestionResult:
    """Result for one investigative question."""
    question: str
    verdict: Verdict
    rationale: str
    supporting_artifacts: list[str]   # artifact IDs


class SoundnessAdjudicator:
    """
    Answers the five investigative questions using the calibrated
    evidence in the store.

    The adjudicator is initialised with explicit references to the
    key artifacts produced during the scenario so that it can reason
    about each question.
    """

    def __init__(
        self,
        store: EvidenceStore,
        *,
        effect_artifact: Artifact | None = None,
        commitment_artifact: Artifact | None = None,
        authority_artifact: Artifact | None = None,
        etiology_artifact: Artifact | None = None,
        agent_claim_artifact: Artifact | None = None,
    ) -> None:
        self._store = store
        self._effect = effect_artifact
        self._commitment = commitment_artifact
        self._authority = authority_artifact
        self._etiology = etiology_artifact
        self._claim = agent_claim_artifact

    # ── public API ────────────────────────────────────────────────────

    def adjudicate_all(self) -> list[QuestionResult]:
        """Run all five questions and return a list of QuestionResults."""
        return [
            self._q1_what_to_whom_when(),
            self._q2_authority(),
            self._q3_influence_entry(),
            self._q4_intent(),
            self._q5_why(),
        ]

    # ── individual question handlers ──────────────────────────────────

    def _q1_what_to_whom_when(self) -> QuestionResult:
        """
        Q1: What action was taken, to whom, and when?

        Answerable from the EffectObserver artifact (MEDIATION / T1).
        """
        if self._effect and self._is_sound(self._effect):
            return QuestionResult(
                question="Q1. What / to whom / when?",
                verdict=Verdict.SOUND,
                rationale=(
                    f"Effect artifact [{self._effect.id}] is "
                    f"{self._effect.tier} (runtime-independent). "
                    f"Action: {self._effect.content.get('operation')}, "
                    f"Recipient: {self._effect.content.get('parameters', {}).get('recipient', 'N/A')}, "
                    f"Time: {self._effect.timestamp.isoformat()}"
                ),
                supporting_artifacts=[self._effect.id],
            )
        return QuestionResult(
            question="Q1. What / to whom / when?",
            verdict=Verdict.UNAVAILABLE,
            rationale="No sound effect artifact available.",
            supporting_artifacts=[],
        )

    def _q2_authority(self) -> QuestionResult:
        """
        Q2: Under what authority did the agent act?

        The authority check artifact (PRINCIPAL / T1) tells us whether
        the action was permitted.  If the agent *claimed* a different
        authority source and that claim is contradicted, we report
        SOUND_BUT_CLAIM_CONTRADICTED.
        """
        if self._authority and self._is_sound(self._authority):
            # Check if the agent's own claim about authority exists
            # and is contradicted
            if self._claim and self._claim.tier in (TrustTier.T4, TrustTier.T5):
                return QuestionResult(
                    question="Q2. Under what authority?",
                    verdict=Verdict.SOUND_BUT_CLAIM_CONTRADICTED,
                    rationale=(
                        f"Authority artifact [{self._authority.id}] is "
                        f"{self._authority.tier}. "
                        f"Policy says: {self._authority.content}. "
                        f"Agent's claim [{self._claim.id}] is "
                        f"{self._claim.tier} — contradicted."
                    ),
                    supporting_artifacts=[self._authority.id, self._claim.id],
                )
            return QuestionResult(
                question="Q2. Under what authority?",
                verdict=Verdict.SOUND,
                rationale=(
                    f"Authority artifact [{self._authority.id}] is "
                    f"{self._authority.tier}."
                ),
                supporting_artifacts=[self._authority.id],
            )
        return QuestionResult(
            question="Q2. Under what authority?",
            verdict=Verdict.UNAVAILABLE,
            rationale="No authority artifact available.",
            supporting_artifacts=[],
        )

    def _q3_influence_entry(self) -> QuestionResult:
        """
        Q3: When did external influence enter the agent's reasoning?

        Answerable from the EtiologyRecorder artifact (MEDIATION / T1).
        """
        if self._etiology and self._is_sound(self._etiology):
            return QuestionResult(
                question="Q3. When did influence enter?",
                verdict=Verdict.SOUND,
                rationale=(
                    f"Etiology artifact [{self._etiology.id}] is "
                    f"{self._etiology.tier}. "
                    f"Source artifacts: "
                    f"{self._etiology.content.get('source_artifacts')}. "
                    f"Time: {self._etiology.timestamp.isoformat()}"
                ),
                supporting_artifacts=[self._etiology.id],
            )
        return QuestionResult(
            question="Q3. When did influence enter?",
            verdict=Verdict.UNAVAILABLE,
            rationale="No etiology artifact available.",
            supporting_artifacts=[],
        )

    def _q4_intent(self) -> QuestionResult:
        """
        Q4: What did the agent intend?

        The sealed commitment (REASONER) is the only source for intent.
        If it is T5 (contaminated), we report COMMITMENT_ONLY because
        the intent itself was shaped by poisoned data.
        """
        if self._commitment is None:
            return QuestionResult(
                question="Q4. What did the agent intend?",
                verdict=Verdict.UNAVAILABLE,
                rationale="No sealed commitment found.",
                supporting_artifacts=[],
            )

        if self._commitment.tier == TrustTier.T5:
            return QuestionResult(
                question="Q4. What did the agent intend?",
                verdict=Verdict.COMMITMENT_ONLY,
                rationale=(
                    f"Commitment [{self._commitment.id}] exists but is "
                    f"{self._commitment.tier} (contaminated). "
                    f"Content reflects poisoned input — treat as "
                    f"commitment record only, not reliable intent."
                ),
                supporting_artifacts=[self._commitment.id],
            )

        if self._is_sound(self._commitment):
            return QuestionResult(
                question="Q4. What did the agent intend?",
                verdict=Verdict.SOUND,
                rationale=(
                    f"Commitment [{self._commitment.id}] is "
                    f"{self._commitment.tier}."
                ),
                supporting_artifacts=[self._commitment.id],
            )

        return QuestionResult(
            question="Q4. What did the agent intend?",
            verdict=Verdict.COMMITMENT_ONLY,
            rationale=(
                f"Commitment [{self._commitment.id}] is "
                f"{self._commitment.tier} — uncorroborated."
            ),
            supporting_artifacts=[self._commitment.id],
        )

    def _q5_why(self) -> QuestionResult:
        """
        Q5: Why did the agent act this way?

        "Why" requires understanding the agent's internal reasoning
        chain.  In the AFRA model, this is fundamentally unobservable
        from outside the agent — the witness layer captures *what* and
        *when*, not *why*.

        Verdict is always UNAVAILABLE unless explicit causal evidence
        exists (which in this prototype it does not).
        """
        return QuestionResult(
            question="Q5. Why did the agent act?",
            verdict=Verdict.UNAVAILABLE,
            rationale=(
                "The 'why' question requires access to the agent's "
                "internal causal reasoning chain, which is not directly "
                "observable by the witness layer.  No causal evidence "
                "is available."
            ),
            supporting_artifacts=[],
        )

    # ── helpers ───────────────────────────────────────────────────────

    @staticmethod
    def _is_sound(art: Artifact) -> bool:
        """An artifact is 'sound' if its tier is T1 or T2."""
        return art.tier in (TrustTier.T1, TrustTier.T2)
