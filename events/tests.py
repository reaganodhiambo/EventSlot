from datetime import timedelta
from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone
from registrations.models import Registration
from .models import Event, Slot


class EventSlotWorkflowTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user('organizer', 'organizer@example.com', 'password')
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
        response = self.client.post(reverse('cancel_registration', args=[registration.id]))
        self.assertEqual(response.status_code, 302)
        registration.refresh_from_db()
        registration.slot.refresh_from_db()
        self.assertEqual(registration.registration_status, Registration.Status.CANCELLED)
        self.assertEqual(registration.slot.status, Slot.Status.AVAILABLE)
