import csv
import io
import json
import logging
from datetime import timedelta, timezone as dt_timezone

import segno
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.db import models
from django.http import FileResponse, Http404, HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET, require_POST

from events.models import Event, Slot
from eventslot.security import get_client_ip, get_safe_redirect_url, is_rate_limited, sanitize_csv_cell
from .emails import send_cancellation, send_confirmation
from .forms import LookupRegistrationForm, RegistrationForm
from .models import Registration
from .services import ReservationError, cancel_registration_service, reserve_slot

logger = logging.getLogger(__name__)


def contact_page(request):
    return render(request, 'contact.html')


def _escape_ics_text(value):
    text = str(value or '')
    return (
        text.replace('\\', '\\\\')
        .replace(';', '\\;')
        .replace(',', '\\,')
        .replace('\r\n', '\\n')
        .replace('\n', '\\n')
    )


@require_GET
def public_event(request, token):
    event = get_object_or_404(Event, public_token=token)
    is_owner = request.user.is_authenticated and request.user == event.organizer
    if event.status == Event.Status.DRAFT and not is_owner:
        raise Http404('Event not found')

    slots = list(event.slots.order_by('number'))
    available_slots = sum(1 for s in slots if s.status == Slot.Status.AVAILABLE)
    registered_count = event.registrations.filter(
        registration_status=Registration.Status.CONFIRMED
    ).count()

    canonical_url = request.build_absolute_uri(event.get_absolute_url())
    seo_description = (
        event.description.strip()
        if event.description and event.description.strip()
        else f'Reserve your slot for {event.title} at {event.venue} on {timezone.localtime(event.event_date).strftime("%b %d, %Y")}.'
    )[:160]
    structured_data = {
        '@context': 'https://schema.org',
        '@type': 'Event',
        'name': event.title,
        'description': seo_description,
        'startDate': event.event_date.isoformat(),
        'eventStatus': 'https://schema.org/EventScheduled',
        'eventAttendanceMode': 'https://schema.org/OfflineEventAttendanceMode',
        'location': {
            '@type': 'Place',
            'name': event.venue,
        },
        'organizer': {
            '@type': 'Organization',
            'name': event.organizer.get_full_name() or event.organizer.username,
        },
        'offers': {
            '@type': 'Offer',
            'url': canonical_url,
            'availability': (
                'https://schema.org/InStock'
                if event.is_registration_open and available_slots > 0
                else 'https://schema.org/SoldOut'
            ),
            'price': '0',
            'priceCurrency': 'USD',
        },
    }
    structured_data_json = (
        json.dumps(structured_data, ensure_ascii=False)
        .replace('<', '\\u003c')
        .replace('>', '\\u003e')
        .replace('&', '\\u0026')
    )

    return render(request, 'events/public_event.html', {
        'event': event,
        'slots': slots,
        'available_slots': available_slots,
        'registered_count': registered_count,
        'registration_state': event.registration_state,
        'is_registration_open': event.is_registration_open,
        'is_owner_preview': is_owner and event.status == Event.Status.DRAFT,
        'canonical_url': canonical_url,
        'seo_description': seo_description,
        'structured_data_json': structured_data_json,
    })


@require_GET
def event_poster(request, token):
    event = get_object_or_404(Event, public_token=token)
    is_owner = request.user.is_authenticated and request.user == event.organizer
    if event.status == Event.Status.DRAFT and not is_owner:
        raise Http404('Event not found')
    if not event.poster:
        raise Http404('Event poster not found')
    return FileResponse(event.poster.open('rb'))


@require_GET
@never_cache
def availability(request, token):
    event = get_object_or_404(Event, public_token=token)
    is_owner = request.user.is_authenticated and request.user == event.organizer
    if event.status == Event.Status.DRAFT and not is_owner:
        raise Http404('Event not found')

    slots = list(event.slots.order_by('number').values('number', 'status'))
    available = sum(1 for slot in slots if slot['status'] == Slot.Status.AVAILABLE)
    return JsonResponse({
        'event_status': event.status,
        'registration_state': event.registration_state,
        'is_open': event.is_registration_open,
        'available': available,
        'registered': len(slots) - available,
        'total': event.total_slots,
        'slots': slots,
    })


