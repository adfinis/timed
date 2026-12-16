"""Tests for the reports endpoint."""

from __future__ import annotations

from datetime import date, timedelta
from typing import TYPE_CHECKING

import pyexcel
import pytest
from django.db import DatabaseError
from django.urls import reverse
from django.utils.duration import duration_string
from pytest_lazy_fixtures import lf
from rest_framework import status

from timed.projects.models import Project
from timed.tracking.models import Report

if TYPE_CHECKING:
    from timed.employment.models import User
    from timed.projects.models import Customer, Task


def test_report_list(
    internal_employee_client,
    report_factory,
):
    user = internal_employee_client.user
    report_factory(user=user)
    report = report_factory(user=user, duration=timedelta(hours=1))
    url = reverse("report-list")

    response = internal_employee_client.get(
        url,
        data={
            "date": report.date,
            "user": user.id,
            "task": report.task_id,
            "project": report.task.project_id,
            "customer": report.task.project.customer_id,
            "include": ("user,task,task.project,task.project.customer,verified_by"),
        },
    )

    assert response.status_code == status.HTTP_200_OK

    json = response.json()
    assert len(json["data"]) == 1
    assert json["data"][0]["id"] == str(report.id)
    assert json["meta"]["total-time"] == "01:00:00"


def test_report_intersection_full(
    internal_employee_client,
    report_factory,
):
    report = report_factory()

    url = reverse("report-intersection")
    response = internal_employee_client.get(
        url,
        data={
            "ordering": "task__name",
            "task": report.task.id,
            "project": report.task.project.id,
            "customer": report.task.project.customer.id,
            "include": "task,customer,project",
        },
    )
    assert response.status_code == status.HTTP_200_OK

    json = response.json()
    pk = json["data"].pop("id")
    assert f"task={report.task.id}" in pk
    assert f"project={report.task.project.id}" in pk
    assert f"customer={report.task.project.customer.id}" in pk

    included = json.pop("included")
    assert len(included) == 3

    expected = {
        "data": {
            "type": "report-intersections",
            "attributes": {
                "comment": report.comment,
                "not-billable": False,
                "verified": False,
                "review": False,
                "billed": False,
                "rejected": False,
                "can-verify": False,
            },
            "relationships": {
                "customer": {
                    "data": {
                        "id": str(report.task.project.customer.id),
                        "type": "customers",
                    }
                },
                "project": {
                    "data": {"id": str(report.task.project.id), "type": "projects"}
                },
                "task": {"data": {"id": str(report.task.id), "type": "tasks"}},
                "user": {"data": {"id": str(report.user.id), "type": "users"}},
            },
        },
        "meta": {"count": 1},
    }
    assert json == expected


def test_report_intersection_partial(
    internal_employee_client,
    report_factory,
    snapshot,
):
    user = internal_employee_client.user
    report = report_factory(review=True, not_billable=True, comment="test")
    report_factory(verified_by=user, comment="test")
    # Billed is not set on create because the factory doesnt seem to work with that
    report.billed = True
    report.save()

    url = reverse("report-intersection")
    response = internal_employee_client.get(url)
    assert response.status_code == status.HTTP_200_OK

    json = response.json()
    assert json == snapshot


def test_report_intersection_accountant_editable(
    internal_employee_client,
    report_factory,
    user_factory,
):
    user = internal_employee_client.user
    user.is_accountant = True
    user.save()

    other_user = user_factory()
    report_factory(review=True, not_billable=True, user=other_user)

    report1 = report_factory(review=True, not_billable=True, user=other_user)
    report1.billed = True
    report1.save()

    url = reverse("report-intersection")
    response = internal_employee_client.get(url, {"editable": 1})
    assert response.status_code == status.HTTP_200_OK

    json = response.json()
    expected = {
        "data": {
            "id": "editable=1",
            "type": "report-intersections",
            "attributes": {
                "comment": None,
                "not-billable": True,
                "verified": False,
                "review": True,
                "billed": None,
                "rejected": False,
                "can-verify": False,
            },
            "relationships": {
                "customer": {"data": None},
                "project": {"data": None},
                "task": {"data": None},
                "user": {"data": {"id": str(other_user.id), "type": "users"}},
            },
        },
        "meta": {"count": 2},
    }
    assert json == expected


def test_report_intersection_accountant_not_editable(
    internal_employee_client,
    report_factory,
    user_factory,
):
    user = internal_employee_client.user
    user.is_accountant = True
    user.save()

    other_user = user_factory()
    report_factory(review=True, not_billable=True, user=other_user)

    report = report_factory(review=True, not_billable=True, user=other_user)
    report.billed = True
    report.save()

    url = reverse("report-intersection")
    response = internal_employee_client.get(url, {"editable": 0})
    assert response.status_code == status.HTTP_200_OK

    json = response.json()
    expected = {
        "data": {
            "id": "editable=0",
            "type": "report-intersections",
            "attributes": {
                "comment": None,
                "not-billable": None,
                "verified": None,
                "review": None,
                "billed": None,
                "rejected": None,
                "can-verify": None,
            },
            "relationships": {
                "customer": {"data": None},
                "project": {"data": None},
                "task": {"data": None},
                "user": {"data": None},
            },
        },
        "meta": {"count": 0},
    }
    assert json == expected


def test_report_list_filter_id(
    internal_employee_client,
    report_factory,
):
    report_1 = report_factory(date="2017-01-01")
    report_2 = report_factory(date="2017-02-01")
    report_factory()

    url = reverse("report-list")

    response = internal_employee_client.get(
        url, data={"id": f"{report_1.id},{report_2.id}", "ordering": "id"}
    )
    assert response.status_code == status.HTTP_200_OK
    json = response.json()
    assert len(json["data"]) == 2
    assert json["data"][0]["id"] == str(report_1.id)
    assert json["data"][1]["id"] == str(report_2.id)


def test_report_list_filter_id_empty(
    internal_employee_client,
    report_factory,
):
    """Test that empty id filter is ignored."""
    report_factory()

    url = reverse("report-list")

    response = internal_employee_client.get(url, data={"id": ""})
    assert response.status_code == status.HTTP_200_OK
    json = response.json()
    assert len(json["data"]) == 1


def test_report_list_filter_reviewer(
    internal_employee_client,
    report_factory,
    project_assignee_factory,
    task_assignee_factory,
    task_factory,
    user_factory,
):
    user = internal_employee_client.user
    report = report_factory(user=user)
    project_assignee_factory(user=user, project=report.task.project, is_reviewer=True)

    # add new task to the project
    task2 = task_factory(project=report.task.project)
    report_factory(user=user, task=task2)

    # add task assignee with reviewer role to the new task
    user2 = user_factory()
    task_assignee_factory(user=user2, task=task2, is_reviewer=True)

    url = reverse("report-list")

    response = internal_employee_client.get(url, data={"reviewer": user.id})
    assert response.status_code == status.HTTP_200_OK
    json = response.json()
    assert len(json["data"]) == 1
    assert json["data"][0]["id"] == str(report.id)


def test_report_list_filter_verifier(
    internal_employee_client,
    report_factory,
):
    user = internal_employee_client.user
    report = report_factory(verified_by=user)
    report_factory()

    url = reverse("report-list")

    response = internal_employee_client.get(url, data={"verifier": user.id})
    assert response.status_code == status.HTTP_200_OK
    json = response.json()
    assert len(json["data"]) == 1
    assert json["data"][0]["id"] == str(report.id)


def test_report_list_filter_editable_owner(
    internal_employee_client,
    report_factory,
):
    user = internal_employee_client.user
    report = report_factory(user=user)
    report_factory()

    url = reverse("report-list")

    response = internal_employee_client.get(url, data={"editable": 1})
    assert response.status_code == status.HTTP_200_OK
    json = response.json()
    assert len(json["data"]) == 1
    assert json["data"][0]["id"] == str(report.id)


def test_report_list_filter_not_editable_owner(
    internal_employee_client,
    report_factory,
):
    user = internal_employee_client.user
    report_factory(user=user)
    report = report_factory()

    url = reverse("report-list")

    response = internal_employee_client.get(url, data={"editable": 0})
    assert response.status_code == status.HTTP_200_OK
    json = response.json()
    assert len(json["data"]) == 1
    assert json["data"][0]["id"] == str(report.id)


def test_report_list_filter_editable_reviewer(
    internal_employee_client, report_factory, user_factory, project_assignee_factory
):
    user = internal_employee_client.user
    # not editable report
    report_factory()

    # editable reports
    # 1st report of current user
    report_factory(user=user)
    # 2nd case: report of a project which has several
    # reviewers and report is created by current user
    report = report_factory(user=user)
    other_user = user_factory()
    project_assignee_factory(user=user, project=report.task.project, is_reviewer=True)
    project_assignee_factory(
        user=other_user, project=report.task.project, is_reviewer=True
    )
    # 3rd case: report by other user and current user
    # is the reviewer
    reviewer_report = report_factory()
    project_assignee_factory(
        user=user, project=reviewer_report.task.project, is_reviewer=True
    )

    url = reverse("report-list")

    response = internal_employee_client.get(url, data={"editable": 1})
    assert response.status_code == status.HTTP_200_OK
    json = response.json()
    assert len(json["data"]) == 3


def test_report_list_filter_editable_superuser(
    superadmin_client, report_factory, employment_factory
):
    employment_factory(user=superadmin_client.user)
    report = report_factory()

    url = reverse("report-list")

    response = superadmin_client.get(url, data={"editable": 1})
    assert response.status_code == status.HTTP_200_OK
    json = response.json()
    assert len(json["data"]) == 1
    assert json["data"][0]["id"] == str(report.id)


def test_report_list_filter_not_editable_superuser(
    superadmin_client, report_factory, employment_factory
):
    employment_factory(user=superadmin_client.user)
    report_factory()

    url = reverse("report-list")

    response = superadmin_client.get(url, data={"editable": 0})
    assert response.status_code == status.HTTP_200_OK
    json = response.json()
    assert len(json["data"]) == 0


