"""Centralized ride-sharing ETL pipeline runner."""

import argparse
import os
import re
import subprocess
import sys

from datetime import datetime
from pathlib import Path
from time import perf_counter
from uuid import uuid4


# ============================================================
# PROJECT CONFIGURATION
# ============================================================

ROOT = Path(__file__).resolve().parents[1]

RAW = ROOT / "data" / "raw"


# ============================================================
# PIPELINE EXECUTION STEPS
# ============================================================

STEPS = [

    (
        "Customers CSV",
        "src.extraction.csv_extractor",
        [],
        ["customers.csv"]
    ),

    (
        "Drivers and rides JSON",
        "src.extraction.json_extractor",
        [],
        ["drivers.json", "rides.json"]
    ),

    (
        "Payments API",
        "src.extraction.api_extractor",
        [],
        ["payments.json"]
    ),

    (
        "Dates",
        "src.loading.date_loader",
        [],
        []
    ),

    (
        "Customers",
        "src.loading.dimension_loader",
        ["customer"],
        []
    ),

    (
        "Drivers",
        "src.loading.dimension_loader",
        ["driver"],
        []
    ),

    (
        "Lookup dimensions",
        "src.loading.dimension_loader",
        ["lookups"],
        []
    ),

    (
        "Rides and payments",
        "src.loading.fact_loader",
        [],
        []
    )
]


# ============================================================
# FUNCTION 1 - VERIFY PYTHON MODULES
# ============================================================

def check_modules():

    """Check whether required Python files have valid syntax."""

    for module in dict.fromkeys(step[1] for step in STEPS):

        path = ROOT.joinpath(
            *module.split(".")
        ).with_suffix(".py")

        compile(
            path.read_bytes(),
            str(path),
            "exec"
        )

        print(f"Syntax OK - {module}")


# ============================================================
# FUNCTION 2 - RETRIEVE FILE INFORMATION
# ============================================================

def file_state(path):

    """Retrieve file identifier, modification time and size."""

    try:

        info = path.stat()

    except FileNotFoundError:

        return None

    return (
        info.st_ino,
        info.st_mtime_ns,
        info.st_size
    )


# ============================================================
# FUNCTION 3 - DETECT FAILURE MESSAGES
# ============================================================

def failure_message(line):

    """Identify errors and failed verification checks."""

    text = line.strip().lower()

    # Explicit failure messages

    if text in {
        "status: failed",
        "status: failure",
        "transaction: rolled back"
    }:

        return line

    # Failed individual verification or error logs

    if (
        re.search(r"\|\s*fail(?:ed)?$", text)
        or " - error - " in text
    ):

        return line

    # Nonzero failed check count

    if re.search(r"failed checks:\s*[1-9]", text):

        return line

    # Compare passed checks against total checks

    counts = re.search(
        r"passed checks:\s*([0-9]+)\s*/\s*([0-9]+)",
        text
    )

    if counts and int(counts[1]) != int(counts[2]):

        return line

    # No failure detected

    return None


# ============================================================
# FUNCTION 4 - EXECUTE INDIVIDUAL PIPELINE STEP
# ============================================================

def run_step(module, arguments, outputs, log):

    """Execute one pipeline operation and verify its result."""

    # Capture existing raw file information

    before = {
        name: file_state(RAW / name)
        for name in outputs
    }

    # Prepare Python execution command

    command = [
        sys.executable,
        "-u",
        "-m",
        module,
        *arguments
    ]

    # Initialize execution variables

    passed = False

    problem = None

    last_line = ""

    # Start child process

    with subprocess.Popen(

        command,

        cwd=ROOT,

        env={
            **os.environ,
            "PYTHONIOENCODING": "utf-8"
        },

        stdout=subprocess.PIPE,

        stderr=subprocess.STDOUT,

        encoding="utf-8",

        errors="replace"

    ) as process:

        try:

            # Read execution messages one by one

            for line in process.stdout:

                message = line.rstrip()

                # Save output into execution log

                log("OUTPUT", message)

                # Remember the latest nonempty message

                if message:

                    last_line = message

                # Identify successful verification

                if message.strip().lower() == "status: passed":

                    passed = True

                # Preserve the first detected failure

                if problem is None:

                    problem = failure_message(message)

            # Wait for module execution to complete

            exit_code = process.wait()

        except BaseException:

            # Stop the child process if still running

            if process.poll() is None:

                process.terminate()

                try:

                    process.wait(timeout=5)

                except subprocess.TimeoutExpired:

                    process.kill()

                    process.wait()

            raise

    # Verify process exit code

    if exit_code != 0:

        reason = problem or last_line or "No output"

        raise RuntimeError(
            f"{module} exited with {exit_code} | {reason}"
        )

    # Check whether any failure message was detected

    if problem:

        raise RuntimeError(problem)

    # Verify extracted raw files

    for name in outputs:

        after = file_state(RAW / name)

        if (
            after is None
            or after[2] == 0
            or after == before[name]
        ):

            raise RuntimeError(
                f"No fresh, nonempty output detected for {name}"
            )

    # Verify database loading results

    if not outputs and not passed:

        raise RuntimeError(
            f"{module} did not print Status: PASSED"
        )


