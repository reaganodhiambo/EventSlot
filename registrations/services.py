from django.db import IntegrityError, transaction
from django.utils import timezone
from events.models import Slot
from .models import Registration


class ReservationError(Exception):
    pass


@transaction.atomic
def reserve_slot(event, participant, slot_number=None):
    if event.status != event.Status.OPEN:
        raise ReservationError('Sorry, registration for this event is currently closed.')
    now = timezone.now()
    if now < event.registration_opening or now > event.registration_deadline:
        raise ReservationError('Sorry, registration is outside the event registration period.')

    if slot_number is not None:
        slot = Slot.objects.select_for_update().filter(event=event, number=slot_number).first()
        if not slot:
            raise ReservationError('This number is not available.')
        if slot.status == Slot.Status.TAKEN:
            raise ReservationError('Sorry, this number has just been reserved. Please select another available number.')
    else:
        slot = Slot.objects.select_for_update().filter(event=event, status=Slot.Status.AVAILABLE).order_by('number').first()
        if not slot:
            raise ReservationError('Sorry, this event is fully booked. No registration slots are currently available.')

    try:
        registration = Registration.objects.create(
            event=event,
            slot=slot,
            full_name=participant['full_name'].strip(),
            phone_number=participant['phone_number'].strip(),
            email=participant['email'].strip(),
        )
        slot.status = Slot.Status.TAKEN
        slot.save(update_fields=['status'])
        return registration
    except IntegrityError as exc:
        raise ReservationError('Sorry, this number has just been reserved. Please select another available number.') from exc
