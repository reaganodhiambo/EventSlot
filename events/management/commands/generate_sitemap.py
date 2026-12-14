from pathlib import Path
from urllib.parse import urlparse

from django.conf import settings
from django.contrib.sitemaps.views import sitemap as sitemap_view
from django.core.management.base import BaseCommand
from django.test import RequestFactory, override_settings

from eventslot.sitemaps import sitemaps


class Command(BaseCommand):
    help = 'Generate an SEO sitemap.xml file from all published EventSlot pages and events.'

    def add_arguments(self, parser):
        parser.add_argument(
            '--base-url',
            default='https://localhost:8000',
            help='Base URL (scheme + host) used in <loc> tags, e.g. https://events.example.com',
        )
        parser.add_argument(
            '--output',
            default='-',
            help='Output file path, or "-" to print XML to stdout (default: stdout).',
        )

    def handle(self, *args, **options):
        parsed = urlparse(options['base_url'])
        scheme = parsed.scheme or 'https'
        host = parsed.netloc or parsed.path or 'localhost'
        hostname = parsed.hostname or host.split(':')[0]

        rf = RequestFactory()
        request = rf.get(
            '/sitemap.xml',
            HTTP_HOST=host,
            **{'wsgi.url_scheme': scheme},
        )
        allowed = list(settings.ALLOWED_HOSTS)
        if '*' not in allowed and hostname not in allowed:
            allowed.append(hostname)
        with override_settings(ALLOWED_HOSTS=allowed):
            response = sitemap_view(request, sitemaps=sitemaps)
            if hasattr(response, 'render'):
                response.render()
        xml_content = response.content.decode('utf-8')

        output_path = options['output']
        if output_path == '-':
            self.stdout.write(xml_content)
        else:
            dest = Path(output_path)
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_text(xml_content, encoding='utf-8')
            self.stdout.write(self.style.SUCCESS(f'Sitemap written to {dest}'))
