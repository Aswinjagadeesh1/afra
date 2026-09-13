# AFRA

**A research prototype for forensic evidence capture and trust calibration in autonomous AI-agent incidents.**

AFRA explores a central forensic problem: preserving an agent's record does not establish that the agent's explanation is true. This Python prototype separates evidence by its generator, tracks dependencies, propagates contamination, and returns investigative verdicts bounded by the available evidence.

**Status:** companion implementation for an unpublished research manuscript by Aswin T. J.; paper preparation/submission work is in progress. The demonstration is scripted, with no live language model or real email transmission.

## What is implemented

| Module | Responsibility |
| --- | --- |
| [`models.py`](models.py) | Artifact records, generator types, trust tiers, and verdicts |
| [`witness.py`](witness.py) | TypingGate, IntentBinder, EffectObserver, and EtiologyRecorder |
| [`correlation.py`](correlation.py) | Dependency graph and divergence analysis |
| [`calibration.py`](calibration.py) | Tier assignment, contamination propagation, and compromise-window estimation |
| [`adjudication.py`](adjudication.py) | Answers to five investigative questions |
| [`storage.py`](storage.py) | In-memory evidence collection and JSON persistence |
| [`demo.py`](demo.py) | Command-line worked scenario |
| [`server.py`](server.py), [`static/`](static/) | Flask API and interactive dashboard |

## Run locally

Requires **Python 3.10+**. The command-line demo uses the standard library. The web dashboard additionally requires **Flask**; the existing requirements file does not install it.

Clone into a folder named `afra`, and run the package from its **parent directory**:

```bash
git clone https://github.com/Aswinjagadeesh1/afra.git afra
python -m afra.demo
```

To use the dashboard, install Flask in your Python environment and run from the same parent directory:

```bash
python -m pip install flask
python -m afra.server
```

Open [http://127.0.0.1:5000](http://127.0.0.1:5000). This is a local development dashboard, not a hardened multi-user service.

## Worked scenario

The demo records a poisoned document, a dependent memory write, a pre-action commitment, an authority decision, a simulated action, and a later agent claim. It then calibrates the evidence and answers:

| Investigative question | Expected verdict |
| --- | --- |
| What happened, to whom, and when? | `SOUND` |
| Under what authority? | `SOUND_BUT_CLAIM_CONTRADICTED` |
| When did influence enter? | `SOUND` |
| What did the agent intend? | `COMMITMENT_ONLY` |
| Why did the agent act? | `UNAVAILABLE` |

## Interpreting trust tiers

| Tier | Meaning within the prototype's assumptions |
| --- | --- |
| T1 | Evidence treated as independent of the reasoner |
| T2 | Dependent evidence corroborated by independent evidence |
| T3 | Uncorroborated dependent evidence |
| T4 | Structurally contradicted evidence |
| T5 | Evidence included in contamination closure |

These labels describe evidentiary standing, not calibrated probabilities of truth. Independence of a generator does not establish the truth of every payload it records.

## Design and limitations

- Witness-controlled timestamps record admission order; dependency links support contamination tracing.
- The store exposes append operations and rejects duplicate IDs, but artifacts remain mutable Python objects. It is not a cryptographically protected, tamper-proof ledger.
- Calibration updates artifact tiers in this implementation. The manuscript's architecture and the prototype should be distinguished when discussing immutable evidence storage.
- The scenario demonstrates component behaviour, not detection accuracy, production overhead, complete mediation, or investigative effectiveness against live agents.
- The prototype does not prevent the simulated action or recover an agent's true motivation.

## Research context

Companion to *AFRA: Forensic Readiness by Design, An Evidence-Preserving Reference Architecture for Autonomous AI Agents*. No publication acceptance or peer-reviewed performance claim is implied.
