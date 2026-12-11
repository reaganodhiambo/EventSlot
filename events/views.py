from django.contrib.auth.decorators import login_required
from django.db.models import Count, Q
from django.shortcuts import get_object_or_404, redirect, render
from registrations.models import Registration
from .forms import EventForm
from .models import Event


@login_required
def dashboard(request):
    events = Event.objects.filter(organizer=request.user)
    registrations = Registration.objects.filter(event__organizer=request.user).select_related('event', 'slot')
    fully_booked = sum(1 for event in events if event.slots.filter(status='taken').count() >= event.total_slots)
    context = {
        'total_events': events.count(),
        'active_events': events.filter(status=Event.Status.OPEN).count(),
        'total_registrations': registrations.filter(registration_status=Registration.Status.CONFIRMED).count(),
        'available_slots': sum(event.slots.filter(status='available').count() for event in events),
        'fully_booked': fully_booked,
        'recent_registrations': registrations[:8],
    }
    return render(request, 'admin/dashboard.html', context)


@login_required
def event_list(request):
    events = Event.objects.filter(organizer=request.user).annotate(
        confirmed_count=Count('registrations', filter=Q(registrations__registration_status=Registration.Status.CONFIRMED)),
    )
    return render(request, 'admin/event_list.html', {'events': events})


@login_required
def event_create(request):
    form = EventForm(request.POST or None)
    if request.method == 'POST' and form.is_valid():
        event = form.save(commit=False)
        event.organizer = request.user
        event.save()
        event.generate_slots()
        return redirect('event_detail', event_id=event.id)
    return render(request, 'admin/event_form.html', {'form': form, 'mode': 'Create'})


@login_required
def event_detail(request, event_id):
    event = get_object_or_404(Event, id=event_id, organizer=request.user)
    registrations = event.registrations.select_related('slot').order_by('-registered_at')
    return render(request, 'admin/event_detail.html', {
        'event': event,
        'registrations': registrations,
        'available_slots': event.slots.filter(status='available').count(),
    })


@login_required
def event_edit(request, event_id):
    event = get_object_or_404(Event, id=event_id, organizer=request.user)
    form = EventForm(request.POST or None, instance=event)
    if request.method == 'POST' and form.is_valid():
        cleaned = form.cleaned_data
        has_confirmed = event.registrations.filter(registration_status=Registration.Status.CONFIRMED).exists()
        range_changed = (
            cleaned['starting_number'] != event.starting_number
            or cleaned['ending_number'] != event.ending_number
            or cleaned['total_slots'] != event.total_slots
        )
        if has_confirmed and range_changed:
            form.add_error(None, 'The slot range cannot be changed while confirmed registrations exist.')
        else:
            updated = form.save()
            updated.generate_slots()
            return redirect('event_detail', event_id=event.id)
    return render(request, 'admin/event_form.html', {'form': form, 'mode': 'Edit', 'event': event})
