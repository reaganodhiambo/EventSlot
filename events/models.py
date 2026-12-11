import secrets
from django.contrib.auth.models import User
from django.core.exceptions import ValidationError
from django.db import models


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
    event_date = models.DateTimeField()
    venue = models.CharField(max_length=250)
    total_slots = models.PositiveIntegerField()
    starting_number = models.PositiveIntegerField(default=1)
    ending_number = models.PositiveIntegerField()
    allocation_mode = models.CharField(max_length=10, choices=AllocationMode.choices, default=AllocationMode.BOTH)
    registration_opening = models.DateTimeField()
    registration_deadline = models.DateTimeField()
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.DRAFT)
    public_token = models.CharField(max_length=32, unique=True, editable=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-created_at']
        indexes = [models.Index(fields=['status', 'public_token'])]

    def save(self, *args, **kwargs):
        if not self.public_token:
            self.public_token = secrets.token_urlsafe(24)
        super().save(*args, **kwargs)

    def clean(self):
        if self.ending_number < self.starting_number:
            raise ValidationError({'ending_number': 'Ending number must be at least the starting number.'})
        if self.total_slots != self.ending_number - self.starting_number + 1:
            raise ValidationError({'total_slots': 'Total slots must match the configured number range.'})
        if self.registration_deadline and self.registration_opening and self.registration_deadline < self.registration_opening:
            raise ValidationError({'registration_deadline': 'Deadline cannot be before opening date.'})

    def generate_slots(self):
        existing = set(self.slots.values_list('number', flat=True))
        Slot.objects.bulk_create([
            Slot(event=self, number=number)
            for number in range(self.starting_number, self.ending_number + 1)
            if number not in existing
        ], ignore_conflicts=True)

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

    def __str__(self):
        return f'{self.event.title} #{self.number}'
