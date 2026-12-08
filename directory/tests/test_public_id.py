"""Service centres are addressed by a random UUID, never by their integer id."""
import uuid

from django.test import TestCase
from rest_framework.test import APIClient

from directory.models import Branch
from users.models import CustomUser, EmployeeProfile


def staff_client():
    user = CustomUser.objects.create_user(email="s@example.com", password="x", first_name="S", last_name="T")
    EmployeeProfile.objects.create(user=user, role="employee", is_approved=True)
    client = APIClient()
    client.force_authenticate(user)
    return client


class PublicIdTests(TestCase):
    def test_every_branch_has_its_own_uuid(self):
        ids = list(Branch.objects.values_list("public_id", flat=True))
        self.assertGreater(len(ids), 1)                 # the NBM centres from migrations
        self.assertTrue(all(isinstance(i, uuid.UUID) for i in ids))
        self.assertEqual(len(ids), len(set(ids)))       # backfill gave each row a different one

    def test_new_branch_gets_uuid_automatically(self):
        self.assertIsInstance(Branch.objects.create(name="New Test Centre").public_id, uuid.UUID)

    def test_detail_by_uuid(self):
        branch = Branch.objects.first()
        res = staff_client().get(f"/api/directory/branches/{branch.public_id}/")
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.json()["public_id"], str(branch.public_id))

    def test_integer_id_is_not_a_valid_address(self):
        branch = Branch.objects.first()
        res = staff_client().get(f"/api/directory/branches/{branch.id}/")
        self.assertEqual(res.status_code, 404)

    def test_unknown_uuid_is_404(self):
        self.assertEqual(staff_client().get(f"/api/directory/branches/{uuid.uuid4()}/").status_code, 404)

    def test_list_exposes_public_id(self):
        data = staff_client().get("/api/directory/branches/").json()
        self.assertTrue(all(b["public_id"] for b in data))
