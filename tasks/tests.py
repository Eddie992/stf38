from django.test import TestCase
from rest_framework.test import APIClient
from rest_framework import status

from users.models import CustomUser, EmployeeProfile
from .models import Task


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def make_user(email, role='employee', password='Pass1234!'):
    user = CustomUser.objects.create_user(
        email=email,
        password=password,
        first_name='Test',
        last_name='User',
    )
    EmployeeProfile.objects.create(user=user, role=role, is_approved=True)
    return user


# ---------------------------------------------------------------------------
# Task visibility  (get_queryset rules)
# ---------------------------------------------------------------------------

class TaskVisibilityTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.emp_a = make_user('empa@test.com', role='employee')
        self.emp_b = make_user('empb@test.com', role='employee')
        self.supervisor = make_user('sup@test.com', role='supervisor')

        # emp_a's own personal task
        self.task_a = Task.objects.create(
            title='Emp A personal task', created_by=self.emp_a
        )
        # task assigned TO emp_a by supervisor
        self.task_assigned_a = Task.objects.create(
            title='Assigned to A', created_by=self.supervisor, assigned_to=self.emp_a
        )
        # emp_b's own personal task (emp_a must not see this)
        self.task_b = Task.objects.create(
            title='Emp B personal task', created_by=self.emp_b
        )

    def test_employee_sees_own_and_assigned_tasks_only(self):
        self.client.force_authenticate(user=self.emp_a)
        response = self.client.get('/api/tasks/')

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        titles = [t['title'] for t in response.data['results']]
        self.assertIn('Emp A personal task', titles)
        self.assertIn('Assigned to A', titles)
        self.assertNotIn('Emp B personal task', titles)

    def test_supervisor_sees_all_tasks(self):
        self.client.force_authenticate(user=self.supervisor)
        response = self.client.get('/api/tasks/')

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        titles = [t['title'] for t in response.data['results']]
        self.assertIn('Emp A personal task', titles)
        self.assertIn('Emp B personal task', titles)
        self.assertIn('Assigned to A', titles)

    def test_unauthenticated_cannot_list(self):
        response = self.client.get('/api/tasks/')
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)


# ---------------------------------------------------------------------------
# Task creation — assignment rules
# ---------------------------------------------------------------------------

class TaskCreateTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.employee = make_user('emp@test.com', role='employee')
        self.supervisor = make_user('sup@test.com', role='supervisor')
        self.other = make_user('other@test.com', role='employee')

    def test_employee_creates_personal_task(self):
        self.client.force_authenticate(user=self.employee)
        response = self.client.post('/api/tasks/', {
            'title': 'My personal task',
            'status': 'in_progress',
        })
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        task = Task.objects.get(title='My personal task')
        self.assertEqual(task.created_by, self.employee)
        self.assertIsNone(task.assigned_to)

    def test_employee_cannot_assign_task_to_others(self):
        # Even if an employee sends assigned_to, it should be forced to None
        self.client.force_authenticate(user=self.employee)
        response = self.client.post('/api/tasks/', {
            'title': 'Try to assign',
            'status': 'in_progress',
            'assigned_to': self.other.id,
        })
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        task = Task.objects.get(title='Try to assign')
        # Assignment must be stripped — employees can only have personal tasks
        self.assertIsNone(task.assigned_to)

    def test_supervisor_can_assign_task_to_employee(self):
        self.client.force_authenticate(user=self.supervisor)
        response = self.client.post('/api/tasks/', {
            'title': 'Supervisor assignment',
            'status': 'in_progress',
            'assigned_to': self.employee.id,
        })
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        task = Task.objects.get(title='Supervisor assignment')
        self.assertEqual(task.assigned_to, self.employee)
        self.assertEqual(task.created_by, self.supervisor)


# ---------------------------------------------------------------------------
# Custom actions: my_tasks, assigned_to_me, assigned_by_me
# ---------------------------------------------------------------------------

class TaskCustomActionsTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.employee = make_user('emp2@test.com', role='employee')
        self.supervisor = make_user('sup2@test.com', role='supervisor')
        self.other_emp = make_user('other2@test.com', role='employee')

        # Personal task (no assignee)
        self.personal = Task.objects.create(
            title='Personal', created_by=self.employee
        )
        # Assigned TO employee by supervisor
        self.assigned_in = Task.objects.create(
            title='Assigned to emp', created_by=self.supervisor, assigned_to=self.employee
        )
        # Supervisor assigns to other_emp (sup's "assigned_by_me")
        self.assigned_out = Task.objects.create(
            title='Sup assigned out', created_by=self.supervisor, assigned_to=self.other_emp
        )

    def test_my_tasks_returns_personal_tasks_only(self):
        self.client.force_authenticate(user=self.employee)
        response = self.client.get('/api/tasks/my_tasks/')

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        titles = [t['title'] for t in response.data]
        self.assertIn('Personal', titles)
        self.assertNotIn('Assigned to emp', titles)

    def test_assigned_to_me_returns_tasks_assigned_to_user(self):
        self.client.force_authenticate(user=self.employee)
        response = self.client.get('/api/tasks/assigned_to_me/')

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        titles = [t['title'] for t in response.data]
        self.assertIn('Assigned to emp', titles)
        self.assertNotIn('Personal', titles)

    def test_assigned_by_me_returns_tasks_supervisor_assigned_out(self):
        self.client.force_authenticate(user=self.supervisor)
        response = self.client.get('/api/tasks/assigned_by_me/')

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        titles = [t['title'] for t in response.data]
        self.assertIn('Sup assigned out', titles)
        self.assertIn('Assigned to emp', titles)

    def test_assigned_by_me_excludes_personal_tasks(self):
        self.client.force_authenticate(user=self.supervisor)
        response = self.client.get('/api/tasks/assigned_by_me/')

        titles = [t['title'] for t in response.data]
        # Supervisor has no personal tasks (all have assigned_to set)
        # The personal task belongs to employee, not supervisor — won't appear
        self.assertNotIn('Personal', titles)


# ---------------------------------------------------------------------------
# Task status transitions (model-level)
# ---------------------------------------------------------------------------

class TaskModelTests(TestCase):
    def setUp(self):
        self.user = make_user('model@test.com')

    def test_completed_date_set_when_status_done(self):
        task = Task.objects.create(
            title='Complete me', created_by=self.user, status=Task.STATUS_IN_PROGRESS
        )
        self.assertIsNone(task.completed_date)

        task.status = Task.STATUS_DONE
        task.save()
        task.refresh_from_db()
        self.assertIsNotNone(task.completed_date)

    def test_completed_date_cleared_when_status_reverted(self):
        task = Task.objects.create(
            title='Revert me', created_by=self.user, status=Task.STATUS_DONE
        )
        task.refresh_from_db()
        self.assertIsNotNone(task.completed_date)

        task.status = Task.STATUS_IN_PROGRESS
        task.save()
        task.refresh_from_db()
        self.assertIsNone(task.completed_date)
