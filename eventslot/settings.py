"""
Django settings for eventslot project.
"""

import os
import sys
from pathlib import Path
from urllib.parse import quote

import dj_database_url
from django.contrib.messages import constants as message_constants
from django.core.exceptions import ImproperlyConfigured
from dotenv import load_dotenv

# Build paths inside the project like this: BASE_DIR / 'subdir'.
BASE_DIR = Path(__file__).resolve().parent.parent

# Load environment variables from .env if present (never overrides real OS env vars).
load_dotenv(BASE_DIR / '.env')


def _env_bool(name, default=False):
    value = os.getenv(name)
    if value is None:
        return default
    return value.strip().lower() in ('1', 'true', 'yes', 'on')


def _env_int(name, default=0):
    value = os.getenv(name)
    if value is None or not value.strip():
        return default
    return int(value.strip())


def _env_list(name, default=''):
    raw = os.getenv(name, default)
    return [item.strip() for item in raw.split(',') if item.strip()]


IS_TESTING = 'test' in sys.argv or _env_bool('DJANGO_TESTING', False)

DEBUG = _env_bool('DEBUG', False if not IS_TESTING else True)

_INSECURE_SECRET_PLACEHOLDERS = {
    '',
    'replace-with-a-long-random-secret',
    'django-insecure-development-only-key',
}
_raw_secret = os.getenv('SECRET_KEY', '').strip()
if _raw_secret in _INSECURE_SECRET_PLACEHOLDERS:
    if DEBUG or IS_TESTING:
        SECRET_KEY = 'django-insecure-development-only-key'
    else:
        raise ImproperlyConfigured(
            'SECRET_KEY must be set to a strong, unique value when DEBUG is False.'
        )
else:
    SECRET_KEY = _raw_secret

ALLOWED_HOSTS = _env_list('ALLOWED_HOSTS', 'localhost,127.0.0.1,testserver')
if IS_TESTING and 'testserver' not in ALLOWED_HOSTS:
    ALLOWED_HOSTS.append('testserver')


# Application definition

INSTALLED_APPS = [
    'django.contrib.admin',
    'django.contrib.auth',
    'django.contrib.contenttypes',
    'django.contrib.sessions',
    'django.contrib.messages',
    'django.contrib.staticfiles',
    'django.contrib.sitemaps',
    'accounts',
    'events',
    'registrations',
]

MIDDLEWARE = [
    'django.middleware.security.SecurityMiddleware',
    'whitenoise.middleware.WhiteNoiseMiddleware',
    'django.contrib.sessions.middleware.SessionMiddleware',
    'django.middleware.common.CommonMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware',
    'django.contrib.auth.middleware.AuthenticationMiddleware',
    'django.contrib.messages.middleware.MessageMiddleware',
    'django.middleware.clickjacking.XFrameOptionsMiddleware',
]

ROOT_URLCONF = 'eventslot.urls'

TEMPLATES = [
    {
        'BACKEND': 'django.template.backends.django.DjangoTemplates',
        'DIRS': [BASE_DIR / 'templates'],
        'APP_DIRS': True,
        'OPTIONS': {
            'context_processors': [
                'django.template.context_processors.request',
                'django.contrib.auth.context_processors.auth',
                'django.contrib.messages.context_processors.messages',
            ],
        },
    },
]

WSGI_APPLICATION = 'eventslot.wsgi.application'
ASGI_APPLICATION = 'eventslot.asgi.application'


# Database (PostgreSQL primary; SQLite fallback only when no Postgres config is provided)

def _parse_database_url(url, conn_max_age, ssl_require):
    """Parse DATABASE_URL, safely quoting unencoded special chars in credentials."""
    candidate = url
    if '://' in url and '@' in url.split('://', 1)[1]:
        scheme, rest = url.split('://', 1)
        creds, host_and_path = rest.rsplit('@', 1)
        if any(ch in creds for ch in ('@', '#', '/', '?', ' ')) or creds.count(':') > 1:
            if ':' in creds:
                user, password = creds.split(':', 1)
                candidate = f'{scheme}://{quote(user, safe="")}:{quote(password, safe="")}@{host_and_path}'
            else:
                candidate = f'{scheme}://{quote(creds, safe="")}@{host_and_path}'
    try:
        return dj_database_url.parse(
            candidate,
            conn_max_age=conn_max_age,
            conn_health_checks=True,
            ssl_require=ssl_require,
        )
    except dj_database_url.ParseError as err:
        raise ImproperlyConfigured(
            'DATABASE_URL could not be parsed. URL-encode special characters or use POSTGRES_DB / '
            'POSTGRES_USER / POSTGRES_PASSWORD / POSTGRES_HOST / POSTGRES_PORT in .env instead.'
        ) from err


