# hall-bookings

A Python batch pipeline that validates a messy community-hall booking export, checks every booking against a reference list of halls, and produces a per-hall income and usage report plus an itemised list of rejected bookings.

> Scenario and data are fictional and synthetic, created for this project.

## Business context

A council hires out five community halls. The booking system exports a month of bookings as nested JSON, but the export contains duplicates, bookings for halls that do not exist, impossible dates, invalid hours, missing fields and over-capacity bookings.

Before a budget meeting, the Community Assets Manager needs:

1. **One line per hall** showing confirmed and cancelled bookings, total hours, expected income and average attendance, including halls with no bookings.
2. **A list of every rejected booking with its reason**, so the bookings team can correct the source records.

## Architecture

```mermaid
flowchart LR
    A[data/halls.csv<br/>parent: 5 halls] --> C[load_halls<br/>dict keyed by hall_id]
    B[data/bookings.json<br/>child: nested records] --> D[validate each booking<br/>9 rules, first failure wins]
    C --> D
    D -->|valid| E[retrieve_summary<br/>per-hall totals]
    D -->|invalid| F[output/rejects.csv]
    E --> G[output/hall_summary.csv]
    E --> H[output/hall_summary.parquet]
```

## Data model

```mermaid
erDiagram
    HALL ||--o{ BOOKING : "is booked by"
    HALL {
        string hall_id PK
        string hall_name
        decimal hourly_rate
        int capacity
    }
    BOOKING {
        string booking_id PK
        string hall_id FK
        string status
        int attendees
        date slot_date
        decimal slot_hours
    }
```

A hall can have zero or many bookings; every booking must belong to exactly one existing hall. Because files have no foreign-key enforcement, the pipeline enforces this relationship in code: halls are loaded first into a dictionary keyed by `hall_id`, and each booking's `hall_id` is checked for membership before any hall attribute (rate, capacity) is looked up.

## Validation rules

Rules are applied in order; the first rule a booking fails becomes its rejection reason.

| # | Rule | Reason |
|---|---|---|
| 1 | `booking_id`, `hall_id`, `status`, `attendees`, `slot.date`, `slot.hours` present, not null, not blank | `missing field` |
| 2 | `booking_id` not already seen (first occurrence kept) | `duplicate booking_id` |
| 3 | `hall_id` exists in the halls reference file | `unknown hall` |
| 4 | `status` (trimmed, lower-cased) is `confirmed` or `cancelled` | `bad status` |
| 5 | `slot.date` is a valid `YYYY-MM-DD` date | `bad date` |
| 6 | Date falls within the reporting period (1–30 Nov 2026 inclusive) | `outside period` |
| 7 | `hours` is numeric, greater than 0 and at most 12 | `bad hours` |
| 8 | `attendees` is a whole number of at least 1 | `bad attendees` |
| 9 | `attendees` does not exceed the hall's capacity | `over capacity` |

Valid cancelled bookings are counted in `cancelled_bookings` but excluded from hours, income and average attendance.

## Outputs

| File | Grain (one row per…) | Columns |
|---|---|---|
| `output/rejects.csv` | rejected booking record, in input order | `booking_id, hall_id, reason` |
| `output/hall_summary.csv` | hall (all halls included, even with no bookings), sorted by `hall_id` | `hall_id, hall_name, confirmed_bookings, cancelled_bookings, total_hours, total_income, avg_attendees` |
| `output/hall_summary.parquet` | hall (same rows as the CSV) | as above, with an explicit schema |

Parquet schema:

```
hall_id: string
hall_name: string
confirmed_bookings: int64
cancelled_bookings: int64
total_hours: decimal128(10, 1)
total_income: decimal128(10, 2)
avg_attendees: decimal128(10, 2)
```

## Results (November 2026 export)

- **25** booking records read, **10** valid, **15** rejected
- Rejections: 3 bad hours, 3 missing field, 2 outside period, 2 bad attendees, and one each of duplicate booking_id, unknown hall, bad date, bad status, over capacity

| Hall | Confirmed | Cancelled | Hours | Income (£) | Avg attendees |
|---|---|---|---|---|---|
| H01 Ashton Old Library Hall | 3 | 0 | 9.5 | 175.75 | 52.33 |
| H02 Droylsden Community Room | 1 | 1 | 2.0 | 24.00 | 20.00 |
| H03 Hyde Town Hall Suite | 3 | 0 | 14.0 | 350.00 | 95.00 |
| H04 Stalybridge Scout Hut | 1 | 1 | 12.0 | 117.00 | 20.00 |
| H05 Mossley Chapel Room | 0 | 0 | 0.0 | 0.00 | – |

Total expected income for the month: **£666.75**. H05 had no bookings, which is flagged for review.

## Design decisions

- **Relationship check in code.** The parent file is loaded before the child file so referential integrity can be enforced with a constant-time dictionary lookup.
- **Decimal for money and hours.** Rates, hours and income use `Decimal` with explicit `quantize` to avoid floating-point rounding errors in financial figures.
- **Isolated failures.** Each booking is validated inside its own `try`/`except`, so one bad record is rejected and logged without stopping the run.
- **Validation helpers raise `ValueError`** with the rejection reason as the message, keeping the rules testable on their own and the main loop simple.
- **Explicit Parquet schema.** Column types and decimal scale are fixed in the schema rather than inferred, so downstream readers always receive the same types.
- **Row-count reconciliation.** The pipeline asserts that rows read equal valid plus rejected rows before writing outputs.
- **Duplicate tracking state** is created per run in `main()` and passed in, rather than held at module level, so repeated runs never share state.

## Project structure

```
hall-bookings/
├── data/
│   ├── halls.csv
│   └── bookings.json
├── hall_bookings/
│   ├── __init__.py
│   ├── pipeline.py       # orchestration, file I/O, logging
│   └── validation.py     # validation rules, hall lookup, summary
├── output/               # generated files
├── tests/
│   └── test_validation.py
├── pyproject.toml
└── README.md
```

## Setup and usage

Requires Python 3.12+.

```bash
git clone https://github.com/Afolakemi01/hall-bookings.git
cd hall-bookings
python3 -m venv .venv
source .venv/bin/activate
pip install pyarrow pytest ruff

python -m hall_bookings.pipeline
```

## Testing and quality

```bash
pytest          # 3 tests: unknown hall, invalid status, clean-row parsing
ruff check .
```

Logging records run start and finish, row counts (read, valid, rejected), each rejected booking with its reason at WARNING level, and each output file written.

## Limitations

- Assumes the halls reference file is clean; it is not validated.
- Processes a single monthly export; there is no incremental loading or history.
- The reporting period is a constant in code rather than a run-time parameter.

## Future improvements

- Model halls and bookings as dataclasses with full type hints.
- Accept the reporting period and file paths as command-line arguments.
- Validate the halls reference file (positive rates and capacities, unique IDs).
- Add tests for every rejection rule and for the zero-bookings summary case.
- Load valid bookings into PostgreSQL with `hall_id` as a foreign key, so the database enforces the relationship.
- Add a GitHub Actions workflow to run Ruff and pytest on every push.
