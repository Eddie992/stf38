from django.core.management import call_command
from django.test import TestCase
from rest_framework.test import APIClient

from information.models import Communication
from tasks.models import Task
from timeseries.models import TimeSeries
from users.management.commands.seed_demo import PEOPLE, demo_users
from users.models import CustomUser


class SeedDemoTests(TestCase):
    def test_seed_creates_all_roles_and_data(self):
        call_command("seed_demo", stdout=open("/dev/null", "w"))
        demo = demo_users()
        self.assertEqual(demo.count(), len(PEOPLE))
        roles = set(demo.values_list("employee_profile__role", flat=True))
        self.assertEqual(roles, {"admin", "supervisor", "employee"})
        self.assertFalse(CustomUser.objects.get(email="pending@demo.stf38.local").employee_profile.is_approved)
        self.assertTrue(TimeSeries.objects.exists())
        self.assertTrue(all(ts.hours_worked > 0 for ts in TimeSeries.objects.all()))
        self.assertEqual(Task.objects.count(), 12)
        self.assertEqual(Communication.objects.count(), 3)

    def test_seed_is_idempotent(self):
        out = open("/dev/null", "w")
        call_command("seed_demo", stdout=out)
        counts = (CustomUser.objects.count(), TimeSeries.objects.count(), Task.objects.count())
        call_command("seed_demo", stdout=out)
        self.assertEqual(counts, (CustomUser.objects.count(), TimeSeries.objects.count(), Task.objects.count()))

    def test_memorable_demo_logins(self):
        call_command("seed_demo", stdout=open("/dev/null", "w"))
        for email, role in (("employee@demo.com", "employee"), ("supervisor@demo.com", "supervisor")):
            res = APIClient().post("/api/user/login/", {"email": email, "password": "123456"}, format="json")
            self.assertEqual(res.status_code, 200, email)
            self.assertEqual(res.data["user"]["role"], role)
            self.assertTrue(res.data["user"]["is_approved"])

    def test_employee_reports_to_supervisor(self):
        call_command("seed_demo", stdout=open("/dev/null", "w"))
        emp = CustomUser.objects.get(email="employee@demo.com").employee_profile
        self.assertEqual(emp.reporting_to.user.email, "supervisor@demo.com")

    def test_reset_removes_override_accounts(self):
        out = open("/dev/null", "w")
        call_command("seed_demo", stdout=out)
        call_command("seed_demo", "--reset", stdout=out)
        self.assertEqual(CustomUser.objects.filter(email="employee@demo.com").count(), 1)

    def test_reset_leaves_non_demo_users_alone(self):
        CustomUser.objects.create_user(email="real@example.com", password="x", first_name="R", last_name="U")
        call_command("seed_demo", "--reset", stdout=open("/dev/null", "w"))
        self.assertTrue(CustomUser.objects.filter(email="real@example.com").exists())

    def test_supervisor_is_officer_of_demo_branch(self):
        from directory.models import Branch
        call_command("seed_demo", stdout=open("/dev/null", "w"))
        branch = Branch.objects.get(name="Lilongwe Service Centre")
        self.assertEqual([u.email for u in branch.officers.all()], ["supervisor@demo.com"])
        sup = CustomUser.objects.get(email="supervisor@demo.com")
        self.assertEqual(list(sup.officer_branches.values_list("name", flat=True)), ["Lilongwe Service Centre"])

    def test_reseed_moves_supervisor_off_other_branches(self):
        from directory.models import Branch
        out = open("/dev/null", "w")
        call_command("seed_demo", stdout=out)
        sup = CustomUser.objects.get(email="supervisor@demo.com")
        Branch.objects.get(name="Capital City Service Centre").officers.add(sup)
        call_command("seed_demo", stdout=out)
        self.assertEqual(list(sup.officer_branches.values_list("name", flat=True)), ["Lilongwe Service Centre"])

    def test_demo_users_have_service_centres_and_centre_announcements(self):
        from information.models import Communication
        call_command("seed_demo", stdout=open("/dev/null", "w"))
        emp = CustomUser.objects.get(email="employee@demo.com").employee_profile
        self.assertEqual(emp.service_centre.name, "Lilongwe Service Centre")
        self.assertEqual(CustomUser.objects.get(email="sup.ops@demo.stf38.local").officer_branches.get().name,
                         "Mzuzu Service Centre")
        self.assertFalse(Communication.objects.filter(scope="department").exists())
        self.assertEqual(Communication.objects.filter(scope="service_centre").count(), 2)

    def test_tasks_are_banking_work_with_real_descriptions(self):
        from users.management.commands.seed_demo import WORK_NOTES
        call_command("seed_demo", stdout=open("/dev/null", "w"))
        tasks = Task.objects.all()
        self.assertTrue(all(t.description and not t.description.startswith("Demo task") for t in tasks))
        # Every status shows up so the Tasks page demos each state.
        self.assertEqual(set(tasks.values_list("status", flat=True)),
                         {Task.STATUS_IN_PROGRESS, Task.STATUS_DONE, Task.STATUS_BLOCKED, Task.STATUS_PAUSED})
        # The demo employee has assigned work and personal tasks.
        emp = CustomUser.objects.get(email="employee@demo.com")
        self.assertGreaterEqual(Task.objects.filter(assigned_to=emp).count(), 3)
        self.assertTrue(Task.objects.filter(created_by=emp, assigned_to__isnull=True).exists())
        text = " ".join([*tasks.values_list("title", flat=True), *WORK_NOTES]).lower()
        for word in ("django", "pull request", "unit test", "regression", "warehouse"):
            self.assertNotIn(word, text)

    def test_reseed_removes_stale_demo_department_extensions(self):
        from information.models import DepartmentExtension
        DepartmentExtension.objects.create(department="Engineering", extension_code="9", notes="Demo extension")
        DepartmentExtension.objects.create(department="Treasury", extension_code="8", notes="Real")
        call_command("seed_demo", stdout=open("/dev/null", "w"))
        names = set(DepartmentExtension.objects.values_list("department", flat=True))
        self.assertNotIn("Engineering", names)
        self.assertIn("Treasury", names)
        self.assertIn("Credit", names)
