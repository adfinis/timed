"""Tests for the tasks endpoint."""

from datetime import date, timedelta

import pytest
from django.urls import reverse
from rest_framework import status

from timed.projects.serializers import TaskSerializer


def test_task_list_not_archived(internal_employee_client, task_factory):
    task = task_factory(archived=False)
    task_factory(archived=True)
    url = reverse("task-list")

    response = internal_employee_client.get(url, data={"archived": 0})
    assert response.status_code == status.HTTP_200_OK

    json = response.json()
    assert len(json["data"]) == 1
    assert json["data"][0]["id"] == str(task.id)


def test_task_my_most_frequent(internal_employee_client, task_factory, report_factory):
    user = internal_employee_client.user
    tasks = task_factory.create_batch(6)

    report_date = date.today() - timedelta(days=20)
    old_report_date = date.today() - timedelta(days=90)

    # tasks[0] should appear as most frequently used task
    report_factory.create_batch(5, date=report_date, user=user, task=tasks[0])
    # tasks[1] should appear as secondly most frequently used task
    report_factory.create_batch(4, date=report_date, user=user, task=tasks[1])
    # tasks[2] should not appear in result, as too far in the past
    report_factory.create_batch(4, date=old_report_date, user=user, task=tasks[2])
    # tasks[3] should not appear in result, as project is archived
    tasks[3].project.archived = True
    tasks[3].project.save()
    report_factory.create_batch(4, date=report_date, user=user, task=tasks[3])
    # tasks[4] should not appear in result, as task is archived
    tasks[4].archived = True
    tasks[4].save()
    report_factory.create_batch(4, date=report_date, user=user, task=tasks[4])

    url = reverse("task-list")

    response = internal_employee_client.get(url, {"my_most_frequent": "10"})
    assert response.status_code == status.HTTP_200_OK

    data = response.json()["data"]
    assert len(data) == 2
    assert data[0]["id"] == str(tasks[0].id)
    assert data[1]["id"] == str(tasks[1].id)


def test_task_detail(internal_employee_client, task):
    url = reverse("task-detail", args=[task.id])

    response = internal_employee_client.get(url)
    assert response.status_code == status.HTTP_200_OK


@pytest.mark.parametrize(
    (
        "project_assignee__is_resource",
        "project_assignee__is_manager",
        "project_assignee__is_reviewer",
        "customer_assignee__is_manager",
        "expected",
    ),
    [
        (True, False, False, False, status.HTTP_403_FORBIDDEN),
        (False, True, False, False, status.HTTP_201_CREATED),
        (False, False, True, False, status.HTTP_403_FORBIDDEN),
        (False, False, False, True, status.HTTP_201_CREATED),
    ],
)
def test_task_create(
    internal_employee_client, project, project_assignee, customer_assignee, expected
):
    user = internal_employee_client.user
    project_assignee.user = user
    project_assignee.save()
    if customer_assignee.is_manager:
        customer_assignee.customer = project.customer
        customer_assignee.user = user
        customer_assignee.save()

    url = reverse("task-list")

    data = {
        "data": {
            "attributes": {"name": "test task"},
            "relationships": {
                "project": {"data": {"type": "projects", "id": project.pk}}
            },
            "type": "tasks",
        }
    }
    response = internal_employee_client.post(url, data=data)
    assert response.status_code == expected


def test_task_create_manager_of_other_project(
    internal_employee_client, project_factory, project_assignee_factory
):
    """A manager of an unrelated project may not create tasks on other projects.

    Being a manager anywhere grants create permission at the view level, but
    the serializer additionally verifies the user manages the *target*
    project, so this must fail with a validation error.
    """
    user = internal_employee_client.user
    other_project = project_factory()
    project_assignee_factory(user=user, project=other_project, is_manager=True)

    target_project = project_factory()

    url = reverse("task-list")
    data = {
        "data": {
            "attributes": {"name": "test task"},
            "relationships": {
                "project": {"data": {"type": "projects", "id": target_project.pk}}
            },
            "type": "tasks",
        }
    }
    response = internal_employee_client.post(url, data=data)
    assert response.status_code == status.HTTP_400_BAD_REQUEST
    assert (
        response.json()["errors"][0]["detail"]
        == "You don't have the permission to create this task"
    )


