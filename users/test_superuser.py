"""`createsuperuser` must produce an account the app treats as an admin.

Regression: on the live server a superuser made with `manage.py createsuperuser`
had no EmployeeProfile, so the app sent them to onboarding instead of the admin
dashboard (the frontend routes on profile.role).
"""
from django.core.cache import cache
from django.core.management import call_command
from django.test import TestCase
from rest_framework.test import APIClient

from .models import CustomUser, EmployeeProfile


class CreateSuperuserTests(TestCase):
    def setUp(self):
        cache.clear()   # fresh login-throttle counters

    def test_superuser_gets_approved_admin_profile(self):
        user = CustomUser.objects.create_superuser(
            email="boss@example.com", password="pw-123456", first_name="B", last_name="O")
        profile = user.employee_profile
        self.assertEqual(profile.role, "admin")
        self.assertTrue(profile.is_approved)
        self.assertTrue(user.is_verified)

    def test_management_command_path(self):
        call_command("createsuperuser", interactive=False, email="cmd@example.com",
                     first_name="C", last_name="M", stdout=open("/dev/null", "w"))
        self.assertEqual(CustomUser.objects.get(email="cmd@example.com").employee_profile.role, "admin")

    def test_app_login_reports_admin_role(self):
        CustomUser.objects.create_superuser(
            email="boss@example.com", password="pw-123456", first_name="B", last_name="O")
        res = APIClient().post("/api/user/login/",
                               {"email": "boss@example.com", "password": "pw-123456"}, format="json")
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.data["user"]["role"], "admin")
        self.assertTrue(res.data["user"]["is_approved"])

    def test_regular_user_gets_no_profile(self):
        user = CustomUser.objects.create_user(email="u@example.com", password="x", first_name="U", last_name="S")
        self.assertFalse(EmployeeProfile.objects.filter(user=user).exists())
