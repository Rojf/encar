from __future__ import annotations

from math import ceil
from pathlib import Path

from fastapi import Depends, FastAPI, Query, Request
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.config import settings
from app.db import get_db
from app.models import Car


BASE_DIR = Path(__file__).resolve().parent.parent
app = FastAPI(title=settings.app_title)
app.mount("/static", StaticFiles(directory=BASE_DIR / "app" / "static"), name="static")
templates = Jinja2Templates(directory=str(BASE_DIR / "app" / "templates"))


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/", response_class=HTMLResponse)
def index(
    request: Request,
    q: str = Query(default=""),
    brand: str = Query(default=""),
    page: int = Query(default=1, ge=1),
    db: Session = Depends(get_db),
):
    page_size = 12
    query_text = q.strip()
    selected_brand = brand.strip()

    filters = [Car.is_active.is_(True)]
    if query_text:
        search = f"%{query_text}%"
        filters.append(or_(Car.brand.ilike(search), Car.model.ilike(search), Car.title.ilike(search)))
    if selected_brand:
        filters.append(Car.brand == selected_brand)

    brands = db.scalars(
        select(Car.brand).where(Car.is_active.is_(True)).distinct().order_by(Car.brand.asc())
    ).all()

    total = db.scalar(select(func.count()).select_from(Car).where(*filters)) or 0
    total_pages = max(1, ceil(total / page_size))
    current_page = min(page, total_pages)
    offset = (current_page - 1) * page_size

    cars = db.scalars(
        select(Car)
        .where(*filters)
        .order_by(Car.updated_at.desc(), Car.id.desc())
        .offset(offset)
        .limit(page_size)
    ).all()

    return templates.TemplateResponse(
        request,
        "index.html",
        {
            "cars": cars,
            "brands": brands,
            "query": query_text,
            "selected_brand": selected_brand,
            "cars_count": total,
            "page": current_page,
            "total_pages": total_pages,
            "has_prev": current_page > 1,
            "has_next": current_page < total_pages,
            "prev_page": current_page - 1,
            "next_page": current_page + 1,
            "format_mileage": format_mileage,
            "format_price": format_price,
        },
    )


@app.get("/api/cars")
def cars_api(
    brand: str | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
):
    filters = [Car.is_active.is_(True)]
    if brand:
        filters.append(Car.brand == brand)

    rows = db.scalars(
        select(Car)
        .where(*filters)
        .order_by(Car.updated_at.desc(), Car.id.desc())
        .offset(offset)
        .limit(limit)
    ).all()

    return [
        {
            "id": car.id,
            "brand": car.brand,
            "model": car.model,
            "title": car.title,
            "year": car.year,
            "mileage_km": car.mileage_km,
            "price_krw": car.price_krw,
            "photo_url": car.photo_url,
            "source_url": car.source_url,
        }
        for car in rows
    ]


def format_mileage(value: int | None) -> str:
    if value is None:
        return "—"
    return f"{value:,} km"



def format_price(value: int | None) -> str:
    if value is None:
        return "—"
    return f"₩ {value:,}"
