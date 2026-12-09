"""Configuration for projects app."""

from django.apps import AppConfig


class ProjectsConfig(AppConfig):
    """App configuration for projects app."""

    name = "timed.projects"
    label = "projects"

    def ready(self):
        # Implicitly connect signal handlers decorated with @receiver.
        from . import signals  # noqa: F401, PLC0415