@require_POST
def register(request, token):
    event = get_object_or_404(Event, public_token=token)
    client_ip = get_client_ip(request)
    rate_key = f'register:{client_ip}:{event.id}'
    if is_rate_limited(rate_key, limit=20, window_seconds=60):
        return JsonResponse(
            {'success': False, 'message': 'Too many registration attempts. Please wait a minute.'},
            status=429,
        )

    form = RegistrationForm(request.POST)
    if not form.is_valid():
        return JsonResponse({'success': False, 'errors': form.errors.get_json_data()}, status=400)

    slot_number = form.cleaned_data.get('slot_number')
    try:
        registration = reserve_slot(
            event,
            {
                'full_name': form.cleaned_data['full_name'],
                'phone_number': form.cleaned_data['phone_number'],
                'email': form.cleaned_data['email'],
            },
            slot_number=slot_number,
        )
    except ReservationError as exc:
        return JsonResponse({'success': False, 'message': str(exc)}, status=409)

    try:
        send_confirmation(registration)
    except Exception:
        logger.exception('Confirmation email failed for %s', registration.registration_reference)

    return JsonResponse({
        'success': True,
        'number': registration.slot.number,
        'reference': registration.registration_reference,
        'redirect_url': reverse('registration_confirmation', args=[registration.registration_reference]),
    })


@require_GET
def confirmation(request, reference):
    registration = get_object_or_404(
        Registration.objects.select_related('event', 'slot'),
        registration_reference=reference,
    )
    confirmation_url = request.build_absolute_uri(
        reverse('registration_confirmation', args=[registration.registration_reference])
    )
    qr = segno.make(confirmation_url, error='m')
    qr_buffer = io.BytesIO()
    qr.save(qr_buffer, kind='svg', xmldecl=False, scale=4, border=1, dark='#1e1b4b', light='#ffffff')
    qr_svg = qr_buffer.getvalue().decode('utf-8')

    response = render(request, 'registrations/confirmation.html', {
        'registration': registration,
        'qr_svg': qr_svg,
    })
    response['X-Robots-Tag'] = 'noindex, nofollow'
    return response


@require_GET
def event_ics(request, token):
    """Download an iCalendar (.ics) file for the event."""
    event = get_object_or_404(Event, public_token=token)
    if event.status == Event.Status.DRAFT and not (request.user.is_authenticated and request.user == event.organizer):
        raise Http404('Event not found')

    start_utc = event.event_date.astimezone(dt_timezone.utc)
    end_utc = (event.event_date + timedelta(hours=2)).astimezone(dt_timezone.utc)
    now_utc = timezone.now().astimezone(dt_timezone.utc)
    public_url = request.build_absolute_uri(reverse('public_event', args=[event.public_token]))

    lines = [
        'BEGIN:VCALENDAR',
        'VERSION:2.0',
        'PRODID:-//EventSlot//Event Calendar//EN',
        'CALSCALE:GREGORIAN',
        'METHOD:PUBLISH',
        'BEGIN:VEVENT',
        f'UID:eventslot-{event.public_token}@eventslot',
        f'DTSTAMP:{now_utc.strftime("%Y%m%dT%H%M%SZ")}',
        f'DTSTART:{start_utc.strftime("%Y%m%dT%H%M%SZ")}',
        f'DTEND:{end_utc.strftime("%Y%m%dT%H%M%SZ")}',
        f'SUMMARY:{_escape_ics_text(event.title)}',
        f'LOCATION:{_escape_ics_text(event.venue)}',
        f'DESCRIPTION:{_escape_ics_text(event.description or "EventSlot registration event")}\\n{public_url}',
        f'URL:{public_url}',
        'END:VEVENT',
        'END:VCALENDAR',
    ]
    response = HttpResponse('\r\n'.join(lines) + '\r\n', content_type='text/calendar; charset=utf-8')
    response['Content-Disposition'] = f'attachment; filename="eventslot-{event.id}.ics"'
    return response


