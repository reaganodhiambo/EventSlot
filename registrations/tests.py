from datetime import timedelta

from django.contrib.auth.models import User
from django.core import mail
from django.core.cache import cache
from django.test import RequestFactory, TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from events.models import Event
from eventslot.security import get_client_ip, sanitize_csv_cell
from .models import Registration


class RegistrationProductionTests(TestCase):
    def setUp(self):
        cache.clear()
        self.user = User.objects.create_user('organizer', 'org@example.com', 'StrongPass123!')
        now = timezone.now()
        self.event = Event.objects.create(
            organizer=self.user,
            title='Tech Summit',
            description='Annual gathering',
            event_date=now + timedelta(days=7),
            venue='Convention Center',
            total_slots=5,
            starting_number=1,
            ending_number=5,
            allocation_mode=Event.AllocationMode.BOTH,
            allow_multiple_per_email=False,
            registration_opening=now - timedelta(hours=1),
            registration_deadline=now + timedelta(days=2),
            status=Event.Status.OPEN,
        )
        self.event.sync_slots()

    def test_contact_page_is_reachable_from_public_navigation(self):
        response = self.client.get(reverse('contact_page'))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Contact EventSlot')
        self.assertContains(response, 'href="https://syntaxhublabs.com"')
        self.assertContains(response, reverse('public_event_list'))
        self.assertNotContains(response, f'href="{reverse("contact_page")}"')

    def test_allocation_mode_enforcement(self):
        self.event.allocation_mode = Event.AllocationMode.MANUAL
        self.event.save()
        missing_slot = self.client.post(reverse('register_slot', args=[self.event.public_token]), {
            'full_name': 'Manual User',
            'phone_number': '111',
            'email': 'manual@example.com',
            'slot_number': '',
        })
        self.assertEqual(missing_slot.status_code, 409)

        self.event.allocation_mode = Event.AllocationMode.AUTOMATIC
        self.event.save()
        explicit_slot = self.client.post(reverse('register_slot', args=[self.event.public_token]), {
            'full_name': 'Auto User',
            'phone_number': '222',
            'email': 'auto@example.com',
            'slot_number': '2',
        })
        self.assertEqual(explicit_slot.status_code, 409)

    def test_duplicate_email_prevention_and_rebooking_after_cancel(self):
        resp1 = self.client.post(reverse('register_slot', args=[self.event.public_token]), {
            'full_name': 'Alice',
            'phone_number': '123',
            'email': 'Alice@Example.com',
            'slot_number': '1',
        })
        self.assertEqual(resp1.status_code, 200)

        # Case-insensitive duplicate email is rejected
        resp2 = self.client.post(reverse('register_slot', args=[self.event.public_token]), {
            'full_name': 'Alice Again',
            'phone_number': '123',
            'email': 'alice@example.com',
            'slot_number': '2',
        })
        self.assertEqual(resp2.status_code, 409)

        # Cancel first registration and verify re-registration succeeds
        reg = Registration.objects.get(email='alice@example.com')
        self.client.force_login(self.user)
        self.client.post(
            reverse('cancel_registration', args=[reg.id]),
            {'reason': 'Rebooking', 'notify_participant': 'on'},
        )
        self.assertEqual(len(mail.outbox), 2)  # confirmation + cancellation

        resp3 = self.client.post(reverse('register_slot', args=[self.event.public_token]), {
            'full_name': 'Alice Rebooked',
            'phone_number': '123',
            'email': 'alice@example.com',
            'slot_number': '2',
        })
        self.assertEqual(resp3.status_code, 200)

    def test_draft_event_visibility_and_window_closure(self):
        self.event.status = Event.Status.DRAFT
        self.event.save()
        self.assertEqual(self.client.get(reverse('public_event', args=[self.event.public_token])).status_code, 404)
        self.assertEqual(self.client.get(reverse('slot_availability', args=[self.event.public_token])).status_code, 404)

        self.client.force_login(self.user)
        owner_preview = self.client.get(reverse('public_event', args=[self.event.public_token]))
        self.assertEqual(owner_preview.status_code, 200)
        self.assertContains(owner_preview, 'Draft Preview')

    def test_confirmation_ics_and_lookup(self):
        resp = self.client.post(reverse('register_slot', args=[self.event.public_token]), {
            'full_name': 'Bob Builder',
            'phone_number': '555',
            'email': 'bob@example.com',
            'slot_number': '4',
        })
        self.assertEqual(resp.status_code, 200)
        ref = resp.json()['reference']

        conf_resp = self.client.get(reverse('registration_confirmation', args=[ref]))
        self.assertEqual(conf_resp.status_code, 200)
        self.assertContains(conf_resp, '<svg')
        self.assertContains(conf_resp, '#4')

        ics_resp = self.client.get(reverse('event_ics', args=[self.event.public_token]))
        self.assertEqual(ics_resp.status_code, 200)
        self.assertIn('text/calendar', ics_resp['Content-Type'])
        self.assertIn(b'BEGIN:VCALENDAR', ics_resp.content)

        # Wrong email does not leak registration
        bad_lookup = self.client.post(reverse('lookup_registration'), {
            'registration_reference': ref,
            'email': 'wrong@example.com',
        })
        self.assertEqual(bad_lookup.status_code, 200)
        self.assertContains(bad_lookup, 'No registration matched')

        good_lookup = self.client.post(reverse('lookup_registration'), {
            'registration_reference': ref,
            'email': 'BOB@example.com',
        })
        self.assertRedirects(good_lookup, reverse('registration_confirmation', args=[ref]))

    def test_csv_export_neutralizes_formula_injection(self):
        import csv
        import io
        self.client.post(reverse('register_slot', args=[self.event.public_token]), {
            'full_name': '=CMD("calc")',
            'phone_number': '+123456',
            'email': 'formula@example.com',
            'slot_number': '1',
        })
        self.client.force_login(self.user)
        csv_resp = self.client.get(reverse('participants_export'))
        self.assertEqual(csv_resp.status_code, 200)
        rows = list(csv.reader(io.StringIO(csv_resp.content.decode('utf-8'))))
        self.assertEqual(rows[1][0], '\'=CMD("calc")')
        self.assertEqual(rows[1][1], "'+123456")
        self.assertEqual(sanitize_csv_cell('=SUM(A1:A2)'), "'=SUM(A1:A2)")

    @override_settings(TRUSTED_PROXY_COUNT=1)
    def test_client_ip_respects_trusted_proxy_count(self):
        rf = RequestFactory()
        req = rf.get('/', HTTP_X_FORWARDED_FOR='198.51.100.1, 203.0.113.50', REMOTE_ADDR='10.0.0.1')
        self.assertEqual(get_client_ip(req), '203.0.113.50')

    def test_registration_rate_limit(self):
        url = reverse('register_slot', args=[self.event.public_token])
        for i in range(20):
            self.client.post(url, {'full_name': f'U{i}', 'phone_number': '1', 'email': 'bad-email'})
        blocked = self.client.post(url, {'full_name': 'Blocked', 'phone_number': '1', 'email': 'bad@example.com'})
        self.assertEqual(blocked.status_code, 429)
