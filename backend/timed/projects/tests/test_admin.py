import pytest
from django.contrib import admin
from django.urls import reverse

from timed.projects.admin import (
    CustomerAssigneeInline,
    ProjectAssigneeInline,
    TaskAssigneeInline,
)
from timed.projects.models import Customer, Project, Task

pytestmark = pytest.mark.django_db


@pytest.mark.parametrize(
    "model_name",
    ["customerassignee", "projectassignee", "taskassignee"],
)
@pytest.mark.parametrize("term", ["test-", "Employee", "Active Employee"])
def test_assignee_autocomplete(client, superadmin_user, user_factory, model_name, term):
    active_user = user_factory(
        username="test-active",
        first_name="Active",
        last_name="Employee",
        is_active=True,
    )
    user_factory(
        username="test-inactive",
        first_name="Inactive",
        last_name="Employee",
        is_active=False,
    )

    client.force_login(superadmin_user)

    response = client.get(
        reverse("admin:autocomplete"),
        {
            "app_label": "projects",
            "model_name": model_name,
            "field_name": "user",
            "term": term,
        },
    )

    assert response.status_code == 200
    assert response.json()["results"] == [
        {"id": str(active_user.pk), "text": active_user.get_full_name()}
    ]


@pytest.mark.parametrize(
    ("inline_class", "parent_model"),
    [
        (CustomerAssigneeInline, Customer),
        (ProjectAssigneeInline, Project),
        (TaskAssigneeInline, Task),
    ],
)
def test_assignee_user_label(
    inline_class, parent_model, user_factory, rf, superadmin_user
):
    user = user_factory.build(first_name="Fritz", last_name="Muster")
    request = rf.get("/")
    request.user = superadmin_user

    inline = inline_class(parent_model, admin.site)
    field = inline.get_formset(request).form.base_fields["user"]

    assert field.label_from_instance(user) == "Fritz Muster"
