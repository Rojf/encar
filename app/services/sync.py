from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import settings
from app.models import Car
from app.services.encar import CarPayload


EXPORT_PATH = Path(settings.export_json_path)


class CarSyncService:
    def __init__(self, session: Session) -> None:
        self.session = session

    def sync(self, items: list[CarPayload], deactivate_missing: bool = False) -> dict[str, int]:
        touched_ids: set[str] = set()
        created = 0
        updated = 0
        now = datetime.now(timezone.utc)

        for item in items:
            touched_ids.add(item.source_id)
            car = self.session.scalar(select(Car).where(Car.source_id == item.source_id))
            if car is None:
                car = Car(
                    source_id=item.source_id,
                    source_url=item.source_url,
                    brand=item.brand,
                    model=item.model,
                    title=item.title,
                    year=item.year,
                    mileage_km=item.mileage_km,
                    price_krw=item.price_krw,
                    photo_url=item.photo_url,
                    is_active=True,
                    last_seen_at=now,
                )
                self.session.add(car)
                created += 1
                continue

            car.source_url = item.source_url
            car.brand = item.brand
            car.model = item.model
            car.title = item.title
            car.year = item.year
            car.mileage_km = item.mileage_km
            car.price_krw = item.price_krw
            car.photo_url = item.photo_url
            car.is_active = True
            car.last_seen_at = now
            updated += 1

        deactivated = 0
        if deactivate_missing and touched_ids:
            active_cars = self.session.scalars(select(Car).where(Car.is_active.is_(True))).all()
            for car in active_cars:
                if car.source_id in touched_ids:
                    continue
                car.is_active = False
                deactivated += 1

        self.session.flush()
        self.export_active_cars()

        return {
            "created": created,
            "updated": updated,
            "deactivated": deactivated,
            "total_in_run": len(items),
        }

    def export_active_cars(self) -> None:
        rows = self.session.scalars(
            select(Car).where(Car.is_active.is_(True)).order_by(Car.updated_at.desc(), Car.id.desc())
        ).all()
        payload = []
        for car in rows:
            payload.append(
                {
                    "source_id": car.source_id,
                    "source_url": car.source_url,
                    "brand": car.brand,
                    "model": car.model,
                    "title": car.title,
                    "year": car.year,
                    "mileage_km": car.mileage_km,
                    "price_krw": car.price_krw,
                    "photo_url": car.photo_url,
                    "updated_at": car.updated_at.isoformat() if car.updated_at else None,
                }
            )

        EXPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
        EXPORT_PATH.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
