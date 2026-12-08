from django.core.cache import cache
from django.test import TestCase
from rest_framework.test import APIClient
from rest_framework import status

from .models import CustomUser, EmployeeProfile


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def make_user(email, password='Pass1234!', role='employee', is_approved=True):
    user = CustomUser.objects.create_user(
        email=email,
        password=password,
        first_name='Test',
        last_name='User',
    )
    EmployeeProfile.objects.create(user=user, role=role, is_approved=is_approved)
    return user


# ---------------------------------------------------------------------------
# UserRegistrationView
# ---------------------------------------------------------------------------

class UserRegistrationViewTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.url = '/api/user/register/'
        # Throttle counters live in the cache and outlast a test; start each test fresh.
        cache.clear()

    def test_registration_success(self):
        response = self.client.post(self.url, {
            'email': 'newuser@test.com',
            'password': 'StrongPass1!',
            'password2': 'StrongPass1!',
            'first_name': 'Alice',
            'last_name': 'Smith',
        })
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertIn('user', response.data)
        self.assertTrue(CustomUser.objects.filter(email='newuser@test.com').exists())
        # Profile should be created automatically
        user = CustomUser.objects.get(email='newuser@test.com')
        self.assertTrue(hasattr(user, 'employee_profile'))

    def test_registration_password_mismatch(self):
        response = self.client.post(self.url, {
            'email': 'mismatch@test.com',
            'password': 'StrongPass1!',
            'password2': 'DifferentPass1!',
            'first_name': 'Bob',
            'last_name': 'Jones',
        })
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_registration_duplicate_email(self):
        make_user('existing@test.com')
        response = self.client.post(self.url, {
            'email': 'existing@test.com',
            'password': 'StrongPass1!',
            'password2': 'StrongPass1!',
            'first_name': 'Dupe',
            'last_name': 'User',
        })
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_registration_missing_required_fields(self):
        response = self.client.post(self.url, {
            'email': 'incomplete@test.com',
        })
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)


# ---------------------------------------------------------------------------
# LoginView
# ---------------------------------------------------------------------------

class LoginViewTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.url = '/api/user/login/'
        # Throttle counters live in the cache and outlast a test; start each test fresh.
        cache.clear()
        self.user = make_user('login@test.com', password='Pass1234!')

    def test_login_success(self):
        response = self.client.post(self.url, {
            'email': 'login@test.com',
            'password': 'Pass1234!',
        })
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIn('access', response.data)
        self.assertIn('refresh', response.data)
        self.assertIn('user', response.data)

    def test_login_wrong_password(self):
        response = self.client.post(self.url, {
            'email': 'login@test.com',
            'password': 'WrongPass!',
        })
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)
        self.assertIn('error', response.data)

    def test_login_nonexistent_user(self):
        response = self.client.post(self.url, {
            'email': 'ghost@test.com',
            'password': 'Pass1234!',
        })
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_login_missing_fields(self):
        response = self.client.post(self.url, {'email': 'login@test.com'})
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)


# ---------------------------------------------------------------------------
# UserDetailView  — IDOR guard (S2)
# ---------------------------------------------------------------------------

class UserDetailViewTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.user = make_user('user@test.com', role='employee')
        self.other = make_user('other@test.com', role='employee')
        self.admin = make_user('admin@test.com', role='admin')

    def _url(self, user_id):
        return f'/api/user/getuser/{user_id}/'

    def test_user_can_get_own_profile(self):
        self.client.force_authenticate(user=self.user)
        response = self.client.get(self._url(self.user.id))
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data['email'], self.user.email)

    def test_employee_cannot_get_other_users_profile(self):
        self.client.force_authenticate(user=self.user)
        response = self.client.get(self._url(self.other.id))
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_admin_can_get_any_profile(self):
        self.client.force_authenticate(user=self.admin)
        response = self.client.get(self._url(self.user.id))
        self.assertEqual(response.status_code, status.HTTP_200_OK)

    def test_employee_cannot_delete_other_user(self):
        self.client.force_authenticate(user=self.user)
        response = self.client.delete(self._url(self.other.id))
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_user_can_delete_own_account(self):
        self.client.force_authenticate(user=self.user)
        response = self.client.delete(self._url(self.user.id))
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertFalse(CustomUser.objects.filter(id=self.user.id).exists())

    def test_unauthenticated_cannot_access(self):
        response = self.client.get(self._url(self.user.id))
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)


# ---------------------------------------------------------------------------
# UserProfileUpdateView  — admin self-promotion blocked (S1)
# ---------------------------------------------------------------------------

class UserProfileUpdateViewTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.url = '/api/user/profile/'

    def test_admin_role_self_assignment_blocked(self):
        user = make_user('selfpromo@test.com', role='employee')
        self.client.force_authenticate(user=user)

        response = self.client.put(self.url, {'role': 'admin'})

        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
        self.assertIn('Admin role cannot be self-assigned', response.data['error'])
        # Role must remain unchanged in the database
        user.employee_profile.refresh_from_db()
        self.assertEqual(user.employee_profile.role, 'employee')

    def test_employee_can_update_to_supervisor(self):
        user = make_user('tosup@test.com', role='employee')
        self.client.force_authenticate(user=user)

        response = self.client.put(self.url, {'role': 'supervisor'})

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        user.employee_profile.refresh_from_db()
        self.assertEqual(user.employee_profile.role, 'supervisor')
        # Supervisors are auto-approved
        self.assertTrue(user.employee_profile.is_approved)

    def test_employee_role_update_sets_pending(self):
        # Changing to employee role should set is_approved=False
        user = make_user('pending@test.com', role='supervisor', is_approved=True)
        self.client.force_authenticate(user=user)

        response = self.client.put(self.url, {'role': 'employee'})

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        user.employee_profile.refresh_from_db()
        self.assertFalse(user.employee_profile.is_approved)

    def test_unauthenticated_cannot_update_profile(self):
        response = self.client.put(self.url, {'role': 'supervisor'})
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)


# ---------------------------------------------------------------------------
# PendingSubordinatesView  — role guard
# ---------------------------------------------------------------------------

class PendingSubordinatesViewTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.url = '/api/user/supervisors/pending/'

    def test_employee_cannot_view_pending(self):
        employee = make_user('emp@test.com', role='employee')
        self.client.force_authenticate(user=employee)
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_supervisor_can_view_pending(self):
        supervisor = make_user('sup@test.com', role='supervisor')
        self.client.force_authenticate(user=supervisor)
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)

    def test_admin_can_view_pending(self):
        admin = make_user('admin2@test.com', role='admin')
        self.client.force_authenticate(user=admin)
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
