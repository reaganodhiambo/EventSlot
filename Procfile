web: gunicorn eventslot.wsgi:application --workers 3 --threads 2 --timeout 60
release: python manage.py migrate --noinput
