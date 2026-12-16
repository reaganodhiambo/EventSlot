from collections import defaultdict
import io
import logging

import segno
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import ValidationError
from django.core.paginator import Paginator
from django.db import IntegrityError, transaction
from django.db.models import Count, F, Q, Sum
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_GET, require_POST

from registrations.emails import send_confirmation
from registrations.forms import RegistrationForm
from registrations.models import Registration
from registrations.services import ReservationError, reserve_slot
from .forms import EventForm
from .models import Event, Slot

logger = logging.getLogger(__name__)


@require_GET
def public_event_list(request):
    events = Event.objects.exclude(status=Event.Status.DRAFT).order_by('event_date')
    search = request.GET.get('q', '').strip()
    if search:
        events = events.filter(
            Q(title__icontains=search)
            | Q(venue__icontains=search)
            | Q(public_token__iexact=search)
        )

    paginator = Paginator(events, 12)
    page = paginator.get_page(request.GET.get('page'))
    query_params = request.GET.copy()
    query_params.pop('page', None)

    return render(request, 'events/public_event_list.html', {
        'page': page,
        'events': page.object_list,
        'query_string': query_params.urlencode(),
    })


@login_required
def dashboard(request):
    events = Event.objects.filter(organizer=request.user).annotate(
        taken_slots=Count('slots', filter=Q(slots__status=Slot.Status.TAKEN), distinct=True),
        available_count=Count('slots', filter=Q(slots__status=Slot.Status.AVAILABLE), distinct=True),
        confirmed_count=Count(
            'registrations',
            filter=Q(registrations__registration_status=Registration.Status.CONFIRMED),
            distinct=True,
        ),
    )
    stats = events.aggregate(
        total_events=Count('id'),
        active_events=Count('id', filter=Q(status=Event.Status.OPEN)),
        available_slots=Sum('available_count'),
        fully_booked=Count('id', filter=Q(taken_slots__gte=F('total_slots'), total_slots__gt=0)),
    )
    registrations = Registration.objects.filter(event__organizer=request.user).select_related('event', 'slot')
    total_registrations = registrations.filter(registration_status=Registration.Status.CONFIRMED).count()
    upcoming_events = events.filter(event_date__gte=timezone.now()).order_by('event_date')[:4]

    context = {
        'total_events': stats['total_events'] or 0,
        'active_events': stats['active_events'] or 0,
        'total_registrations': total_registrations,
        'available_slots': stats['available_slots'] or 0,
        'fully_booked': stats['fully_booked'] or 0,
        'recent_registrations': registrations[:8],
        'upcoming_events': upcoming_events,
    }
    return render(request, 'admin/dashboard.html', context)


@login_required
def event_list(request):
    events = Event.objects.filter(organizer=request.user).annotate(
        confirmed_count=Count(
            'registrations',
            filter=Q(registrations__registration_status=Registration.Status.CONFIRMED),
            distinct=True,
        ),
        available_count=Count('slots', filter=Q(slots__status=Slot.Status.AVAILABLE), distinct=True),
    )
    search = request.GET.get('q', '').strip()
    status = request.GET.get('status', '').strip()
    if search:
        events = events.filter(Q(title__icontains=search) | Q(venue__icontains=search))
    if status in dict(Event.Status.choices):
        events = events.filter(status=status)

    paginator = Paginator(events.order_by('-created_at'), 12)
    page = paginator.get_page(request.GET.get('page'))
    query_params = request.GET.copy()
    query_params.pop('page', None)

    return render(request, 'admin/event_list.html', {
        'page': page,
        'events': page.object_list,
        'status_choices': Event.Status.choices,
        'query_string': query_params.urlencode(),
    })


@login_required
def event_create(request):
    form = EventForm(request.POST or None, request.FILES or None)
    if request.method == 'POST' and form.is_valid():
        with transaction.atomic():
            event = form.save(commit=False)
            event.organizer = request.user
            try:
                with transaction.atomic():
                    event.save()
            except IntegrityError:
                form.add_error(None, 'An event with this name, date, and venue already exists.')
                return render(request, 'admin/event_form.html', {'form': form, 'mode': 'Create'})
            else:
                event.sync_slots()
        messages.success(request, f'Event "{event.title}" created with {event.total_slots} slots.')
        return redirect('event_detail', event_id=event.id)
    return render(request, 'admin/event_form.html', {'form': form, 'mode': 'Create'})


