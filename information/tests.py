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


# ---------------------------------------------------------------------------
# CommunicationListCreateView — GET (filtering)
# ---------------------------------------------------------------------------

class CommunicationListViewTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.eng_user = make_user('eng@test.com', department='Engineering')
        self.hr_user = make_user('hr@test.com', department='HR')
        self.supervisor = make_user('sup@test.com', role='supervisor', department='Engineering')

        # Company-wide (everyone sees it)
        self.company_comm = Communication.objects.create(
            title='Company Announcement',
            body='All staff',
            scope=Communication.SCOPE_COMPANY,
            department=None,
            author=self.supervisor,
        )
        # Engineering-only
        self.eng_comm = Communication.objects.create(
            title='Engineering Update',
            body='Eng only',
            scope=Communication.SCOPE_DEPARTMENT,
            department='Engineering',
            author=self.supervisor,
        )
        # HR-only
        self.hr_comm = Communication.objects.create(
            title='HR Notice',
            body='HR only',
            scope=Communication.SCOPE_DEPARTMENT,
            department='HR',
            author=self.hr_user,
        )

    def test_engineering_user_sees_company_and_own_dept(self):
        self.client.force_authenticate(user=self.eng_user)
        response = self.client.get('/api/information/communications/')

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        titles = [c['title'] for c in response.data]
        self.assertIn('Company Announcement', titles)
        self.assertIn('Engineering Update', titles)
        self.assertNotIn('HR Notice', titles)

    def test_hr_user_does_not_see_engineering_comms(self):
        self.client.force_authenticate(user=self.hr_user)
        response = self.client.get('/api/information/communications/')

        titles = [c['title'] for c in response.data]
        self.assertIn('HR Notice', titles)
        self.assertNotIn('Engineering Update', titles)

    def test_unauthenticated_cannot_list(self):
        response = self.client.get('/api/information/communications/')
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)


# ---------------------------------------------------------------------------
# CommunicationListCreateView — POST (permission rules)
# ---------------------------------------------------------------------------

class CommunicationCreateViewTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.employee = make_user('emp@test.com', role='employee', department='Engineering')
        self.supervisor = make_user('sup@test.com', role='supervisor', department='Engineering')

    def test_employee_can_create_department_scoped(self):
        self.client.force_authenticate(user=self.employee)
        response = self.client.post('/api/information/communications/', {
            'title': 'Team Lunch',
            'body': 'Friday at noon',
            'scope': Communication.SCOPE_DEPARTMENT,
        })
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        comm = Communication.objects.get(title='Team Lunch')
        # Department should be auto-filled from author's profile
        self.assertEqual(comm.department, 'Engineering')

    def test_employee_cannot_create_company_wide(self):
        self.client.force_authenticate(user=self.employee)
        response = self.client.post('/api/information/communications/', {
            'title': 'Unauthorized Blast',
            'body': 'Should fail',
            'scope': Communication.SCOPE_COMPANY,
        })
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_supervisor_can_create_company_wide(self):
        self.client.force_authenticate(user=self.supervisor)
        response = self.client.post('/api/information/communications/', {
            'title': 'Company-Wide Notice',
            'body': 'From supervisor',
            'scope': Communication.SCOPE_COMPANY,
        })
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        comm = Communication.objects.get(title='Company-Wide Notice')
        # Company-wide → department should be None
        self.assertIsNone(comm.department)


# ---------------------------------------------------------------------------
# CommunicationDetailView — PUT / DELETE permissions
# ---------------------------------------------------------------------------

class CommunicationDetailViewTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.author = make_user('author@test.com', role='employee', department='Engineering')
        self.other = make_user('other@test.com', role='employee', department='Engineering')
        self.admin = make_user('admin@test.com', role='admin', department='Engineering')

        self.comm = Communication.objects.create(
            title='Original Title',
            body='Body text',
            scope=Communication.SCOPE_DEPARTMENT,
            department='Engineering',
            author=self.author,
        )

    def _url(self, pk):
        return f'/api/information/communications/{pk}/'

    def test_author_can_edit_own_communication(self):
        self.client.force_authenticate(user=self.author)
        response = self.client.put(self._url(self.comm.pk), {
            'title': 'Updated Title',
            'body': 'Updated body',
            'scope': Communication.SCOPE_DEPARTMENT,
        })
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.comm.refresh_from_db()
        self.assertEqual(self.comm.title, 'Updated Title')

    def test_non_author_cannot_edit(self):
        self.client.force_authenticate(user=self.other)
        response = self.client.put(self._url(self.comm.pk), {
            'title': 'Hacked Title',
            'body': 'Hacked',
            'scope': Communication.SCOPE_DEPARTMENT,
        })
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_admin_can_edit_any_communication(self):
        self.client.force_authenticate(user=self.admin)
        response = self.client.put(self._url(self.comm.pk), {
            'title': 'Admin Edit',
            'body': 'Admin body',
            'scope': Communication.SCOPE_DEPARTMENT,
        })
        self.assertEqual(response.status_code, status.HTTP_200_OK)

    def test_author_can_delete_own_communication(self):
        self.client.force_authenticate(user=self.author)
        response = self.client.delete(self._url(self.comm.pk))
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertFalse(Communication.objects.filter(pk=self.comm.pk).exists())

    def test_non_author_cannot_delete(self):
        self.client.force_authenticate(user=self.other)
        response = self.client.delete(self._url(self.comm.pk))
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
        self.assertTrue(Communication.objects.filter(pk=self.comm.pk).exists())

    def test_put_scope_change_to_company_clears_department(self):
        # Author is a supervisor so they can change to company scope
        supervisor = make_user('sup2@test.com', role='supervisor', department='Engineering')
        comm = Communication.objects.create(
            title='Dept Comm',
            body='Dept',
            scope=Communication.SCOPE_DEPARTMENT,
            department='Engineering',
            author=supervisor,
        )
        self.client.force_authenticate(user=supervisor)
        response = self.client.put(f'/api/information/communications/{comm.pk}/', {
            'title': 'Now Company-Wide',
            'body': 'Dept',
            'scope': Communication.SCOPE_COMPANY,
        })
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        comm.refresh_from_db()
        self.assertIsNone(comm.department)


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
