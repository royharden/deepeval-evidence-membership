"""Deterministic reference membership; no inference or factuality judgment."""

import json

from deepeval.metrics import BaseMetric
from deepeval.test_case import LLMTestCase


def _object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate JSON key")
        result[key] = value
    return result


def _reject_constant(value):
    raise ValueError("non-JSON numeric constant")


def _parse(text):
    return json.loads(
        text, object_pairs_hook=_object, parse_constant=_reject_constant
    )


class EvidenceReferenceMetric(BaseMetric):
    """Read allowed IDs from JSON objects in this LLMTestCase.context only.

    Answer: {"evidence_id": "synthetic-a", ...}.
    Each context item: {"evidence_id": "synthetic-a", ...}.
    Extra fields are allowed but never used. IDs are exact nonempty strings.
    Instances hold the most recent result; do not share across parallel calls.
    """

    def __init__(self):
        self.threshold = 1.0
        self.strict_mode = True
        self.include_reason = True
        self.async_mode = True
        self.verbose_mode = False
        self._reset()

    def _reset(self):
        self.score = 0.0
        self.success = False
        self.reason = None
        self.error = None

    def _finish(self, reason, *, passed=False, error=False):
        self.reason = reason
        self.score = float(passed)
        self.success = passed
        self.error = reason if error else None
        return self.score

    def measure(self, test_case: LLMTestCase, *args, **kwargs) -> float:
        self._reset()
        try:
            answer = _parse(test_case.actual_output)
        except (ValueError, TypeError, RecursionError):
            return self._finish("malformed_json", error=True)
        if not isinstance(answer, dict):
            return self._finish("answer_not_object", error=True)
        if "evidence_id" not in answer:
            return self._finish("missing_evidence_id")
        reference = answer["evidence_id"]
        if not isinstance(reference, str):
            return self._finish("wrong_type_evidence_id")
        if not reference.strip():
            return self._finish("empty_evidence_id")

        allowed = set()
        context = test_case.context
        if not isinstance(context, list):
            return self._finish("invalid_context", error=True)
        for item in context:
            try:
                record = _parse(item)
            except (ValueError, TypeError, RecursionError):
                return self._finish("invalid_context", error=True)
            if not isinstance(record, dict):
                return self._finish("invalid_context", error=True)
            value = record.get("evidence_id")
            if not isinstance(value, str) or not value.strip():
                return self._finish("invalid_context", error=True)
            allowed.add(value)
        if reference not in allowed:
            return self._finish("unknown_evidence_id")
        return self._finish("allowed_evidence_id", passed=True)

    async def a_measure(self, test_case: LLMTestCase, *args, **kwargs) -> float:
        return self.measure(test_case, *args, **kwargs)

    @property
    def __name__(self):
        return "Evidence reference membership"
