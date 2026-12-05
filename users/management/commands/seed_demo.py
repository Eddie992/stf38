"""Seed a local database with demo data for client showcases.

Usage:
    python manage.py seed_demo            # create/refresh demo data
    python manage.py seed_demo --reset    # wipe demo users (and their data) first

Idempotent: re-running updates the demo accounts in place and regenerates
their clock records, tasks and communications. Only touches accounts whose
email ends in DEMO_DOMAIN or is in EMAIL_OVERRIDES, so real local data is never affected.
"""
from datetime import date, datetime, time, timedelta
from decimal import Decimal
import random

from django.core.management.base import BaseCommand
from django.db import transaction
from django.db.models import Q

from information.models import Communication, DepartmentExtension
from tasks.models import Task
from timeseries.models import TasksAccomplished, TimeSeries
from directory.models import Branch
from users.models import CustomUser, EmployeeProfile

DEMO_DOMAIN = "demo.stf38.local"
DEMO_PASSWORD = "123456"  # demo only; set_password bypasses validators
HISTORY_DAYS = 14
DEMO_OFFICER_BRANCH = "Lilongwe Service Centre"
SECOND_BRANCH = "Mzuzu Service Centre"
# Where each demo person works (drives which announcements they see).
HOME_CENTRE = {
    "admin": "Henderson Street Service Centre",
    "sup.eng": DEMO_OFFICER_BRANCH, "emp1": DEMO_OFFICER_BRANCH, "emp2": DEMO_OFFICER_BRANCH,
    "pending": DEMO_OFFICER_BRANCH,
    "sup.ops": SECOND_BRANCH, "emp3": SECOND_BRANCH, "emp4": SECOND_BRANCH,
}
# Officers (Branch admin / Service Centre officer): edit extensions, post announcements.
OFFICER_OF = {"sup.eng": DEMO_OFFICER_BRANCH, "sup.ops": SECOND_BRANCH}

# (key, first, last, role, department, position, reports_to_key, approved)
PEOPLE = [
    ("admin", "Ada", "Admin", "admin", "Human Resources", "HR Director", None, True),
    ("sup.eng", "Sam", "Okafor", "supervisor", "Operations", "Operations Manager", "admin", True),
    ("sup.ops", "Grace", "Mensah", "supervisor", "Credit", "Credit Manager", "admin", True),
    ("emp1", "John", "Doe", "employee", "Operations", "Teller", "sup.eng", True),
    ("emp2", "Amina", "Bello", "employee", "Operations", "Customer Service Officer", "sup.eng", True),
    ("emp3", "Kofi", "Asante", "employee", "Credit", "Credit Officer", "sup.ops", True),
    ("emp4", "Lena", "Park", "employee", "Credit", "Loans Administrator", "sup.ops", True),
    ("pending", "Tom", "Newhire", "employee", "Operations", "Graduate Trainee", "sup.eng", False),
]

# Daily "tasks accomplished" notes on the clock records (Time Logs page).
WORK_NOTES = [
    "Balanced till and handed over cash to the vault custodian.",
    "Opened 4 new savings accounts and completed KYC checks.",
    "Processed 3 RTGS transfers and filed the signed instructions.",
    "Replenished ATM 2 and logged the cash-in-transit receipt.",
    "Reviewed 2 personal loan applications for affordability.",
    "Followed up arrears on 6 overdue loan accounts.",
    "Resolved a disputed card transaction for a walk-in customer.",
    "Reconciled the suspense account and cleared 5 open items.",
]


# Short, memorable logins for the two accounts used in client demos.
EMAIL_OVERRIDES = {
    "sup.eng": "supervisor@demo.com",
    "emp1": "employee@demo.com",
}


def email_for(key):
    return EMAIL_OVERRIDES.get(key, f"{key}@{DEMO_DOMAIN}")


def demo_users():
    """Every account this command owns (and is allowed to delete)."""
    return CustomUser.objects.filter(
        Q(email__endswith="@" + DEMO_DOMAIN) | Q(email__in=EMAIL_OVERRIDES.values())
    )


