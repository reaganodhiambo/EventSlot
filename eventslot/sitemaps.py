"""SEO sitemaps for EventSlot public pages and published events."""

from django.contrib.sitemaps import Sitemap
from django.urls import reverse

from events.models import Event


class StaticViewSitemap(Sitemap):
    """Public utility pages that should be discoverable by search engines."""

    priority = 0.5
    changefreq = 'monthly'

    def items(self):
        return ['public_event_list', 'lookup_registration']

    def location(self, item):
        return reverse(item)


class EventSitemap(Sitemap):
    """Published (non-draft) event registration pages."""

    limit = 5000

    def items(self):
        return Event.objects.exclude(status=Event.Status.DRAFT).order_by('-updated_at')

    def lastmod(self, obj):
        return obj.updated_at

    def changefreq(self, obj):
        return 'hourly' if obj.is_registration_open else 'weekly'

    def priority(self, obj):
        return 0.9 if obj.is_registration_open else 0.5


sitemaps = {
    'events': EventSitemap,
    'pages': StaticViewSitemap,
}
