"""Failure classifiers: they look at ONE attempt's log and say what went wrong and what to do.

Rule-based and ML recovery use the same interface (`diagnose`) and the same recovery actions,
so the only experimental difference between the two modes is how the diagnosis is made.
"""
import importlib

from .interfaces import Diagnosis, FailureClassifier, FailureType, RecoveryAction
from .validation import AGGREGATION_FLAGS, INCOMPLETE_FLAGS

SYNTAX_MARKERS = ("syntax error", "incomplete input", "unrecognized token", "unterminated",
                  "no such function")
SCHEMA_MARKERS = ("no such table", "no such column", "ambiguous column name")


class RuleBasedClassifier:
    name = "rule_based"

    def diagnose(self, log: dict) -> Diagnosis:
        status = log["execution_status"]
        flags = log.get("validation_flags") or []
        if status == "timeout":
            return Diagnosis(FailureType.TIMEOUT, RecoveryAction.SIMPLIFY_QUERY)
        if status == "error":
            error = (log.get("error") or "").lower()
            if any(m in error for m in SCHEMA_MARKERS):
                return Diagnosis(FailureType.SCHEMA_ERROR, RecoveryAction.RELINK_SCHEMA)
            if any(m in error for m in SYNTAX_MARKERS):
                return Diagnosis(FailureType.SYNTAX_ERROR, RecoveryAction.FIX_SYNTAX)
            return Diagnosis(FailureType.OTHER, RecoveryAction.REGENERATE)
        if any(f in AGGREGATION_FLAGS for f in flags):
            return Diagnosis(FailureType.WRONG_AGGREGATION, RecoveryAction.REVIEW_AGGREGATION)
        if any(f in INCOMPLETE_FLAGS for f in flags):
            return Diagnosis(FailureType.INCOMPLETE_RESULT, RecoveryAction.REVIEW_FILTERS)
        return Diagnosis(FailureType.NONE, RecoveryAction.NONE)


class PlaceholderClassifier:
    """Stand-in until Teammate 2's model exists. NOT machine learning.

    It regenerates the query whenever a run-time problem is visible, so results from
    mode "ml" with this placeholder must never be reported as ML results.
    """
    name = "placeholder_regenerate"

    def diagnose(self, log: dict) -> Diagnosis:
        failed = log["execution_status"] != "success" or log["validation_status"] == "suspect"
        if failed:
            return Diagnosis(FailureType.OTHER, RecoveryAction.REGENERATE, confidence=0.0)
        return Diagnosis(FailureType.NONE, RecoveryAction.NONE, confidence=0.0)


def load_classifier(spec: str = "") -> FailureClassifier:
    """spec = "package.module:ClassName" (class needs a no-argument constructor)."""
    if not spec:
        return PlaceholderClassifier()
    module_name, _, class_name = spec.partition(":")
    if not class_name:
        raise ValueError("REAGENT_CLASSIFIER must look like 'package.module:ClassName'")
    classifier = getattr(importlib.import_module(module_name), class_name)()
    if not callable(getattr(classifier, "diagnose", None)):
        raise TypeError(f"{spec} has no diagnose(log) method")
    return classifier


def classifier_name(classifier) -> str:
    return getattr(classifier, "name", type(classifier).__name__)