def lookup_registration(request):
    """Allow participants to look up their confirmation pass using reference + email."""
    form = LookupRegistrationForm(request.POST or None)
    if request.method == 'POST':
        rate_key = f'lookup:{get_client_ip(request)}'
        if is_rate_limited(rate_key, limit=20, window_seconds=60):
            form.add_error(None, 'Too many lookup attempts. Please wait a minute and try again.')
            return render(request, 'registrations/lookup.html', {'form': form}, status=429)

        if form.is_valid():
            registration = Registration.objects.filter(
                registration_reference=form.cleaned_data['registration_reference'],
                email__iexact=form.cleaned_data['email'],
            ).first()
            if registration:
                return redirect('registration_confirmation', reference=registration.registration_reference)
            form.add_error(None, 'No registration matched that reference and email address.')

    return render(request, 'registrations/lookup.html', {
        'form': form,
        'canonical_url': request.build_absolute_uri(reverse('lookup_registration')),
    })


@login_required
def participants(request):
    registrations = Registration.objects.filter(event__organizer=request.user).select_related('event', 'slot')
    search = request.GET.get('q', '').strip()
    event_id = request.GET.get('event', '').strip()
    status = request.GET.get('status', '').strip()

    if search:
        registrations = registrations.filter(
            models.Q(full_name__icontains=search)
            | models.Q(phone_number__icontains=search)
            | models.Q(email__icontains=search)
            | models.Q(registration_reference__icontains=search)
        )
    if event_id:
        registrations = registrations.filter(event_id=event_id)
    if status in dict(Registration.Status.choices):
        registrations = registrations.filter(registration_status=status)

    paginator = Paginator(registrations.order_by('-registered_at'), 20)
    page = paginator.get_page(request.GET.get('page'))
    query_params = request.GET.copy()
    query_params.pop('page', None)

    return render(request, 'admin/participants.html', {
        'page': page,
        'events': Event.objects.filter(organizer=request.user),
        'query_string': query_params.urlencode(),
    })


@login_required
def export_csv(request):
    registrations = Registration.objects.filter(event__organizer=request.user).select_related('event', 'slot')
    search = request.GET.get('q', '').strip()
    event_id = request.GET.get('event', '').strip()
    status = request.GET.get('status', '').strip()

    if search:
        registrations = registrations.filter(
            models.Q(full_name__icontains=search)
            | models.Q(phone_number__icontains=search)
            | models.Q(email__icontains=search)
            | models.Q(registration_reference__icontains=search)
        )
    if event_id:
        registrations = registrations.filter(event_id=event_id)
    if status in dict(Registration.Status.choices):
        registrations = registrations.filter(registration_status=status)

    response = HttpResponse(content_type='text/csv; charset=utf-8')
    response['Content-Disposition'] = 'attachment; filename="eventslot-participants.csv"'
    writer = csv.writer(response)
    writer.writerow([
        'Name', 'Phone', 'Email', 'Event', 'Number',
        'Reference', 'Status', 'Registered At', 'Cancelled At',
    ])
    for registration in registrations.order_by('-registered_at'):
        writer.writerow([
            sanitize_csv_cell(registration.full_name),
            sanitize_csv_cell(registration.phone_number),
            sanitize_csv_cell(registration.email),
            sanitize_csv_cell(registration.event.title),
            registration.slot.number,
            sanitize_csv_cell(registration.registration_reference),
            registration.registration_status,
            registration.registered_at.isoformat(),
            registration.cancelled_at.isoformat() if registration.cancelled_at else '',
        ])
    return response


@login_required
@require_POST
def cancel_registration(request, registration_id):
    reason = request.POST.get('reason', '').strip()
    registration = cancel_registration_service(registration_id, request.user, reason=reason)
    if not registration:
        raise Http404('Confirmed registration not found')

    if request.POST.get('notify_participant') == 'on':
        try:
            send_cancellation(registration, reason=reason)
        except Exception:
            logger.exception('Cancellation email failed for %s', registration.registration_reference)

    messages.success(
        request,
        f'Cancelled registration for {registration.full_name} and released slot #{registration.slot.number}.',
    )
    fallback = reverse('event_detail', args=[registration.event_id])
    target = get_safe_redirect_url(request, request.POST.get('next') or request.META.get('HTTP_REFERER'), fallback)
    return redirect(target)