class Command(BaseCommand):
    help = "Seed demo users, clock records, tasks and announcements."

    def add_arguments(self, parser):
        parser.add_argument("--reset", action="store_true", help="Delete demo users first.")
        parser.add_argument("--seed", type=int, default=38, help="Random seed (deterministic output).")

    @transaction.atomic
    def handle(self, *args, **opts):
        rng = random.Random(opts["seed"])
        if opts["reset"]:
            n, _ = demo_users().delete()
            self.stdout.write(f"Deleted {n} demo rows.")

        users = self._seed_users()
        self._seed_timeseries(users, rng)
        self._seed_tasks(users)
        self._seed_info(users)
        self._seed_branch_officers(users)

        self.stdout.write(self.style.SUCCESS("Demo data ready. Password for every account: " + DEMO_PASSWORD))
        for key, first, last, role, dept, *_rest in PEOPLE:
            approved = _rest[-1]
            tag = "" if approved else "  (pending approval)"
            self.stdout.write(f"  {role:<10} {email_for(key):<32} {dept}{tag}")

    def _seed_users(self):
        users = {}
        for idx, (key, first, last, role, dept, pos, _boss, approved) in enumerate(PEOPLE, start=1):
            user, _ = CustomUser.objects.get_or_create(
                email=email_for(key),
                defaults={"first_name": first, "last_name": last},
            )
            user.first_name, user.last_name = first, last
            user.is_staff = user.is_superuser = role == "admin"
            user.is_verified = True
            user.set_password(DEMO_PASSWORD)
            user.save()
            EmployeeProfile.objects.update_or_create(
                user=user,
                defaults=dict(
                    role=role, department=dept, position=pos, unit=dept,
                    employee_id=f"STF-{idx:04d}", grade="G" + str(4 - min(idx, 3)),
                    is_approved=approved, rejection_feedback=None,
                    service_centre=Branch.objects.filter(name=HOME_CENTRE.get(key)).first(),
                ),
            )
            users[key] = user
        for key, *_mid, boss, _approved in PEOPLE:
            profile = users[key].employee_profile
            profile.reporting_to = users[boss].employee_profile if boss else None
            profile.save(update_fields=["reporting_to"])
        return users

    def _seed_timeseries(self, users, rng):
        staff = [u for k, u in users.items() if k != "pending"]
        TimeSeries.objects.filter(user__in=staff).delete()
        today = date.today()
        for user in staff:
            for back in range(HISTORY_DAYS, 0, -1):
                day = today - timedelta(days=back)
                if day.weekday() >= 5:
                    continue
                start = time(8, rng.randint(0, 45))
                b_start = time(12, rng.randint(0, 30))
                b_end = time(13, b_start.minute)
                end = time(17, rng.randint(0, 59))
                worked = _hours(day, start, end) - _hours(day, b_start, b_end)
                ts = TimeSeries.objects.create(
                    user=user, date=day, start_time=start, end_time=end,
                    break_start_time=b_start, break_end_time=b_end,
                    hours_worked=Decimal(str(round(worked, 2))),
                )
                TasksAccomplished.objects.create(time_series=ts, task_description=rng.choice(WORK_NOTES))

    def _seed_tasks(self, users):
        Task.objects.filter(created_by__in=users.values()).delete()
        today = date.today()
        specs = [
            # (creator, assignee, title, description, status, due in days)
            ("sup.eng", "emp1", "Reconcile teller cash with vault balance",
             "Count Till 3, match it to the vault register and sign off the daily cash position "
             "before branch close.", Task.STATUS_IN_PROGRESS, 0),
            ("sup.eng", "emp1", "Clear unmatched entries in the suspense account",
             "Twelve items over 7 days old. Trace each to its source transaction and post the "
             "correcting entries.", Task.STATUS_IN_PROGRESS, 2),
            ("sup.eng", "emp1", "Complete KYC refresh for dormant accounts",
             "Contact the 18 customers on the dormant list, collect updated ID and proof of address. "
             "Waiting on the list from Compliance.", Task.STATUS_BLOCKED, 5),
            ("sup.eng", "emp2", "Resolve customer complaint on double card debit",
             "Customer was debited twice at a POS on 28 Nov. Raise the chargeback and call the "
             "customer with the reference.", Task.STATUS_IN_PROGRESS, 1),
            ("sup.eng", "emp2", "Submit monthly AML large-cash report",
             "List cash deposits above MWK 5,000,000 for November and send to the Compliance "
             "Officer.", Task.STATUS_DONE, -3),
            ("sup.eng", "emp2", "Verify ATM cash replenishment log",
             "Check the cash-in-transit receipts against the ATM counters for ATMs 1 and 2.",
             Task.STATUS_PAUSED, 6),
            ("sup.ops", "emp3", "Appraise SME loan for Kamuzu Hardware",
             "MWK 25,000,000 working capital request. Review 12 months of statements and the "
             "collateral valuation.", Task.STATUS_IN_PROGRESS, 4),
            ("sup.ops", "emp3", "Follow up loans in arrears over 30 days",
             "Call each customer on the arrears report and log promises to pay.",
             Task.STATUS_IN_PROGRESS, 3),
            ("sup.ops", "emp4", "Prepare loan files for disbursement",
             "Check security documents and signed offer letters for the 5 approved personal loans.",
             Task.STATUS_DONE, -1),
            ("sup.ops", "emp4", "Update collateral register",
             "Record the new title deeds received this week. Paused until the valuer's report "
             "arrives.", Task.STATUS_PAUSED, 10),
            ("emp1", None, "Finish anti-fraud awareness e-learning",
             "Mandatory module on the training portal.", Task.STATUS_DONE, -5),
            ("emp1", None, "Read updated cash handling policy",
             "Version 4.2 circulated by Operations.", Task.STATUS_IN_PROGRESS, 7),
        ]
        for creator, assignee, title, description, st, due in specs:
            Task.objects.create(
                title=title, description=description, status=st,
                due_date=today + timedelta(days=due), created_by=users[creator],
                assigned_to=users[assignee] if assignee else None,
            )

    def _seed_info(self, users):
        Communication.objects.filter(author__in=users.values()).delete()
        Communication.objects.create(
            title="Welcome to STF38", body="All staff: please clock in and out daily via the dashboard.",
            scope=Communication.SCOPE_COMPANY, is_pinned=True, author=users["admin"],
        )
        Communication.objects.create(
            title="Staff meeting Friday", body="All Lilongwe Service Centre staff: meeting at 3pm in the banking hall.",
            scope=Communication.SCOPE_SERVICE_CENTRE, author=users["sup.eng"],
            service_centre=Branch.objects.get(name=DEMO_OFFICER_BRANCH),
        )
        Communication.objects.create(
            title="Early closing Monday", body="Mzuzu Service Centre closes at 12:00 on Monday for system maintenance.",
            scope=Communication.SCOPE_SERVICE_CENTRE, author=users["sup.ops"],
            service_centre=Branch.objects.get(name=SECOND_BRANCH),
        )
        depts = (("Operations", "201"), ("Credit", "301"), ("Human Resources", "101"))
        # Drop demo rows from older seeds (e.g. "Engineering"); real rows have other notes.
        DepartmentExtension.objects.filter(notes="Demo extension").exclude(
            department__in=[d for d, _ in depts]).delete()
        for dept, ext in depts:
            DepartmentExtension.objects.update_or_create(
                department=dept, defaults={"extension_code": ext, "notes": "Demo extension"},
            )

    def _seed_branch_officers(self, users):
        # supervisor@demo.com is the Service Centre officer for one branch, so the
        # demo shows the edit controls there and read-only cards everywhere else.
        # Exactly one branch: re-running after changing DEMO_OFFICER_BRANCH moves them.
        for key, branch_name in OFFICER_OF.items():
            users[key].officer_branches.set(Branch.objects.filter(name=branch_name))


def _hours(day, a, b):
    return (datetime.combine(day, b) - datetime.combine(day, a)).total_seconds() / 3600
