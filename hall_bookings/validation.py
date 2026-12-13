import csv
from copy import deepcopy
from datetime import date, datetime
from decimal import Decimal, InvalidOperation

STATUS = ["confirmed", "cancelled"]
START_DATE = date(2026, 11, 1)
END_DATE = date(2026, 11, 30)


def check_field(record):

    booking_id = record.get("booking_id")
    if booking_id is None or (isinstance(booking_id, str) and booking_id.strip() == ""):
        raise ValueError("missing field")
    booking_id = str(booking_id).strip()

    hall_id = record.get("hall_id")
    if hall_id is None or (isinstance(hall_id, str) and hall_id.strip() == ""):
        raise ValueError("missing field")
    hall_id = hall_id.strip()

    status = record.get("status")
    if status is None or (isinstance(status, str) and status.strip() == ""):
        raise ValueError("missing field")
    status = status.strip().lower()

    attendees = record.get("attendees")
    if attendees is None or (isinstance(attendees, str) and attendees.strip() == ""):
        raise ValueError("missing field")

    slot = record.get("slot")
    if not isinstance(slot, dict):
        raise ValueError("missing field")

    booking_date = slot.get("date")
    if booking_date is None or (
        isinstance(booking_date, str) and booking_date.strip() == ""
    ):
        raise ValueError("missing field")

    booking_date = booking_date.strip()

    booking_hours = slot.get("hours")
    if booking_hours is None or (
        isinstance(booking_hours, str) and booking_hours.strip() == ""
    ):
        raise ValueError("missing field")
    booking_hours = booking_hours.strip()

    bookings_record = deepcopy(record)

    bookings_record["booking_id"] = booking_id
    bookings_record["hall_id"] = hall_id
    bookings_record["status"] = status
    bookings_record["attendees"] = attendees
    bookings_record["slot"]["date"] = booking_date
    bookings_record["slot"]["hours"] = booking_hours

    return bookings_record


def check_duplicate_id(record, seen):
    if record["booking_id"] in seen:
        raise ValueError("duplicate booking_id")

    seen.add(record["booking_id"])
    return record


def load_halls(path):
    halls = {}

    with open(path, "r", encoding="utf-8") as f:
        reader = csv.DictReader(f)

        for row in reader:
            hall_id = row["hall_id"].strip()
            halls[hall_id] = row

    return halls


def check_hall(record, halls):
    if record["hall_id"] not in halls:
        raise ValueError("unknown hall")

    return record


def check_status(record):
    if record["status"] not in STATUS:
        raise ValueError("bad status")

    return record


def parse_session(record, halls):
    try:
        date = datetime.strptime(record["slot"]["date"], "%Y-%m-%d").date()
    except ValueError:
        raise ValueError("bad date")

    if date < START_DATE or date > END_DATE:
        raise ValueError("outside period")

    try:
        hours = Decimal(record["slot"]["hours"])
    except (InvalidOperation, TypeError):
        raise ValueError("bad hours")

    if hours <= 0 or hours > 12:
        raise ValueError("bad hours")

    try:
        attendees = int(record["attendees"])
    except (ValueError, TypeError):
        raise ValueError("bad attendees")

    if attendees < 1:
        raise ValueError("bad attendees")

    hall_id = record["hall_id"]
    hall_capacity = int(halls[hall_id]["capacity"])

    if attendees > hall_capacity:
        raise ValueError("over capacity")

    record_new = deepcopy(record)

    record_new["slot"]["date"] = date
    record_new["slot"]["hours"] = hours
    record_new["attendees"] = attendees

    return record_new


def validate(record, seen, halls):
    record = check_field(record)
    record = check_duplicate_id(record, seen)
    record = check_hall(record, halls)
    record = check_status(record)
    record = parse_session(record, halls)

    return record


def retrieve_summary(records, halls):
    summary = {}

    for hall_id, hall in halls.items():
        summary[hall_id] = {
            "hall_name": hall["hall_name"],
            "confirmed_bookings": 0,
            "cancelled_bookings": 0,
            "total_hours": Decimal("0.0"),
            "total_income": Decimal("0.00"),
            "total_attendees": 0,
            "avg_attendees": None,
        }

    for record in records:
        hall_id = record["hall_id"]

        if record["status"] == "confirmed":
            summary[hall_id]["confirmed_bookings"] += 1
            summary[hall_id]["total_attendees"] += record["attendees"]
            summary[hall_id]["total_hours"] += record["slot"]["hours"]

            try:
                hourly_rate = Decimal(halls[hall_id]["hourly_rate"])
            except (InvalidOperation, TypeError):
                raise ValueError("bad hourly_rate")

            income = hourly_rate * record["slot"]["hours"]
            summary[hall_id]["total_income"] += income

        elif record["status"] == "cancelled":
            summary[hall_id]["cancelled_bookings"] += 1

    for hall_id, hall_summary in summary.items():
        hall_summary["total_hours"] = round(hall_summary["total_hours"], 1)
        hall_summary["total_income"] = round(hall_summary["total_income"], 2)

        if hall_summary["confirmed_bookings"] > 0:
            avg = Decimal(hall_summary["total_attendees"]) / Decimal(
                hall_summary["confirmed_bookings"]
            )
            hall_summary["avg_attendees"] = avg.quantize(Decimal("0.01"))

        else:
            hall_summary["avg_attendees"] = None

        del hall_summary["total_attendees"]

    sorted_summary = sorted(summary.items(), key=lambda pair: pair[0])

    return sorted_summary


if __name__ == "__main__":
    print("validation.py is a module, run pipeline.py instead!")
