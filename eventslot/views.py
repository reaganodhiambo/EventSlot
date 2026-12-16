"""Project-level endpoints such as readiness/health checks and SEO robots.txt."""

import logging
from django.db import connections
from django.db.utils import OperationalError
from django.http import HttpRequest, HttpResponse, JsonResponse
from django.shortcuts import render
from django.urls import reverse
from django.views.decorators.cache import cache_control, never_cache
from django.views.decorators.http import require_GET

logger = logging.getLogger(__name__)


def page_not_found(request: HttpRequest, exception: Exception):
    return render(request, '404.html', status=404)


@require_GET
@never_cache
def health_check(request):
    """Verify application and PostgreSQL/database connectivity for load balancers."""
    try:
        with connections['default'].cursor() as cursor:
            cursor.execute('SELECT 1')
            cursor.fetchone()
    except OperationalError as exc:
        logger.warning('Health check database failure: %s', exc)
        return JsonResponse({'status': 'error', 'database': 'unavailable'}, status=503)

    return JsonResponse({'status': 'ok', 'database': 'ok'})


@require_GET
@cache_control(public=True, max_age=3600)
def robots_txt(request):
    """Serve robots.txt pointing crawlers to public pages and the XML sitemap."""
    sitemap_url = request.build_absolute_uri(reverse('django.contrib.sitemaps.views.sitemap'))
    lines = [
        'User-agent: *',
        'Allow: /events/',
        'Allow: /lookup/',
        'Disallow: /admin/',
        'Disallow: /login/',
        'Disallow: /logout/',
        'Disallow: /account/',
        'Disallow: /participants/',
        'Disallow: /confirmation/',
        'Disallow: /registrations/',
        'Disallow: /health/',
        'Disallow: /events/create/',
        'Disallow: /events/*/edit/',
        'Disallow: /events/*/status/',
        'Disallow: /events/*/delete/',
        'Disallow: /events/*/register-participant/',
        'Disallow: /events/*/qr.svg',
        'Disallow: /events/*/availability/',
        'Disallow: /events/*/register/',
        'Disallow: /events/*/calendar.ics',
        f'Sitemap: {sitemap_url}',
    ]
    return HttpResponse('\n'.join(lines) + '\n', content_type='text/plain; charset=utf-8')
