from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('events', '0002_event_allow_multiple_per_email_and_more'),
    ]

    operations = [
        migrations.AddConstraint(
            model_name='event',
            constraint=models.UniqueConstraint(
                fields=('title', 'event_date', 'venue'),
                name='unique_event_title_date_venue',
            ),
        ),
    ]