def test_report_list_filter_editable_supervisor(
    internal_employee_client,
    report_factory,
    user_factory,
):
    user = internal_employee_client.user
    # not editable report
    report_factory()

    # editable reports
    # 1st case: report by current user
    report_factory(user=user)
    # 2nd case: report by current user with several supervisors
    report = report_factory(user=user)
    report.user.supervisors.add(user)
    other_user = user_factory()
    report.user.supervisors.add(other_user)
    # 3rd case: report by different user with current user as supervisor
    supervisor_report = report_factory()
    supervisor_report.user.supervisors.add(user)

    url = reverse("report-list")

    response = internal_employee_client.get(url, data={"editable": 1})
    assert response.status_code == status.HTTP_200_OK
    json = response.json()
    assert len(json["data"]) == 3


def test_report_list_filter_billed(
    internal_employee_client,
    report,
):
    # Billed is not set on create because the factory doesnt seem to work with that
    report.billed = True
    report.save()

    url = reverse("report-list")

    response = internal_employee_client.get(url, data={"billed": 1})
    assert response.status_code == status.HTTP_200_OK
    json = response.json()
    assert len(json["data"]) == 1
    assert json["data"][0]["id"] == str(report.id)


def test_report_export_missing_type(
    internal_employee_client,
):
    user = internal_employee_client.user
    url = reverse("report-export")

    response = internal_employee_client.get(url, data={"user": user.id})

    assert response.status_code == status.HTTP_400_BAD_REQUEST


def test_report_detail(
    internal_employee_client,
    report_factory,
):
    user = internal_employee_client.user
    report = report_factory(user=user)

    url = reverse("report-detail", args=[report.id])
    response = internal_employee_client.get(url)

    assert response.status_code == status.HTTP_200_OK


@pytest.mark.parametrize(
    (
        "task_assignee__is_reviewer",
        "task_assignee__is_manager",
        "task_assignee__is_resource",
        "is_external",
        "expected_status",
    ),
    [
        (True, False, False, True, status.HTTP_400_BAD_REQUEST),
        (False, True, False, True, status.HTTP_403_FORBIDDEN),
        (False, False, True, True, status.HTTP_201_CREATED),
        (True, False, False, False, status.HTTP_201_CREATED),
        (False, True, False, False, status.HTTP_201_CREATED),
        (False, False, True, False, status.HTTP_201_CREATED),
    ],
)
def test_report_create(
    auth_client,
    task_factory,
    task_assignee,
    is_external,
    expected_status,
    employment_factory,
):
    """Should create a new report and automatically set the user."""
    user = auth_client.user
    task = task_factory()
    task_assignee.user = user
    task_assignee.task = task
    task_assignee.save()

    if is_external:
        employment_factory(user=user, is_external=True)
    else:
        employment_factory(user=user, is_external=False)

    data = {
        "data": {
            "type": "reports",
            "id": None,
            "attributes": {
                "comment": "foo",
                "duration": "00:50:00",
                "date": "2017-02-01",
            },
            "relationships": {
                "task": {"data": {"type": "tasks", "id": task.id}},
                "verified-by": {"data": None},
            },
        }
    }

    url = reverse("report-list")

    response = auth_client.post(url, data)
    assert response.status_code == expected_status

    if response.status_code == status.HTTP_201_CREATED:
        json = response.json()
        assert json["data"]["relationships"]["user"]["data"]["id"] == str(user.id)

        assert json["data"]["relationships"]["task"]["data"]["id"] == str(task.id)


def test_report_create_billed(internal_employee_client, project_factory, task_factory):
    """Should create a new report and automatically set the user."""
    user = internal_employee_client.user
    project = project_factory(billed=True)
    task = task_factory(project=project)

    data = {
        "data": {
            "type": "reports",
            "id": None,
            "attributes": {
                "comment": "foo",
                "duration": "00:50:00",
                "date": "2017-02-01",
            },
            "relationships": {
                "task": {"data": {"type": "tasks", "id": task.id}},
                "verified-by": {"data": None},
            },
        }
    }

    url = reverse("report-list")

    response = internal_employee_client.post(url, data)
    assert response.status_code == status.HTTP_201_CREATED

    json = response.json()
    assert json["data"]["relationships"]["user"]["data"]["id"] == str(user.id)

    assert json["data"]["relationships"]["task"]["data"]["id"] == str(task.id)

    assert json["data"]["attributes"]["billed"]


def test_report_update_bulk(
    internal_employee_client,
    report_factory,
    task_factory,
):
    report = report_factory(user=internal_employee_client.user)
    task = task_factory(project=report.task.project)

    url = reverse("report-bulk")

    data = {
        "data": {
            "type": "report-bulks",
            "id": None,
            "relationships": {"task": {"data": {"type": "tasks", "id": task.id}}},
        }
    }

    response = internal_employee_client.post(url, data, query_params={"editable": "1"})
    assert response.status_code == status.HTTP_204_NO_CONTENT

    report.refresh_from_db()
    assert report.task == task


def test_report_update_bulk_filter_comment(
    internal_employee_client,
    report_factory,
):
    user = internal_employee_client.user
    matching_report = report_factory(
        user=user,
        comment="customer meeting",
        not_billable=False,
    )
    other_report = report_factory(
        user=user,
        task=matching_report.task,
        comment="internal documentation",
        not_billable=False,
    )

    url = reverse("report-bulk")

    data = {
        "data": {
            "type": "report-bulks",
            "id": None,
            "attributes": {"not-billable": True},
        }
    }

    response = internal_employee_client.post(
        url,
        data,
        query_params={"editable": "1", "comment": "customer meeting"},
    )
    assert response.status_code == status.HTTP_204_NO_CONTENT

    matching_report.refresh_from_db()
    other_report.refresh_from_db()

    assert matching_report.not_billable
    assert not other_report.not_billable


def test_report_update_bulk_verify_non_reviewer(
    internal_employee_client,
    report_factory,
):
    report_factory(user=internal_employee_client.user)

    url = reverse("report-bulk")

    data = {
        "data": {"type": "report-bulks", "id": None, "attributes": {"verified": True}}
    }

    response = internal_employee_client.post(url + "?editable=1", data)
    assert response.status_code == status.HTTP_400_BAD_REQUEST


def test_report_update_bulk_verify_superuser(
    superadmin_client, report_factory, employment_factory
):
    user = superadmin_client.user
    employment_factory(user=user)
    report = report_factory(user=user)

    url = reverse("report-bulk")

    data = {
        "data": {"type": "report-bulks", "id": None, "attributes": {"verified": True}}
    }

    response = superadmin_client.post(url + "?editable=1", data)
    assert response.status_code == status.HTTP_204_NO_CONTENT

    report.refresh_from_db()
    assert report.verified_by == user


def test_report_update_bulk_verify_reviewer(
    internal_employee_client, report_factory, project_assignee_factory
):
    user = internal_employee_client.user
    report = report_factory(user=user)
    project_assignee_factory(user=user, project=report.task.project, is_reviewer=True)

    url = reverse("report-bulk")

    data = {
        "data": {
            "type": "report-bulks",
            "id": None,
            "attributes": {"verified": True, "comment": "some comment"},
        }
    }

    response = internal_employee_client.post(url + "?editable=1", data)
    assert response.status_code == status.HTTP_204_NO_CONTENT

    report.refresh_from_db()
    assert report.verified_by == user
    assert report.comment == "some comment"


def test_report_update_bulk_reset_verify(
    superadmin_client, report_factory, employment_factory
):
    user = superadmin_client.user
    employment_factory(user=user)
    report = report_factory(verified_by=user)

    url = reverse("report-bulk")

    data = {
        "data": {"type": "report-bulks", "id": None, "attributes": {"verified": False}}
    }

    response = superadmin_client.post(url + "?editable=1", data)
    assert response.status_code == status.HTTP_204_NO_CONTENT

    report.refresh_from_db()
    assert report.verified_by_id is None


@pytest.mark.parametrize("editable", [None, "0", "false", "invalid", "-1"])
def test_report_update_bulk_requires_parsed_editable_true(
    internal_employee_client,
    editable,
):
    url = reverse("report-bulk")

    params = {} if editable is None else {"editable": editable}

    data = {
        "data": {
            "type": "report-bulks",
            "id": None,
            "attributes": {"not_billable": True},
        }
    }

    response = internal_employee_client.post(url, data, query_params=params)
    assert response.status_code == status.HTTP_400_BAD_REQUEST


def test_report_update_verified_as_non_staff_but_owner(
    internal_employee_client,
    report_factory,
):
    """Test that an owner (not staff) may not change a verified report."""
    user = internal_employee_client.user
    report = report_factory(user=user, verified_by=user, duration=timedelta(hours=2))

    url = reverse("report-detail", args=[report.id])

    data = {
        "data": {
            "type": "reports",
            "id": report.id,
            "attributes": {"duration": "01:00:00"},
        }
    }

    response = internal_employee_client.patch(url, data)
    assert response.status_code == status.HTTP_403_FORBIDDEN


def test_report_update_owner(
    internal_employee_client, report_factory, task_factory, mailoutbox
):
    """Should update an existing report."""
    user = internal_employee_client.user
    report = report_factory(user=user)
    task = task_factory()

    data = {
        "data": {
            "type": "reports",
            "id": report.id,
            "attributes": {
                "comment": "foobar",
                "duration": "01:00:00",
                "rejected": False,
                "date": "2017-02-04",
            },
            "relationships": {"task": {"data": {"type": "tasks", "id": task.id}}},
        }
    }

    url = reverse("report-detail", args=[report.id])

    response = internal_employee_client.patch(url, data)
    assert response.status_code == status.HTTP_200_OK

    json = response.json()
    assert (
        json["data"]["attributes"]["comment"] == data["data"]["attributes"]["comment"]
    )
    assert (
        json["data"]["attributes"]["duration"] == data["data"]["attributes"]["duration"]
    )
    assert json["data"]["attributes"]["date"] == data["data"]["attributes"]["date"]
    assert json["data"]["relationships"]["task"]["data"]["id"] == str(
        data["data"]["relationships"]["task"]["data"]["id"]
    )
    assert len(mailoutbox) == 0


