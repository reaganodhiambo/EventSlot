from django.db import IntegrityError, connection, transaction
from django.utils import timezone

from events.models import Event, Slot
from .models import CancellationAudit, Registration


class ReservationError(Exception):
    pass


def _lock_slots_queryset(queryset, skip_locked=False):
    if skip_locked and connection.features.has_select_for_update_skip_locked:
        return queryset.select_for_update(skip_locked=True)
    if connection.features.has_select_for_update:
        return queryset.select_for_update()
    return queryset


@transaction.atomic
def reserve_slot(
    event,
    participant,
    slot_number=None,
    bypass_window=False,
    allow_any_mode=False,
    allow_shared_slot=False,
):
    """Atomically reserve a specific or next-available slot for an event.

    When allow_shared_slot=True (organizer-reserved), a specific slot number may
    be assigned to multiple confirmed participants (2, 3, or more).
    """
    event = Event.objects.get(pk=event.pk)

    if bypass_window:
        if event.status == Event.Status.COMPLETED:
            raise ReservationError('Cannot add registrations to a completed event.')
    else:
        if event.status != Event.Status.OPEN:
            raise ReservationError('Sorry, registration for this event is currently closed.')
        now = timezone.now()
        if now < event.registration_opening or now > event.registration_deadline:
            raise ReservationError('Sorry, registration is outside the event registration period.')

    if not allow_any_mode:
        if event.allocation_mode == Event.AllocationMode.MANUAL and slot_number is None:
            raise ReservationError('Please select a specific slot number for this event.')
        if event.allocation_mode == Event.AllocationMode.AUTOMATIC and slot_number is not None:
            raise ReservationError('This event only supports automatic slot assignment.')

    normalized_email = participant['email'].strip().lower()
    if not event.allow_multiple_per_email:
        already_registered = Registration.objects.filter(
            event=event,
            email__iexact=normalized_email,
            registration_status=Registration.Status.CONFIRMED,
        ).exists()
        if already_registered:
            raise ReservationError(
                'This email address already has a confirmed registration for this event.'
            )

    if slot_number is not None:
        slot = _lock_slots_queryset(
            Slot.objects.filter(event=event, number=slot_number)
        ).first()
        if not slot:
            raise ReservationError('This number is not available for this event.')
        if not allow_shared_slot:
            has_confirmed = Registration.objects.filter(
                slot=slot,
                registration_status=Registration.Status.CONFIRMED,
            ).exists()
            if slot.status == Slot.Status.TAKEN or has_confirmed:
                raise ReservationError(
                    'Sorry, this number has just been reserved. Please select another available number.'
                )
    else:
        slot = _lock_slots_queryset(
            Slot.objects.filter(event=event, status=Slot.Status.AVAILABLE).order_by('number'),
            skip_locked=True,
        ).first()
        if not slot:
            raise ReservationError(
                'Sorry, this event is fully booked. No registration slots are currently available.'
            )

    try:
        registration = Registration.objects.create(
            event=event,
            slot=slot,
            full_name=participant['full_name'].strip(),
            phone_number=participant['phone_number'].strip(),
            email=normalized_email,
        )
        if slot.status != Slot.Status.TAKEN:
            slot.status = Slot.Status.TAKEN
            slot.save(update_fields=['status'])
        return registration
    except IntegrityError as exc:
        raise ReservationError(
            'Sorry, this number has just been reserved. Please select another available number.'
        ) from exc


@transaction.atomic
def cancel_registration_service(registration_id, organizer, reason=''):
    """Atomically cancel a confirmed registration, release its slot if no other active bookings remain, and log audit."""
    qs = Registration.objects.select_related('event', 'slot').filter(
        id=registration_id,
        event__organizer=organizer,
        registration_status=Registration.Status.CONFIRMED,
    )
    if connection.features.has_select_for_update:
        qs = qs.select_for_update()
    registration = qs.first()
    if not registration:
        return None

    registration.registration_status = Registration.Status.CANCELLED
    registration.cancelled_at = timezone.now()
    registration.save(update_fields=['registration_status', 'cancelled_at'])

    slot = _lock_slots_queryset(Slot.objects.filter(id=registration.slot_id)).get()
    still_occupied = Registration.objects.filter(
        slot=slot,
        registration_status=Registration.Status.CONFIRMED,
    ).exists()
    new_status = Slot.Status.TAKEN if still_occupied else Slot.Status.AVAILABLE
    if slot.status != new_status:
        slot.status = new_status
        slot.save(update_fields=['status'])

    CancellationAudit.objects.create(
        registration=registration,
        cancelled_by=organizer,
        reason=(reason or '').strip()[:500],
    )
    return registration
