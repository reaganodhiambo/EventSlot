from django.conf import settings
from django.core.mail import EmailMultiAlternatives
from django.template.loader import render_to_string


def send_confirmation(registration):
    event = registration.event
    context = {
        'participant_name': registration.full_name,
        'event': event,
        'number': registration.slot.number,
        'reference': registration.registration_reference,
        'organizer_name': event.organizer.get_full_name() or event.organizer.username,
    }
    subject = 'Your Event Registration is Confirmed!'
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
