import csv
from django.contrib.auth.decorators import login_required
from django.core.cache import cache
from django.core.paginator import Paginator
from django.db import models, transaction
from django.http import HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST
from events.models import Event, Slot
from .emails import send_confirmation
from .forms import RegistrationForm
from .models import CancellationAudit, Registration
from .services import ReservationError, reserve_slot


def public_event(request, token):
    event = get_object_or_404(Event, public_token=token)
    return render(request, 'events/public_event.html', {
        'event': event,
        'slots': event.slots.all(),
        'available_slots': event.slots.filter(status='available').count(),
        'registered_count': event.registrations.filter(registration_status='confirmed').count(),
    })


def availability(request, token):
    event = get_object_or_404(Event, public_token=token)
    slots = list(event.slots.values('number', 'status'))
    return JsonResponse({
        'event_status': event.status,
        'available': sum(slot['status'] == 'available' for slot in slots),
        'slots': slots,
    })


@require_POST
def register(request, token):
    event = get_object_or_404(Event, public_token=token)
    rate_key = f'register:{request.META.get("REMOTE_ADDR")}:{event.id}'
    attempts = cache.get(rate_key, 0)
    if attempts >= 20:
        return JsonResponse({'success': False, 'message': 'Too many registration attempts. Please wait a minute.'}, status=429)
    cache.set(rate_key, attempts + 1, 60)
    form = RegistrationForm(request.POST)
    if not form.is_valid():
        return JsonResponse({'success': False, 'errors': form.errors.get_json_data()}, status=400)
    raw_number = request.POST.get('slot_number')
    try:
        registration = reserve_slot(
            event,
            {
                'full_name': form.cleaned_data['full_name'],
                'phone_number': form.cleaned_data['phone_number'],
                'email': form.cleaned_data['email'],
            },
            int(raw_number) if raw_number not in (None, '', '0') else None,
        )
    except (ReservationError, ValueError) as exc:
        return JsonResponse({'success': False, 'message': str(exc)}, status=409)
    try:
        send_confirmation(registration)
    except Exception:
        import logging
        logging.getLogger(__name__).exception('Confirmation email failed for %s', registration.registration_reference)
    return JsonResponse({
        'success': True,
        'number': registration.slot.number,
        'reference': registration.registration_reference,
        'redirect_url': f'/confirmation/{registration.registration_reference}/',
    })


def confirmation(request, reference):
    registration = get_object_or_404(Registration, registration_reference=reference)
    return render(request, 'registrations/confirmation.html', {'registration': registration})


@login_required
def participants(request):
    registrations = Registration.objects.filter(event__organizer=request.user).select_related('event', 'slot')
    search = request.GET.get('q', '').strip()
    event_id = request.GET.get('event')
    status = request.GET.get('status')
    if search:
        registrations = registrations.filter(
            models.Q(full_name__icontains=search)
            | models.Q(phone_number__icontains=search)
            | models.Q(email__icontains=search)
        )
    if event_id:
        registrations = registrations.filter(event_id=event_id)
    if status:
        registrations = registrations.filter(registration_status=status)
    page = Paginator(registrations.order_by('-registered_at'), 20).get_page(request.GET.get('page'))
    return render(request, 'admin/participants.html', {
        'page': page,
        'events': Event.objects.filter(organizer=request.user),
    })


@login_required
def export_csv(request):
    registrations = Registration.objects.filter(event__organizer=request.user).select_related('event', 'slot')
    if request.GET.get('event'):
        registrations = registrations.filter(event_id=request.GET['event'])
    if request.GET.get('status'):
        registrations = registrations.filter(registration_status=request.GET['status'])
    response = HttpResponse(content_type='text/csv')
    response['Content-Disposition'] = 'attachment; filename="eventslot-participants.csv"'
    writer = csv.writer(response)
    writer.writerow(['Name', 'Phone', 'Email', 'Event', 'Number', 'Reference', 'Status', 'Registered At'])
    for registration in registrations:
        writer.writerow([
            registration.full_name, registration.phone_number, registration.email,
            registration.event.title, registration.slot.number, registration.registration_reference,
            registration.registration_status, registration.registered_at.isoformat(),
        ])
    return response


@login_required
@require_POST
def cancel_registration(request, registration_id):
    registration = get_object_or_404(
        Registration,
        id=registration_id,
        event__organizer=request.user,
        registration_status=Registration.Status.CONFIRMED,
    )
    with transaction.atomic():
        registration.registration_status = Registration.Status.CANCELLED
        registration.cancelled_at = timezone.now()
        registration.save(update_fields=['registration_status', 'cancelled_at'])
        slot = Slot.objects.select_for_update().get(id=registration.slot_id)
        slot.status = Slot.Status.AVAILABLE
        slot.save(update_fields=['status'])
        CancellationAudit.objects.create(
            registration=registration,
            cancelled_by=request.user,
            reason=request.POST.get('reason', '').strip(),
        )
    return redirect(request.META.get('HTTP_REFERER') or reverse('event_detail', args=[registration.event_id]))
