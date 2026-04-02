# ENCAR test task on FastAPI

Небольшой MVP-проект под тестовое задание, собранный ближе к стеку вакансии:

- FastAPI
- SQLAlchemy 2.0
- Alembic
- Playwright + BeautifulSoup
- Jinja2 templates
- SQLite по умолчанию, PostgreSQL можно подключить через `DATABASE_URL`
- простой landing page без тяжелого фронтенда

## Что реализовано

### 1) Парсинг ENCAR

Собираются поля:

- марка
- модель
- год
- пробег
- цена
- фото

Данные сохраняются в БД. Дополнительно после обновления формируется JSON-снимок.

### 2) Landing page

На главной странице выводится список автомобилей:

- фото
- название
- год
- пробег
- цена
- кнопка перехода на исходное объявление

Страница адаптивная и быстро открывается, потому что рендерится на сервере.

## Почему решение именно такое

Для тестового я оставил решение приземленным:

- без лишней микросервисности;
- без React/Next.js для одной страницы каталога;
- без Redis, очередей и фоновых воркеров;
- с понятной структурой, которую легко проверить за несколько минут.

При этом базово показан стек, который указан в вакансии: FastAPI, SQLAlchemy, Alembic, Playwright, BeautifulSoup, Docker.

## Структура

```text
app/
  main.py              # FastAPI-приложение и роуты
  config.py            # настройки через env
  db.py                # engine / session / Base
  models.py            # модель Car
  services/
    encar.py           # парсинг ENCAR
    sync.py            # синхронизация в БД и export в JSON
  templates/
    index.html         # landing page
  static/css/
    style.css          # стили
alembic/
  versions/            # миграции
scripts/
  refresh_encar.py     # обновление данных вручную / по cron
```

## Быстрый запуск через uv

```bash
uv venv
source .venv/bin/activate
uv sync
python -m playwright install chromium
cp .env.example .env
alembic upgrade head
python scripts/refresh_encar.py --url "https://www.encar.com/"
uv run uvicorn app.main:app --reload
```

Открыть:

- `http://127.0.0.1:8000/`
- `http://127.0.0.1:8000/api/cars`
- `http://127.0.0.1:8000/health`

## Комментарий по ENCAR

У сайта возможны ограничения на автоматический сбор данных. Поэтому парсер сделан как аккуратный MVP:

- использует Playwright для рендера страницы;
- BeautifulSoup — для разбора HTML;
