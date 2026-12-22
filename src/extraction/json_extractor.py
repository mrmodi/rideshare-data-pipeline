"""Streaming JSON extraction utilities for the ride-sharing pipeline."""

import shutil
import time
import ijson

from itertools import islice
from pathlib import Path
from tempfile import NamedTemporaryFile

from src.config.settings import (
    DRIVERS_FILE,
    RIDES_FILE,
    JSON_BATCH_SIZE,
    RAW_DATA_DIR
)

from src.utils.logger import get_logger


logger = get_logger(__name__)

def read_json_batches(file_path, batch_size=JSON_BATCH_SIZE):
    """Read JSON array records in manageable batches."""

    if batch_size <= 0:
        raise ValueError(
            "Batch size must be greater than zero"
        )

    with open(file_path, mode="rb") as file:

        # iterate one dictionary at a time
        records = ijson.items(file, "item")

        while True:

            batch = list(islice(records, batch_size))

            if not batch:
                break

            yield batch

def extract_json(file_path, source_name):
    """Extract and verify a JSON dataset in raw storage."""

    start_time = time.perf_counter()

    total_records = 0
    total_batches = 0

    output_file = RAW_DATA_DIR / f"{source_name}.json"

    temp_file = None

    logger.info(
        "%s JSON extraction started",
        source_name
    )

    try:

        RAW_DATA_DIR.mkdir(
            parents=True,
            exist_ok=True
        )

        # Create temporary output file
        with NamedTemporaryFile(
            mode="wb",
            dir=RAW_DATA_DIR,
            prefix=f"{source_name}_",
            suffix=".tmp",
            delete=False
        ) as file:

            temp_file = Path(file.name)

            # Copy source data in 1 MiB blocks
            with open(file_path, "rb") as source:

                shutil.copyfileobj(
                    source,
                    file,
                    length=1024 * 1024
                )

        # Verify copied JSON records
        for batch in read_json_batches(temp_file):

            if not all(
                isinstance(record, dict)
                for record in batch
            ):
                raise ValueError(
                    f"{source_name} contains invalid JSON record types"
                )

            total_batches += 1
            total_records += len(batch)

            logger.info(
                "%s batch %s verified | Records: %s | Cumulative: %s",
                source_name,
                total_batches,
                len(batch),
                total_records
            )

        # Reject empty datasets
        if total_records == 0:
            raise ValueError(f"{source_name} contains no records")

        # Publish verified output
        temp_file.replace(output_file)

        execution_time = time.perf_counter() - start_time

        logger.info(
            "%s extraction completed | Records: %s | "
            "Batches: %s | Duration: %.4f seconds",
            source_name,
            total_records,
            total_batches,
            execution_time
        )

        return {
            "source": source_name,
            "status": "Success",
            "records_extracted": total_records,
            "batches_processed": total_batches,
            "output_file": str(output_file),
            "execution_time_seconds": round(execution_time, 4)
        }

    except (OSError, ValueError, ijson.JSONError):

        logger.exception("%s JSON extraction failed",source_name)

        raise

    finally:

        if temp_file is not None:
            temp_file.unlink(missing_ok=True)

def main():

    datasets = [
        (DRIVERS_FILE, "drivers"),
        (RIDES_FILE, "rides")
    ]

    for file_path, source_name in datasets:

        result = extract_json(file_path,source_name)

        print("=" * 70)
        print(f"JSON EXTRACTION - {source_name.upper()}")
        print("=" * 70)

        print("Status:", result["status"])

        print(
            f"Records extracted: "
            f"{result['records_extracted']:,}"
        )

        print(
            "Batches processed:",
            result["batches_processed"]
        )

        print("Output file:", result["output_file"])

        print(
            "Execution time:",
            result["execution_time_seconds"]
        )

        print("=" * 70)


if __name__ == "__main__":
    main()