@pytest.mark.parametrize(
    (
        "task_assignee__is_resource",
        "task_assignee__is_manager",
        "task_assignee__is_reviewer",
        "project_assignee__is_reviewer",
        "project_assignee__is_manager",
        "different_project",
        "expected",
    ),
    [
        (True, False, False, False, False, False, status.HTTP_403_FORBIDDEN),
        (False, True, False, False, False, False, status.HTTP_200_OK),
        (False, False, True, False, False, False, status.HTTP_403_FORBIDDEN),
        (False, False, False, True, False, False, status.HTTP_403_FORBIDDEN),
        (False, False, False, False, True, False, status.HTTP_200_OK),
        (False, False, False, False, True, True, status.HTTP_403_FORBIDDEN),
        (False, False, False, False, False, False, status.HTTP_403_FORBIDDEN),
    ],
)
def test_task_update(
    auth_client,
    task,
    task_assignee,
    project_assignee,
    different_project,
    expected,
    employment_factory,
    project_factory,
):
    user = auth_client.user
    employment_factory(user=user)
    task_assignee.task = task
    task_assignee.user = user
    task_assignee.save()
    if different_project:
        project = project_factory()
        project_assignee.project = project
    project_assignee.user = user
    project_assignee.save()

    data = {
        "data": {
            "type": "tasks",
            "id": task.id,
            "attributes": {"name": "Test Task"},
        }
    }

    url = reverse("task-detail", args=[task.id])

    response = auth_client.patch(url, data)
    assert response.status_code == expected


def test_task_serializer_update_no_permission(db, rf, task, user_factory):  # noqa: ARG001
    """A user without manager rights on the task may not update it.

    The view's object-level permission check already enforces the same
    condition the serializer checks here, so this branch of
    ``TaskSerializer.validate`` can't be reached through the API and is
    exercised directly instead.
    """
    request = rf.patch("/")
    request.user = user_factory()

    serializer = TaskSerializer(
        instance=task,
        data={"name": "Test Task"},
        partial=True,
        context={"request": request},
    )

    assert not serializer.is_valid()
    assert (
        serializer.errors["non_field_errors"][0]
        == "You don't have the permission to update this task"
    )


@pytest.mark.parametrize(
    (
        "project_assignee__is_resource",
        "project_assignee__is_manager",
        "project_assignee__is_reviewer",
        "expected",
    ),
    [
        (True, False, False, status.HTTP_403_FORBIDDEN),
        (False, True, False, status.HTTP_204_NO_CONTENT),
        (False, False, True, status.HTTP_403_FORBIDDEN),
    ],
)
def test_task_delete(auth_client, task, project_assignee, expected, employment_factory):
    user = auth_client.user
    project_assignee.project = task.project
    project_assignee.user = user
    project_assignee.save()
    employment_factory(user=user)

    url = reverse("task-detail", args=[task.id])

    response = auth_client.delete(url)
    assert response.status_code == expected


def test_task_detail_no_reports(internal_employee_client, task):
    url = reverse("task-detail", args=[task.id])

    res = internal_employee_client.get(url)

    assert res.status_code == status.HTTP_200_OK

    json = res.json()
    assert json["meta"]["spent-time"] == "00:00:00"
    assert json["meta"]["spent-billable"] == "00:00:00"


def test_task_detail_with_reports(internal_employee_client, task, report_factory):
    report_factory.create_batch(5, task=task, duration=timedelta(minutes=30))

    url = reverse("task-detail", args=[task.id])

    res = internal_employee_client.get(url)

    assert res.status_code == status.HTTP_200_OK

    json = res.json()
    assert json["meta"]["spent-time"] == "02:30:00"
    assert json["meta"]["spent-billable"] == "02:30:00"


@pytest.mark.parametrize(("is_assigned", "expected"), [(True, 1), (False, 0)])
def test_task_list_external_employee(
    external_employee_client, is_assigned, expected, task_factory
):
    task_factory.create_batch(4)
    task = task_factory()
    if is_assigned:
        task.assignees.add(external_employee_client.user)

    url = reverse("task-list")

    response = external_employee_client.get(url)
    assert response.status_code == status.HTTP_200_OK

    json = response.json()
    assert len(json["data"]) == expected


