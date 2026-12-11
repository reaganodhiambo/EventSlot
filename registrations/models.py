import secrets
from django.db import models
from events.models import Event, Slot


class Registration(models.Model):
    class Status(models.TextChoices):
        CONFIRMED = 'confirmed', 'Confirmed'
        CANCELLED = 'cancelled', 'Cancelled'

    event = models.ForeignKey(Event, on_delete=models.PROTECT, related_name='registrations')
    slot = models.ForeignKey(Slot, on_delete=models.PROTECT, related_name='registrations')
    full_name = models.CharField(max_length=200)
    phone_number = models.CharField(max_length=50)
    email = models.EmailField()
    registration_reference = models.CharField(max_length=32, unique=True, editable=False)
    registration_status = models.CharField(max_length=10, choices=Status.choices, default=Status.CONFIRMED)
    registered_at = models.DateTimeField(auto_now_add=True)
    cancelled_at = models.DateTimeField(blank=True, null=True)

    class Meta:
        ordering = ['-registered_at']
        constraints = [
            models.UniqueConstraint(
                fields=['slot'],
                condition=models.Q(registration_status='confirmed'),
                name='one_confirmed_registration_per_slot',
            )
        ]
        indexes = [models.Index(fields=['full_name', 'email'])]

    def save(self, *args, **kwargs):
        if not self.registration_reference:
            self.registration_reference = secrets.token_urlsafe(18)
        super().save(*args, **kwargs)


class CancellationAudit(models.Model):
    registration = models.ForeignKey(Registration, on_delete=models.PROTECT, related_name='cancellations')
    cancelled_by = models.ForeignKey('auth.User', on_delete=models.PROTECT)
    reason = models.CharField(max_length=500, blank=True)
    cancelled_at = models.DateTimeField(auto_now_add=True)
