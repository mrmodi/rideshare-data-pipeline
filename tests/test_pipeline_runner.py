"""Automated tests for the centralized pipeline runner."""

from pathlib import Path
from tempfile import TemporaryDirectory

import shutil
import subprocess
import sys
import unittest


# ============================================================
# PIPELINE RUNNER TESTS
# ============================================================

class RunnerTests(unittest.TestCase):

    # ========================================================
    # PREPARE TEMPORARY TEST ENVIRONMENT
    # ========================================================

    def setUp(self):

        # Create temporary directory

        temp = TemporaryDirectory()

        self.addCleanup(temp.cleanup)

        self.root = Path(temp.name)

        self.src = self.root / "src"

        # Create temporary project directories

        for name in ("", "loading", "extraction"):

            folder = self.src / name

            folder.mkdir(
                exist_ok=True
            )

            (folder / "__init__.py").touch()

        # Create temporary raw directory

        self.raw = self.root / "data" / "raw"

        self.raw.mkdir(parents=True)

        # Locate the actual pipeline runner

        source = (
            Path(__file__).resolve().parents[1]
            / "src"
            / "pipeline_runner.py"
        )

        # Copy pipeline runner into temporary project

        shutil.copy(source, self.src)

        # Prepare simulated extraction modules

        extraction_files = {
            "csv": ["customers.csv"],
            "json": ["drivers.json", "rides.json"],
            "api": ["payments.json"]
        }

        for kind, names in extraction_files.items():

            self.write(
                f"extraction/{kind}_extractor",
                f"""
from pathlib import Path

for name in {names!r}:

    (Path("data/raw") / name).write_text("sample")

print("Status: Success")
"""
            )

        # Prepare simulated loading modules

        for kind in ("date", "dimension", "fact"):

            self.write(
                f"loading/{kind}_loader",
                'print("Status: PASSED")'
            )

    # ========================================================
    # HELPER METHOD - CREATE TEMPORARY PYTHON MODULE
    # ========================================================

    def write(self, module, code):

        path = self.src / (module + ".py")

        path.write_text(
            code,
            encoding="utf-8"
        )

    # ========================================================
    # HELPER METHOD - EXECUTE PIPELINE RUNNER
    # ========================================================

    def invoke(self, *flags, expected=0):

        result = subprocess.run(

            [
                sys.executable,
                "-m",
                "src.pipeline_runner",
                *flags
            ],

            cwd=self.root,

            capture_output=True,

            text=True,

            timeout=60
        )

        self.assertEqual(
            result.returncode,
            expected,
            result.stdout + result.stderr
        )

        return result.stdout

    # ========================================================
    # HELPER METHOD - RETRIEVE EXECUTION LOGS
    # ========================================================

    def logs(self):

        return list(
            (self.root / "logs").glob("etl_run_*.log")
        )

    # ========================================================
    # TEST 1 - CHECK MODE
    # ========================================================

    def test_check_only(self):

        output = self.invoke("--check")

        self.assertIn("[8/8]", output)

        self.assertFalse(self.logs())

        self.assertFalse(
            list(self.raw.iterdir())
        )

    # ========================================================
    # TEST 2 - INVALID COMMAND-LINE ARGUMENTS
    # ========================================================

    def test_invalid_options(self):

        self.invoke(
            "--run",
            "--check",
            expected=2
        )

    # ========================================================
    # TEST 3 - SUCCESSFUL PIPELINE EXECUTION
    # ========================================================

    def test_success(self):

        self.invoke("--run")

        log = self.logs()[0].read_text(
            encoding="utf-8"
        )

        self.assertIn(
            "Completed=8 | Unsuccessful=0 | Skipped=0 | Exit=0",
            log
        )

    # ========================================================
    # TEST 4 - CUSTOMER FAILURE AND RECOVERY
    # ========================================================

    def test_customer_failure_and_recovery(self):

        # Simulate the actual customer loading error

        self.write(
            "loading/dimension_loader",
            """
import sys

if sys.argv[1] == "customer":

    raise UnboundLocalError(
        "result referenced before assignment"
    )

print("Status: PASSED")
"""
        )

        # Execute failed pipeline

        self.invoke("--run", expected=1)

        failed_log = self.logs()[0]

        text = failed_log.read_text(
            encoding="utf-8"
        )

        # Verify failure location

        self.assertIn(
            "FAILED | [5/8] Customers",
            text
        )

        # Verify failure reason

        self.assertIn(
            "UnboundLocalError",
            text
        )

        # Verify execution accounting

        self.assertIn(
            "Completed=4 | Unsuccessful=1 | Skipped=3",
            text
        )

        # Verify remaining operations were skipped

        for number in (6, 7, 8):

            self.assertIn(
                f"SKIPPED | [{number}/8]",
                text
            )

            self.assertNotIn(
                f"START | [{number}/8]",
                text
            )

        # Correct the temporary dimension loader

        self.write(
            "loading/dimension_loader",
            'print("Status: PASSED")'
        )

        # Verify successful recovery

        self.assertIn(
            "Completed=8",
            self.invoke("--run")
        )

        # Verify separate execution logs

        self.assertEqual(
            len(self.logs()),
            2
        )

        # Verify original failure log is preserved

        self.assertEqual(
            failed_log.read_text(encoding="utf-8"),
            text
        )

    # ========================================================
    # TEST 5 - INVALID PYTHON SYNTAX
    # ========================================================

    def test_bad_syntax_before_extraction(self):

        self.write(
            "loading/fact_loader",
            "if"
        )

        output = self.invoke(
            "--run",
            expected=1
        )

        self.assertIn(
            "Skipped=8",
            output
        )

        self.assertFalse(
            list(self.raw.iterdir())
        )

    # ========================================================
    # TEST 6 - NONZERO EXIT CODE
    # ========================================================

    def test_nonzero_exit(self):

        self.write(
            "extraction/api_extractor",
            "raise SystemExit(7)"
        )

        self.assertIn(
            "exited with 7",
            self.invoke("--run", expected=1)
        )

    # ========================================================
    # TEST 7 - STALE OUTPUT FILE
    # ========================================================

    def test_stale_output(self):

        (self.raw / "customers.csv").write_text("old")

        self.write(
            "extraction/csv_extractor",
            'print("Status: Success")'
        )

        self.assertIn(
            "No fresh",
            self.invoke("--run", expected=1)
        )

    # ========================================================
    # TEST 8 - EMPTY OUTPUT FILE
    # ========================================================

    def test_empty_output(self):

        self.write(
            "extraction/csv_extractor",
            'open("data/raw/customers.csv", "w").close()'
        )

        self.assertIn(
            "No fresh",
            self.invoke("--run", expected=1)
        )

    # ========================================================
    # TEST 9 - MISSING LOADER SUCCESS MESSAGE
    # ========================================================

    def test_missing_loader_status(self):

        self.write(
            "loading/date_loader",
            "pass"
        )

        self.assertIn(
            "did not print",
            self.invoke("--run", expected=1)
        )

    # ========================================================
    # TEST 10 - MISLEADING SUCCESS MESSAGE
    # ========================================================

    def test_false_success(self):

        problems = [
            "Passed checks: 10/11",
            "Failed checks: 1",
            "Records | FAIL",
            "Status: FAILED",
            "app - ERROR - database unavailable"
        ]

        for problem in problems:

            with self.subTest(problem=problem):

                self.write(
                    "loading/date_loader",
                    f'print({problem!r})\nprint("Status: PASSED")'
                )

                self.assertIn(
                    "FAILED | [4/8]",
                    self.invoke("--run", expected=1)
                )

    # ========================================================
    # TEST 11 - VALID FAILED PAYMENT INFORMATION
    # ========================================================

    def test_failed_payments_are_business_data(self):

        self.write(
            "loading/date_loader",
            """
print("Failed payments: 12,879")
print("Failed checks: 0")
print("Passed checks: 11/11")
print("Status: PASSED")
"""
        )

        self.assertIn(
            "Completed=8",
            self.invoke("--run")
        )


# ============================================================
# TEST EXECUTION
# ============================================================

if __name__ == "__main__":

    unittest.main()