def test_report_update_date_reviewer(
    internal_employee_client, report_factory, project_assignee_factory
):
    user = internal_employee_client.user
    report = report_factory()
    project_assignee_factory(user=user, project=report.task.project, is_reviewer=True)

    data = {
        "data": {
            "type": "reports",
            "id": report.id,
            "attributes": {"date": "2017-02-04"},
        }
    }

    url = reverse("report-detail", args=[report.id])

    response = internal_employee_client.patch(url, data)
    assert response.status_code == status.HTTP_400_BAD_REQUEST


def test_report_update_duration_reviewer(
    internal_employee_client, report_factory, project_assignee_factory
):
    user = internal_employee_client.user
    report = report_factory(duration=timedelta(hours=2))
    project_assignee_factory(user=user, project=report.task.project, is_reviewer=True)

    data = {
        "data": {
            "type": "reports",
            "id": report.id,
            "attributes": {"duration": "01:00:00"},
        }
    }

    url = reverse("report-detail", args=[report.id])

    res = internal_employee_client.patch(url, data)
    assert res.status_code == status.HTTP_400_BAD_REQUEST


def test_report_update_by_user(
    internal_employee_client,
    report_factory,
):
    """Updating of report belonging to different user is not allowed."""
    report = report_factory()
    data = {
        "data": {
            "type": "reports",
            "id": report.id,
            "attributes": {"comment": "foobar"},
        }
    }

    url = reverse("report-detail", args=[report.id])
    response = internal_employee_client.patch(url, data)
    assert response.status_code == status.HTTP_403_FORBIDDEN


@pytest.mark.parametrize(
    ("has_needs_review", "set_needs_review", "expected_status"),
    [
        (True, False, status.HTTP_200_OK),
        (False, True, status.HTTP_400_BAD_REQUEST),
    ],
)
def test_report_update_verified_and_review_reviewer(
    internal_employee_client,
    report_factory,
    project_assignee_factory,
    has_needs_review,
    expected_status,
    set_needs_review,
):
    user = internal_employee_client.user
    report = report_factory(duration=timedelta(hours=2))
    project_assignee_factory(user=user, project=report.task.project, is_reviewer=True)
    user = internal_employee_client.user
    report = report_factory.create(duration=timedelta(hours=2), review=has_needs_review)
    project_assignee_factory.create(
        user=user, project=report.task.project, is_reviewer=True
    )

    data = {
        "data": {
            "type": "reports",
            "id": report.id,
            "attributes": {"review": set_needs_review},
            "relationships": {
                "verified-by": {"data": {"id": user.pk, "type": "users"}}
            },
        }
    }

    url = reverse("report-detail", args=[report.id])

    res = internal_employee_client.patch(url, data)
    assert res.status_code == expected_status


def test_report_set_verified_by_user(
    internal_employee_client,
    report_factory,
):
    """Test that normal user may not verify report."""
    user = internal_employee_client.user
    report = report_factory(user=user)
    data = {
        "data": {
            "type": "reports",
            "id": report.id,
            "relationships": {
                "verified-by": {"data": {"id": user.id, "type": "users"}}
            },
        }
    }

    url = reverse("report-detail", args=[report.id])
    response = internal_employee_client.patch(url, data)
    assert response.status_code == status.HTTP_400_BAD_REQUEST


def test_report_update_reviewer(
    internal_employee_client, report_factory, mailoutbox, project_assignee_factory
):
    user = internal_employee_client.user
    report = report_factory(user=user)
    project_assignee_factory(user=user, project=report.task.project, is_reviewer=True)

    data = {
        "data": {
            "type": "reports",
            "id": report.id,
            "attributes": {"comment": "foobar", "rejected": False},
            "relationships": {
                "verified-by": {"data": {"id": user.id, "type": "users"}}
            },
        }
    }

    url = reverse("report-detail", args=[report.id])

    response = internal_employee_client.patch(url, data)
    assert response.status_code == status.HTTP_200_OK
    assert len(mailoutbox) == 0


def test_report_update_supervisor(
    internal_employee_client,
    report_factory,
):
    user = internal_employee_client.user
    report = report_factory(user=user)
    report.user.supervisors.add(user)

    data = {
        "data": {
            "type": "reports",
            "id": report.id,
            "attributes": {"comment": "foobar"},
        }
    }

    url = reverse("report-detail", args=[report.id])

    response = internal_employee_client.patch(url, data)
    assert response.status_code == status.HTTP_200_OK


def test_report_verify_other_user(
    superadmin_client, report_factory, user_factory, employment_factory
):
    """Verify that superuser may not verify to other user."""
    employment_factory(user=superadmin_client.user)
    user = user_factory()
    report = report_factory()

    data = {
        "data": {
            "type": "reports",
            "id": report.id,
            "relationships": {
                "verified-by": {"data": {"id": user.id, "type": "users"}}
            },
        }
    }

    url = reverse("report-detail", args=[report.id])
    response = superadmin_client.patch(url, data)
    assert response.status_code == status.HTTP_400_BAD_REQUEST


def test_report_reset_verified_by_reviewer(
    internal_employee_client, report_factory, project_assignee_factory, user_factory
):
    """Test that reviewer may not change verified report."""
    user = internal_employee_client.user
    reviewer = user_factory()
    report = report_factory(user=user, verified_by=reviewer)
    project_assignee_factory(
        user=reviewer, project=report.task.project, is_reviewer=True
    )

    data = {
        "data": {
            "type": "reports",
            "id": report.id,
            "attributes": {"comment": "foobar"},
            "relationships": {"verified-by": {"data": None}},
        }
    }

    url = reverse("report-detail", args=[report.id])
    response = internal_employee_client.patch(url, data)
    assert response.status_code == status.HTTP_403_FORBIDDEN

    report.refresh_from_db()
    report.verified_by = None


def test_report_reset_verified_and_billed_by_reviewer(
    internal_employee_client, report_factory, project_assignee_factory
):
    """Test that reviewer may not change verified and billed report."""
    user = internal_employee_client.user
    report = report_factory(user=user, verified_by=user)
    project_assignee_factory(user=user, project=report.task.project, is_reviewer=True)
    # Billed is not set on create because the factory doesnt seem to work with that
    report.billed = True
    report.save()

    data = {
        "data": {
            "type": "reports",
            "id": report.id,
            "attributes": {"comment": "foobar"},
            "relationships": {"verified-by": {"data": None}},
        }
    }

    url = reverse("report-detail", args=[report.id])
    response = internal_employee_client.patch(url, data)
    assert response.status_code == status.HTTP_403_FORBIDDEN


@pytest.mark.parametrize(
    (
        "task_assignee__is_reviewer",
        "task_assignee__is_manager",
        "task_assignee__is_resource",
        "is_external",
        "verified",
        "expected",
    ),
    [
        (True, False, False, False, True, status.HTTP_403_FORBIDDEN),
        (True, False, False, False, False, status.HTTP_204_NO_CONTENT),
        (False, True, False, False, False, status.HTTP_204_NO_CONTENT),
        (False, True, False, False, True, status.HTTP_403_FORBIDDEN),
        (False, False, True, False, False, status.HTTP_204_NO_CONTENT),
        (False, False, True, False, True, status.HTTP_403_FORBIDDEN),
        (True, False, False, True, False, status.HTTP_403_FORBIDDEN),
        (False, True, False, True, False, status.HTTP_403_FORBIDDEN),
        (False, False, True, True, False, status.HTTP_204_NO_CONTENT),
        (True, False, False, True, True, status.HTTP_403_FORBIDDEN),
        (False, True, False, True, True, status.HTTP_403_FORBIDDEN),
        (False, False, True, True, True, status.HTTP_403_FORBIDDEN),
    ],
)
def test_report_delete_own_report(
    auth_client,
    report_factory,
    task_assignee,
    is_external,
    verified,
    expected,
    employment_factory,
    user_factory,
):
    user = auth_client.user
    task_assignee.user = user
    task_assignee.save()
    report = report_factory(user=user, task=task_assignee.task)

    if verified:
        report.verified_by = user_factory()
        report.save()

    if is_external:
        employment_factory(user=user, is_external=True)
    else:
        employment_factory(user=user, is_external=False)

    url = reverse("report-detail", args=[report.id])
    response = auth_client.delete(url)
    assert response.status_code == expected


@pytest.mark.parametrize(
    (
        "task_assignee__is_reviewer",
        "task_assignee__is_manager",
        "task_assignee__is_resource",
        "is_external",
        "verified",
    ),
    [
        (True, False, False, False, True),
        (True, False, False, False, False),
        (False, True, False, False, False),
        (False, True, False, False, True),
        (False, False, True, False, False),
        (False, False, True, False, True),
        (True, False, False, True, False),
        (True, False, False, True, True),
        (False, True, False, True, False),
        (False, True, False, True, True),
        (False, False, True, True, False),
        (False, False, True, True, True),
    ],
)
def test_report_delete_not_report_owner(
    auth_client,
    report_factory,
    task_assignee,
    is_external,
    verified,
    employment_factory,
    user_factory,
):
    user = auth_client.user
    task_assignee.user = user
    task_assignee.save()

    user2 = user_factory()
    report = report_factory(user=user2, task=task_assignee.task)

    if verified:
        report.verified_by = user_factory()
        report.save()

    if is_external:
        employment_factory(user=user, is_external=True)
    else:
        employment_factory(user=user, is_external=False)

    url = reverse("report-detail", args=[report.id])
    response = auth_client.delete(url)
    # status code 404 is expected, when the user cannot see the specific report
    # otherwise the user shouldn't be allowed to delete it, therefore code 403
    assert response.status_code in [
        status.HTTP_403_FORBIDDEN,
        status.HTTP_404_NOT_FOUND,
    ]


