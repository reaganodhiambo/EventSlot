from datetime import timedelta
import io
import json
import re

from django.contrib.auth.models import User
from django.core.cache import cache
from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone
from PIL import Image

from registrations.models import CancellationAudit, Registration
from .forms import EventForm
from .models import Event, MAX_EVENT_SLOTS, Slot


class EventSlotWorkflowTests(TestCase):
    def setUp(self):
        cache.clear()
        self.user = User.objects.create_user('organizer', 'organizer@example.com', 'StrongPass123!')
        self.other_user = User.objects.create_user('other', 'other@example.com', 'StrongPass123!')
        now = timezone.now()
        self.event = Event.objects.create(
            organizer=self.user,
            title='Community Event',
            event_date=now + timedelta(days=5),
            venue='Main Hall',
            total_slots=3,
            starting_number=1,
            ending_number=3,
            allocation_mode=Event.AllocationMode.BOTH,
            registration_opening=now - timedelta(hours=1),
            registration_deadline=now + timedelta(days=1),
            status=Event.Status.OPEN,
        )
        self.event.generate_slots()

    def test_public_directory_lists_published_events_and_searches_by_name_or_link(self):
        draft = Event.objects.create(
            organizer=self.user,
            title='Private Draft Listing Test',
            event_date=timezone.now() + timedelta(days=8),
            venue='Private Room',
            total_slots=1,
            starting_number=1,
            ending_number=1,
            registration_opening=timezone.now(),
            registration_deadline=timezone.now() + timedelta(days=2),
            status=Event.Status.DRAFT,
        )
        response = self.client.get(reverse('public_event_list'))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, self.event.title)
        self.assertNotContains(response, draft.title)

        by_name = self.client.get(reverse('public_event_list'), {'q': 'community event'})
        self.assertContains(by_name, self.event.title)
        self.assertNotContains(by_name, draft.title)

        by_public_link = self.client.get(reverse('public_event_list'), {'q': self.event.public_token})
        self.assertContains(by_public_link, self.event.title)

    @override_settings(DEBUG=False)
    def test_missing_event_returns_branded_404_with_directory_link(self):
        response = self.client.get(reverse('public_event', args=['unavailable-event-token']))

        self.assertEqual(response.status_code, 404)
        self.assertTemplateUsed(response, '404.html')
        self.assertContains(response, 'Browse public events', status_code=404)
        self.assertContains(response, reverse('public_event_list'), status_code=404)

    def test_public_page_and_manual_reservation(self):
        response = self.client.get(reverse('public_event', args=[self.event.public_token]))
        self.assertEqual(response.status_code, 200)
        html = response.content.decode()
        self.assertLess(html.index('About this event'), html.index('When and where'))
        self.assertLess(html.index('When and where'), html.index('Available numbers'))
        self.assertLess(html.index('Available numbers'), html.index('Reserve Your Spot</h2>'))
        response = self.client.post(reverse('register_slot', args=[self.event.public_token]), {
            'full_name': 'Test Person',
            'phone_number': '+123456789',
            'email': 'person@example.com',
            'slot_number': '2',
        })
        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.event.slots.get(number=2).status, Slot.Status.TAKEN)

    def test_duplicate_reservation_is_prevented(self):
        payload = {'full_name': 'First Person', 'phone_number': '123', 'email': 'first@example.com', 'slot_number': '1'}
        self.assertEqual(self.client.post(reverse('register_slot', args=[self.event.public_token]), payload).status_code, 200)
        payload.update(full_name='Second Person', email='second@example.com')
        response = self.client.post(reverse('register_slot', args=[self.event.public_token]), payload)
        self.assertEqual(response.status_code, 409)

    def test_auto_reservation_and_cancellation_releases_slot(self):
        response = self.client.post(reverse('register_slot', args=[self.event.public_token]), {
            'full_name': 'Automatic Person',
            'phone_number': '123',
            'email': 'auto@example.com',
            'slot_number': '',
        })
        self.assertEqual(response.status_code, 200)
        registration = Registration.objects.get(email='auto@example.com')
        self.assertEqual(registration.slot.status, Slot.Status.TAKEN)
        self.client.force_login(self.user)
        response = self.client.post(
            reverse('cancel_registration', args=[registration.id]),
            {'reason': 'Schedule change'},
        )
        self.assertEqual(response.status_code, 302)
        registration.refresh_from_db()
        registration.slot.refresh_from_db()
        self.assertEqual(registration.registration_status, Registration.Status.CANCELLED)
        self.assertEqual(registration.slot.status, Slot.Status.AVAILABLE)
        self.assertTrue(CancellationAudit.objects.filter(registration=registration, reason='Schedule change').exists())

    def test_event_validation_and_slot_sync_on_edit(self):
        now = timezone.now()
        invalid_event = Event(
            organizer=self.user,
            title='Too Big',
            event_date=now + timedelta(days=5),
            venue='Hall',
            total_slots=MAX_EVENT_SLOTS + 1,
            starting_number=1,
            ending_number=MAX_EVENT_SLOTS + 1,
            registration_opening=now,
            registration_deadline=now + timedelta(days=1),
        )
        with self.assertRaises(ValidationError):
            invalid_event.clean()

        self.client.force_login(self.user)
        resp = self.client.get(reverse('event_edit', args=[self.event.id]))
        self.assertEqual(resp.status_code, 200)
        # Verify datetime-local format renders cleanly for editing
        form = EventForm(instance=self.event)
        self.assertIn('T', form.fields['event_date'].widget.format_value(self.event.event_date))

        # Shifting range when no registrations exist removes stale slots and adds new ones
        edit_resp = self.client.post(reverse('event_edit', args=[self.event.id]), {
            'title': 'Community Event Updated',
            'description': 'Updated',
            'event_date': (now + timedelta(days=5)).strftime('%Y-%m-%dT%H:%M'),
            'venue': 'Main Hall',
            'total_slots': 3,
            'starting_number': 10,
            'ending_number': 12,
            'allocation_mode': Event.AllocationMode.BOTH,
            'registration_opening': (now - timedelta(hours=1)).strftime('%Y-%m-%dT%H:%M'),
            'registration_deadline': (now + timedelta(days=1)).strftime('%Y-%m-%dT%H:%M'),
            'status': Event.Status.OPEN,
        })
        self.assertRedirects(edit_resp, reverse('event_detail', args=[self.event.id]))
        self.assertEqual(list(self.event.slots.values_list('number', flat=True)), [10, 11, 12])

    def test_event_with_same_title_date_and_venue_is_rejected(self):
        self.event.event_date = self.event.event_date.replace(microsecond=0)
        self.event.save(update_fields=['event_date'])
        self.client.force_login(self.user)
        response = self.client.post(reverse('event_create'), {
            'title': self.event.title,
            'description': '',
            'event_date': self.event.event_date.strftime('%Y-%m-%dT%H:%M:%S'),
            'venue': self.event.venue,
            'total_slots': 1,
            'starting_number': 1,
            'ending_number': 1,
            'allocation_mode': Event.AllocationMode.BOTH,
            'registration_opening': (timezone.now() - timedelta(hours=1)).strftime('%Y-%m-%dT%H:%M'),
            'registration_deadline': (timezone.now() + timedelta(days=1)).strftime('%Y-%m-%dT%H:%M'),
            'status': Event.Status.DRAFT,
        })
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'already exists.')
        self.assertEqual(Event.objects.filter(
            title=self.event.title,
            event_date=self.event.event_date,
            venue=self.event.venue,
        ).count(), 1)

    def test_event_poster_upload_is_available_on_public_page(self):
        image_buffer = io.BytesIO()
        Image.new('RGB', (1, 1), color='blue').save(image_buffer, format='PNG')
        image_buffer.seek(0)
        poster = SimpleUploadedFile('poster.png', image_buffer.read(), content_type='image/png')

        self.client.force_login(self.user)
        now = timezone.now()
        response = self.client.post(reverse('event_create'), {
            'title': 'Poster Event',
            'description': 'An event with a poster.',
            'poster': poster,
            'event_date': (now + timedelta(days=5)).strftime('%Y-%m-%dT%H:%M'),
            'venue': 'Poster Hall',
            'total_slots': 1,
            'starting_number': 1,
            'ending_number': 1,
            'allocation_mode': Event.AllocationMode.BOTH,
            'registration_opening': (now - timedelta(hours=1)).strftime('%Y-%m-%dT%H:%M'),
            'registration_deadline': (now + timedelta(days=1)).strftime('%Y-%m-%dT%H:%M'),
            'status': Event.Status.OPEN,
        })

        event = Event.objects.get(title='Poster Event')
        self.addCleanup(event.poster.delete, save=False)
        self.assertRedirects(response, reverse('event_detail', args=[event.id]))

        public_response = self.client.get(reverse('public_event', args=[event.public_token]))
        poster_url = reverse('event_poster', args=[event.public_token])
        self.assertContains(public_response, poster_url)
        image_response = self.client.get(poster_url)
        self.addCleanup(image_response.close)
        self.assertEqual(image_response.status_code, 200)
        self.assertEqual(image_response['Content-Type'], 'image/png')
        self.assertTrue(b''.join(image_response.streaming_content))

    def test_event_permissions_status_delete_walkin_and_qr(self):
        self.client.force_login(self.other_user)
        self.assertEqual(self.client.get(reverse('event_detail', args=[self.event.id])).status_code, 404)

        self.client.force_login(self.user)
        # Dashboard & list
        dashboard_response = self.client.get(reverse('dashboard'))
        self.assertEqual(dashboard_response.status_code, 200)
        self.assertRegex(dashboard_response.content.decode(), r'<footer[^>]*lg:ml-64')
        self.assertEqual(self.client.get(reverse('event_list')).status_code, 200)

        # QR SVG endpoint
        qr_resp = self.client.get(reverse('event_qr', args=[self.event.id]))
        self.assertEqual(qr_resp.status_code, 200)
        self.assertIn(b'<svg', qr_resp.content)

        # Walk-in registration
        walkin_resp = self.client.post(reverse('event_register_participant', args=[self.event.id]), {
            'full_name': 'Walk In Guest',
            'phone_number': '555-0100',
            'email': 'walkin@example.com',
            'slot_number': '3',
        })
        self.assertRedirects(walkin_resp, reverse('event_detail', args=[self.event.id]))
        self.assertEqual(self.event.slots.get(number=3).status, Slot.Status.TAKEN)

        # Cannot delete event once registrations exist
        del_resp = self.client.post(reverse('event_delete', args=[self.event.id]))
        self.assertRedirects(del_resp, reverse('event_detail', args=[self.event.id]))
        self.assertTrue(Event.objects.filter(id=self.event.id).exists())

        # Quick status update
        status_resp = self.client.post(reverse('event_status_update', args=[self.event.id]), {'status': Event.Status.CLOSED})
        self.assertRedirects(status_resp, reverse('event_detail', args=[self.event.id]))
        self.event.refresh_from_db()
        self.assertEqual(self.event.status, Event.Status.CLOSED)

        # Empty event can be deleted
        now = timezone.now()
        empty_event = Event.objects.create(
            organizer=self.user,
            title='Empty Draft',
            event_date=now + timedelta(days=3),
            venue='Room B',
            total_slots=2,
            starting_number=1,
            ending_number=2,
            registration_opening=now,
            registration_deadline=now + timedelta(days=1),
            status=Event.Status.DRAFT,
        )
        del_empty = self.client.post(reverse('event_delete', args=[empty_event.id]))
        self.assertRedirects(del_empty, reverse('event_list'))
        self.assertFalse(Event.objects.filter(id=empty_event.id).exists())

    def test_sitemap_robots_and_seo_metadata(self):
        now = timezone.now()
        draft_event = Event.objects.create(
            organizer=self.user,
            title='Hidden Draft Event',
            event_date=now + timedelta(days=10),
            venue='Secret Room',
            total_slots=2,
            starting_number=1,
            ending_number=2,
            registration_opening=now,
            registration_deadline=now + timedelta(days=2),
            status=Event.Status.DRAFT,
        )
        closed_event = Event.objects.create(
            organizer=self.user,
            title='Past Closed Event',
            event_date=now - timedelta(days=2),
            venue='Old Hall',
            total_slots=2,
            starting_number=1,
            ending_number=2,
            registration_opening=now - timedelta(days=10),
            registration_deadline=now - timedelta(days=3),
            status=Event.Status.CLOSED,
        )

        # Sitemap XML includes open & closed events + lookup, excludes draft
        sitemap_resp = self.client.get(reverse('django.contrib.sitemaps.views.sitemap'))
        self.assertEqual(sitemap_resp.status_code, 200)
        self.assertIn('xml', sitemap_resp['Content-Type'])
        xml_body = sitemap_resp.content.decode('utf-8')
        self.assertIn(self.event.public_token, xml_body)
        self.assertIn(closed_event.public_token, xml_body)
        self.assertNotIn(draft_event.public_token, xml_body)
        self.assertIn('/lookup/', xml_body)
        self.assertIn('<priority>0.9</priority>', xml_body)
        self.assertIn('<changefreq>hourly</changefreq>', xml_body)

        # robots.txt points to sitemap and blocks private paths
        robots_resp = self.client.get(reverse('robots_txt'))
        self.assertEqual(robots_resp.status_code, 200)
        self.assertIn('text/plain', robots_resp['Content-Type'])
        robots_body = robots_resp.content.decode('utf-8')
        self.assertIn('Sitemap:', robots_body)
        self.assertIn('/sitemap.xml', robots_body)
        self.assertIn('Disallow: /confirmation/', robots_body)
        self.assertIn('Disallow: /admin/', robots_body)

        # Public event page contains canonical, OG, indexable robots, and valid JSON-LD
        pub_resp = self.client.get(reverse('public_event', args=[self.event.public_token]))
        self.assertEqual(pub_resp.status_code, 200)
        html = pub_resp.content.decode('utf-8')
        self.assertIn('<meta name="robots" content="index, follow">', html)
        self.assertIn('<link rel="canonical"', html)
        self.assertIn('property="og:title"', html)
        ld_match = re.search(r'<script type="application/ld\+json">(.*?)</script>', html, re.DOTALL)
        self.assertIsNotNone(ld_match)
        ld_data = json.loads(ld_match.group(1))
        self.assertEqual(ld_data['@type'], 'Event')
        self.assertEqual(ld_data['name'], 'Community Event')
        self.assertEqual(ld_data['offers']['availability'], 'https://schema.org/InStock')

        # Draft preview is noindex and has no JSON-LD
        self.client.force_login(self.user)
        draft_resp = self.client.get(reverse('public_event', args=[draft_event.public_token]))
        self.assertEqual(draft_resp.status_code, 200)
        self.assertContains(draft_resp, '<meta name="robots" content="noindex, nofollow">')
        self.assertNotContains(draft_resp, 'application/ld+json')

        # Confirmation pass sends X-Robots-Tag: noindex, nofollow
        reg_resp = self.client.post(reverse('register_slot', args=[self.event.public_token]), {
            'full_name': 'SEO Tester',
            'phone_number': '123',
            'email': 'seo@example.com',
            'slot_number': '1',
        })
        ref = reg_resp.json()['reference']
        conf_resp = self.client.get(reverse('registration_confirmation', args=[ref]))
        self.assertEqual(conf_resp['X-Robots-Tag'], 'noindex, nofollow')

        # Management command generates static sitemap XML cleanly
        out = io.StringIO()
        call_command('generate_sitemap', base_url='https://events.example.com', output='-', stdout=out)
        generated_xml = out.getvalue()
        self.assertIn('https://events.example.com/events/', generated_xml)
        self.assertNotIn(draft_event.public_token, generated_xml)
