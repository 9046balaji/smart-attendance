"""Holiday calendar endpoints."""

from datetime import date

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict
from sqlalchemy.orm import Session

from ..holidays import add_holiday, list_holidays, remove_holiday
from ..models import HolidayType, get_db

router = APIRouter(prefix="/holidays", tags=["Holidays"])


class HolidayCreate(BaseModel):
    date: str  # YYYY-MM-DD
    name: str
    type: str = "university_holiday"
    affects_sections: str = "all"


class HolidayOut(BaseModel):
    id: str
    date: str
    name: str
    type: str
    affects_sections: str

    model_config = ConfigDict(from_attributes=True)


@router.post("/", response_model=HolidayOut)
def create(data: HolidayCreate, db: Session = Depends(get_db)):
    try:
        d = date.fromisoformat(data.date)
        ht = HolidayType(data.type)
        h = add_holiday(db, d, data.name, ht, data.affects_sections)
        return _h_out(h)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.get("/", response_model=list[HolidayOut])
def get_list(
    date_from: str | None = None,
    date_to: str | None = None,
    type: str | None = None,
    db: Session = Depends(get_db),
):
    dfrom = date.fromisoformat(date_from) if date_from else None
    dto = date.fromisoformat(date_to) if date_to else None
    ht = HolidayType(type) if type else None
    holidays = list_holidays(db, dfrom, dto, ht)
    return [_h_out(h) for h in holidays]


@router.delete("/{holiday_date}")
def delete(holiday_date: str, db: Session = Depends(get_db)):
    try:
        d = date.fromisoformat(holiday_date)
        removed = remove_holiday(db, d)
        if not removed:
            raise HTTPException(status_code=404, detail="Holiday not found")
        return {"detail": "Deleted"}
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid date")


def _h_out(h) -> dict:
    return {
        "id": h.id,
        "date": h.date.isoformat() if h.date else None,
        "name": h.name,
        "type": h.type.value,
        "affects_sections": h.affects_sections,
    }