@pytest.mark.django_db
def test_report_round_duration(report_factory):
    """Should round the duration of a report to 15 minutes."""
    report = report_factory()

    report.duration = timedelta(hours=1, minutes=7)
    report.save()

    assert duration_string(report.duration) == "01:00:00"

    report.duration = timedelta(hours=1, minutes=8)
    report.save()

    assert duration_string(report.duration) == "01:15:00"

    report.duration = timedelta(hours=1, minutes=53)
    report.save()

    assert duration_string(report.duration) == "02:00:00"


def test_report_list_no_result(admin_client, employment_factory):
    employment_factory(user=admin_client.user)
    url = reverse("report-list")
    res = admin_client.get(url)

    assert res.status_code == status.HTTP_200_OK
    json = res.json()
    assert json["meta"]["total-time"] == "00:00:00"


def test_report_delete_superuser(superadmin_client, report_factory, employment_factory):
    """Test that superuser may not delete reports of other users."""
    employment_factory(user=superadmin_client.user)
    report = report_factory()
    url = reverse("report-detail", args=[report.id])

    response = superadmin_client.delete(url)
    assert response.status_code == status.HTTP_403_FORBIDDEN


def test_report_list_filter_cost_center(
    internal_employee_client,
    report_factory,
    cost_center_factory,
    project_factory,
    task_factory,
):
    cost_center = cost_center_factory()
    # 1st valid case: report with task of given cost center
    # but different project cost center
    task = task_factory(cost_center=cost_center)
    report_task = report_factory(task=task)
    # 2nd valid case: report with project of given cost center
    project = project_factory(cost_center=cost_center)
    task = task_factory(cost_center=None, project=project)
    report_project = report_factory(task=task)
    # Invalid case: report without cost center
    project = project_factory(cost_center=None)
    task = task_factory(cost_center=None, project=project)
    report_factory(task=task)

    url = reverse("report-list")

    res = internal_employee_client.get(url, data={"cost_center": cost_center.id})
    assert res.status_code == status.HTTP_200_OK
    json = res.json()
    assert len(json["data"]) == 2
    ids = {int(entry["id"]) for entry in json["data"]}
    assert {report_task.id, report_project.id} == ids


@pytest.mark.parametrize("file_type", ["csv", "xlsx", "ods"])
@pytest.mark.parametrize(
    ("project_cs_name", "task_cs_name", "project_bt_name"),
    [("Project cost center", "Task cost center", "Some billing type")],
)
@pytest.mark.parametrize(
    ("project_cs", "task_cs", "expected_cs_name"),
    [
        (True, True, "Task cost center"),
        (True, False, "Project cost center"),
        (False, True, "Task cost center"),
        (False, False, ""),
    ],
)
@pytest.mark.parametrize(
    ("project_bt", "expected_bt_name"), [(True, "Some billing type"), (False, "")]
)
def test_report_export(
    internal_employee_client,
    django_assert_num_queries,
    report,
    task,
    project,
    cost_center_factory,
    file_type,
    project_cs,
    task_cs,
    expected_cs_name,
    project_bt,
    expected_bt_name,
    project_cs_name,
    task_cs_name,
    project_bt_name,
):
    report.task.project.cost_center = cost_center_factory(name=project_cs_name)
    report.task.cost_center = cost_center_factory(name=task_cs_name)
    report.task.project.billing_type.name = project_bt_name
    report.task.project.billing_type.save()

    if not project_cs:
        project.cost_center = None
    if not task_cs:
        task.cost_center = None
    if not project_bt:
        project.billing_type = None
    project.save()
    task.save()

    url = reverse("report-export")

    with django_assert_num_queries(7):
        response = internal_employee_client.get(url, data={"file_type": file_type})

    assert response.status_code == status.HTTP_200_OK

    book = pyexcel.get_book(file_content=response.content, file_type=file_type)
    # bookdict is a dict of tuples(name, content)
    sheet = book.bookdict.popitem()[1]

    assert len(sheet) == 2
    assert sheet[1][-2:] == [expected_bt_name, expected_cs_name]


@pytest.mark.parametrize(
    ("settings_count", "given_count", "expected_status"),
    [
        (-1, 9, status.HTTP_200_OK),
        (0, 9, status.HTTP_200_OK),
        (10, 9, status.HTTP_200_OK),
        (9, 10, status.HTTP_400_BAD_REQUEST),
    ],
)
def test_report_export_max_count(
    internal_employee_client,
    report_factory,
    task,
    settings,
    settings_count,
    given_count,
    expected_status,
):
    settings.REPORTS_EXPORT_MAX_COUNT = settings_count
    report_factory.create_batch(given_count, task=task)

    url = reverse("report-export")

    response = internal_employee_client.get(url, data={"file_type": "csv"})

    assert response.status_code == expected_status


def test_report_update_bulk_reviewer_multiple_notify(
    internal_employee_client,
    task: Task,
    task_factory,
    project: Project,
    report_factory,
    user_factory,
    project_assignee_factory,
    mailoutbox,
):
    reviewer = internal_employee_client.user
    project_assignee_factory(user=reviewer, project=project, is_reviewer=True)

    user1, user2, user3 = user_factory.create_batch(3)
    report1_1 = report_factory(user=user1, task=task)
    report1_2 = report_factory(user=user1, task=task)
    report2 = report_factory(user=user2, task=task)
    report3 = report_factory(user=user3, task=task)

    other_task = task_factory(project=project)

    url = reverse("report-bulk")

    data = {
        "data": {
            "type": "report-bulks",
            "id": None,
            "attributes": {"comment": "some comment"},
            "relationships": {"task": {"data": {"type": "tasks", "id": other_task.id}}},
        }
    }

    reports = [report1_1, report1_2, report2, report3]
    params = {
        "editable": 1,
        "id": ",".join(str(r.id) for r in reports),
    }
    response = internal_employee_client.post(url, data, query_params=params)
    assert response.status_code == status.HTTP_204_NO_CONTENT

    for report in reports:
        report.refresh_from_db()
        assert report.comment == "some comment"
        assert report.task == other_task

    # every user received one mail
    assert len(mailoutbox) == 3
    assert all(True for mail in mailoutbox if len(mail.to) == 1)
    assert {mail.to[0] for mail in mailoutbox} == {
        user.email for user in [user1, user2, user3]
    }


@pytest.mark.parametrize("own_report", [True, False])
@pytest.mark.parametrize(
    ("has_attributes", "different_attributes", "verified", "expected"),
    [
        (True, True, True, True),
        (True, True, False, True),
        (True, False, True, False),
        (False, None, True, False),
        (False, None, False, False),
    ],
)
def test_report_update_reviewer_notify(
    internal_employee_client,
    user_factory,
    report_factory,
    task_factory,
    mailoutbox,
    own_report,
    has_attributes,
    different_attributes,
    verified,
    expected,
    project_assignee_factory,
    task_assignee_factory,
):
    reviewer = internal_employee_client.user
    user = user_factory()

    if own_report:
        report = report_factory(user=reviewer, review=True)
    else:
        report = report_factory(user=user, review=True)
    project_assignee_factory(
        user=reviewer, project=report.task.project, is_reviewer=True
    )
    project_assignee_factory(user=user, project=report.task.project, is_reviewer=True)
    new_task = task_factory(project=report.task.project)
    task = report.task
    task_assignee_factory(user=user, is_resource=True, task=task)
    task_assignee_factory(user=reviewer, is_reviewer=True, task=task)

    data = {
        "data": {
            "type": "reports",
            "id": report.id,
            "attributes": {},
            "relationships": {},
        }
    }
    if has_attributes:
        if different_attributes:
            data["data"]["attributes"] = {"comment": "foobar", "review": False}
            data["data"]["relationships"]["task"] = {
                "data": {"id": new_task.id, "type": "tasks"}
            }
        else:
            data["data"]["attributes"] = {"comment": report.comment}

    if verified:
        data["data"]["attributes"]["verified"] = verified

    url = reverse("report-detail", args=[report.id])

    response = internal_employee_client.patch(url, data)
    assert response.status_code == status.HTTP_200_OK

    mail_count = 1 if not own_report and expected else 0
    assert len(mailoutbox) == mail_count

    if mail_count:
        mail = mailoutbox[0]
        assert len(mail.to) == 1
        assert mail.to[0] == user.email


def test_report_notify_rendering(
    internal_employee_client,
    user_factory,
    project,
    report_factory,
    task_factory,
    mailoutbox,
    snapshot,
    project_assignee_factory,
):
    reviewer = internal_employee_client.user
    user = user_factory()
    project_assignee_factory(user=reviewer, project=project, is_reviewer=True)
    task1, task2, task3 = task_factory.create_batch(3, project=project)

    report1 = report_factory(
        user=user,
        task=task1,
        comment="original comment",
        not_billable=False,
        date=date(2022, 1, 1),
    )
    report2 = report_factory(
        user=user,
        task=task2,
        comment="some other comment",
        not_billable=False,
        date=date(2022, 2, 1),
    )
    report3 = report_factory(
        user=user, task=task3, comment="foo", not_billable=False, date=date(2022, 3, 1)
    )
    report4 = report_factory(
        user=user,
        task=task1,
        comment=report2.comment,
        not_billable=True,
        date=date(2022, 3, 1),
    )

    data = {
        "data": {
            "type": "report-bulks",
            "id": None,
            "attributes": {"comment": report2.comment, "not-billable": False},
            "relationships": {
                "task": {"data": {"id": report1.task.id, "type": "tasks"}}
            },
        }
    }

    url = reverse("report-bulk")

    query_params = "?editable=1&id=" + ",".join(
        str(r.id) for r in [report1, report2, report3, report4]
    )
    response = internal_employee_client.post(url + query_params, data)
    assert response.status_code == status.HTTP_204_NO_CONTENT

    assert len(mailoutbox) == 1
    snapshot.assert_match(mailoutbox[0].body)


