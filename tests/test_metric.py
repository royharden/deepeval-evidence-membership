"""All fixtures are invented here; no user or production data."""

import json
import os
import socket
import unittest

from deepeval.metrics import BaseMetric
from deepeval.test_case import LLMTestCase

from evidence_metric import EvidenceReferenceMetric
from __main__ import ATTEMPTS


def case(output, ids=("synthetic-a",)):
    return LLMTestCase(
        input="Synthetic reference check", actual_output=output,
        context=[json.dumps({"evidence_id": value}) for value in ids],
    )


def immediate(coroutine):
    # A deterministic async metric completes without I/O or an event loop.
    # Driving it directly also proves it never suspends for external work.
    try:
        coroutine.send(None)
    except StopIteration as result:
        return result.value
    finally:
        coroutine.close()
    raise AssertionError("metric unexpectedly suspended")


def snapshot(metric, test_case, asynchronous):
    result = (immediate(metric.a_measure(test_case)) if asynchronous
              else metric.measure(test_case))
    return result, metric.score, metric.success, metric.reason, metric.error


class EvidenceTests(unittest.TestCase):
    def test_acceptance_matrix_sync_async(self):
        rows = [
            ('{"evidence_id":"synthetic-a"}', "allowed_evidence_id", 1),
            ('{"evidence_id":"other"}', "unknown_evidence_id", 0),
            ('{}', "missing_evidence_id", 0),
            ('{"evidence_id":""}', "empty_evidence_id", 0),
            ('{"evidence_id":"  "}', "empty_evidence_id", 0),
            ('{"evidence_id":null}', "wrong_type_evidence_id", 0),
            ('{"evidence_id":42}', "wrong_type_evidence_id", 0),
            ('{"evidence_id":true}', "wrong_type_evidence_id", 0),
            ('{"evidence_id":[]}', "wrong_type_evidence_id", 0),
            ('{"evidence_id":{}}', "wrong_type_evidence_id", 0),
            ('broken', "malformed_json", 0),
            ('[]', "answer_not_object", 0),
            ('null', "answer_not_object", 0),
            ('{"evidence_id":"synthetic-a",}', "malformed_json", 0),
            ('{"evidence_id":"synthetic-a"} {}', "malformed_json", 0),
            ('{"evidence_id":"other","evidence_id":"synthetic-a"}',
             "malformed_json", 0),
            ('{"evidence_id":"synthetic-a","extra":NaN}', "malformed_json", 0),
            ('{"evidence_id":"synthetic-a","extra":Infinity}', "malformed_json", 0),
            ('{"evidence_id":" synthetic-a"}', "unknown_evidence_id", 0),
        ]
        for output, reason, score in rows:
            with self.subTest(output=output):
                sync = EvidenceReferenceMetric()
                async_metric = EvidenceReferenceMetric()
                self.assertIsInstance(sync, BaseMetric)
                result = snapshot(sync, case(output), False)
                self.assertEqual(result, snapshot(async_metric, case(output), True))
                self.assertEqual((result[0], result[2], result[3]),
                                 (score, bool(score), reason))
                self.assertEqual(sync.is_successful(), bool(score))

    def test_state_reset_both_orders_and_modes(self):
        valid = case('{"evidence_id":"synthetic-a"}')
        invalid = case('broken')
        for asynchronous in (False, True):
            for sequence in ((invalid, valid), (valid, invalid)):
                metric = EvidenceReferenceMetric()
                metric.error = "stale error"
                for item in sequence:
                    actual = snapshot(metric, item, asynchronous)
                    expected = snapshot(EvidenceReferenceMetric(), item, asynchronous)
                    self.assertEqual(actual, expected)
                    self.assertEqual(metric.is_successful(), item is valid)

    def test_context_per_case_and_instance(self):
        for asynchronous in (False, True):
            metric = EvidenceReferenceMetric()
            output = '{"evidence_id":"synthetic-a"}'
            for ids, expected in ((("synthetic-a",), 1), (("synthetic-b",), 0),
                                  ((), 0), (("synthetic-b", "synthetic-a"), 1)):
                self.assertEqual(snapshot(metric, case(output, ids), asynchronous)[0], expected)
            fresh = EvidenceReferenceMetric()
            self.assertEqual((fresh.score, fresh.success, fresh.reason, fresh.error),
                             (0, False, None, None))

    def test_context_schema(self):
        for context in (None, ['broken'], ['[]'], ['{}'],
                        ['{"evidence_id":1}'], ['{"evidence_id":""}'],
                        ['{"evidence_id":"a","evidence_id":"b"}'],
                        ['{"evidence_id":"synthetic-a"}', 'broken']):
            for asynchronous in (False, True):
                item = case('{"evidence_id":"synthetic-a"}')
                item.context = context
                result = snapshot(EvidenceReferenceMetric(), item, asynchronous)
                self.assertEqual((result[0], result[3], result[4]),
                                 (0, "invalid_context", "invalid_context"))

    def test_other_fields_cannot_grant_membership(self):
        item = case('{"evidence_id":"synthetic-b"}')
        item.retrieval_context = ['{"evidence_id":"synthetic-b"}']
        item.expected_output = '{"evidence_id":"synthetic-b"}'
        for asynchronous in (False, True):
            result = snapshot(EvidenceReferenceMetric(), item, asynchronous)
            self.assertEqual((result[0], result[3]), (0, "unknown_evidence_id"))

    def test_expression_shaped_id_is_matched_literally(self):
        literal_id = "1 + 1"
        output = json.dumps({"evidence_id": literal_id, "answer": "invented"})
        for asynchronous in (False, True):
            metric = EvidenceReferenceMetric()
            self.assertEqual(snapshot(metric, case(output, (literal_id,)), asynchronous)[0], 1)
            self.assertEqual(snapshot(metric, case(output, ("2",)), asynchronous)[0], 0)

    def test_offline_and_isolation(self):
        self.assertEqual(os.environ["DEEPEVAL_TELEMETRY_OPT_OUT"], "1")
        self.assertEqual(os.environ["DEEPEVAL_DISABLE_DOTENV"], "1")
        self.assertEqual(os.environ["HOME"], os.environ["DEEPEVAL_HOME"])
        self.assertFalse(any("KEY" in k or "TOKEN" in k for k in os.environ))
        self.assertEqual(ATTEMPTS, [])
        for probe in (
            lambda: socket.create_connection(("offline-check.invalid", 443)),
            lambda: socket.getaddrinfo("offline-check.invalid", 443),
            self.raw_connection,
        ):
            with self.assertRaises(PermissionError):
                probe()
            self.assertEqual(len(ATTEMPTS), 1)
            ATTEMPTS.clear()

    @staticmethod
    def raw_connection():
        with socket.socket() as connection:
            connection.connect(("192.0.2.1", 443))
