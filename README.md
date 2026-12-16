# EventSlot

EventSlot is a production-ready Django & PostgreSQL event slot-number registration platform.

## Features

- **Concurrent-safe slot reservations**: Uses PostgreSQL row-level locking (`FOR UPDATE` and `FOR UPDATE SKIP LOCKED`) with partial unique constraints to prevent double-booking.
- **Flexible allocation modes**: Manual number selection, automatic next-available assignment, or both, plus duplicate-email protection per event.
- **Organizer console**: Responsive dashboard with live slot map, walk-in registration desk, quick status transitions, QR code poster export (`SVG`), CSV export (with formula-injection protection), and cancellation audit trail.
- **Participant self-service**: Real-time availability polling, slot search/filtering, confirmation pass with QR verification, `.ics` calendar download, and pass lookup by reference + email.
- **Production hardening**: `python-dotenv` + `dj-database-url` Postgres pooling & SSL support, WhiteNoise compressed static assets, atomic rate limiting, proxy-aware IP & HTTPS headers, structured logging, and `/health/` readiness probe.

## Local Setup

### 1. Activate the virtual environment & install dependencies

On Windows (PowerShell):

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

On macOS/Linux:

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

### 2. Configure `.env` for PostgreSQL

Edit `.env` (created from `.env.example`) and fill in your PostgreSQL connection string (`DATABASE_URL` or `POSTGRES_*`), `SECRET_KEY`, `ALLOWED_HOSTS`, and SMTP credentials. For cPanel mail, create a mailbox under **Email Accounts**, then copy the SMTP hostname and secure settings from **Connect Devices**. Use the complete mailbox address as `EMAIL_HOST_USER` and its mailbox password as `EMAIL_HOST_PASSWORD`. Common configurations are port `465` with `EMAIL_USE_SSL=True` and `EMAIL_USE_TLS=False`, or port `587` with `EMAIL_USE_TLS=True` and `EMAIL_USE_SSL=False`. The sender address should be that mailbox or another address authorized by your provider. Webmail is the browser-based inbox; the application sends mail through that mailbox's SMTP service.

```env
DATABASE_URL=postgresql://YOUR_PG_USER:YOUR_PG_PASSWORD@localhost:5432/eventslot
```

The public event directory is available at `/` and supports searching by event name, venue, or public event link. Unavailable URLs return a branded 404 page with a link back to the directory. Organizer tools remain available at `/dashboard/`.

### 3. Migrate, collect static files, and start

```bash
python manage.py migrate
python manage.py createsuperuser
python manage.py collectstatic --noinput
python manage.py runserver
```

- Organizer login: `http://127.0.0.1:8000/login/`
- Participant pass lookup: `http://127.0.0.1:8000/lookup/`
- Health check: `http://127.0.0.1:8000/health/`
- XML Sitemap: `http://127.0.0.1:8000/sitemap.xml`
- Robots policy: `http://127.0.0.1:8000/robots.txt`

### Generate a Static Sitemap File (Optional)

```bash
python manage.py generate_sitemap --base-url https://your-domain.com --output sitemap.xml
```

## Production Deployment

- **Render**: Use the included `render.yaml` (runs `collectstatic` + `migrate` and boots `gunicorn` with `/health/` health checks).
- **Docker**: Build and run via the included `Dockerfile`:

```bash
docker build -t eventslot .
docker run --env-file .env -p 8000:8000 eventslot
```

- **Deployment check**:

```bash
python manage.py check --deploy
```

## Running Tests

```bash
python manage.py test
```