@pytest.mark.parametrize(
    ("is_customer", "customer_visible", "expected"),
    [
        (True, True, 1),
        (True, False, 0),
        (False, False, 0),
        (False, True, 0),
    ],
)
def test_task_list_no_employment(
    auth_client,
    is_customer,
    customer_visible,
    expected,
    customer_assignee_factory,
    task_factory,
):
    task_factory.create_batch(4)
    task = task_factory()
    if is_customer:
        customer_assignee_factory(
            user=auth_client.user, is_customer=True, customer=task.project.customer
        )
    if customer_visible:
        task.project.customer_visible = True
        task.project.save()

    url = reverse("task-list")

    response = auth_client.get(url)
    assert response.status_code == status.HTTP_200_OK

    json = response.json()
    assert len(json["data"]) == expected


def test_task_multi_number_value_filter(internal_employee_client, task_factory):
    task1, task2, *_ = task_factory.create_batch(4)

    url = reverse("task-list")

    response = internal_employee_client.get(
        url, {"project": (",").join([str(task1.project.id), str(task2.project.id)])}
    )
    assert response.status_code == status.HTTP_200_OK

    json = response.json()
    assert len(json["data"]) == 2


def test_task_detail_spent_billable(internal_employee_client, task, report_factory):
    report_factory(task=task, duration=timedelta(minutes=30), not_billable=True)

    url = reverse("task-detail", args=[task.id])

    res = internal_employee_client.get(url)

    assert res.status_code == status.HTTP_200_OK

    json = res.json()
    assert json["meta"]["spent-time"] == "00:30:00"
    assert json["meta"]["spent-billable"] == "00:00:00"


@pytest.mark.parametrize(
    ("archived", "expected"),
    [
        (False, status.HTTP_200_OK),
        (True, status.HTTP_400_BAD_REQUEST),
    ],
)
@pytest.mark.parametrize("is_superuser", [False, True])
def test_task_update_archived_project(
    internal_employee_client,
    task_factory,
    project_assignee_factory,
    archived,
    expected,
    is_superuser,
):
    user = internal_employee_client.user
    user.is_superuser = is_superuser
    user.save(update_fields=["is_superuser"])

    task = task_factory(project__archived=archived)
    project_assignee_factory(
        user=internal_employee_client.user,
        project=task.project,
        is_manager=True,
    )

    original_name = task.name
    url = reverse("task-detail", args=[task.id])

    response = internal_employee_client.patch(
        url,
        {
            "data": {
                "type": "tasks",
                "id": task.id,
                "attributes": {"name": "Updated task"},
            }
        },
    )

    assert response.status_code == expected

    task.refresh_from_db()
    assert task.name == (original_name if archived else "Updated task")


def test_task_create_archived_project(
    internal_employee_client,
    project_factory,
    project_assignee_factory,
):
    project = project_factory(archived=True)
    project_assignee_factory(
        user=internal_employee_client.user,
        project=project,
        is_manager=True,
    )

    response = internal_employee_client.post(
        reverse("task-list"),
        {
            "data": {
                "type": "tasks",
                "attributes": {"name": "New task"},
                "relationships": {
                    "project": {"data": {"type": "projects", "id": project.pk}}
                },
            }
        },
    )

    assert response.status_code == status.HTTP_400_BAD_REQUEST
    assert not project.tasks.exists()


def test_task_move_to_archived_project(
    internal_employee_client,
    task_factory,
    project_factory,
    project_assignee_factory,
):
    task = task_factory()
    target_project = project_factory(archived=True)
    original_project_id = task.project_id

    for project in (task.project, target_project):
        project_assignee_factory(
            user=internal_employee_client.user,
            project=project,
            is_manager=True,
        )

    response = internal_employee_client.patch(
        reverse("task-detail", args=[task.pk]),
        {
            "data": {
                "type": "tasks",
                "id": task.pk,
                "relationships": {
                    "project": {"data": {"type": "projects", "id": target_project.pk}}
                },
            }
        },
    )

    assert response.status_code == status.HTTP_400_BAD_REQUEST

    task.refresh_from_db()
    assert task.project_id == original_project_id
