from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from rest_framework.test import APIClient

from directory.models import Branch, BranchExtension, ExtensionImport
from users.models import CustomUser, EmployeeProfile

from . import files

ROWS = [['Position', 'Extension'], ['Service Centre Manager', '2101'], ['Teller 1', '2120']]


def make_user(email, role='employee'):
    u = CustomUser.objects.create_user(email=email, password='x', first_name=email.split('@')[0], last_name='T')
    EmployeeProfile.objects.create(user=u, role=role, is_approved=True)
    return u


def client_for(user):
    c = APIClient()
    c.force_authenticate(user)
    return c


class Base(TestCase):
    def setUp(self):
        self.branch = Branch.objects.get(name='Kasungu Service Centre')
        self.other = Branch.objects.get(name='Mzuzu Service Centre')
        self.admin = make_user('admin@x.com', 'admin')
        self.officer = make_user('officer@x.com', 'supervisor')
        self.staff = make_user('staff@x.com')
        self.branch.officers.add(self.officer)
        self.url = f'/api/directory/branches/{self.branch.public_id}/'

    def upload(self, user, data, name='ext.xlsx', **extra):
        f = SimpleUploadedFile(name, data)
        return client_for(user).post(self.url + 'import/', {'file': f, **extra}, format='multipart')


class BranchReadTests(Base):
    def test_migration_loaded_all_service_centres(self):
        self.assertEqual(Branch.objects.count(), 32)

    def test_requires_login(self):
        self.assertEqual(APIClient().get('/api/directory/branches/').status_code, 401)

    def test_list_marks_editable_branches(self):
        data = client_for(self.officer).get('/api/directory/branches/').json()
        editable = {b['name'] for b in data if b['can_edit']}
        self.assertEqual(editable, {'Kasungu Service Centre'})
        self.assertTrue(all(b['can_edit'] for b in client_for(self.admin).get('/api/directory/branches/').json()))
        self.assertFalse(any(b['can_edit'] for b in client_for(self.staff).get('/api/directory/branches/').json()))

    def test_search_by_name_region_position_and_extension(self):
        BranchExtension.objects.create(branch=self.branch, position='Forex Desk', extension='2155')
        c = client_for(self.staff)
        names = lambda q: {b['name'] for b in c.get('/api/directory/branches/', q).json()}
        self.assertEqual(names({'q': 'kasungu'}), {'Kasungu Service Centre'})
        self.assertEqual(names({'q': 'forex'}), {'Kasungu Service Centre'})
        self.assertEqual(names({'q': '2155'}), {'Kasungu Service Centre'})
        self.assertTrue(all(b['region'] == 'Northern' for b in c.get('/api/directory/branches/', {'region': 'Northern'}).json()))

    def test_detail_shows_positions_and_extensions(self):
        BranchExtension.objects.create(branch=self.branch, position='Teller 1', extension='2120')
        data = client_for(self.staff).get(self.url).json()
        self.assertEqual(data['extensions'][0]['position'], 'Teller 1')
        self.assertEqual(data['extensions'][0]['extension'], '2120')
        self.assertEqual(data['extension_count'], 1)
        self.assertEqual([o['email'] for o in data['officers']], ['officer@x.com'])