# ============================================================
# FUNCTION 5 - EXECUTE COMPLETE PIPELINE
# ============================================================

def execute_pipeline(log):

    """Execute pipeline steps sequentially and handle failures."""

    # Start execution timer

    started = perf_counter()

    # Initialize execution statistics

    completed = 0

    failed = 0

    exit_code = 0

    current = "Module checks"

    step_start = started

    try:

        # Verify all required Python modules

        log("START", current)

        check_modules()

        # Execute each pipeline operation

        for number, (label, module, arguments, outputs) in enumerate(
            STEPS, 1
        ):

            current = f"[{number}/{len(STEPS)}] {label}"

            step_start = perf_counter()

            log("START", current)

            # Execute individual pipeline step

            run_step(
                module,
                arguments,
                outputs,
                log
            )

            # Calculate individual step duration

            elapsed = perf_counter() - step_start

            log(
                "PASSED",
                f"{current} | {elapsed:.2f} seconds"
            )

            completed += 1

    except (Exception, KeyboardInterrupt) as error:

        # Identify manual interruption

        interrupted = isinstance(
            error,
            KeyboardInterrupt
        )

        # Assign appropriate exit code

        exit_code = 130 if interrupted else 1

        # Count unsuccessful pipeline step

        failed = int(current != "Module checks")

        # Capture failure reason

        reason = (
            "Ctrl+C"
            if interrupted
            else f"{type(error).__name__} - {error}"
        )

        # Calculate time spent on unsuccessful operation

        elapsed = perf_counter() - step_start

        log(
            "INTERRUPTED" if interrupted else "FAILED",
            f"{current} | {elapsed:.2f} seconds | {reason}"
        )

    # ========================================================
    # IDENTIFY SKIPPED PIPELINE STEPS
    # ========================================================

    skipped = 0

    for index in range(
        completed + failed,
        len(STEPS)
    ):

        label = STEPS[index][0]

        log(
            "SKIPPED",
            f"[{index + 1}/{len(STEPS)}] {label} | "
            f"stopped at {current}"
        )

        skipped += 1

    # ========================================================
    # FINAL PIPELINE STATUS
    # ========================================================

    status = {
        0: "PASSED",
        1: "FAILED",
        130: "INTERRUPTED"
    }[exit_code]

    # Generate final execution summary

    log(
        "SUMMARY",
        f"{status} | "
        f"Completed={completed} | "
        f"Unsuccessful={failed} | "
        f"Skipped={skipped} | "
        f"Exit={exit_code} | "
        f"{perf_counter() - started:.2f} seconds"
    )

    return exit_code


# ============================================================
# FUNCTION 6 - CREATE EXECUTION LOG
# ============================================================

def run_with_log():

    """Create a separate execution log for each pipeline run."""

    # Generate unique execution ID

    run_id = (
        datetime.now().strftime("%Y%m%d_%H%M%S")
        + "_"
        + uuid4().hex
    )

    # Prepare logs directory

    directory = ROOT / "logs"

    directory.mkdir(
        parents=True,
        exist_ok=True
    )

    # Prepare unique execution log file

    path = directory / f"etl_run_{run_id}.log"

    # Create new log file

    with path.open("x", encoding="utf-8") as file:

        # ====================================================
        # NESTED FUNCTION - WRITE LOG MESSAGES
        # ====================================================

        def log(event, message):

            timestamp = (
                datetime.now()
                .astimezone()
                .isoformat(timespec="seconds")
            )

            line = f"{timestamp} | {event} | {message}"

            # Write message into log file

            print(
                line,
                file=file,
                flush=True
            )

            # Display message in terminal

            print(
                line,
                flush=True
            )

        # Record execution information

        log("RUN", run_id)

        log("FILE", path)

        # Start complete pipeline execution

        return execute_pipeline(log)


# ============================================================
# FUNCTION 7 - MAIN EXECUTION
# ============================================================

def main():

    """Manage command-line arguments and execution mode."""

    parser = argparse.ArgumentParser(
        description="Ride-sharing ETL runner"
    )

    mode = parser.add_mutually_exclusive_group(
        required=True
    )

    mode.add_argument(
        "--check",
        action="store_true",
        help="Check syntax and show plan only"
    )

    mode.add_argument(
        "--run",
        action="store_true",
        help="Refresh raw files and load PostgreSQL"
    )

    args = parser.parse_args()

    try:

        # Check mode

        if args.check:

            check_modules()

            for number, (label, module, arguments, _) in enumerate(
                STEPS, 1
            ):

                print(
                    f"[{number}/{len(STEPS)}] {label}"
                )

                print(
                    "python -m",
                    module,
                    *arguments
                )

            print(
                "Plan and syntax checks passed. "
                "No ETL commands executed."
            )

            return 0

        # Actual execution mode

        return run_with_log()

    except KeyboardInterrupt:

        return 130

    except Exception as error:

        print(
            f"Runner error - {error}",
            file=sys.stderr
        )

        return 1


# ============================================================
# PROGRAM ENTRY POINT
# ============================================================

if __name__ == "__main__":

    sys.exit(main())