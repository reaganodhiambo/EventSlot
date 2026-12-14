from datetime import timedelta

from django.contrib.auth.models import User
from django.core.cache import cache
from django.core.exceptions import ValidationError
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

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

    def test_public_page_and_manual_reservation(self):
        response = self.client.get(reverse('public_event', args=[self.event.public_token]))
        self.assertEqual(response.status_code, 200)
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

    def test_event_permissions_status_delete_walkin_and_qr(self):
        self.client.force_login(self.other_user)
        self.assertEqual(self.client.get(reverse('event_detail', args=[self.event.id])).status_code, 404)

        self.client.force_login(self.user)
        # Dashboard & list
        self.assertEqual(self.client.get(reverse('dashboard')).status_code, 200)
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