class ManualEditTests(Base):
    def test_officer_adds_amends_and_deletes(self):
        c = client_for(self.officer)
        res = c.post(self.url + 'extensions/', {'position': 'Teller 1', 'extension': 'Ext. 2120'}, format='json')
        self.assertEqual(res.status_code, 201)
        self.assertEqual(res.json()['extension'], '2120')
        ext_url = f"{self.url}extensions/{res.json()['id']}/"
        res = c.patch(ext_url, {'extension': '2121'}, format='json')
        self.assertEqual(res.json()['extension'], '2121')
        self.assertEqual(BranchExtension.objects.get().updated_by, self.officer)
        self.assertEqual(c.delete(ext_url).status_code, 204)
        self.assertFalse(BranchExtension.objects.exists())

    def test_staff_and_other_branch_officers_cannot_edit(self):
        ext = BranchExtension.objects.create(branch=self.branch, position='Teller', extension='2120')
        for user in (self.staff,):
            c = client_for(user)
            self.assertEqual(c.post(self.url + 'extensions/', {'position': 'A', 'extension': '1'}, format='json').status_code, 403)
            self.assertEqual(c.patch(f'{self.url}extensions/{ext.id}/', {'extension': '9'}, format='json').status_code, 403)
            self.assertEqual(c.delete(f'{self.url}extensions/{ext.id}/').status_code, 403)
        other_url = f'/api/directory/branches/{self.other.public_id}/extensions/'
        self.assertEqual(client_for(self.officer).post(other_url, {'position': 'A', 'extension': '1'}, format='json').status_code, 403)

    def test_admin_can_edit_any_branch(self):
        url = f'/api/directory/branches/{self.other.public_id}/extensions/'
        self.assertEqual(client_for(self.admin).post(url, {'position': 'A', 'extension': '1'}, format='json').status_code, 201)

    def test_duplicate_position_rejected_case_insensitive(self):
        BranchExtension.objects.create(branch=self.branch, position='Teller', extension='2120')
        res = client_for(self.officer).post(self.url + 'extensions/', {'position': 'TELLER', 'extension': '1'}, format='json')
        self.assertEqual(res.status_code, 400)
        self.assertIn('position', res.json())

    def test_invalid_extension_rejected(self):
        res = client_for(self.officer).post(self.url + 'extensions/', {'position': 'A', 'extension': 'call me'}, format='json')
        self.assertEqual(res.status_code, 400)


class ImportTests(Base):
    def test_preview_writes_nothing(self):
        res = self.upload(self.officer, files.xlsx(ROWS), dry_run='true')
        self.assertEqual(res.status_code, 200)
        self.assertTrue(res.json()['dry_run'])
        self.assertEqual(res.json()['summary']['created'], 2)
        self.assertFalse(BranchExtension.objects.exists())
        self.assertFalse(ExtensionImport.objects.exists())

    def test_commit_merge_adds_updates_keeps(self):
        BranchExtension.objects.create(branch=self.branch, position='Teller 1', extension='9999')
        BranchExtension.objects.create(branch=self.branch, position='Security', extension='2199')
        res = self.upload(self.officer, files.xlsx(ROWS))
        self.assertEqual(res.status_code, 201)
        s = res.json()['summary']
        self.assertEqual((s['created'], s['updated'], s['removed']), (1, 1, 0))
        got = dict(self.branch.extensions.values_list('position', 'extension'))
        self.assertEqual(got, {'Service Centre Manager': '2101', 'Teller 1': '2120', 'Security': '2199'})
        log = ExtensionImport.objects.get()
        self.assertEqual((log.uploaded_by, log.filename, log.created, log.updated), (self.officer, 'ext.xlsx', 1, 1))

    def test_replace_removes_positions_missing_from_file(self):
        BranchExtension.objects.create(branch=self.branch, position='Security', extension='2199')
        preview = self.upload(self.officer, files.xlsx(ROWS), mode='replace', dry_run='true').json()
        self.assertEqual([r['position'] for r in preview['removed']], ['Security'])
        self.upload(self.officer, files.xlsx(ROWS), mode='replace')
        self.assertFalse(self.branch.extensions.filter(position='Security').exists())
        self.assertEqual(self.branch.extensions.count(), 2)

    def test_reupload_same_file_is_unchanged(self):
        self.upload(self.officer, files.xlsx(ROWS))
        s = self.upload(self.officer, files.xlsx(ROWS)).json()['summary']
        self.assertEqual((s['created'], s['updated'], s['unchanged']), (0, 0, 2))

    def test_every_format_through_the_api(self):
        for name, data in [('a.xlsx', files.xlsx(ROWS)), ('a.xls', files.xls(ROWS)), ('a.ods', files.ods(ROWS)),
                           ('a.csv', files.text(ROWS)), ('a.tsv', files.text(ROWS, '\t'))]:
            res = self.upload(self.officer, data, name=name, dry_run='true')
            self.assertEqual(res.status_code, 200, name)
            self.assertEqual(res.json()['summary']['created'], 2, name)

    def test_bad_file_returns_readable_error(self):
        res = self.upload(self.officer, b'%PDF', name='list.pdf')
        self.assertEqual(res.status_code, 400)
        self.assertIn('Unsupported', res.json()['error'])

    def test_staff_and_other_officers_cannot_import(self):
        self.assertEqual(self.upload(self.staff, files.xlsx(ROWS)).status_code, 403)
        self.url = f'/api/directory/branches/{self.other.public_id}/'
        self.assertEqual(self.upload(self.officer, files.xlsx(ROWS)).status_code, 403)
        self.assertFalse(BranchExtension.objects.exists())

    def test_missing_file_and_bad_mode(self):
        c = client_for(self.officer)
        self.assertEqual(c.post(self.url + 'import/', {}, format='multipart').status_code, 400)
        self.assertEqual(self.upload(self.officer, files.xlsx(ROWS), mode='wipe').status_code, 400)


