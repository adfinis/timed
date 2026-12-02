"""Views for the admin interface."""

from django import forms
from django.contrib import admin
from django.forms.models import BaseInlineFormSet
from django.utils.translation import gettext_lazy as _
from nested_inline.admin import NestedModelAdmin, NestedStackedInline

from timed.forms import DurationInHoursField
from timed.projects import models
from timed.redmine.admin import RedmineProjectInline
from timed.utils import get_user_display_name


class AssigneeInlineMixin:
    def formfield_for_foreignkey(self, db_field, request, **kwargs):
        field = super().formfield_for_foreignkey(db_field, request, **kwargs)
        if db_field.name == "user" and field is not None:
            field.label_from_instance = get_user_display_name
        return field


class CustomerAssigneeInline(AssigneeInlineMixin, admin.TabularInline):
    autocomplete_fields = ("user",)
    model = models.CustomerAssignee
    extra = 0


class ProjectAssigneeInline(AssigneeInlineMixin, admin.StackedInline):
    inlines = ()
    autocomplete_fields = ("user",)
    model = models.ProjectAssignee
    extra = 0


class TaskAssigneeInline(AssigneeInlineMixin, NestedStackedInline):
    autocomplete_fields = ("user",)
    model = models.TaskAssignee
    extra = 1


@admin.register(models.Customer)
class CustomerAdmin(admin.ModelAdmin):
    """Customer admin view."""

    list_display = ("name",)
    search_fields = ("name",)
    inlines = (CustomerAssigneeInline,)

    def has_delete_permission(self, _request, obj=None):
        return obj and not obj.projects.exists()


@admin.register(models.BillingType)
class BillingType(admin.ModelAdmin):
    list_display = ("name",)
    search_fields = ("name",)


@admin.register(models.CostCenter)
class CostCenter(admin.ModelAdmin):
    list_display = (
        "name",
        "reference",
    )
    search_fields = ("name",)


class TaskForm(forms.ModelForm):
    """Task form making sure that initial forms are marked as changed.

    Otherwise when saving project default tasks would not be saved.
    """

    model = models.Task
    estimated_time = DurationInHoursField(
        label=_("Estimated time in hours"), required=False
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        initial = kwargs.get("initial")
        if initial:
            self.changed_data = ["name"]


class TaskInlineFormset(BaseInlineFormSet):
    """Task formset defaulting to task templates when project is created."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        project = kwargs["instance"]
        if not project.pk or project.tasks.count() == 0:
            self.initial = [
                {"name": tmpl.name}
                for tmpl in models.TaskTemplate.objects.order_by("name")
            ]
            self.extra += len(self.initial)


class TaskInline(NestedStackedInline):
    formset = TaskInlineFormset
    form = TaskForm
    model = models.Task
    extra = 0
    inlines = (TaskAssigneeInline,)

    def has_delete_permission(self, _request, _obj):
        # for some reason obj is parent object and not task
        # so this doesn't work
        return False


class ProjectForm(forms.ModelForm):
    model = models.Project
    estimated_time = DurationInHoursField(
        label=_("Estimated time in hours"), required=False
    )


@admin.register(models.Project)
class ProjectAdmin(NestedModelAdmin):
    """Project admin view."""

    form = ProjectForm
    list_display = (
        "name",
        "customer",
    )
    list_filter = ("customer",)
    search_fields = (
        "name",
        "customer__name",
    )

    inlines = (TaskInline, RedmineProjectInline, ProjectAssigneeInline)

    def has_delete_permission(self, _request, obj=None):
        return obj and not obj.tasks.exists()


@admin.register(models.TaskTemplate)
class TaskTemplateAdmin(admin.ModelAdmin):
    """Task template admin view."""

    list_display = ("name",)
