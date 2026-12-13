from datetime import date
from decimal import Decimal

import pytest

from hall_bookings.validation import check_hall, check_status, parse_session


def test_check_halls_rejects_unknown_halls():
    record = {"booking_id": "B001", "hall_id": "H999"}

    halls = {
        "H001": {"hall_name": "Town Hall"},
        "H002": {"hall_name": "Community Hall"},
    }

    with pytest.raises(ValueError, match="unknown hall"):
        check_hall(record, halls)


def test_check_status_rejects_unknown_status():
    record = {"booking_id": "B001", "hall_id": "H999", "status": "unverified"}
    with pytest.raises(ValueError, match="bad status"):
        check_status(record)


def test_parse_session_accepts_a_clean_row():
    record = {
        "booking_id": "B001",
        "hall_id": "H001",
        "status": "confirmed",
        "attendees": 20,
        "slot": {"date": "2026-11-15", "hours": "3"},
    }

    halls = {
        "H001": {"hall_name": "Town Hall", "capacity": "50", "hourly_rate": "25.00"}
    }

    result = parse_session(record, halls)

    assert result["slot"]["hours"] == Decimal(3)
    assert result["slot"]["date"] == date(2026, 11, 15)
    assert result["attendees"] == 20
