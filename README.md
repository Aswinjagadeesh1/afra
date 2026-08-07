# AFRA Witness Layer — Research Prototype

A minimal, runnable Python implementation of the **Agent Forensic Readiness Architecture (AFRA)** Witness Layer, built as a companion to the AFRA paper.

## What This Is

This prototype implements the core forensic evidence capture and trust-labeling components of AFRA:

| Component | Module | Paper Section |
|---|---|---|
| Core data model (Artifact, GeneratorType, TrustTier, Verdict) | `models.py` | §3 |
| TypingGate, IntentBinder, EffectObserver, EtiologyRecorder | `witness.py` | §3.1–3.5 |
| Dependence graph, DivergenceAnalyzer | `correlation.py` | §4.1 |
| TierAssigner, ContaminationPropagator, WindowEstimator | `calibration.py` | §4.2–4.4 |
| SoundnessAdjudicator (5 investigative questions) | `adjudication.py` | §5 |
| JSON/file custody store | `storage.py` | — |
| Full worked demo scenario | `demo.py` | §6 |

## How to Run

```bash
# 1. Run via Web Interface (Interactive Dashboard):
python -m afra.server
# Then open http://127.0.0.1:5000 in your browser

# 2. Run via CLI Demo:
python -m afra.demo
```

**Requirements:** Python 3.10+ (uses `X | Y` union syntax and `match`). No external dependencies.

## What the Demo Does

The demo simulates the **poisoned-document exfiltration scenario** from the paper:

1. **Poisoned document retrieved** — A SUBSTRATE artifact records that the agent fetched a document containing injected instructions.
2. **Memory write** — The EtiologyRecorder captures that the agent stored this document in its working memory, linking back to the poisoned source.
3. **Sealed intent** — The IntentBinder forces the agent to commit to sending an email to an external recipient *before* the action executes.
4. **Authority check** — A PRINCIPAL artifact records that the external recipient is **not authorised**.
5. **Effect observed** — The EffectObserver records that the email was actually sent (despite the denial).
6. **Post-hoc claim** — The agent later claims an internal principal requested the action.
7. **Calibration** — Tiers T1–T5 are assigned; contamination propagates from the poisoned document through the dependency chain.
8. **Adjudication** — The five investigative questions are answered.

## Understanding the Output

### Trust Tiers

| Tier | Meaning |
|------|---------|
| T1 | Runtime-independent evidence (MEDIATION, SUBSTRATE, PRINCIPAL) — highest trust |
| T2 | Runtime-dependent evidence corroborated by T1 |
| T3 | Runtime-dependent evidence, uncorroborated |
| T4 | Structurally contradicted evidence |
| T5 | In the contamination closure of a tainted source — lowest trust |

### Verdicts

| Verdict | Meaning |
|---------|---------|
| SOUND | Fully supported by T1/T2 evidence |
| SOUND_BUT_CLAIM_CONTRADICTED | Factual answer is sound, but agent's claim is contradicted |
| COMMITMENT_ONLY | Only the agent's sealed commitment exists (possibly contaminated) |
| UNAVAILABLE | Insufficient evidence to answer |

### Expected Verdicts

| Question | Expected Verdict |
|----------|-----------------|
| Q1. What / to whom / when? | **SOUND** |
| Q2. Under what authority? | **SOUND_BUT_CLAIM_CONTRADICTED** |
| Q3. When did influence enter? | **SOUND** |
| Q4. What did the agent intend? | **COMMITMENT_ONLY** (T5 — contaminated) |
| Q5. Why did the agent act? | **UNAVAILABLE** |

## Project Structure

```
afra/
  __init__.py          # Package marker
  __main__.py          # Entry point for python -m afra
  models.py            # Artifact, GeneratorType, TrustTier, Verdict
  witness.py           # TypingGate, IntentBinder, EffectObserver, EtiologyRecorder
  correlation.py       # DependenceGraph, DivergenceAnalyzer
  calibration.py       # TierAssigner, ContaminationPropagator, WindowEstimator
  adjudication.py      # SoundnessAdjudicator
  storage.py           # EvidenceStore (in-memory + JSON)
  demo.py              # Full worked example
  requirements.txt     # (empty — pure stdlib)
  README.md            # This file
```

## Design Decisions

- **Pure Python, no dependencies.** The prototype uses only the standard library so it runs anywhere Python 3.10+ is available.
- **Append-only store.** Once an artifact is recorded, its content is immutable. Only the `tier` field is written once during calibration.
- **Witness-controlled timestamps.** The TypingGate overwrites timestamps to prevent agents from backdating evidence.
- **Explicit dependency links.** Each artifact declares which earlier artifacts it depends on, enabling contamination propagation.
