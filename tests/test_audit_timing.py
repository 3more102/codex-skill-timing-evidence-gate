import copy
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / ".agents/skills/timing-evidence-gate/scripts/audit_timing.py"
EXAMPLE = ROOT / "examples/comparison.json"

class TimingCLI(unittest.TestCase):
    def data(self):
        return json.loads(EXAMPLE.read_text())

    def execute(self, data):
        if not isinstance(data, (str, bytes)):
            data = json.dumps(data)
        if isinstance(data, str):
            data = data.encode()
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "evidence.json"
            path.write_bytes(data)
            result = subprocess.run([sys.executable, str(SCRIPT), str(path)],
                                    capture_output=True, text=True, timeout=10)
            self.assertEqual(path.read_bytes(), data)
        return result

    def report(self, data, expected=0):
        result = self.execute(data)
        self.assertEqual(result.returncode, expected, result.stderr)
        return json.loads(result.stdout)

    def invalid(self, data):
        result = self.execute(data)
        self.assertEqual(result.returncode, 2, result.stdout)
        self.assertFalse(result.stdout)
        self.assertIn("ERROR", result.stderr)

    def test_example_all_statuses(self):
        report = self.report(self.data())
        self.assertEqual([r["status"] for r in report["runs"]],
                         ["PASS", "FAIL", "INCOMPLETE", "NOT_COMPARABLE",
                          "REVIEW_ZERO_MARGIN", "FAIL"])
        self.assertEqual(report["fastest_eligible_run_ids"], ["conservative"])
        self.assertEqual(report["runs"][0]["declared_clock_mhz"], "192.307692")
        self.assertEqual(report["runs"][1]["corners"]["FF"]["hold_ps"], "-4")
        self.assertEqual(report["runs"][1]["violations"], ["FF.hold"])

    def test_golden_deterministic(self):
        result = self.execute(EXAMPLE.read_bytes())
        self.assertEqual(result.stdout, (ROOT / "examples/report.json").read_text())
        self.assertEqual(result.stdout, self.execute(EXAMPLE.read_bytes()).stdout)

    def test_unit_normalization_and_equal_period_ties(self):
        data = self.data()
        r = copy.deepcopy(data["runs"][0])
        r["run_id"], r["units"], r["period"] = "same-ps", "ps", 5200
        for v in r["corners"].values():
            for k in v:
                v[k] = round(v[k] * 1000, 10)
        data["runs"].append(r)
        report = self.report(data)
        self.assertEqual(report["fastest_eligible_run_ids"], ["conservative", "same-ps"])
        self.assertEqual(report["runs"][-1]["period_ps"], "5200")

    def test_exact_ranking_not_rounded_frequency(self):
        data = self.data()
        r = copy.deepcopy(data["runs"][0])
        r["run_id"], r["period"] = "slightly-faster", 5.199999999999
        data["runs"].append(r)
        report = self.report(data)
        self.assertEqual(report["fastest_eligible_run_ids"], ["slightly-faster"])
        self.assertEqual(report["runs"][0]["declared_clock_mhz"],
                         report["runs"][-1]["declared_clock_mhz"])

    def test_no_pass_exit_one(self):
        data = self.data()
        data["runs"] = data["runs"][1:]
        report = self.report(data, 1)
        self.assertEqual(report["result"], "NO_ELIGIBLE_RUN")
        self.assertEqual(report["fastest_eligible_run_ids"], [])

    def test_missing_required_drc(self):
        data = self.data()
        del data["runs"][0]["routing_drc"]
        report = self.report(data, 1)
        self.assertEqual(report["runs"][0]["status"], "INCOMPLETE")
        self.assertIn("routing_drc", report["runs"][0]["missing"])

    def test_missing_slack_not_zero(self):
        data = self.data()
        del data["runs"][0]["corners"]["TT"]["setup"]
        r = self.report(data, 1)["runs"][0]
        self.assertEqual(r["status"], "INCOMPLETE")
        self.assertEqual(r["missing"], ["corners.TT.setup"])

    def test_missing_context_part(self):
        data = self.data()
        del data["runs"][0]["context"]["constraints_id"]
        row = self.report(data, 1)["runs"][0]
        self.assertIn("context.constraints_id", row["missing"])

    def test_incomplete_retains_negative_reason(self):
        data = self.data()
        del data["runs"][0]["routing_drc"]
        data["runs"][0]["corners"]["TT"]["hold"] = -0.001
        row = self.report(data, 1)["runs"][0]
        self.assertEqual(row["status"], "INCOMPLETE")
        self.assertEqual(row["violations"], ["TT.hold"])

    def test_changed_context_retains_other_reasons(self):
        data = self.data()
        del data["runs"][0]["routing_drc"]
        data["runs"][0]["context"]["flow_stage"] = "pre-route"
        data["runs"][0]["corners"]["TT"]["hold"] = -0.001
        row = self.report(data, 1)["runs"][0]
        self.assertEqual(row["status"], "NOT_COMPARABLE")
        self.assertEqual(row["mismatch"], ["context.flow_stage"])
        self.assertEqual(row["violations"], ["TT.hold"])
        self.assertEqual(row["missing"], ["routing_drc"])

    def test_signed_zero_is_review(self):
        data = self.data()
        data["runs"][0]["corners"]["TT"]["hold"] = -0.0
        row = self.report(data, 1)["runs"][0]
        self.assertEqual(row["status"], "REVIEW_ZERO_MARGIN")
        self.assertEqual(row["zero_margin"], ["TT.hold"])

    def test_invalid_duplicate_json_key(self):
        self.invalid('{"schema_version":1,"schema_version":1}')

    def test_duplicate_run_id(self):
        data = self.data()
        data["runs"].append(copy.deepcopy(data["runs"][0]))
        self.invalid(data)

    def test_case_ambiguous_run_id(self):
        data = self.data()
        r = copy.deepcopy(data["runs"][0]); r["run_id"] = r["run_id"].upper()
        data["runs"].append(r)
        self.invalid(data)

    def test_duplicate_required_corner(self):
        data = self.data()
        data["required_corners"].append("tt")
        self.invalid(data)

    def test_undeclared_corner(self):
        data = self.data()
        data["runs"][0]["corners"]["extra"] = {"setup": 1, "hold": 1}
        self.invalid(data)

    def test_nonfinite(self):
        for value in (float("nan"), float("inf"), -float("inf")):
            with self.subTest(value=value):
                data = self.data()
                data["runs"][0]["corners"]["TT"]["hold"] = value
                self.invalid(data)

    def test_invalid_units(self):
        data = self.data()
        data["runs"][0]["units"] = "MHz"
        self.invalid(data)

    def test_invalid_time_json_types(self):
        for value in ("0.02", True, None, [], {}):
            with self.subTest(value=value):
                data = self.data(); data["runs"][0]["period"] = value
                self.invalid(data)

    def test_invalid_period(self):
        for value in (0, -1, 1e-15, 1e13):
            with self.subTest(value=value):
                data = self.data(); data["runs"][0]["period"] = value
                self.invalid(data)

    def test_invalid_drc(self):
        for value in (-1, 0.5, True, "0"):
            with self.subTest(value=value):
                data = self.data(); data["runs"][0]["routing_drc"] = value
                self.invalid(data)

    def test_unknown_key_prevents_silent_typo(self):
        data = self.data(); data["runs"][0]["routing_dcr"] = 0
        self.invalid(data)

    def test_reference_requires_post_route(self):
        data = self.data(); data["reference_context"]["flow_stage"] = "pre-route"
        self.invalid(data)

    def test_wrong_schema_version(self):
        data = self.data(); data["schema_version"] = True
        self.invalid(data)

    def test_oversized(self):
        self.invalid(b" " * 1_000_001)

    def test_invalid_utf8(self):
        self.invalid(b"\xff")

    def test_invalid_reference_identifier(self):
        data = self.data(); data["reference_context"]["design_id"] = "bad spaces"
        self.invalid(data)

if __name__ == "__main__":
    unittest.main()
