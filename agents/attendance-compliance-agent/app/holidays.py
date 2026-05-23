"""Holiday calendar management."""

from datetime import date
from typing import List, Optional

from sqlalchemy.orm import Session

from .models import Holiday, HolidayType


def add_holiday(
    db: Session,
    holiday_date: date,
    name: str,
    holiday_type: HolidayType = HolidayType.UNIVERSITY,
    affects_sections: str = "all",  # JSON list or "all"
) -> Holiday:
    existing = db.query(Holiday).filter(Holiday.date == holiday_date).first()
    if existing:
        existing.name = name
        existing.type = holiday_type
        existing.affects_sections = affects_sections
        db.commit()
        db.refresh(existing)
        return existing

    holiday = Holiday(
        date=holiday_date,
        name=name,
        type=holiday_type,
        affects_sections=affects_sections,
    )
    db.add(holiday)
    db.commit()
    db.refresh(holiday)
    return holiday


def remove_holiday(db: Session, holiday_date: date) -> bool:
    holiday = db.query(Holiday).filter(Holiday.date == holiday_date).first()
    if holiday:
        db.delete(holiday)
        db.commit()
        return True
    return False


def list_holidays(
    db: Session,
    date_from: date = None,
    date_to: date = None,
    holiday_type: HolidayType = None,
) -> List[Holiday]:
    query = db.query(Holiday)
    if date_from:
        query = query.filter(Holiday.date >= date_from)
    if date_to:
        query = query.filter(Holiday.date <= date_to)
    if holiday_type:
        query = query.filter(Holiday.type == holiday_type)
    return query.order_by(Holiday.date).all()


def get_holiday(db: Session, holiday_date: date) -> Optional[Holiday]:
    return db.query(Holiday).filter(Holiday.date == holiday_date).first()
