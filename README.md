# Ganjoor Django

Django and Django REST Framework backend for browsing, searching, and administering a large Persian poetry archive. It includes a responsive server-rendered website, a customized administration interface, JWT authentication, OpenAPI documentation, and an API consumed by the separate Next.js frontend.

## Highlights

- Persian-first, bilingual and RTL-aware public interface
- Poet, category, poem, verse, audio, favorite, and user-setting APIs
- Search, filtering, ordering, pagination, and throttling
- Customized Django admin with filters, counts, autocomplete, inlines, and bulk actions
- PostgreSQL for production and isolated SQLite test settings
- Optional Redis caching and OpenTelemetry export
- Docker Compose stack with PostgreSQL, Redis, Django, and Nginx

## Requirements

- Python 3.13
- PostgreSQL 17 for local or production data
- GNU gettext when compiling translations outside Docker

## Local setup

```bash
git clone https://github.com/farokhpakbaz/ganjoor-django.git
cd ganjoor-django

python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements-dev.txt

cp .env.example .env
python manage.py migrate
python manage.py createsuperuser
python manage.py compilemessages
python manage.py runserver
```

Update the database credentials and generate a production-quality `SECRET_KEY` in `.env` before running with `DEBUG=False`.

## Docker

```bash
cp .env.example .env
# Set SECRET_KEY and DB_PASSWORD in .env first.
docker compose up --build
```

The application is served through Nginx on `http://localhost`.

## Useful endpoints

| Endpoint | Purpose |
| --- | --- |
| `/` | Server-rendered poetry archive |
| `/admin/` | Administration interface |
| `/api/` | REST API |
| `/api/schema/` | OpenAPI schema |
| `/api/schema/swagger-ui/` | Interactive API documentation |
| `/api/token/` | JWT access and refresh tokens |
| `/health/` | Liveness check |

## Importing archive data

```bash
python manage.py import_ganjoor \
  --poets /path/to/poets.csv \
  --cats /path/to/categories.csv \
  --poems /path/to/poems.csv \
  --verses /path/to/verses.csv \
  --batch-size 1000
```

## Quality checks

The default checks use an in-memory SQLite database and never touch the configured PostgreSQL database.

```bash
python manage.py check --settings=ganjoor.test_settings
python manage.py test --settings=ganjoor.test_settings
ruff check core ganjoor
```

## Static files and translations

Only project-owned static assets belong in `static/`. Django admin and DRF assets are dependency-owned and are produced by `collectstatic`; they should not be committed.

```bash
python manage.py compilemessages
python manage.py collectstatic --noinput
```

The production Docker image performs both steps automatically.

## Related project

The standalone Next.js client lives in [farokhpakbaz/ganjoor-frontend](https://github.com/farokhpakbaz/ganjoor-frontend).