class DownloadTests(Base):
    def test_template_xlsx_roundtrips_through_importer(self):
        res = client_for(self.staff).get('/api/directory/template/')
        self.assertEqual(res.status_code, 200)
        preview = self.upload(self.officer, res.content, name='t.xlsx', dry_run='true').json()
        self.assertEqual(preview['summary']['created'], 3)

    def test_export_then_reimport_is_unchanged(self):
        self.upload(self.officer, files.xlsx(ROWS))
        for fmt, name in (('xlsx', 'e.xlsx'), ('csv', 'e.csv')):
            res = client_for(self.staff).get(self.url + 'export/', {'type': fmt})
            self.assertIn('kasungu-service-centre-extensions', res['Content-Disposition'])
            s = self.upload(self.officer, res.content, name=name, dry_run='true').json()['summary']
            self.assertEqual(s['unchanged'], 2, fmt)


class OfficerTests(Base):
    def test_admin_assigns_officers(self):
        c = client_for(self.admin)
        cands = c.get(self.url + 'officers/').json()['candidates']
        self.assertIn('staff@x.com', [u['email'] for u in cands])
        res = c.put(self.url + 'officers/', {'user_ids': [self.staff.id]}, format='json')
        self.assertEqual([o['email'] for o in res.json()['officers']], ['staff@x.com'])
        self.assertEqual(self.upload(self.staff, files.xlsx(ROWS)).status_code, 201)
        self.assertEqual(self.upload(self.officer, files.xlsx(ROWS)).status_code, 403)

    def test_non_admin_cannot_manage_officers(self):
        c = client_for(self.officer)
        self.assertEqual(c.get(self.url + 'officers/').status_code, 403)
        self.assertEqual(c.put(self.url + 'officers/', {'user_ids': [self.officer.id]}, format='json').status_code, 403)

    def test_bad_user_ids(self):
        c = client_for(self.admin)
        self.assertEqual(c.put(self.url + 'officers/', {'user_ids': 'x'}, format='json').status_code, 400)
        self.assertEqual(c.put(self.url + 'officers/', {'user_ids': [99999]}, format='json').status_code, 400)


class BranchDataTests(TestCase):
    def test_every_branch_has_town_and_region(self):
        missing = list(Branch.objects.filter(town='') | Branch.objects.filter(region=''))
        self.assertEqual(missing, [])

    def test_south_end_is_in_lilongwe(self):
        b = Branch.objects.get(name='South End')
        self.assertEqual((b.town, b.region), ('Lilongwe', 'Central'))
