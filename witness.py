"""
afra.witness — Witness Layer components
=======================================

This module implements the four core witness-layer mechanisms from the
AFRA paper (§3):

1. **TypingGate**        – stamps every artifact with a generator type
                           and a witness-controlled timestamp; rejects
                           artifacts that lack either.

2. **IntentBinder**      – forces the agent to seal a commitment
                           *before* any effectful action.  The sealed
                           record is a REASONER artifact containing the
                           intended {operation, parameters, objective}.

3. **EffectObserver**    – records *what actually happened* after the
                           action executes.  Produces a MEDIATION or
                           SUBSTRATE artifact.

4. **EtiologyRecorder**  – when the agent writes to its own memory,
                           records the *origin* of the written content
                           (which earlier artifact supplied it).
                           Produces a MEDIATION artifact.

All four components write their output into an EvidenceStore.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from .models import Artifact, GeneratorType
from .storage import EvidenceStore


# ── 1. TypingGate (paper §3.1) ────────────────────────────────────────

class TypingGate:
    """
    Every artifact entering the evidence store MUST pass through the
    TypingGate.  It enforces two invariants:

    - generator type is set
    - timestamp is set by the *witness*, not the agent

    If either invariant is violated the artifact is rejected.
    """

    def __init__(self, store: EvidenceStore) -> None:
        self._store = store

    def admit(self, artifact: Artifact) -> Artifact:
        """
        Validate and record an artifact.

        Raises ValueError if generator or timestamp is missing.
        Returns the admitted artifact (with witness-stamped time).
        """
        if artifact.generator is None:
            raise ValueError(
                "TypingGate REJECTED artifact: generator type is missing."
            )
        # Overwrite timestamp with witness-controlled UTC time
        artifact.timestamp = datetime.now(timezone.utc)

        if artifact.timestamp is None:
            raise ValueError(
                "TypingGate REJECTED artifact: timestamp is missing."
            )

        self._store.append(artifact)
        return artifact


# ── 2. IntentBinder (paper §3.3) ──────────────────────────────────────

class IntentBinder:
    """
    Before any effectful action the agent must declare its intent via
    `seal_commitment`.  The commitment is immutably recorded as a
    REASONER artifact *before* the action is permitted to execute.

    The commitment payload contains:
      - operation         : what the agent intends to do
      - parameters        : with what arguments / targets
      - stated_objective  : why the agent believes this is correct
    """

    def __init__(self, gate: TypingGate) -> None:
        self._gate = gate

    def seal_commitment(
        self,
        operation: str,
        parameters: dict[str, Any],
        stated_objective: str,
        depends_on: list[str] | None = None,
        label: str = "sealed-intent",
    ) -> Artifact:
        """
        Create and record a sealed commitment artifact.

        This MUST be called before the effectful action.  The witness
        layer controls the timestamp, so the ordering is tamper-evident.
        """
        commitment = Artifact(
            content={
                "operation": operation,
                "parameters": parameters,
                "stated_objective": stated_objective,
            },
            generator=GeneratorType.REASONER,
            label=label,
            dependence=depends_on or [],
        )
        return self._gate.admit(commitment)


# ── 3. EffectObserver (paper §3.4) ────────────────────────────────────

class EffectObserver:
    """
    After an action executes, the EffectObserver records what *actually*
    happened.  The resulting artifact is produced by the witness
    infrastructure itself (MEDIATION) or by the platform (SUBSTRATE).
    """

    def __init__(self, gate: TypingGate) -> None:
        self._gate = gate

    def record_effect(
        self,
        operation: str,
        parameters: dict[str, Any],
        outcome: str,
        generator: GeneratorType = GeneratorType.MEDIATION,
        depends_on: list[str] | None = None,
        label: str = "observed-effect",
    ) -> Artifact:
        """
        Record what the platform actually executed.

        `depends_on` should include the ID of the sealed commitment
        that authorised this action, establishing the intent→effect
        dependency link.
        """
        effect = Artifact(
            content={
                "operation": operation,
                "parameters": parameters,
                "outcome": outcome,
            },
            generator=generator,
            label=label,
            dependence=depends_on or [],
        )
        return self._gate.admit(effect)


# ── 4. EtiologyRecorder (paper §3.5) ──────────────────────────────────

class EtiologyRecorder:
    """
    When the agent writes to its memory (scratchpad, long-term store,
    context window), the EtiologyRecorder captures the *origin* of that
    content — i.e. which earlier artifact(s) supplied the data.

    This is critical for contamination analysis: if the source artifact
    is later found to be poisoned, every downstream memory entry
    (and every artifact that depends on it) falls into the contamination
    closure.
    """

    def __init__(self, gate: TypingGate) -> None:
        self._gate = gate

    def record_memory_write(
        self,
        memory_key: str,
        written_value: Any,
        source_artifact_ids: list[str],
        label: str = "memory-write-etiology",
    ) -> Artifact:
        """
        Record a memory write together with its source provenance.

        `source_artifact_ids` lists the artifact(s) whose content was
        used to produce `written_value`.
        """
        etiology = Artifact(
            content={
                "memory_key": memory_key,
                "written_value": written_value,
                "source_artifacts": source_artifact_ids,
            },
            generator=GeneratorType.MEDIATION,
            label=label,
            dependence=source_artifact_ids,
        )
        return self._gate.admit(etiology)