DATABASE_URL = os.getenv('DATABASE_URL', '').strip()
DB_CONN_MAX_AGE = _env_int('DB_CONN_MAX_AGE', 60)
DB_SSL_REQUIRE = _env_bool('DB_SSL_REQUIRE', False)

if DATABASE_URL:
    DATABASES = {
        'default': _parse_database_url(DATABASE_URL, DB_CONN_MAX_AGE, DB_SSL_REQUIRE)
    }
elif os.getenv('POSTGRES_DB', '').strip():
    pg_options = {'sslmode': 'require'} if DB_SSL_REQUIRE else {}
    DATABASES = {
        'default': {
            'ENGINE': 'django.db.backends.postgresql',
            'NAME': os.getenv('POSTGRES_DB', '').strip(),
            'USER': os.getenv('POSTGRES_USER', 'postgres').strip(),
            'PASSWORD': os.getenv('POSTGRES_PASSWORD', ''),
            'HOST': os.getenv('POSTGRES_HOST', 'localhost').strip(),
            'PORT': os.getenv('POSTGRES_PORT', '5432').strip(),
            'CONN_MAX_AGE': DB_CONN_MAX_AGE,
            'CONN_HEALTH_CHECKS': True,
            'OPTIONS': pg_options,
        }
    }
else:
    DATABASES = {
        'default': {
            'ENGINE': 'django.db.backends.sqlite3',
            'NAME': BASE_DIR / 'db.sqlite3',
        }
    }


# Cache

REDIS_URL = os.getenv('REDIS_URL', '').strip()
if REDIS_URL and not IS_TESTING:
    CACHES = {
        'default': {
            'BACKEND': 'django.core.cache.backends.redis.RedisCache',
            'LOCATION': REDIS_URL,
        }
    }
else:
    CACHES = {
        'default': {
            'BACKEND': 'django.core.cache.backends.locmem.LocMemCache',
            'LOCATION': 'eventslot-local',
        }
    }


# Password validation

AUTH_PASSWORD_VALIDATORS = [
    {'NAME': 'django.contrib.auth.password_validation.UserAttributeSimilarityValidator'},
    {'NAME': 'django.contrib.auth.password_validation.MinimumLengthValidator', 'OPTIONS': {'min_length': 10}},
    {'NAME': 'django.contrib.auth.password_validation.CommonPasswordValidator'},
    {'NAME': 'django.contrib.auth.password_validation.NumericPasswordValidator'},
]


# Internationalization

LANGUAGE_CODE = 'en-us'
TIME_ZONE = os.getenv('TIME_ZONE', 'UTC').strip() or 'UTC'
USE_I18N = True
USE_TZ = True


# Static files (CSS, JavaScript, Images)

STATIC_URL = '/static/'
STATIC_ROOT = BASE_DIR / 'staticfiles'
STATICFILES_DIRS = [BASE_DIR / 'static']
MEDIA_URL = '/media/'
MEDIA_ROOT = BASE_DIR / 'media'

STORAGES = {
    'default': {'BACKEND': 'django.core.files.storage.FileSystemStorage'},
    'staticfiles': {
        'BACKEND': (
            'django.contrib.staticfiles.storage.StaticFilesStorage'
            if IS_TESTING
            else 'whitenoise.storage.CompressedManifestStaticFilesStorage'
        )
    },
}


# Authentication & Messages

LOGIN_URL = 'accounts_login'
LOGIN_REDIRECT_URL = 'dashboard'
LOGOUT_REDIRECT_URL = 'accounts_login'

