from django.conf import settings
from django.core.mail import EmailMultiAlternatives
from django.template.loader import render_to_string
from django.utils import timezone


def _build_email_context(registration, extra=None):
    event = registration.event
    local_event_date = timezone.localtime(event.event_date)
    context = {
        'participant_name': registration.full_name,
        'event': event,
        'formatted_event_date': local_event_date.strftime('%A, %b %d, %Y at %I:%M %p %Z').strip(),
        'number': registration.slot.number,
        'reference': registration.registration_reference,
        'organizer_name': event.organizer.get_full_name() or event.organizer.username,
    }
    if extra:
        context.update(extra)
    return context


def send_confirmation(registration):
    context = _build_email_context(registration)
    subject = f'Registration Confirmed: {registration.event.title} (#{registration.slot.number})'
    text_body = render_to_string('emails/confirmation.txt', context)
    html_body = render_to_string('emails/confirmation.html', context)
    message = EmailMultiAlternatives(
        subject,
        text_body,
        settings.DEFAULT_FROM_EMAIL,
        [registration.email],
    )
    message.attach_alternative(html_body, 'text/html')
    message.send(fail_silently=False)


def send_cancellation(registration, reason=''):
    context = _build_email_context(registration, {'reason': (reason or '').strip()})
    subject = f'Registration Cancelled: {registration.event.title} (#{registration.slot.number})'
    text_body = render_to_string('emails/cancellation.txt', context)
    html_body = render_to_string('emails/cancellation.html', context)
    message = EmailMultiAlternatives(
        subject,
        text_body,
        settings.DEFAULT_FROM_EMAIL,
        [registration.email],
    )
    message.attach_alternative(html_body, 'text/html')
    message.send(fail_silently=False)
