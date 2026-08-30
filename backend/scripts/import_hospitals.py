"""Idempotently import verified, GCJ-02 hospital records into the production tables."""

from __future__ import annotations

import csv
from datetime import date
from pathlib import Path

from sqlalchemy import select

from app.core.config import get_settings
from app.database import Database
from app.business.models.hospital import Hospital, HospitalDataSource, HospitalType, RecordStatus


CSV_FILE = Path(__file__).resolve().parents[1] / "data" / "import" / "hospitals.csv"


def _as_bool(value: str) -> bool:
    """Reject ambiguous boolean values instead of silently changing service flags."""
    if value.lower() == "true":
        return True
    if value.lower() == "false":
        return False
    raise ValueError(f"Invalid boolean value: {value}")


def main() -> None:
    """Upsert hospitals by stable code; run this from the backend directory."""
    database = Database(get_settings())
    try:
        with CSV_FILE.open(encoding="utf-8-sig", newline="") as file:
            rows = list(csv.DictReader(file))
        with database.session_factory() as session:
            for row in rows:
                hospital = session.scalar(select(Hospital).where(Hospital.code == row["code"]))
                if hospital is None:
                    hospital = Hospital(code=row["code"], name=row["name"])
                    session.add(hospital)
                hospital.name = row["name"]
                hospital.level = row["level"]
                hospital.hospital_type = HospitalType(row["hospital_type"])
                hospital.address = row["address"]
                # All import coordinates are GCJ-02 so they match Amap client locations.
                hospital.latitude = float(row["latitude"])
                hospital.longitude = float(row["longitude"])
                hospital.phone = row["phone"] or None
                hospital.introduction = row["introduction"]
                hospital.emergency_available = _as_bool(row["emergency_available"])
                hospital.status = RecordStatus(row["status"])
                # The import file is restricted to records whose official sources were reviewed.
                hospital.data_source = HospitalDataSource.OFFICIAL_VERIFIED
                hospital.verification_date = date.fromisoformat(row["verification_date"])
            session.commit()
    finally:
        database.dispose()


if __name__ == "__main__":
    main()