@login_required
def event_detail(request, event_id):
    event = get_object_or_404(Event, id=event_id, organizer=request.user)
    all_registrations = event.registrations.select_related('slot').order_by('-registered_at')

    confirmed_qs = all_registrations.filter(registration_status=Registration.Status.CONFIRMED)
    confirmed_count = confirmed_qs.count()
    cancelled_count = all_registrations.filter(registration_status=Registration.Status.CANCELLED).count()
    available_slots = event.slots.filter(status=Slot.Status.AVAILABLE).count()
    taken_slots = event.total_slots - available_slots

    confirmed_by_slot_id = defaultdict(list)
    for reg in confirmed_qs:
        confirmed_by_slot_id[reg.slot_id].append(reg)

    slots = list(event.slots.order_by('number'))
    slot_assignments = {}
    for slot in slots:
        assignees = confirmed_by_slot_id.get(slot.id, [])
        slot.active_registrations = assignees
        slot.assigned_count = len(assignees)
        if assignees:
            slot_assignments[str(slot.number)] = [
                {
                    'id': reg.id,
                    'name': reg.full_name,
                    'email': reg.email,
                    'phone': reg.phone_number,
                    'reference': reg.registration_reference,
                    'cancel_url': reverse('cancel_registration', args=[reg.id]),
                }
                for reg in assignees
            ]

    search = request.GET.get('q', '').strip()
    status_filter = request.GET.get('status', '').strip()
    filtered_registrations = all_registrations
    if search:
        filtered_registrations = filtered_registrations.filter(
            Q(full_name__icontains=search)
            | Q(email__icontains=search)
            | Q(phone_number__icontains=search)
            | Q(registration_reference__icontains=search)
        )
    if status_filter in dict(Registration.Status.choices):
        filtered_registrations = filtered_registrations.filter(registration_status=status_filter)

    paginator = Paginator(filtered_registrations, 25)
    page = paginator.get_page(request.GET.get('page'))
    query_params = request.GET.copy()
    query_params.pop('page', None)

    public_url = request.build_absolute_uri(reverse('public_event', args=[event.public_token]))

    return render(request, 'admin/event_detail.html', {
        'event': event,
        'page': page,
        'registrations': page.object_list,
        'confirmed_count': confirmed_count,
        'cancelled_count': cancelled_count,
        'available_slots': available_slots,
        'taken_slots': taken_slots,
        'fill_percent': round((taken_slots / event.total_slots) * 100) if event.total_slots else 0,
        'slots': slots,
        'slot_assignments': slot_assignments,
        'public_url': public_url,
        'walkin_form': RegistrationForm(),
        'status_choices': Event.Status.choices,
        'query_string': query_params.urlencode(),
    })


@login_required
def event_edit(request, event_id):
    event = get_object_or_404(Event, id=event_id, organizer=request.user)
    original_range = (event.starting_number, event.ending_number, event.total_slots)
    form = EventForm(request.POST or None, request.FILES or None, instance=event)
    if request.method == 'POST' and form.is_valid():
        cleaned = form.cleaned_data
        range_changed = (
            cleaned['starting_number'] != original_range[0]
            or cleaned['ending_number'] != original_range[1]
            or cleaned['total_slots'] != original_range[2]
        )
        has_registrations = event.registrations.exists()
        if has_registrations and range_changed:
            form.add_error(None, 'The slot range cannot be changed once registrations exist for this event.')
        else:
            try:
                with transaction.atomic():
                    updated = form.save(commit=False)
                    try:
                        with transaction.atomic():
                            updated.save()
                    except IntegrityError:
                        form.add_error(None, 'An event with this name, date, and venue already exists.')
                    else:
                        updated.sync_slots()
                        messages.success(request, f'Event "{updated.title}" updated.')
                        return redirect('event_detail', event_id=event.id)
            except ValidationError as exc:
                form.add_error(None, exc.message)
    return render(request, 'admin/event_form.html', {'form': form, 'mode': 'Edit', 'event': event})


@login_required
@require_POST
def event_status_update(request, event_id):
    event = get_object_or_404(Event, id=event_id, organizer=request.user)
    new_status = request.POST.get('status', '').strip()
    valid_statuses = dict(Event.Status.choices)
    if new_status not in valid_statuses:
        messages.error(request, 'Invalid event status selected.')
        return redirect('event_detail', event_id=event.id)
    event.status = new_status
    event.save(update_fields=['status', 'updated_at'])
    messages.success(request, f'Event status updated to {valid_statuses[new_status]}.')
    return redirect('event_detail', event_id=event.id)


@login_required
@require_POST
def event_delete(request, event_id):
    event = get_object_or_404(Event, id=event_id, organizer=request.user)
    if event.registrations.exists():
        messages.error(
            request,
            'Events with existing registration history cannot be deleted. Close or complete the event instead.',
        )
        return redirect('event_detail', event_id=event.id)
    title = event.title
    event.delete()
    messages.success(request, f'Event "{title}" deleted.')
    return redirect('event_list')


@login_required
@require_POST
def event_register_participant(request, event_id):
    """Allow an organizer to register a walk-in or manually assigned participant."""
    event = get_object_or_404(Event, id=event_id, organizer=request.user)
    form = RegistrationForm(request.POST)
    if not form.is_valid():
        messages.error(request, 'Please check the participant details and try again.')
        return redirect('event_detail', event_id=event.id)

    try:
        registration = reserve_slot(
            event,
            {
                'full_name': form.cleaned_data['full_name'],
                'phone_number': form.cleaned_data['phone_number'],
                'email': form.cleaned_data['email'],
            },
            slot_number=form.cleaned_data.get('slot_number'),
            bypass_window=True,
            allow_any_mode=True,
            allow_shared_slot=True,
        )
    except ReservationError as exc:
        messages.error(request, str(exc))
        return redirect('event_detail', event_id=event.id)

    if request.POST.get('send_email') == 'on':
        try:
            send_confirmation(registration)
        except Exception:
            logger.exception('Walk-in confirmation email failed for %s', registration.registration_reference)

    messages.success(
        request,
        f'Registered {registration.full_name} for slot #{registration.slot.number}.',
    )
    return redirect('event_detail', event_id=event.id)


@login_required
@require_GET
def event_qr(request, event_id):
    """Return a clean SVG QR code pointing to the event public registration page."""
    event = get_object_or_404(Event, id=event_id, organizer=request.user)
    public_url = request.build_absolute_uri(reverse('public_event', args=[event.public_token]))
    qr = segno.make(public_url, error='m')
    buffer = io.BytesIO()
    qr.save(buffer, kind='svg', scale=6, border=2, dark='#1e1b4b', light='#ffffff')
    response = HttpResponse(buffer.getvalue(), content_type='image/svg+xml')
    if request.GET.get('download') == '1':
        response['Content-Disposition'] = f'attachment; filename="eventslot-{event.id}-qr.svg"'
    return response
