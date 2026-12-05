from django.test import TestCase
from rest_framework.test import APIClient
from rest_framework import status

from users.models import CustomUser, EmployeeProfile
from .models import Communication, DepartmentExtension


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def make_user(email, role='employee', department='Engineering', password='Pass1234!'):
    user = CustomUser.objects.create_user(
        email=email,
        password=password,
        first_name='Test',
        last_name='User',
    )
    EmployeeProfile.objects.create(
        user=user, role=role, is_approved=True, department=department
    )
    return user


# Announcement tests live in test_announcements.py


# ---------------------------------------------------------------------------
# DepartmentExtensionListCreateView — role guard
# ---------------------------------------------------------------------------

class DepartmentExtensionViewTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.employee = make_user('empext@test.com', role='employee')
        self.supervisor = make_user('supext@test.com', role='supervisor')
        self.url = '/api/information/directory/extensions/'

    def test_any_authenticated_user_can_list_extensions(self):
        DepartmentExtension.objects.create(department='IT', extension_code='200')
        self.client.force_authenticate(user=self.employee)
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)

    def test_employee_cannot_create_extension(self):
        self.client.force_authenticate(user=self.employee)
        response = self.client.post(self.url, {
            'department': 'Finance',
            'extension_code': '300',
        })
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_supervisor_can_create_extension(self):
        self.client.force_authenticate(user=self.supervisor)
        response = self.client.post(self.url, {
            'department': 'Finance',
            'extension_code': '300',
        })
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
