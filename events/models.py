import secrets

from django.contrib.auth.models import User
from django.core.exceptions import ValidationError
from django.core.validators import MinValueValidator
from django.db import models, transaction
from django.urls import reverse
from django.utils import timezone


MAX_EVENT_SLOTS = 10000


class Event(models.Model):
    class Status(models.TextChoices):
        DRAFT = 'draft', 'Draft'
        OPEN = 'open', 'Open'
        CLOSED = 'closed', 'Closed'
        COMPLETED = 'completed', 'Completed'

    class AllocationMode(models.TextChoices):
        MANUAL = 'manual', 'Manual selection'
        AUTOMATIC = 'automatic', 'Automatic allocation'
        BOTH = 'both', 'Both'

    organizer = models.ForeignKey(User, on_delete=models.PROTECT, related_name='events')
    title = models.CharField(max_length=200)
    description = models.TextField(blank=True)
    poster = models.ImageField(upload_to='event_posters/', blank=True)
    event_date = models.DateTimeField()
    venue = models.CharField(max_length=250)
    total_slots = models.PositiveIntegerField(validators=[MinValueValidator(1)])
    starting_number = models.PositiveIntegerField(default=1, validators=[MinValueValidator(1)])
    ending_number = models.PositiveIntegerField(validators=[MinValueValidator(1)])
    allocation_mode = models.CharField(max_length=10, choices=AllocationMode.choices, default=AllocationMode.BOTH)
    allow_multiple_per_email = models.BooleanField(
        default=False,
        help_text='Allow the same email address to hold multiple active registrations for this event.',
    )
    registration_opening = models.DateTimeField()
    registration_deadline = models.DateTimeField()
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.DRAFT)
    public_token = models.CharField(max_length=32, unique=True, editable=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-created_at']
        indexes = [models.Index(fields=['status', 'public_token'])]
        constraints = [
            models.UniqueConstraint(
                fields=['title', 'event_date', 'venue'],
                name='unique_event_title_date_venue',
            ),
        ]

    def save(self, *args, **kwargs):
        if not self.public_token:
            self.public_token = secrets.token_urlsafe(24)
        super().save(*args, **kwargs)

    def clean(self):
        errors = {}
        if self.starting_number is not None and self.starting_number < 1:
            errors['starting_number'] = 'Starting number must be at least 1.'
        if self.ending_number is not None and self.starting_number is not None:
            if self.ending_number < self.starting_number:
                errors['ending_number'] = 'Ending number must be at least the starting number.'
            elif self.total_slots is not None:
                expected_total = self.ending_number - self.starting_number + 1
                if self.total_slots != expected_total:
                    errors['total_slots'] = 'Total slots must match the configured number range.'
        if self.total_slots is not None and self.total_slots > MAX_EVENT_SLOTS:
            errors['total_slots'] = f'Total slots cannot exceed {MAX_EVENT_SLOTS:,} per event.'
        if self.registration_deadline and self.registration_opening:
            if self.registration_deadline <= self.registration_opening:
                errors['registration_deadline'] = 'Deadline must be after the registration opening date.'
        if errors:
            raise ValidationError(errors)

    @property
    def registration_state(self):
        """Return a normalized lifecycle state for UI and API consumers."""
        if self.status == self.Status.DRAFT:
            return 'draft'
        if self.status == self.Status.COMPLETED:
            return 'completed'
        if self.status == self.Status.CLOSED:
            return 'closed'
        now = timezone.now()
        if now < self.registration_opening:
            return 'upcoming'
        if now > self.registration_deadline:
            return 'ended'
        return 'open'

    @property
    def is_registration_open(self):
        return self.registration_state == 'open'

    @transaction.atomic
    def sync_slots(self):
        """Synchronize slots with [starting_number, ending_number] safely."""
        desired_numbers = set(range(self.starting_number, self.ending_number + 1))
        stale_slots = self.slots.exclude(number__in=desired_numbers)
        if stale_slots.filter(status=Slot.Status.TAKEN).exists() or stale_slots.filter(registrations__isnull=False).exists():
            raise ValidationError('Cannot remove slot numbers that already have registrations.')
        stale_slots.delete()
        existing = set(self.slots.values_list('number', flat=True))
        to_create = sorted(desired_numbers - existing)
        if to_create:
            Slot.objects.bulk_create(
                [Slot(event=self, number=number) for number in to_create],
                ignore_conflicts=True,
            )

    def generate_slots(self):
        """Backward-compatible wrapper around sync_slots()."""
        self.sync_slots()

    def get_absolute_url(self):
        return reverse('public_event', args=[self.public_token])

    def __str__(self):
        return self.title


class Slot(models.Model):
    class Status(models.TextChoices):
        AVAILABLE = 'available', 'Available'
        TAKEN = 'taken', 'Taken'

    event = models.ForeignKey(Event, on_delete=models.CASCADE, related_name='slots')
    number = models.PositiveIntegerField()
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.AVAILABLE)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ('event', 'number')
        ordering = ['number']
        indexes = [models.Index(fields=['event', 'status', 'number'])]

    def __str__(self):
        return f'{self.event.title} #{self.number}'
