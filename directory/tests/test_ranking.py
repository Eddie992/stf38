from django.test import SimpleTestCase

from directory.ranking import (
    LEVEL_LEADERSHIP as L, LEVEL_MANAGER as M, LEVEL_STAFF as S, classify_level, parse_level,
)


class ClassifyLevelTests(SimpleTestCase):
    def test_head_of_branch_goes_first(self):
        for title in ['Service Centre Manager', 'Service Center Manager', 'SERVICE CENTRE MANAGER',
                      'SC Manager', 'Branch Manager', 'Manager', 'Branch Head', 'Head of Branch',
                      'Acting Service Centre Manager', 'NBM Service Centre Manager']:
            self.assertEqual(classify_level(title), M, title)

    def test_deputies_and_other_leaders(self):
        for title in ['Deputy Service Centre Manager', 'Assistant Branch Manager', 'Operations Manager',
                      'Head Teller', 'Customer Service Supervisor', 'Team Leader', 'Officer In-Charge',
                      'Officer in charge', 'Credit Controller', 'Chief Cashier', 'Sales Lead']:
            self.assertEqual(classify_level(title), L, title)

    def test_everyone_else_is_staff(self):
        for title in ['Teller 1', 'Forex Desk', 'Credit Analyst', 'Security Desk', 'Customer Relations Officer',
                      'Receptionist', 'Leading Teller'.replace('Leading', 'Senior')]:
            self.assertEqual(classify_level(title), S, title)

    def test_parse_level_cell(self):
        cases = {'1': M, '2': L, '3': S, 'Service Centre Manager': M, 'Manager': M, 'Leadership': L,
                 'Leaders': L, 'Staff': S, 'Other': S, '': None, 'banana': None}
        for text, want in cases.items():
            self.assertEqual(parse_level(text), want, text)
