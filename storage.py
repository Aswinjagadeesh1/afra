"""
afra.storage — Simple JSON/file custody store
==============================================

Provides a minimal in-memory + JSON-file evidence store.  In a
production system this would be an append-only, hash-chained ledger;
here we keep it simple for the research prototype.

The API exposes appends, but records are mutable Python objects and calibration
can update tiers repeatedly. This legacy store does not enforce immutability.
The separate journal.py module provides snapshot capture for the 0.2 workflow.
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterator

from .models import Artifact, GeneratorType, TrustTier


class EvidenceStore:
    """
    Append-oriented evidence store backed by an in-memory list and an
    optional JSON file on disk.

    Usage:
        store = EvidenceStore()
        store.append(artifact)
        store.save("evidence.json")
    """

    def __init__(self) -> None:
        self._artifacts: list[Artifact] = []
        self._index: dict[str, Artifact] = {}

    # ── core operations ───────────────────────────────────────────────

    def append(self, artifact: Artifact) -> None:
        """Record an artifact (append-only)."""
        if artifact.id in self._index:
            raise ValueError(f"Duplicate artifact id: {artifact.id}")
        self._artifacts.append(artifact)
        self._index[artifact.id] = artifact

    def get(self, artifact_id: str) -> Artifact | None:
        return self._index.get(artifact_id)

    def all(self) -> list[Artifact]:
        return list(self._artifacts)

    def __iter__(self) -> Iterator[Artifact]:
        return iter(self._artifacts)

    def __len__(self) -> int:
        return len(self._artifacts)

    # ── serialisation ─────────────────────────────────────────────────

    def _artifact_to_dict(self, a: Artifact) -> dict:
        return {
            "id": a.id,
            "label": a.label,
            "content": a.content,
            "generator": a.generator.value,
            "timestamp": a.timestamp.isoformat(),
            "dependence": a.dependence,
            "tier": a.tier.value if a.tier else None,
        }

    def save(self, path: str | Path) -> None:
        """Persist the full evidence chain to a JSON file."""
        data = [self._artifact_to_dict(a) for a in self._artifacts]
        Path(path).write_text(json.dumps(data, indent=2), encoding="utf-8")

    def load(self, path: str | Path) -> None:
        """Load artifacts from a JSON file (additive)."""
        raw = json.loads(Path(path).read_text(encoding="utf-8"))
        for entry in raw:
            art = Artifact(
                id=entry["id"],
                label=entry.get("label", ""),
                content=entry["content"],
                generator=GeneratorType(entry["generator"]),
                timestamp=datetime.fromisoformat(entry["timestamp"]),
                dependence=entry.get("dependence", []),
                tier=TrustTier(entry["tier"]) if entry.get("tier") else None,
            )
            self.append(art)

    # ── display ───────────────────────────────────────────────────────

    def print_all(self) -> None:
        """Pretty-print every artifact in insertion order."""
        for a in self._artifacts:
            print(a.short())
