# EventSlot

EventSlot is a Django and Tailwind CSS number-slot registration platform.

## Local development

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
python manage.py migrate
python manage.py createsuperuser
python manage.py runserver
```

Open `http://127.0.0.1:8000/login/` for the admin dashboard. SQLite is used when `DATABASE_URL` is unset.

## Production database

Set `DATABASE_URL` to a PostgreSQL URL. PostgreSQL provides the row-level locking required for reliable concurrent reservations. On SQLite, locking guarantees are weaker but the application remains suitable for local development.

Required environment variables:

- `SECRET_KEY`
- `ALLOWED_HOSTS`
- `DATABASE_URL`
- `EMAIL_HOST`, `EMAIL_PORT`, `EMAIL_HOST_USER`, `EMAIL_HOST_PASSWORD`
- `EMAIL_USE_TLS`, `DEFAULT_FROM_EMAIL`

## Deployment on Render

The included `render.yaml` defines a Python web service and PostgreSQL database. Render runs migrations and static collection during the build.

```bash
gunicorn eventslot.wsgi:application
```

Configure HTTPS-related settings and SMTP credentials in the Render environment.

## Tests

```bash
python manage.py test
```
