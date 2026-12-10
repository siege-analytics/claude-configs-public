#!/usr/bin/env python3
"""Exercise kernel-budget input errors and its CLI error boundary."""
from contextlib import redirect_stderr
import importlib.util
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
SPEC = importlib.util.spec_from_file_location("kernel_budget", ROOT / "bin/kernel-budget.py")
MODULE = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = MODULE
SPEC.loader.exec_module(MODULE)


class KernelBudgetHandlerTests(unittest.TestCase):
    def test_invalid_utf8_is_reported_as_unicode_error(self):
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "kernel.md"
            path.write_bytes(b"\xff")
            with self.assertRaises(UnicodeError):
                MODULE.measure(path)

    def test_invalid_kernel_is_reported_as_value_error(self):
        with self.assertRaises(ValueError):
            MODULE.validate_text("# invalid kernel")

    def test_invalid_authority_json_is_reported_as_json_decode_error(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary).resolve()
            source = root / "skills/KERNEL.md"
            source.parent.mkdir(parents=True)
            source.write_text((ROOT / "skills/KERNEL.md").read_text())
            for form in MODULE.FORMS:
                artifact = root / "dist" / form / "skills/KERNEL.md"
                artifact.parent.mkdir(parents=True)
                artifact.write_text(source.read_text())
            authority = root / "catalog/authority.json"
            authority.parent.mkdir(parents=True)
            authority.write_text("{")
            with self.assertRaises(json.JSONDecodeError):
                MODULE.build_catalog(root, source, authority_path=authority)

    def test_authority_io_errors_are_reported_as_oserror(self):
        with mock.patch.object(MODULE.subprocess, "run", side_effect=OSError("unavailable")):
            with self.assertRaises(OSError):
                MODULE.verify_authority_fresh(ROOT)

    def test_authority_process_errors_are_reported_as_subprocess_error(self):
        with mock.patch.object(MODULE.subprocess, "run", side_effect=subprocess.SubprocessError("failed")):
            with self.assertRaises(subprocess.SubprocessError):
                MODULE.verify_authority_fresh(ROOT)

    def test_cli_converts_expected_failures_to_reported_error_status(self):
        failures = (
            OSError("io failure"),
            UnicodeError("decode failure"),
            ValueError("invalid value"),
            subprocess.SubprocessError("authority unavailable"),
        )
        for failure in failures:
            with self.subTest(failure=type(failure).__name__):
                output = io.StringIO()
                with mock.patch.object(sys, "argv", ["kernel-budget"]):
                    with mock.patch.object(MODULE, "verify_authority_fresh", side_effect=failure):
                        with redirect_stderr(output):
                            self.assertEqual(MODULE.main(), 1)
                self.assertIn("KERNEL BUDGET ERROR:", output.getvalue())


if __name__ == "__main__":
    unittest.main()