@pytest.mark.django_db
@pytest.mark.usefixtures("project", "task")
@pytest.mark.parametrize(
    ("report__review", "needs_review"), [(True, False), (False, True), (True, True)]
)
def test_report_update_bulk_review_and_verified(
    superadmin_client, report, needs_review, employment_factory
):
    employment_factory(user=superadmin_client.user)
    data = {
        "data": {"type": "report-bulks", "id": None, "attributes": {"verified": True}}
    }

    if needs_review:
        data["data"]["attributes"]["review"] = True

    url = reverse("report-bulk")

    query_params = f"?id={report.id}"
    response = superadmin_client.post(url + query_params, data)
    assert response.status_code == status.HTTP_400_BAD_REQUEST


def test_report_update_bulk_bill_non_reviewer(
    internal_employee_client,
    report_factory,
):
    report_factory(user=internal_employee_client.user)

    url = reverse("report-bulk")

    data = {"data": {"type": "report-bulks", "id": None, "attributes": {"billed": 1}}}

    response = internal_employee_client.post(url + "?editable=1", data)
    assert response.status_code == status.HTTP_400_BAD_REQUEST


def test_report_update_bulk_bill_reviewer(
    internal_employee_client, report_factory, project_assignee_factory
):
    user = internal_employee_client.user
    report = report_factory(user=user)
    project_assignee_factory(user=user, project=report.task.project, is_reviewer=True)

    url = reverse("report-bulk")

    data = {
        "data": {
            "type": "report-bulks",
            "id": None,
            "attributes": {"billed": True},
        }
    }

    response = internal_employee_client.post(url + "?editable=1", data)
    assert response.status_code == status.HTTP_400_BAD_REQUEST

    report.refresh_from_db()
    assert not report.billed


def test_report_update_bulk_bill_accountant(
    internal_employee_client,
    report_factory,
):
    user = internal_employee_client.user
    user.is_accountant = True
    user.save()
    report = report_factory(user=user)
    url = reverse("report-bulk")

    data = {
        "data": {
            "type": "report-bulks",
            "id": None,
            "attributes": {"billed": True},
        }
    }

    response = internal_employee_client.post(url + "?editable=1", data)
    assert response.status_code == status.HTTP_204_NO_CONTENT

    report.refresh_from_db()
    assert report.billed


def test_report_update_billed_user(
    internal_employee_client,
    report_factory,
):
    report = report_factory()

    data = {
        "data": {
            "type": "reports",
            "id": report.id,
            "attributes": {"billed": 1},
        }
    }

    url = reverse("report-detail", args=[report.id])

    response = internal_employee_client.patch(url, data)
    assert response.status_code == status.HTTP_403_FORBIDDEN


@pytest.mark.parametrize(
    ("is_accountant", "expected"),
    [
        (True, status.HTTP_200_OK),
        (False, status.HTTP_400_BAD_REQUEST),
    ],
)
def test_report_set_billed_by_user(
    internal_employee_client,
    report_factory,
    is_accountant,
    expected,
):
    """Test that normal user may not bill report."""
    user = internal_employee_client.user
    if is_accountant:
        user.is_accountant = True
        user.save()
    report = report_factory(user=user)
    data = {
        "data": {
            "type": "reports",
            "id": report.id,
            "attributes": {"billed": 1},
        }
    }

    url = reverse("report-detail", args=[report.id])
    response = internal_employee_client.patch(url, data)
    assert response.status_code == expected


def test_report_update_billed(internal_employee_client, report_factory, task):
    user = internal_employee_client.user
    report = report_factory(user=user, billed=True)
    report.task.project.billed = True
    report.task.project.save()

    data = {
        "data": {
            "type": "reports",
            "id": report.id,
            "attributes": {"comment": "foobar"},
        }
    }

    url = reverse("report-detail", args=[report.id])
    response = internal_employee_client.patch(url, data)
    assert response.status_code == status.HTTP_200_OK

    report.refresh_from_db()
    assert report.billed

    data = {
        "data": {
            "type": "reports",
            "id": report.id,
            "relationships": {
                "project": {"data": {"type": "projects", "id": task.project.id}},
                "task": {"data": {"type": "tasks", "id": task.id}},
            },
        }
    }

    response = internal_employee_client.patch(url, data)
    assert response.status_code == status.HTTP_200_OK

    report.refresh_from_db()
    assert not report.billed


def test_report_update_bulk_billed(
    internal_employee_client,
    report_factory,
    customer: Customer,
    task_factory,
    project_assignee_factory,
):
    """Test that reports are automatically marked as billed when bulk-moved to a billed project."""
    user = internal_employee_client.user

    unbilled_task = task_factory(project__customer=customer, project__billed=False)
    billed_task = task_factory(project__customer=customer, project__billed=True)

    report: Report = report_factory(user=user, task=unbilled_task, billed=False)

    project_assignee_factory(user=user, project=unbilled_task.project, is_reviewer=True)
    url = reverse("report-bulk")

    data = {
        "data": {
            "type": "report-bulks",
            "id": None,
            "relationships": {
                "task": {"data": {"type": "tasks", "id": billed_task.pk}},
            },
        }
    }

    response = internal_employee_client.post(url, data, query_params={"editable": 1})
    assert response.status_code == status.HTTP_204_NO_CONTENT

    report.refresh_from_db()
    assert report.billed


def test_report_list_external_employee(
    external_employee_client, report_factory, task_assignee_factory
):
    user = external_employee_client.user
    report = report_factory(user=user, duration=timedelta(hours=1))
    task_assignee_factory(user=user, task=report.task, is_resource=True)
    report_factory.create_batch(4)
    url = reverse("report-list")

    response = external_employee_client.get(
        url,
        data={
            "date": report.date,
            "user": user.id,
            "task": report.task_id,
            "project": report.task.project_id,
            "customer": report.task.project.customer_id,
            "include": ("user,task,task.project,task.project.customer,verified_by"),
        },
    )

    assert response.status_code == status.HTTP_200_OK

    json = response.json()
    assert len(json["data"]) == 1
    assert json["data"][0]["id"] == str(report.id)
    assert json["meta"]["total-time"] == "01:00:00"


@pytest.mark.parametrize(
    ("is_assigned", "expected", "status_code"),
    [(True, 1, status.HTTP_200_OK), (False, 0, status.HTTP_403_FORBIDDEN)],
)
def test_report_list_no_employment(
    auth_client,
    report_factory,
    is_assigned,
    expected,
    status_code,
    customer_assignee_factory,
):
    user = auth_client.user
    report = report_factory(
        user=user, duration=timedelta(hours=1), task__project__customer_visible=True
    )
    if is_assigned:
        customer_assignee_factory(
            user=user, is_customer=True, customer=report.task.project.customer
        )
    report_factory.create_batch(4)

    url = reverse("report-list")

    response = auth_client.get(url)
    assert response.status_code == status_code

    json = response.json()
    if expected:
        assert len(json["data"]) == expected
        assert json["data"][0]["id"] == str(report.id)
        assert json["meta"]["total-time"] == "01:00:00"


@pytest.mark.parametrize(
    ("report_owner", "reviewer", "expected", "mail_count", "status_code"),
    [
        (True, True, False, 0, status.HTTP_400_BAD_REQUEST),
        (False, True, True, 1, status.HTTP_200_OK),
        (True, False, False, 0, status.HTTP_400_BAD_REQUEST),
        (False, False, False, 0, status.HTTP_403_FORBIDDEN),
    ],
)
def test_report_reject(
    internal_employee_client,
    report_owner,
    report_factory,
    reviewer,
    expected,
    status_code,
    mail_count,
    mailoutbox,
    project_assignee_factory,
    user_factory,
):
    user = internal_employee_client.user
    user2 = user_factory()
    report = report_factory(user=user2 if not report_owner else user)
    if reviewer:
        project_assignee_factory(
            user=user, is_reviewer=True, project=report.task.project
        )

    data = {
        "data": {
            "type": "reports",
            "id": report.id,
            "attributes": {"rejected": True},
        }
    }

    url = reverse("report-detail", args=[report.id])
    response = internal_employee_client.patch(url, data)
    assert response.status_code == status_code

    report.refresh_from_db()
    assert report.rejected == expected

    assert len(mailoutbox) == mail_count

    if mail_count:
        mail = mailoutbox[0]
        assert mail.to[0] == user2.email if not report_owner else user


def test_report_update_rejected_owner(
    internal_employee_client, report_factory, mailoutbox
):
    user = internal_employee_client.user
    report = report_factory(user=user, rejected=True)

    data = {
        "data": {
            "type": "reports",
            "id": report.id,
            "attributes": {
                "comment": "foobar",
                "rejected": True,
            },
        }
    }

    url = reverse("report-detail", args=[report.id])
    response = internal_employee_client.patch(url, data)
    assert response.status_code == status.HTTP_200_OK
    assert len(mailoutbox) == 0


def test_report_reject_multiple_notify(
    internal_employee_client,
    task: Task,
    project: Project,
    report_factory,
    user_factory,
    project_assignee_factory,
    mailoutbox,
):
    reviewer = internal_employee_client.user

    project_assignee_factory(user=reviewer, project=project, is_reviewer=True)

    user1, user2, user3 = user_factory.create_batch(3)
    report1_1 = report_factory(user=user1, task=task)
    report1_2 = report_factory(user=user1, task=task)
    report2 = report_factory(user=user2, task=task)
    report3 = report_factory(user=user3, task=task)

    url = reverse("report-bulk")

    data = {
        "data": {
            "type": "report-bulks",
            "id": None,
            "attributes": {"rejected": True, "review_comment": "why?"},
        }
    }

    params = {
        "editable": 1,
        "id": ",".join(str(r.id) for r in [report1_1, report1_2, report2, report3]),
    }
    response = internal_employee_client.post(url, data, query_params=params)
    assert response.status_code == status.HTTP_204_NO_CONTENT

    for report in [report1_1, report1_2, report2, report3]:
        report.refresh_from_db()
        assert report.rejected

    # every user received one mail
    assert len(mailoutbox) == 3
    assert all(True for mail in mailoutbox if len(mail.to) == 1)
    assert {mail.to[0] for mail in mailoutbox} == {
        user.email for user in [user1, user2, user3]
    }


