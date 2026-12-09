from django.db.models import Q
from django.db.models.signals import pre_save
from django.dispatch import receiver

from timed.projects.models import Project
from timed.tracking.models import Report


@receiver(pre_save, sender=Project)
def update_billed_flag_on_reports(sender, instance, **kwargs):  # noqa: ARG001
    """Update billed flag on all reports from the updated project.

    Only update reports if the billed flag on the project was changed.
    Setting the billed flag to True on a project in Django Admin should set
    all existing reports to billed=True. Same goes for setting the flag to billed=False.
    The billed flag should primarily be set in frontend.
    This is only a quicker way for the accountants to update all reports at once.
    """
    # ignore signal when loading a fixture
    if kwargs.get("raw"):  # pragma: no cover
        return

    # check whether the project was created or is being updated
    if instance.pk and instance.billed != Project.objects.get(id=instance.id).billed:
        Report.objects.filter(Q(task__project=instance)).update(billed=instance.billed)
