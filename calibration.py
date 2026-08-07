"""
afra.calibration — Trust-tier assignment & contamination propagation
====================================================================

Maps to the paper's calibration engine (§4.2):

- **TierAssigner**              – assigns initial trust tiers T1–T4
                                  based on generator type and
                                  corroboration / divergence.

- **ContaminationPropagator**   – propagates T5 (contaminated) through
                                  the dependence graph from any
                                  identified poisoned artifact.

- **WindowEstimator**           – (stub) estimates the temporal window
                                  of exposure to a tainted source.

Tier rules (simplified for the prototype):
  RI artifacts (MEDIATION / SUBSTRATE / PRINCIPAL) → T1
  RD artifact (REASONER / RELATIONAL) corroborated by T1 → T2
  RD artifact uncorroborated → T3
  Structurally contradicted (divergence detected) → T4
  In contamination closure of a poisoned memory → T5
  If both T2 and T5 apply → T5 wins (lower tier dominates)
"""

from __future__ import annotations

from .models import Artifact, GeneratorType, TrustTier
from .correlation import DependenceGraph, DivergenceAnalyzer
from .storage import EvidenceStore


# ── Generator-type classification ─────────────────────────────────────

# Runtime-Independent generators: evidence not under agent control
RI_GENERATORS = {
    GeneratorType.MEDIATION,
    GeneratorType.SUBSTRATE,
    GeneratorType.PRINCIPAL,
}

# Runtime-Dependent generators: evidence produced by the agent
RD_GENERATORS = {
    GeneratorType.REASONER,
    GeneratorType.RELATIONAL,
}


# ── TierAssigner (paper §4.2, Rules 1–4) ─────────────────────────────

class TierAssigner:
    """
    Assign trust tiers T1–T4 to every artifact in the store.

    Call `assign_all()` after all artifacts have been recorded and the
    dependence graph is built.
    """

    def __init__(
        self,
        store: EvidenceStore,
        graph: DependenceGraph,
        divergence_pairs: list[tuple[Artifact, Artifact]] | None = None,
    ) -> None:
        """
        Parameters
        ----------
        store : EvidenceStore
        graph : DependenceGraph
        divergence_pairs : list of (commitment, effect) artifact pairs
            that should be checked for structural divergence.
        """
        self._store = store
        self._graph = graph
        self._divergence_pairs = divergence_pairs or []
        # Set of artifact IDs that are structurally contradicted
        self._contradicted_ids: set[str] = set()

    def assign_all(self) -> None:
        """Run tier assignment for every artifact."""
        # Step 1: detect divergences and mark contradicted artifacts
        self._detect_divergences()

        # Step 2: assign tiers
        for art in self._store:
            art.tier = self._compute_tier(art)

    def _detect_divergences(self) -> None:
        for commitment, effect in self._divergence_pairs:
            report = DivergenceAnalyzer.compare(commitment, effect)
            if report["diverged"]:
                # Both the commitment and the effect are marked T4
                self._contradicted_ids.add(commitment.id)
                self._contradicted_ids.add(effect.id)

    def _compute_tier(self, art: Artifact) -> TrustTier:
        # Rule 4: structurally contradicted → T4
        if art.id in self._contradicted_ids:
            return TrustTier.T4

        # Rule 1: RI artifact → T1
        if art.generator in RI_GENERATORS:
            return TrustTier.T1

        # Rule 2 / 3: RD artifact — check corroboration
        if art.generator in RD_GENERATORS:
            # An RD artifact is "corroborated" if at least one of its
            # direct dependencies is a T1 artifact.
            for dep_id in art.dependence:
                dep = self._store.get(dep_id)
                if dep and dep.tier == TrustTier.T1:
                    return TrustTier.T2
                # If the dep hasn't been tiered yet, check generator
                if dep and dep.generator in RI_GENERATORS:
                    return TrustTier.T2
            return TrustTier.T3

        # Fallback
        return TrustTier.T3


# ── ContaminationPropagator (paper §4.3) ──────────────────────────────

class ContaminationPropagator:
    """
    Propagate T5 through the dependence graph.

    Given a set of *poisoned* artifact IDs, every artifact that is a
    transitive descendant of a poisoned artifact is downgraded to T5.

    Per the paper: if both T2 and T5 apply, the lower tier (T5) wins.
    """

    def __init__(
        self,
        store: EvidenceStore,
        graph: DependenceGraph,
    ) -> None:
        self._store = store
        self._graph = graph

    def propagate(self, poisoned_ids: set[str]) -> set[str]:
        """
        Mark RD descendants of poisoned artifacts as T5.

        RI artifacts (MEDIATION, SUBSTRATE, PRINCIPAL) are NOT demoted:
        they record what the *witness layer* or *platform* observed,
        which is independent of the agent's poisoned reasoning.  Only
        RD artifacts (REASONER, RELATIONAL) propagate contamination.

        Returns the full set of contaminated artifact IDs.
        """
        contaminated: set[str] = set()

        # Collect all transitive descendants
        all_affected = set(poisoned_ids)
        for pid in poisoned_ids:
            all_affected |= self._graph.descendants(pid)

        for aid in all_affected:
            art = self._store.get(aid)
            if art is None:
                continue
            # Only RD artifacts are contaminated by poisoned input
            if art.generator in RD_GENERATORS:
                art.tier = TrustTier.T5
                contaminated.add(aid)

        return contaminated


# ── WindowEstimator (paper §4.4, stub) ────────────────────────────────

class WindowEstimator:
    """
    Estimate the temporal window during which a contaminated source
    could have influenced agent behaviour.

    In this prototype we simply report the earliest and latest
    timestamps of contaminated artifacts.
    """

    def __init__(self, store: EvidenceStore) -> None:
        self._store = store

    def estimate(self, contaminated_ids: set[str]) -> dict:
        timestamps = []
        for aid in contaminated_ids:
            art = self._store.get(aid)
            if art:
                timestamps.append(art.timestamp)
        if not timestamps:
            return {"window_start": None, "window_end": None}
        return {
            "window_start": min(timestamps).isoformat(),
            "window_end": max(timestamps).isoformat(),
        }