def test_report_automatic_unreject(internal_employee_client, report_factory, task):
    user = internal_employee_client.user
    report = report_factory(user=user, rejected=True)

    data = {
        "data": {
            "type": "reports",
            "id": report.id,
            "attributes": {"comment": "foo bar"},
            "relationships": {
                "project": {"data": {"type": "projects", "id": task.project.id}},
                "task": {"data": {"type": "tasks", "id": task.id}},
            },
        }
    }

    url = reverse("report-detail", args=[report.id])
    response = internal_employee_client.patch(url, data)
    assert response.status_code == status.HTTP_200_OK

    report.refresh_from_db()
    assert not report.rejected


def test_report_bulk_automatic_unreject(
    internal_employee_client, user, report_factory, task: Task, project_assignee_factory
):
    reviewer = internal_employee_client.user

    report = report_factory(user=user, rejected=True, task__project=task.project)

    project_assignee_factory(
        user=reviewer, project=report.task.project, is_reviewer=True
    )

    url = reverse("report-bulk")

    data = {
        "data": {
            "type": "report-bulks",
            "id": None,
            "relationships": {
                "task": {"data": {"type": "tasks", "id": task.pk}},
            },
        }
    }

    params = {"editable": 1, "id": report.id}
    response = internal_employee_client.post(url, data, query_params=params)
    assert response.status_code == status.HTTP_204_NO_CONTENT

    report.refresh_from_db()
    assert not report.rejected


@pytest.mark.parametrize(
    ("is_external", "remaining_effort_active", "is_superuser", "expected"),
    [
        (True, True, False, status.HTTP_403_FORBIDDEN),
        (True, False, False, status.HTTP_403_FORBIDDEN),
        (False, True, False, status.HTTP_200_OK),
        (False, False, False, status.HTTP_200_OK),
        (False, False, True, status.HTTP_200_OK),
        (False, True, True, status.HTTP_200_OK),
    ],
)
def test_report_set_remaining_effort(
    auth_client,
    is_external,
    remaining_effort_active,
    expected,
    is_superuser,
    report_factory,
    employment_factory,
):
    user = auth_client.user
    employment_factory(user=user, is_external=is_external)
    report = report_factory(user=user)

    if remaining_effort_active:
        report.task.project.remaining_effort_tracking = True
        report.task.project.save()

    if is_superuser:
        user.is_superuser = True
        user.save()

    data = {
        "data": {
            "type": "reports",
            "id": report.id,
            "attributes": {
                "comment": "foo bar",
                "remaining_effort": "01:00:00",
            },
        }
    }

    url = reverse("report-detail", args=[report.id])

    response = auth_client.patch(url, data)
    assert response.status_code == expected


@pytest.mark.parametrize(("remaining_effort_active"), [True, False])
def test_report_create_remaining_effort(
    internal_employee_client,
    project_factory,
    task_factory,
    remaining_effort_active,
):
    user = internal_employee_client.user
    project = project_factory(
        billed=True, remaining_effort_tracking=remaining_effort_active
    )
    task = task_factory(project=project)

    data = {
        "data": {
            "type": "reports",
            "id": None,
            "attributes": {
                "comment": "foo",
                "duration": "00:15:00",
                "date": "2022-02-01",
                "remaining_effort": "01:00:00",
            },
            "relationships": {
                "task": {"data": {"type": "tasks", "id": task.id}},
            },
        }
    }

    url = reverse("report-list")

    response = internal_employee_client.post(url, data)
    assert response.status_code == status.HTTP_201_CREATED

    json = response.json()
    assert json["data"]["relationships"]["user"]["data"]["id"] == str(user.id)
    assert json["data"]["relationships"]["task"]["data"]["id"] == str(task.id)

    task.refresh_from_db()

    if remaining_effort_active:
        assert task.most_recent_remaining_effort == timedelta(hours=1)
        assert task.project.total_remaining_effort == timedelta(hours=1)
    else:
        assert task.most_recent_remaining_effort == timedelta(0)
        assert task.project.total_remaining_effort == timedelta(0)


def test_report_remaining_effort_total(
    internal_employee_client, report_factory, task_factory
):
    user = internal_employee_client.user
    report = report_factory(user=user)
    task_2 = task_factory(project=report.task.project)
    report_2 = report_factory(user=user, task=task_2)
    report.task.project.remaining_effort_tracking = True
    report.task.project.save()

    data = {
        "data": {
            "type": "reports",
            "id": report.id,
            "attributes": {
                "remaining_effort": "01:00:00",
            },
        }
    }

    url = reverse("report-detail", args=[report.id])

    response = internal_employee_client.patch(url, data)
    assert response.status_code == status.HTTP_200_OK

    report.task.refresh_from_db()
    assert report.task.most_recent_remaining_effort == timedelta(hours=1)
    assert report.task.project.total_remaining_effort == timedelta(hours=1)

    data = {
        "data": {
            "type": "reports",
            "id": report_2.id,
            "attributes": {
                "remaining_effort": "03:00:00",
            },
        }
    }

    url = reverse("report-detail", args=[report_2.id])

    response = internal_employee_client.patch(url, data)
    assert response.status_code == status.HTTP_200_OK

    task_2.refresh_from_db()
    assert task_2.most_recent_remaining_effort == timedelta(hours=3)
    assert task_2.project.total_remaining_effort == timedelta(hours=4)


def test_report_remaining_effort_update(
    internal_employee_client,
    report_factory,
):
    user = internal_employee_client.user
    report = report_factory(user=user, date="2022-02-01")
    report_2 = report_factory(user=user, task=report.task, date="2022-02-01")
    report.task.project.remaining_effort_tracking = True
    report.task.project.save()

    data = {
        "data": {
            "type": "reports",
            "id": report.id,
            "attributes": {
                "remaining_effort": "01:00:00",
            },
        }
    }

    url = reverse("report-detail", args=[report.id])

    response = internal_employee_client.patch(url, data)
    assert response.status_code == status.HTTP_200_OK

    report.task.refresh_from_db()
    assert report.task.most_recent_remaining_effort == timedelta(hours=1)
    assert report.task.project.total_remaining_effort == timedelta(hours=1)

    data = {
        "data": {
            "type": "reports",
            "id": report_2.id,
            "attributes": {
                "remaining_effort": "03:00:00",
            },
        }
    }

    url = reverse("report-detail", args=[report_2.id])

    response = internal_employee_client.patch(url, data)
    assert response.status_code == status.HTTP_200_OK

    report.task.refresh_from_db()
    assert report.task.most_recent_remaining_effort == timedelta(hours=3)
    assert report.task.project.total_remaining_effort == timedelta(hours=3)

    data = {
        "data": {
            "type": "reports",
            "id": report.id,
            "attributes": {
                "comment": "foo bar",
            },
        }
    }

    url = reverse("report-detail", args=[report.id])

    response = internal_employee_client.patch(url, data)
    assert response.status_code == status.HTTP_200_OK

    report.task.refresh_from_db()
    assert report.task.most_recent_remaining_effort == timedelta(hours=3)
    assert report.task.project.total_remaining_effort == timedelta(hours=3)


def test_report_list_filter_comment(
    internal_employee_client,
    report_factory,
):
    report_1 = report_factory(comment="review thing with Test User")
    report_2 = report_factory(comment="help Test User setup their laptop")
    report_3 = report_factory(comment="created LDAP account for Test User")
    report_factory(comment="nothing related to the other comments")

    url = reverse("report-list")

    response = internal_employee_client.get(
        url,
        data={
            "comment": "Test User",
            "ordering": "id",
        },
    )
    assert response.status_code == status.HTTP_200_OK
    json = response.json()
    assert len(json["data"]) == 3
    assert json["data"][0]["id"] == str(report_1.id)
    assert json["data"][1]["id"] == str(report_2.id)
    assert json["data"][2]["id"] == str(report_3.id)


def test_report_bulk_reject_requires_review_comment(
    internal_employee_client, user, report_factory, project_assignee_factory
):
    reviewer = internal_employee_client.user

    report = report_factory(user=user, rejected=False)

    project_assignee_factory(
        user=reviewer, project=report.task.project, is_reviewer=True
    )

    url = reverse("report-bulk")

    data = {
        "data": {
            "type": "report-bulks",
            "id": None,
            "attributes": {"rejected": True},
        }
    }

    params = {"editable": 1, "id": report.id}
    response = internal_employee_client.post(url, data, query_params=params)
    assert response.status_code == status.HTTP_400_BAD_REQUEST

    report.refresh_from_db()
    assert not report.rejected


def test_report_bulk_customer_change_requires_review_comment(
    internal_employee_client,
    user: User,
    report_factory,
    task: Task,
    project_assignee_factory,
):
    reviewer = internal_employee_client.user

    report = report_factory(user=user)

    assert report.task.project.customer != task.project.customer

    project_assignee_factory(
        user=reviewer, project=report.task.project, is_reviewer=True
    )

    url = reverse("report-bulk")

    data = {
        "data": {
            "type": "report-bulks",
            "id": None,
            "relationships": {
                "task": {"data": {"type": "tasks", "id": task.pk}},
            },
        }
    }

    params = {"editable": 1, "id": report.id}
    response = internal_employee_client.post(url, data, query_params=params)
    assert response.status_code == status.HTTP_400_BAD_REQUEST

    report.refresh_from_db()
    assert report.task != task