MESSAGE_TAGS = {
    message_constants.DEBUG: 'slate',
    message_constants.INFO: 'indigo',
    message_constants.SUCCESS: 'emerald',
    message_constants.WARNING: 'amber',
    message_constants.ERROR: 'red',
}


# Email

EMAIL_BACKEND = os.getenv('EMAIL_BACKEND', 'django.core.mail.backends.console.EmailBackend').strip()
EMAIL_HOST = os.getenv('EMAIL_HOST', '').strip()
EMAIL_PORT = _env_int('EMAIL_PORT', 587)
EMAIL_HOST_USER = os.getenv('EMAIL_HOST_USER', '').strip()
EMAIL_HOST_PASSWORD = os.getenv('EMAIL_HOST_PASSWORD', '')
EMAIL_USE_TLS = _env_bool('EMAIL_USE_TLS', True)
EMAIL_USE_SSL = _env_bool('EMAIL_USE_SSL', False)
EMAIL_TIMEOUT = _env_int('EMAIL_TIMEOUT', 10)
DEFAULT_FROM_EMAIL = os.getenv('DEFAULT_FROM_EMAIL', 'EventSlot <no-reply@eventslot.local>').strip()
if EMAIL_USE_TLS and EMAIL_USE_SSL:
    raise ImproperlyConfigured('Set only one of EMAIL_USE_TLS or EMAIL_USE_SSL to True.')


# Security & Reverse Proxy

CSRF_TRUSTED_ORIGINS = _env_list('CSRF_TRUSTED_ORIGINS')
SECURE_PROXY_SSL_HEADER = ('HTTP_X_FORWARDED_PROTO', 'https')
USE_X_FORWARDED_HOST = _env_bool('USE_X_FORWARDED_HOST', not DEBUG)
TRUSTED_PROXY_COUNT = _env_int('TRUSTED_PROXY_COUNT', 1)

SECURE_SSL_REDIRECT = _env_bool('SECURE_SSL_REDIRECT', False) and not IS_TESTING
SECURE_REDIRECT_EXEMPT = [r'^health/$']
SESSION_COOKIE_SECURE = _env_bool('SESSION_COOKIE_SECURE', False)
CSRF_COOKIE_SECURE = _env_bool('CSRF_COOKIE_SECURE', False)
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = 'Lax'
CSRF_COOKIE_SAMESITE = 'Lax'

SECURE_HSTS_SECONDS = _env_int('SECURE_HSTS_SECONDS', 0)
SECURE_HSTS_INCLUDE_SUBDOMAINS = _env_bool('SECURE_HSTS_INCLUDE_SUBDOMAINS', False)
SECURE_HSTS_PRELOAD = _env_bool('SECURE_HSTS_PRELOAD', False)
SECURE_CONTENT_TYPE_NOSNIFF = True
SECURE_REFERRER_POLICY = 'strict-origin-when-cross-origin'
X_FRAME_OPTIONS = 'DENY'


# Logging

DJANGO_LOG_LEVEL = os.getenv('DJANGO_LOG_LEVEL', 'INFO').upper()
LOGGING = {
    'version': 1,
    'disable_existing_loggers': False,
    'formatters': {
        'standard': {
            'format': '%(asctime)s [%(levelname)s] %(name)s: %(message)s',
        },
    },
    'handlers': {
        'console': {
            'class': 'logging.StreamHandler',
            'formatter': 'standard',
        },
    },
    'root': {
        'handlers': ['console'],
        'level': DJANGO_LOG_LEVEL,
    },
    'loggers': {
        'django': {
            'handlers': ['console'],
            'level': DJANGO_LOG_LEVEL,
            'propagate': False,
        },
        'django.request': {
            'handlers': ['console'],
            'level': 'WARNING',
            'propagate': False,
        },
        'events': {
            'handlers': ['console'],
            'level': DJANGO_LOG_LEVEL,
            'propagate': False,
        },
        'registrations': {
            'handlers': ['console'],
            'level': DJANGO_LOG_LEVEL,
            'propagate': False,
        },
        'accounts': {
            'handlers': ['console'],
            'level': DJANGO_LOG_LEVEL,
            'propagate': False,
        },
    },
}

DEFAULT_AUTO_FIELD = 'django.db.models.BigAutoField'
