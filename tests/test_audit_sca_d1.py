"""Synthetic controls only. No local experiment package is required."""
import importlib.util
from pathlib import Path
import tempfile
import unittest

SCRIPT = Path(__file__).resolve().parents[1] / "scripts/audit_sca_d1.py"
spec = importlib.util.spec_from_file_location("audit", SCRIPT)
audit = importlib.util.module_from_spec(spec)
spec.loader.exec_module(audit)


class Controls(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        self.path = self.folder / "fixture.csv"

    def parse(self, data):
        self.path.write_text(
            f"application_id,{audit.TARGET},requested_amount,application_date\n" + data,
            encoding="utf-8",
        )
        return audit.cohort(self.path, {"a"})

    def test_public_scope(self):
        result = audit.audit(None)
        self.assertEqual(result["config"], "PASS")
        self.assertEqual(result["local_artifacts"], "NOT_CHECKED")

    def test_changed_file(self):
        self.path.write_bytes(b"initial")
        expected = {self.path.name: audit.digest(self.path)}
        self.path.write_bytes(b"changed")
        with self.assertRaisesRegex(ValueError, "SHA-256 mismatch"):
            audit.verify_files(self.folder, expected)

    def test_duplicate_id(self):
        with self.assertRaisesRegex(ValueError, "duplicate"):
            self.parse("a,1,25.00,2025-01-01\n" * 2)

    def test_out_of_scope_id(self):
        with self.assertRaisesRegex(ValueError, "Out-of-scope"):
            self.parse("b,0,5.00,2025-01-01\n")

    def test_missing_row(self):
        with self.assertRaisesRegex(ValueError, "Incomplete"):
            self.parse("")

    def test_exact_amount(self):
        self.assertEqual(self.parse("a,0,95.07,2025-01-01\n")["a"][1], 9507)
        with self.assertRaisesRegex(ValueError, "Invalid amount"):
            self.parse("a,0,95.071,2025-01-01\n")

    def test_binary_target(self):
        with self.assertRaisesRegex(ValueError, "Invalid target"):
            self.parse("a,3,10.00,2025-01-01\n")

    def test_xgb_score_on_cutoff(self):
        # An abbreviated decimal appears lower than the exact float32 cutoff.
        cutoff = 0.1673756241798401
        self.assertLess(float("0.16737562"), cutoff)
        self.assertEqual(audit.float32("0.16737562"), cutoff)
        self.assertFalse(audit.float32("0.16737562") < cutoff)
        self.assertLess(audit.float32("0.1626932"), cutoff)
