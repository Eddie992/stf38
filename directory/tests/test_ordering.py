from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from rest_framework.test import APIClient

from directory.models import Branch, BranchExtension
from directory.ranking import LEVEL_LEADERSHIP, LEVEL_MANAGER, LEVEL_STAFF

from . import files
from .test_api import client_for, make_user

# Deliberately messy: manager listed last, staff before leaders.
FILE_ROWS = [
    ['Position', 'Extension'],
    ['Teller 2', '2121'],
    ['Operations Manager', '2102'],
    ['Teller 1', '2120'],
    ['Customer Service Supervisor', '2103'],
    ['Service Centre Manager', '2101'],
]
EXPECTED = ['Service Centre Manager', 'Operations Manager', 'Customer Service Supervisor', 'Teller 2', 'Teller 1']


class OrderingTests(TestCase):
    def setUp(self):
        self.branch = Branch.objects.get(name='Lilongwe Service Centre')
        self.officer = make_user('officer@x.com', 'supervisor')
        self.staff = make_user('staff@x.com')
        self.branch.officers.add(self.officer)
        self.url = f'/api/directory/branches/{self.branch.public_id}/'
        self.c = client_for(self.officer)

    def upload(self, rows, **extra):
        f = SimpleUploadedFile('ext.xlsx', files.xlsx(rows))
        return self.c.post(self.url + 'import/', {'file': f, **extra}, format='multipart')

    def positions(self):
        return [e['position'] for e in client_for(self.staff).get(self.url).json()['extensions']]

    def test_manager_first_then_leaders_then_staff_in_file_order(self):
        self.upload(FILE_ROWS)
        self.assertEqual(self.positions(), EXPECTED)
        levels = [e['level_label'] for e in client_for(self.staff).get(self.url).json()['extensions']]
        self.assertEqual(levels, ['Service Centre Manager', 'Leadership', 'Leadership', 'Staff', 'Staff'])

    def test_preview_shows_final_order(self):
        rows = self.upload(FILE_ROWS, dry_run='true').json()['rows']
        self.assertEqual([r['position'] for r in rows], EXPECTED)

    def test_level_column_overrides_title(self):
        rows = [['Position', 'Extension', 'Level'], ['Forex Desk', '2130', 'Leadership'], ['Manager', '2101', '']]
        self.upload(rows)
        self.assertEqual(self.positions(), ['Manager', 'Forex Desk'])
        self.assertEqual(BranchExtension.objects.get(position='Forex Desk').level, LEVEL_LEADERSHIP)

    def test_unknown_level_warns_and_uses_title(self):
        rows = [['Position', 'Extension', 'Level'], ['Teller', '2120', 'banana']]
        res = self.upload(rows, dry_run='true').json()
        self.assertEqual(res['rows'][0]['level'], LEVEL_STAFF)
        self.assertTrue(any('not recognised' in w for w in res['warnings']))

    def test_reupload_in_new_order_is_detected_and_applied(self):
        self.upload(FILE_ROWS)
        swapped = [FILE_ROWS[0], FILE_ROWS[3], FILE_ROWS[1], FILE_ROWS[2], FILE_ROWS[4], FILE_ROWS[5]]  # Teller 1 before Teller 2
        s = self.upload(swapped, dry_run='true').json()['summary']
        self.assertEqual((s['created'], s['updated'], s['reordered']), (0, 0, True))
        self.upload(swapped)
        self.assertEqual(self.positions()[-2:], ['Teller 1', 'Teller 2'])

    def test_same_file_again_is_not_reordered(self):
        self.upload(FILE_ROWS)
        self.assertFalse(self.upload(FILE_ROWS, dry_run='true').json()['summary']['reordered'])

    def test_merge_keeps_positions_missing_from_file_after_file_rows_in_their_level(self):
        self.upload(FILE_ROWS)
        self.upload([['Position', 'Extension'], ['Teller 3', '2122']])
        self.assertEqual(self.positions(), ['Service Centre Manager', 'Operations Manager',
                                            'Customer Service Supervisor', 'Teller 3', 'Teller 2', 'Teller 1'])

    def test_officer_correction_of_level_survives_reupload(self):
        self.upload(FILE_ROWS)
        ext = BranchExtension.objects.get(position='Teller 1')
        self.c.patch(f'{self.url}extensions/{ext.id}/', {'level': LEVEL_LEADERSHIP}, format='json')
        self.upload(FILE_ROWS)
        self.assertEqual(BranchExtension.objects.get(position='Teller 1').level, LEVEL_LEADERSHIP)

    def test_manual_add_goes_to_end_of_its_level(self):
        self.upload(FILE_ROWS)
        self.c.post(self.url + 'extensions/', {'position': 'Head Teller', 'extension': '2104'}, format='json')
        self.c.post(self.url + 'extensions/', {'position': 'Cleaner', 'extension': '2190'}, format='json')
        p = self.positions()
        self.assertEqual(p.index('Head Teller'), 3)
        self.assertEqual(p[-1], 'Cleaner')

    def test_manual_add_with_explicit_level(self):
        res = self.c.post(self.url + 'extensions/', {'position': 'Forex Desk', 'extension': '2130', 'level': LEVEL_MANAGER}, format='json')
        self.assertEqual(res.json()['level'], LEVEL_MANAGER)
        self.assertEqual(res.json()['level_label'], 'Service Centre Manager')

    def test_reorder_within_level(self):
        self.upload(FILE_ROWS)
        exts = list(self.branch.extensions.all())
        ids = [e.id for e in exts]
        ids[-1], ids[-2] = ids[-2], ids[-1]   # swap the two tellers
        res = self.c.put(self.url + 'extensions/order/', {'ids': ids}, format='json')
        self.assertEqual(res.status_code, 200)
        self.assertEqual(self.positions()[-2:], ['Teller 1', 'Teller 2'])

    def test_reorder_cannot_lift_staff_above_manager(self):
        self.upload(FILE_ROWS)
        ids = [e.id for e in self.branch.extensions.all()][::-1]
        self.c.put(self.url + 'extensions/order/', {'ids': ids}, format='json')
        self.assertEqual(self.positions()[0], 'Service Centre Manager')

    def test_reorder_validation_and_permissions(self):
        self.upload(FILE_ROWS)
        ids = [e.id for e in self.branch.extensions.all()]
        self.assertEqual(self.c.put(self.url + 'extensions/order/', {'ids': ids[:-1]}, format='json').status_code, 400)
        self.assertEqual(self.c.put(self.url + 'extensions/order/', {'ids': ids + [ids[0]]}, format='json').status_code, 400)
        self.assertEqual(self.c.put(self.url + 'extensions/order/', {'ids': 'x'}, format='json').status_code, 400)
        self.assertEqual(client_for(self.staff).put(self.url + 'extensions/order/', {'ids': ids}, format='json').status_code, 403)

    def test_export_keeps_order_and_level_and_roundtrips(self):
        self.upload(FILE_ROWS)
        res = client_for(self.staff).get(self.url + 'export/', {'type': 'csv'})
        lines = res.content.decode('utf-8-sig').strip().splitlines()
        self.assertEqual(lines[0], 'Position,Extension,Notes,Level')
        self.assertEqual(lines[1], 'Service Centre Manager,2101,,Service Centre Manager')
        f = SimpleUploadedFile('e.csv', res.content)
        s = self.c.post(self.url + 'import/', {'file': f, 'dry_run': 'true'}, format='multipart').json()['summary']
        self.assertEqual((s['created'], s['updated'], s['unchanged'], s['reordered']), (0, 0, 5, False))
