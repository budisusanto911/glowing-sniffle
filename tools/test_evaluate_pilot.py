from io import StringIO
import unittest

from evaluate_pilot import evaluate, FIELDS


class PilotTest(unittest.TestCase):
    header = ",".join(FIELDS) + "\n"
    digest = "a" * 64

    def test_unavailable_is_not_a_detection(self):
        rows = ["ALLOW,ALLOW", "ALLOW,STEP_UP", "HOLD,ALLOW", "HOLD,DENY", "HOLD,UNAVAILABLE"]
        stream = self.header + "".join(
            f"{self.digest},app_access,{row},{i}\n" for i, row in enumerate(rows, 1)
        )
        summary = evaluate(StringIO(stream), self.digest)
        self.assertEqual(summary["observed"]["app_access"], {
            "samples": 5, "expected_allow": 2, "expected_hold": 3, "unavailable": 1,
            "correct_holds": 1, "missed_holds": 1, "false_blocks": 1, "p95_ms": 5,
        })
        self.assertIn("root", summary["unmeasured"])
        self.assertIn("hook", summary["unmeasured"])

    def test_rejects_mixed_versions_and_extra_fields(self):
        valid = f"{self.digest},device_integrity,HOLD,STEP_UP,15\n"
        for data in [self.header, self.header + valid + valid.replace(self.digest, "b" * 64),
                     self.header.rstrip() + ",email\n" + valid, self.header + valid.rstrip() + ",extra",
                     self.header + valid.replace("15", "-1")]:
            with self.assertRaises(ValueError):
                evaluate(StringIO(data), self.digest)

    def test_p95_is_per_control(self):
        data = self.header + "".join(f"{self.digest},runtime,ALLOW,ALLOW,{i}\n" for i in range(20, 0, -1))
        data += f"{self.digest},app_identity,HOLD,DENY,420\n"
        counts = evaluate(StringIO(data), self.digest)["observed"]
        self.assertEqual(19, counts["runtime"]["p95_ms"])
        self.assertEqual(420, counts["app_identity"]["p95_ms"])
