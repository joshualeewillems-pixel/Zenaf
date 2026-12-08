"""
Prose recognition source: spaCy ``en_core_web_sm`` as an additional span
source for the identity union (``identity.py``).

Why this exists: the pattern union (``identity_wash_v2``) has no class for a
free-standing person name, an organization, a location, or a month-only date,
so on narrative prose it substituted nothing (measured in
``prose-detection-gap-investigation-2026-12-08.md``: pattern union 3/30 gold
mentions on three synthetic prose texts; spaCy ``en_core_web_sm`` 26/30
class-scored, 29/30 at span level, ~0.4 s per passage). Founder authorization
2026-12-08: spaCy is adopted as a local recognition source inside the existing
span discipline — Presidio and unmeasured engines (GLiNER) are NOT adopted.

Discipline:

- PINNED ARTIFACT: spaCy 3.8.18 + ``en_core_web_sm`` 3.8.0 (the measured
  versions), pinned in ``api/requirements.txt`` — the manifest the Fly image
  build installs from.
- LAZY LOAD: importing this module never imports spaCy. The pipeline loads on
  first use and the outcome is cached for the process.
- FAIL-VISIBLE ABSENCE: if the package or the model is missing, or loading
  fails for any reason, :func:`status` reports ``available=False`` with the
  exception CLASS NAME only (never material, never a path echo). Absence is
  a recorded state, never an exception escaping ``capability.wash`` and
  never a silent narrowing — the policy layer (``policy.py``) decides what
  an unavailable recognizer means for a release.
- This module emits spans only. Classification into washing classes,
  temporal sub-classification, precedence, and substitution all live in
  ``identity.py``; release policy lives in ``policy.py`` / ``capability.py``.
"""
from __future__ import annotations

import threading
from dataclasses import dataclass
from typing import Optional

RECOGNITION_VERSION = "spacy_recognition_v1"

#: Pinned artifact (measured in the 2026-12-08 investigation).
SPACY_PACKAGE_VERSION = "3.8.18"
MODEL_NAME = "en_core_web_sm"
MODEL_VERSION = "3.8.0"


@dataclass(frozen=True)
class RecognizedEntity:
    start: int
    end: int
    label: str  # spaCy entity label: PERSON, ORG, GPE, LOC, DATE, TIME, ...
    text: str


@dataclass(frozen=True)
class RecognitionStatus:
    available: bool
    model: str = MODEL_NAME
    model_version: Optional[str] = None
    spacy_version: Optional[str] = None
    error: Optional[str] = None  # exception class name only — no material


_lock = threading.Lock()
_pipeline = None
_status: Optional[RecognitionStatus] = None


def _attempt_load() -> None:
    global _pipeline, _status
    try:
        import spacy

        nlp = spacy.load(MODEL_NAME)
        _pipeline = nlp
        _status = RecognitionStatus(
            available=True,
            model_version=str(nlp.meta.get("version") or "") or None,
            spacy_version=str(getattr(spacy, "__version__", "") or "") or None,
        )
    except Exception as exc:  # ImportError / OSError (model absent) / anything
        _pipeline = None
        _status = RecognitionStatus(available=False, error=type(exc).__name__)


def _ensure_loaded() -> None:
    if _status is None:
        with _lock:
            if _status is None:
                _attempt_load()


def status() -> RecognitionStatus:
    """Load (once, lazily) and report the recognizer's availability state."""
    _ensure_loaded()
    assert _status is not None
    return _status


def recognizer_available() -> bool:
    return status().available


def recognize(text: str) -> list[RecognizedEntity]:
    """
    Entities for ``text``. Returns [] when the recognizer is unavailable —
    callers that need to distinguish "no entities" from "no recognizer"
    consult :func:`status` (``identity.detect_all`` does).
    """
    if not text or not isinstance(text, str):
        return []
    _ensure_loaded()
    if _pipeline is None:
        return []
    doc = _pipeline(text)
    return [
        RecognizedEntity(
            start=ent.start_char, end=ent.end_char, label=ent.label_, text=ent.text
        )
        for ent in doc.ents
    ]


def _set_state_for_testing(
    status_override: Optional[RecognitionStatus], pipeline=None
) -> tuple[Optional[RecognitionStatus], object]:
    """
    Test support: force the cached load state (e.g. simulate absence) and
    return the previous state so the caller can restore it. Production code
    never calls this.
    """
    global _pipeline, _status
    previous = (_status, _pipeline)
    _status = status_override
    _pipeline = pipeline
    return previous  # type: ignore[return-value]


def _restore_state(previous: tuple[Optional[RecognitionStatus], object]) -> None:
    global _pipeline, _status
    _status, _pipeline = previous  # type: ignore[assignment]
