from django.conf import settings
from django.contrib.admin import AdminSite
from django.contrib.admin.views.autocomplete import AutocompleteJsonView
from django.utils.decorators import method_decorator
from django.views.decorators.cache import never_cache

from timed.projects.models import CustomerAssignee, ProjectAssignee, TaskAssignee
from timed.utils import get_user_display_name


class TimedAutocompleteJsonView(AutocompleteJsonView):
    @property
    def is_assignee_user(self):
        return self.source_field.name == "user" and self.source_field.model in (
            CustomerAssignee,
            ProjectAssignee,
            TaskAssignee,
        )

    def get_queryset(self):
        queryset = super().get_queryset()
        if self.is_assignee_user:
            return queryset.filter(is_active=True)
        return queryset

    def serialize_result(self, obj, to_field_name):
        result = super().serialize_result(obj, to_field_name)
        if self.is_assignee_user:
            result["text"] = get_user_display_name(obj)
        return result


class TimedAdminSite(AdminSite):
    login_template = "login.html"

    def autocomplete_view(self, request):
        return TimedAutocompleteJsonView.as_view(admin_site=self)(request)

    @method_decorator(never_cache)
    def login(self, request, extra_context=None):
        extra = {"show_local_login": settings.ALLOW_LOCAL_LOGIN}

        if isinstance(extra_context, dict):
            extra_context.update(extra)
        else:
            extra_context = extra
        return super().login(request, extra_context)
