"""
The only signal in the project.

Reputation logic is deliberately NOT done with signals (see models.py);
this one just guarantees every User (including ones made by
`createsuperuser`) has a Profile row.
"""
from django.conf import settings
from django.db.models.signals import post_save
from django.dispatch import receiver

from .models import Profile


@receiver(post_save, sender=settings.AUTH_USER_MODEL)
def create_profile(sender, instance, created, **kwargs):
    if created:
        Profile.objects.get_or_create(user=instance)
