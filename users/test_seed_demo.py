from django.core.management import call_command
from django.test import TestCase
from rest_framework.test import APIClient

from information.models import Communication
from tasks.models import Task
from timeseries.models import TimeSeries
from users.management.commands.seed_demo import DEMO_DOMAIN, DEMO_PASSWORD, PEOPLE
from users.models import CustomUser


class SeedDemoTests(TestCase):
    def test_seed_creates_all_roles_and_data(self):
        call_command("seed_demo", stdout=open("/dev/null", "w"))
        demo = CustomUser.objects.filter(email__endswith="@" + DEMO_DOMAIN)
        self.assertEqual(demo.count(), len(PEOPLE))
        roles = set(demo.values_list("employee_profile__role", flat=True))
        self.assertEqual(roles, {"admin", "supervisor", "employee"})
        self.assertFalse(CustomUser.objects.get(email="pending@" + DEMO_DOMAIN).employee_profile.is_approved)
        self.assertTrue(TimeSeries.objects.exists())
        self.assertTrue(all(ts.hours_worked > 0 for ts in TimeSeries.objects.all()))
        self.assertEqual(Task.objects.count(), 6)
        self.assertEqual(Communication.objects.count(), 3)

    def test_seed_is_idempotent(self):
        out = open("/dev/null", "w")
        call_command("seed_demo", stdout=out)
        counts = (CustomUser.objects.count(), TimeSeries.objects.count(), Task.objects.count())
        call_command("seed_demo", stdout=out)
        self.assertEqual(counts, (CustomUser.objects.count(), TimeSeries.objects.count(), Task.objects.count()))

    def test_demo_accounts_can_log_in(self):
        call_command("seed_demo", stdout=open("/dev/null", "w"))
        res = APIClient().post("/api/user/login/", {"email": "emp1@" + DEMO_DOMAIN, "password": DEMO_PASSWORD}, format="json")
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.data["user"]["role"], "employee")
        self.assertTrue(res.data["user"]["is_approved"])

    def test_reset_leaves_non_demo_users_alone(self):
        CustomUser.objects.create_user(email="real@example.com", password="x", first_name="R", last_name="U")
        call_command("seed_demo", "--reset", stdout=open("/dev/null", "w"))
        self.assertTrue(CustomUser.objects.filter(email="real@example.com").exists())