@pytest.mark.parametrize(
    (
        "updated_comment",
        "new_comment",
        "split_comment",
        "original_duration",
    ),
    [
        (
            "updated comment",
            "new_comment",
            "split comment",
            timedelta(hours=7, minutes=30),
        )
    ],
)
@pytest.mark.parametrize(
    (
        "updated_duration",
        "new_duration",
        "verified",
        "original_report_exists",
        "expected",
        "expected_error_string",
        "database_error",
    ),
    [
        # default
        (
            timedelta(hours=4),
            timedelta(hours=3, minutes=30),
            False,
            True,
            status.HTTP_200_OK,
            None,
            False,
        ),
        # missing field
        (
            None,
            timedelta(hours=3, minutes=30),
            False,
            True,
            status.HTTP_400_BAD_REQUEST,
            None,
            False,
        ),
        # verified original report
        (
            timedelta(hours=4),
            timedelta(hours=3, minutes=30),
            True,
            True,
            status.HTTP_403_FORBIDDEN,
            None,
            False,
        ),
        # durations do not match
        (
            timedelta(hours=5),
            timedelta(hours=3, minutes=30),
            False,
            True,
            status.HTTP_400_BAD_REQUEST,
            "Total split time must match the original report's duration.",
            False,
        ),
        # invalid duration
        (
            timedelta(hours=0),
            timedelta(hours=7, minutes=30),
            False,
            True,
            status.HTTP_400_BAD_REQUEST,
            "Durations of the original and second report have to be greater than 0.",
            False,
        ),
        # original report does not exist
        (
            timedelta(hours=4),
            timedelta(hours=3, minutes=30),
            False,
            False,
            status.HTTP_404_NOT_FOUND,
            None,
            False,
        ),
        # database rollback
        (
            timedelta(hours=4),
            timedelta(hours=3, minutes=30),
            False,
            True,
            status.HTTP_409_CONFLICT,
            None,
            True,
        ),
    ],
)
def test_report_split(
    internal_employee_client,
    report_factory,
    user_factory,
    task_factory,
    mocker,
    updated_comment,
    updated_duration,
    new_comment,
    new_duration,
    split_comment,
    verified,
    original_report_exists,
    original_duration,
    expected,
    expected_error_string,
    database_error,
    mailoutbox,
):
    reviewer = user_factory() if verified else None

    report = report_factory(
        user=internal_employee_client.user,
        duration=original_duration,
        verified_by=reviewer,
    )

    report_id = report.id if original_report_exists else (report.id + 9000)

    url = reverse("report-split", args=[report_id])

    updated_report_task, new_report_task = task_factory.create_batch(2)

    original_report_count = Report.objects.count()
    original_comment = report.comment
    original_task = report.task

    data = {
        "data": {
            "type": "split-reports",
            "attributes": {
                "comment": split_comment,
                "updated_original_report": {
                    "comment": updated_comment,
                    "duration": updated_duration,
                    "not_billable": True,
                    "review": False,
                    "task": {
                        "type": "tasks",
                        "id": updated_report_task.pk,
                    },
                },
                "second_report": {
                    "comment": new_comment,
                    "duration": new_duration,
                    "not_billable": False,
                    "review": True,
                    "task": {
                        "type": "tasks",
                        "id": new_report_task.pk,
                    },
                },
                "review-comment": "test",
            },
        }
    }

    if database_error:
        mocker.patch(
            "timed.tracking.models.Report.save", side_effect=[None, DatabaseError()]
        )

    response = internal_employee_client.post(url, data)
    assert response.status_code == expected

    if expected_error_string:
        assert response.json()["errors"][0]["detail"] == expected_error_string
        assert len(mailoutbox) == 0

    if response.status_code == status.HTTP_200_OK:
        report.refresh_from_db()
        assert report.comment == updated_comment
        assert report.duration == updated_duration
        assert report.task == updated_report_task
        assert Report.objects.count() == original_report_count + 1
        assert (
            Report.objects.filter(
                comment=new_comment, duration=new_duration, task=new_report_task
            ).count()
            == 1
        )
        assert len(mailoutbox) == 1

    else:
        assert report.comment == original_comment
        assert report.duration == original_duration
        assert report.task == original_task
        assert not Report.objects.filter(
            comment=new_comment, duration=new_duration, task=new_report_task
        ).exists()
        assert original_report_count == Report.objects.count()
        assert len(mailoutbox) == 0


@pytest.mark.parametrize(
    ("ids", "reviewer", "expected_status"),
    [
        (None, None, status.HTTP_200_OK),
        ("1", None, status.HTTP_200_OK),
        ("-1", None, status.HTTP_400_BAD_REQUEST),
        (None, "-1", status.HTTP_400_BAD_REQUEST),
        ("1,2", "0.5", status.HTTP_400_BAD_REQUEST),
        ("1,2.6", "1", status.HTTP_400_BAD_REQUEST),
    ],
)
def test_report_filters(
    internal_employee_client,
    snapshot,
    ids: str | None,
    reviewer: int | None,
    expected_status: int,
) -> None:
    params = {"id": ids, "reviewer": reviewer}
    params = {name: value for name, value in params.items() if value is not None}
    url = reverse("report-list")
    response = internal_employee_client.get(url, query_params=params)
    assert response.status_code == expected_status
    assert response.json() == snapshot


@pytest.mark.parametrize(
    (
        "is_owner",
        "is_reviewer_on_task_1",
        "is_reviewer_on_task_2",
        "expected_can_verify",
        "expected_count",
    ),
    [
        # can verify all reports, since user is reviewer on all tasks (is also owner on one of them)
        (True, True, True, True, 3),
        # can verify, since user is reviewer on one report (is also owner on that report)
        (True, True, False, True, 1),
        # can not verify, even though user is reviewer on some reports, user can edit all of the reports, but isn't reviewer on all of the reports
        (True, False, True, False, 3),
        # can not verify any reports, since user isn't reviewer on any of the reports (can edit since he is owner on one of them)
        (True, False, False, False, 1),
        # can verify all reports, since user is reviewer on all reports
        (False, True, True, True, 3),
        # can verify one of the reports, since user is reviewer on one report
        (False, True, False, True, 1),
        # can verify none of the reports, since user isn't reviewer on any of the reports
        (False, False, False, None, 0),
    ],
)
def test_report_intersection_can_verify(
    internal_employee_client,
    report_factory,
    project_factory,
    task_factory,
    task_assignee_factory,
    expected_can_verify,
    expected_count,
    is_owner,
    is_reviewer_on_task_1,
    is_reviewer_on_task_2,
):
    project = project_factory()
    task1, task2 = task_factory.create_batch(2, project=project)

    if is_reviewer_on_task_1:
        task_assignee_factory(
            user=internal_employee_client.user, task=task1, is_reviewer=True
        )

    if is_reviewer_on_task_2:
        task_assignee_factory(
            user=internal_employee_client.user, task=task2, is_reviewer=True
        )

    report1 = report_factory(task=task1)
    report2, report3 = report_factory.create_batch(2, task=task2)

    if is_owner:
        report1.user = internal_employee_client.user
        report1.save()

    ids = f"{report1.id},{report2.id},{report3.id}"

    url = reverse("report-intersection")
    response = internal_employee_client.get(
        url,
        data={
            "id": ids,
            "editable": 1,
            "customer": project.customer.id,
            "include": "task,customer,project",
        },
    )
    assert response.status_code == status.HTTP_200_OK

    json = response.json()

    assert json["meta"]["count"] == expected_count
    assert json["data"]["attributes"]["can-verify"] == expected_can_verify


def test_report_change_finished_report(
    internal_employee_client,
    report_factory,
    project_assignee_factory,
):
    comment = "test comment"
    user = internal_employee_client.user
    report = report_factory(user=user, billed=True, verified_by=user, comment=comment)
    project_assignee_factory(user=user, project=report.task.project, is_reviewer=True)

    url = reverse("report-bulk")

    data = {
        "data": {
            "type": "report-bulks",
            "id": None,
            "attributes": {"verified": True, "comment": "some comment"},
        }
    }

    response = internal_employee_client.post(
        url, data, query_params={"editable": 1, "id": report.id}
    )
    assert response.status_code == status.HTTP_204_NO_CONTENT
    report.refresh_from_db()
    assert report.comment == comment
    assert report.verified_by == user


def test_report_change_finished_reports(
    internal_employee_client,
    report_factory,
    project_assignee_factory,
):
    ids = []
    comment = "test comment"
    user = internal_employee_client.user
    reports = report_factory.create_batch(
        6, user=user, billed=True, verified_by=user, comment=comment
    )
    for r in reports:
        project_assignee_factory(user=user, project=r.task.project, is_reviewer=True)
        ids.append(str(r.id))

    url = reverse("report-bulk")

    data = {
        "data": {
            "type": "report-bulks",
            "attributes": {"verified": True, "comment": "some comment"},
        }
    }

    response = internal_employee_client.post(
        url,
        data,
        query_params={"editable": 1, "id": ",".join(ids)},
    )

    assert response.status_code == status.HTTP_204_NO_CONTENT
    for r in reports:
        r.refresh_from_db()
        assert r.comment == comment
        assert r.verified_by == user


@pytest.mark.parametrize("editable", ["1", "true", "TRUE"])
def test_report_update_bulk_accepts_parsed_editable_true(
    internal_employee_client,
    report_factory,
    editable,
):
    report = report_factory(user=internal_employee_client.user)
    url = reverse("report-bulk")

    data = {
        "data": {
            "type": "report-bulks",
            "id": None,
            "attributes": {"not_billable": True},
        }
    }

    response = internal_employee_client.post(
        url, data, query_params={"editable": editable}
    )
    assert response.status_code == status.HTTP_204_NO_CONTENT

    report.refresh_from_db()
    assert report.not_billable is True


