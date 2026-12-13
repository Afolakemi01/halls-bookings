import csv
import json
import logging

import pyarrow as pa
import pyarrow.parquet as pq

from hall_bookings.validation import load_halls, retrieve_summary, validate

logging.basicConfig(level=logging.INFO, format="%(asctime)s, %(levelname)s %(message)s")

logger = logging.getLogger(__name__)


def read_file(bookings_path, halls_path, seen):
    rows_in = 0
    rows_rejected = 0
    rows_cleaned = 0
    cleaned = []
    rejects = []

    halls = load_halls(halls_path)

    with open(bookings_path, "r", encoding="utf-8") as f:
        data = json.load(f)

        for row in data["bookings"]:
            rows_in += 1

            try:
                record = validate(row, seen, halls)

            except ValueError as e:
                reason = str(e)
                booking_id = row.get("booking_id")
                hall_id = row.get("hall_id")
                logger.warning(" WARNING Rejected booking %s: %s", booking_id, reason)

                rejected = {
                    "booking_id": booking_id,
                    "hall_id": hall_id,
                    "reason": reason,
                }
                rejects.append(rejected)
                rows_rejected += 1

            else:
                cleaned.append(record)
                rows_cleaned += 1

    assert rows_in == rows_rejected + rows_cleaned, (
        f"Assertion failed: rows do not match: "
        f"rows_in: {rows_in}, rejected: {rows_rejected}, "
        f"cleaned: {rows_cleaned}"
    )

    return cleaned, rejects, halls, rows_in, rows_rejected, rows_cleaned


def write_summary(path, summary):
    with open(path, "w", newline="", encoding="utf-8") as f:
        fieldnames = [
            "hall_id",
            "hall_name",
            "confirmed_bookings",
            "cancelled_bookings",
            "total_hours",
            "total_income",
            "avg_attendees",
        ]

        summary_writer = csv.DictWriter(f, fieldnames=fieldnames)
        summary_writer.writeheader()

        summary_writer.writerows(
            {"hall_id": hall_id, **values} for hall_id, values in summary
        )

    return len(summary)


def write_parquet(path, summary):
    schema = pa.schema(
        [
            ("hall_id", pa.string()),
            ("hall_name", pa.string()),
            ("confirmed_bookings", pa.int64()),
            ("cancelled_bookings", pa.int64()),
            ("total_hours", pa.decimal128(10, 1)),
            ("total_income", pa.decimal128(10, 2)),
            ("avg_attendees", pa.decimal128(10, 2)),
        ]
    )

    rows = [{"hall_id": hall_id, **values} for hall_id, values in summary]

    table = pa.Table.from_pylist(rows, schema=schema)

    pq.write_table(table, path)


def write_rejects(path, rejects):
    with open(path, "w", newline="", encoding="utf-8") as f:
        fieldnames = ["booking_id", "hall_id", "reason"]

        reject_writer = csv.DictWriter(f, fieldnames=fieldnames)
        reject_writer.writeheader()
        reject_writer.writerows(rejects)

    return len(rejects)


def main():
    logger.info("run started")

    seen = set()

    cleaned, rejects, halls, rows_in, rows_rejected, rows_cleaned = read_file(
        "data/bookings.json", "data/halls.csv", seen
    )
    logger.info(
        "read %s rows, cleaned %s rows, rejected %s rows",
        rows_in,
        rows_cleaned,
        rows_rejected,
    )

    logger.info("Preparing hall summary")
    summary = retrieve_summary(cleaned, halls)

    write_summary("output/hall_summary.csv", summary)
    logger.info("wrote %s rows to output/hall_summary.csv", len(summary))

    write_parquet("output/hall_summary.parquet", summary)
    logger.info("wrote hall summary in parquet format to output/hall_summary.parquet")

    write_rejects("output/rejects.csv", rejects)
    logger.info("wrote %s rows to output/rejects.csv", len(rejects))

    logger.info("run finished")


if __name__ == "__main__":
    try:
        main()
    except Exception:
        logger.exception("run failed")
        raise
