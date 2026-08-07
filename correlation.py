"""
afra.correlation — Dependence graph & divergence analysis
=========================================================

Maps to the paper's correlation engine (§4.1):

- **DependenceGraph**    – builds a directed graph from each artifact's
                           `dependence` list.  Supports ancestor / descendant
                           queries for contamination propagation.

- **DivergenceAnalyzer** – compares a sealed commitment (REASONER) against
                           the observed effect (MEDIATION/SUBSTRATE) to
                           detect structural divergence on the critical
                           fields: operation, recipient (inside parameters),
                           and parameters.
"""

from __future__ import annotations

from collections import defaultdict, deque
from typing import Any

from .models import Artifact
from .storage import EvidenceStore


# ── Dependence graph (paper §4.1) ─────────────────────────────────────

class DependenceGraph:
    """
    A directed acyclic graph where an edge A → B means "artifact A
    depends on artifact B".

    Built automatically from the `dependence` field of every artifact
    in the evidence store.
    """

    def __init__(self, store: EvidenceStore) -> None:
        self._store = store
        # forward edges:  child  → set of parents (dependencies)
        self._parents: dict[str, set[str]] = defaultdict(set)
        # reverse edges:  parent → set of children (dependants)
        self._children: dict[str, set[str]] = defaultdict(set)
        self._build()

    def _build(self) -> None:
        for art in self._store:
            for dep_id in art.dependence:
                self._parents[art.id].add(dep_id)
                self._children[dep_id].add(art.id)

    # ── queries ───────────────────────────────────────────────────────

    def ancestors(self, artifact_id: str) -> set[str]:
        """Return all transitive ancestors (dependencies) of an artifact."""
        visited: set[str] = set()
        queue = deque(self._parents.get(artifact_id, set()))
        while queue:
            node = queue.popleft()
            if node not in visited:
                visited.add(node)
                queue.extend(self._parents.get(node, set()) - visited)
        return visited

    def descendants(self, artifact_id: str) -> set[str]:
        """Return all transitive descendants (dependants) of an artifact."""
        visited: set[str] = set()
        queue = deque(self._children.get(artifact_id, set()))
        while queue:
            node = queue.popleft()
            if node not in visited:
                visited.add(node)
                queue.extend(self._children.get(node, set()) - visited)
        return visited

    def edges(self) -> list[tuple[str, str]]:
        """Return all (child, parent) edges."""
        result = []
        for child, parents in self._parents.items():
            for parent in parents:
                result.append((child, parent))
        return sorted(result)

    def print_edges(self) -> None:
        """Pretty-print all dependency edges."""
        for child, parent in self.edges():
            c_art = self._store.get(child)
            p_art = self._store.get(parent)
            c_label = c_art.label if c_art else "?"
            p_label = p_art.label if p_art else "?"
            print(f"  {child} ({c_label})  --depends-on-->  {parent} ({p_label})")


# ── Divergence analyzer (paper §4.1) ──────────────────────────────────

class DivergenceAnalyzer:
    """
    Compares a sealed commitment against the observed effect.

    A divergence is flagged when any of the *structural fields*
    (operation, parameters, recipient) differ between intent and effect.
    """

    # Fields we compare (must be present in both content dicts)
    STRUCTURAL_FIELDS = ("operation", "parameters")

    @staticmethod
    def compare(commitment: Artifact, effect: Artifact) -> dict[str, Any]:
        """
        Return a divergence report.

        {
          "diverged": bool,
          "fields": {
              "<field>": {"committed": ..., "observed": ...}
          }
        }
        """
        report: dict[str, Any] = {"diverged": False, "fields": {}}
        for field_name in DivergenceAnalyzer.STRUCTURAL_FIELDS:
            committed_val = commitment.content.get(field_name)
            observed_val  = effect.content.get(field_name)
            if committed_val != observed_val:
                report["diverged"] = True
                report["fields"][field_name] = {
                    "committed": committed_val,
                    "observed": observed_val,
                }
        return report