def test_customer_can_only_see_customer_visible_reports(
    auth_client,
    customer_assignee_factory,
    project_factory,
    report_factory,
    customer,
):

    user: User = auth_client.user
    assignee = customer_assignee_factory(user=user, is_customer=True)
    other_customer, customer = customer, assignee.customer

    # check sanity
    assert user.get_active_employment() is None
    assert customer != other_customer
    assert Report.objects.filter(user=user).count() == 0

    # we create 3 projects
    # a `customer_visible` one owned by another customer
    # and a `visible` and not `visible` one on the customer itself
    projects = [
        project_factory(customer=other_customer, customer_visible=True),
        project_factory(customer=customer, customer_visible=True),
        project_factory(customer=customer, customer_visible=False),
    ]

    # we create the same amount of reports in all of them
    reports_per_project = 10
    for project in projects:
        report_factory.create_batch(reports_per_project, task__project=project)

    # sanity check again
    assert Report.objects.filter(user=user).count() == 0

    url = reverse("report-list")

    response = auth_client.get(url)
    assert response.status_code == status.HTTP_200_OK

    # customer can only see reports on their customer
    # that are marked as customer visible
    assert len(response.data) == reports_per_project

    # we update the "invisble" project on the customer to be customer visible
    project = Project.objects.get(customer=customer, customer_visible=False)
    project.customer_visible = True
    project.save()

    response = auth_client.get(url)
    assert response.status_code == status.HTTP_200_OK

    # customer can only see reports on their customer
    # that are marked as customer visible
    assert len(response.data) == reports_per_project * 2


@pytest.mark.parametrize(
    ("client", "has_employment", "expected_status"),
    [
        (lf("auth_client"), False, status.HTTP_403_FORBIDDEN),
        (lf("internal_employee_client"), True, status.HTTP_204_NO_CONTENT),
        (lf("external_employee_client"), True, status.HTTP_204_NO_CONTENT),
    ],
)
def test_report_bulk_edit_permissions(client, has_employment, expected_status):
    user = client.user
    employment = user.get_active_employment()

    assert (employment is not None) == has_employment

    url = reverse("report-bulk")
    data = {
        "data": {
            "type": "report-bulks",
            "id": None,
            "attributes": {"comment": "chungus"},
            "relationships": {},
        }
    }

    response = client.post(url, data=data, query_params={"editable": "1"})

    assert response.status_code == expected_status


def test_report_reject_own_report(internal_employee_client, report_factory, snapshot):
    user = internal_employee_client.user
    url = reverse("report-bulk")

    report = report_factory(user=user)

    data = {
        "data": {
            "type": "report-bulks",
            "attributes": {"rejected": True, "review-comment": "foobar"},
        }
    }

    response = internal_employee_client.post(
        url,
        data,
        query_params={"editable": 1, "id": report.id},
    )

    assert response.status_code == status.HTTP_400_BAD_REQUEST
    assert response.json()["errors"][0]["detail"] == snapshot
    report.refresh_from_db()
    assert report.rejected is False


def test_report_edit_verified_report_as_owner(
    internal_employee_client, report_factory, superadmin_client
):
    report = report_factory(
        user=internal_employee_client.user, verified_by=superadmin_client.user
    )

    url = reverse("report-bulk")

    data = {
        "data": {
            "type": "report-bulks",
            "attributes": {
                "rejected": True,
                "review-comment": "foobar",
            },
        }
    }

    response = internal_employee_client.post(
        url,
        data,
        query_params={"editable": 1, "id": report.id},
    )

    assert response.status_code == status.HTTP_204_NO_CONTENT
    report.refresh_from_db()
    assert report.rejected is False
    assert report.not_billable is False


def test_report_verify_rejected_report(
    internal_employee_client,
    report_factory,
    task_assignee_factory,
    snapshot,
):
    user = internal_employee_client.user
    report = report_factory(user=user, rejected=True)
    task_assignee_factory(task=report.task, user=user, is_reviewer=True)

    url = reverse("report-bulk")

    data = {
        "data": {
            "type": "report-bulks",
            "attributes": {
                "review-comment": "foobar",
                "verified": True,
            },
        }
    }

    response = internal_employee_client.post(
        url,
        data,
        query_params={"editable": 1, "id": report.id},
    )

    assert response.status_code == status.HTTP_400_BAD_REQUEST
    assert response.json()["errors"][0]["detail"] == snapshot
    report.refresh_from_db()
    assert report.rejected is True
    assert report.verified_by is None


def test_report_reject_verified_report(
    internal_employee_client, report_factory, task_assignee_factory
):
    user = internal_employee_client.user
    report = report_factory(user=user, verified_by=user)
    task_assignee_factory(task=report.task, user=user, is_reviewer=True)

    url = reverse("report-bulk")

    data = {
        "data": {
            "type": "report-bulks",
            "attributes": {
                "rejected": True,
                "review-comment": "foobar",
            },
        }
    }

    response = internal_employee_client.post(
        url,
        data,
        query_params={"editable": 1, "id": report.id},
    )

    assert response.status_code == status.HTTP_204_NO_CONTENT
    report.refresh_from_db()
    assert report.rejected is False
    assert report.verified_by == user


def test_report_set_not_billable_on_verified_report(
    internal_employee_client, report_factory, task_assignee_factory
):
    user = internal_employee_client.user
    report = report_factory(user=user, verified_by=user)
    task_assignee_factory(task=report.task, user=user, is_reviewer=True)

    url = reverse("report-bulk")

    data = {
        "data": {
            "type": "report-bulks",
            "attributes": {"not_billable": True},
        }
    }

    response = internal_employee_client.post(
        url,
        data,
        query_params={"editable": 1, "id": report.id},
    )

    assert response.status_code == status.HTTP_204_NO_CONTENT
    report.refresh_from_db()
    assert report.rejected is False
    assert report.verified_by == user


@pytest.mark.parametrize(
    ("client", "is_superuser", "expected_status"),
    [
        (lf("superadmin_client"), True, status.HTTP_204_NO_CONTENT),
        (lf("internal_employee_client"), False, status.HTTP_400_BAD_REQUEST),
    ],
)
def test_report_move_and_unverify_report(
    report_factory,
    task_factory,
    user_factory,
    employment_factory,
    client,
    is_superuser,
    expected_status,
    snapshot,
):
    reviewer = user_factory()
    if is_superuser:
        employment_factory(user=client.user)
    task1, task2 = task_factory.create_batch(2)
    report = report_factory(verified_by=reviewer, task=task1)

    url = reverse("report-bulk")

    data = {
        "data": {
            "type": "report-bulks",
            "id": None,
            "attributes": {"verified": False, "review-comment": "foobar"},
            "relationships": {
                "task": {"data": {"type": "tasks", "id": task2.pk}},
            },
        }
    }

    params = {"editable": 1, "id": report.id}

    response = client.post(
        url,
        data=data,
        query_params=params,
    )

    assert response.status_code == expected_status
    report.refresh_from_db()
    if is_superuser:
        assert report.task == task2
        assert report.verified_by is None
    else:
        assert response.json()["errors"][0]["detail"] == snapshot
        assert report.task == task1


@pytest.mark.parametrize(
    "can_edit_all",
    [True, False],
)
def test_report_can_edit_all_without_filter(
    internal_employee_client,
    report_factory,
    task_assignee_factory,
    can_edit_all,
    task_factory,
):
    t = task_factory()
    report_factory.create_batch(5, task=t)
    if can_edit_all:
        task_assignee_factory(
            task=t, user=internal_employee_client.user, is_reviewer=True
        )

    url = reverse("report-list")

    data = {
        "data": {
            "type": "report-bulks",
            "attributes": {"needs_review": True},
        }
    }

    response = internal_employee_client.get(
        url,
        data,
        query_params={"editable": 0, "task": t.id},
    )

    assert response.json()["meta"]["can-edit-all"] == can_edit_all


@pytest.mark.django_db
# positive and negative test, set current reviewer (report entry reviewer) as destination reviewer or not
@pytest.mark.parametrize(
    ("is_destination_reviewer", "expected"),
    [(True, status.HTTP_204_NO_CONTENT), (False, status.HTTP_400_BAD_REQUEST)],
)
# The endpoint should behave the same as long as verified is set (false or true)
@pytest.mark.parametrize(("verified_flag"), [True, False])
# The endpoint should check permissions on all of the three 'permission levels'
@pytest.mark.parametrize(("move_to"), ["customer", "project", "task"])
def test_report_move_and_verify(
    user: User,
    task: Task,
    report_factory,
    project_assignee_factory,
    internal_employee_client,
    customer_assignee_factory,
    task_assignee_factory,
    move_to,
    verified_flag,
    is_destination_reviewer,
    expected,
):
    reviewer = internal_employee_client.user
    report = report_factory(user=user)
    task_assignee_factory(user=reviewer, task=report.task, is_reviewer=True)

    original_report_task = report.task
    original_report_verified_by = report.verified_by

    if is_destination_reviewer:
        if move_to == "customer":
            customer_assignee_factory(
                user=reviewer, customer=task.project.customer, is_reviewer=True
            )
        if move_to == "project":
            project_assignee_factory(
                user=reviewer, project=task.project, is_reviewer=True
            )
        if move_to == "task":
            task_assignee_factory(user=reviewer, task=task, is_reviewer=True)

    url = reverse("report-bulk")

    data = {
        "data": {
            "type": "report-bulks",
            "id": None,
            "attributes": {
                "review-comment": "some review comment",
                "verified": verified_flag,
            },
            "relationships": {
                "task": {"data": {"type": "tasks", "id": task.pk}},
            },
        }
    }
    params = {"editable": 1, "reviewer": reviewer.id, "id": report.id}
    response = internal_employee_client.post(url, data, query_params=params)
    assert response.status_code == expected

    report.refresh_from_db()

    if is_destination_reviewer:
        verified_by = reviewer if verified_flag else None
        assert report.task == task
        assert report.verified_by == verified_by
    else:
        assert report.task == original_report_task
        assert report.verified_by == original_report_verified_by
