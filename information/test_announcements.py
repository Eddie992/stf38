from django.test import TestCase
from rest_framework.test import APIClient

from directory.models import Branch
from users.models import CustomUser, EmployeeProfile

from .models import Communication

URL = '/api/information/communications/'


def make_user(email, role='employee', centre=None, department='Operations'):
    u = CustomUser.objects.create_user(email=email, password='x', first_name=email.split('@')[0], last_name='T')
    EmployeeProfile.objects.create(user=u, role=role, is_approved=True, department=department, service_centre=centre)
    return u


def client(user):
    c = APIClient()
    c.force_authenticate(user)
    return c


class Base(TestCase):
    def setUp(self):
        self.llw = Branch.objects.get(name='Lilongwe Service Centre')
        self.mzuzu = Branch.objects.get(name='Mzuzu Service Centre')
        self.officer = make_user('officer@x.com', 'supervisor', self.llw)
        self.llw.officers.add(self.officer)
        self.llw_staff = make_user('llw@x.com', centre=self.llw)
        self.mzuzu_staff = make_user('mzu@x.com', centre=self.mzuzu)
        self.no_centre = make_user('none@x.com')
        self.admin = make_user('admin@x.com', 'admin')
        self.other_sup = make_user('sup@x.com', 'supervisor', self.mzuzu)

    def post(self, user, **data):
        return client(user).post(URL, {'body': 'Hello', **data}, format='json')

    def titles(self, user, **params):
        return sorted(c['title'] for c in client(user).get(URL, params).json())


class VisibilityTests(Base):
    def setUp(self):
        super().setUp()
        Communication.objects.create(title='all', body='b', scope='company', author=self.admin)
        Communication.objects.create(title='llw', body='b', scope='service_centre', service_centre=self.llw, author=self.officer)
        Communication.objects.create(title='mzu', body='b', scope='service_centre', service_centre=self.mzuzu, author=self.admin)
        Communication.objects.create(title='old-dept', body='b', scope='department', department='Operations', author=self.admin)

    def test_staff_see_company_and_their_own_centre(self):
        self.assertEqual(self.titles(self.llw_staff), ['all', 'llw', 'old-dept'])
        self.assertEqual(self.titles(self.mzuzu_staff), ['all', 'mzu', 'old-dept'])

    def test_user_without_centre_sees_company_only(self):
        u = make_user('nodept@x.com', department='')
        self.assertEqual(self.titles(u), ['all'])

    def test_officer_sees_centres_they_manage(self):
        self.officer.employee_profile.service_centre = None
        self.officer.employee_profile.save()
        self.assertIn('llw', self.titles(self.officer))

    def test_admin_sees_everything(self):
        self.assertEqual(self.titles(self.admin), ['all', 'llw', 'mzu', 'old-dept'])

    def test_filter_by_centre(self):
        self.assertEqual(self.titles(self.admin, service_centre=self.mzuzu.id), ['mzu'])
        self.assertEqual(self.titles(self.llw_staff, service_centre=self.mzuzu.id), [])

    def test_cannot_open_another_centres_announcement(self):
        mzu = Communication.objects.get(title='mzu')
        self.assertEqual(client(self.llw_staff).get(f'{URL}{mzu.id}/').status_code, 404)

    def test_requires_login(self):
        self.assertEqual(APIClient().get(URL).status_code, 401)

    def test_payload_names_the_centre(self):
        item = next(c for c in client(self.llw_staff).get(URL).json() if c['title'] == 'llw')
        self.assertEqual((item['scope'], item['service_centre'], item['service_centre_name']),
                         ('service_centre', self.llw.id, 'Lilongwe Service Centre'))


class PostingTests(Base):
    def test_officer_posts_to_own_centre(self):
        res = self.post(self.officer, scope='service_centre', service_centre=self.llw.id)
        self.assertEqual(res.status_code, 201)
        c = Communication.objects.get()
        self.assertEqual((c.scope, c.service_centre, c.department), ('service_centre', self.llw, None))

    def test_officer_cannot_post_to_other_centre(self):
        self.assertEqual(self.post(self.officer, scope='service_centre', service_centre=self.mzuzu.id).status_code, 403)

    def test_staff_cannot_post_even_to_own_centre(self):
        self.assertEqual(self.post(self.llw_staff, scope='service_centre', service_centre=self.llw.id).status_code, 403)

    def test_supervisor_who_is_not_officer_cannot_post_to_centre(self):
        self.assertEqual(self.post(self.other_sup, scope='service_centre', service_centre=self.mzuzu.id).status_code, 403)

    def test_admin_posts_anywhere(self):
        self.assertEqual(self.post(self.admin, scope='service_centre', service_centre=self.mzuzu.id).status_code, 201)
        self.assertEqual(self.post(self.admin, scope='company').status_code, 201)

    def test_company_wide_is_supervisors_and_admins(self):
        self.assertEqual(self.post(self.other_sup, scope='company').status_code, 201)
        self.assertEqual(self.post(self.llw_staff, scope='company').status_code, 403)
        self.assertIsNone(Communication.objects.get().service_centre)

    def test_centre_required_and_must_exist(self):
        self.assertEqual(self.post(self.admin, scope='service_centre').status_code, 400)
        self.assertEqual(self.post(self.admin, scope='service_centre', service_centre=99999).status_code, 400)

    def test_title_is_optional(self):
        res = self.post(self.admin, scope='company', title='')
        self.assertEqual(res.status_code, 201)
        self.assertEqual(Communication.objects.get().title, '')

    def test_new_department_posts_rejected(self):
        res = self.post(self.admin, scope='department')
        self.assertEqual(res.status_code, 400)
        self.assertIn('replaced', res.json()['error'])

    def test_staff_see_the_officers_post(self):
        self.post(self.officer, scope='service_centre', service_centre=self.llw.id, title='Meeting')
        self.assertEqual(self.titles(self.llw_staff), ['Meeting'])
        self.assertEqual(self.titles(self.mzuzu_staff), [])


class EditTests(Base):
    def setUp(self):
        super().setUp()
        self.comm = Communication.objects.create(title='t', body='b', scope='service_centre',
                                                 service_centre=self.llw, author=self.officer)
        self.url = f'{URL}{self.comm.id}/'

    def test_author_edits_text(self):
        res = client(self.officer).put(self.url, {'body': 'new'}, format='json')
        self.assertEqual(res.status_code, 200)
        self.comm.refresh_from_db()
        self.assertEqual((self.comm.body, self.comm.service_centre), ('new', self.llw))

    def test_author_cannot_move_post_to_centre_they_dont_manage(self):
        res = client(self.officer).put(self.url, {'service_centre': self.mzuzu.id}, format='json')
        self.assertEqual(res.status_code, 403)

    def test_others_cannot_edit_or_delete(self):
        self.assertEqual(client(self.llw_staff).put(self.url, {'body': 'x'}, format='json').status_code, 403)
        self.assertEqual(client(self.llw_staff).delete(self.url).status_code, 403)

    def test_admin_can_edit_and_delete(self):
        self.assertEqual(client(self.admin).put(self.url, {'scope': 'company'}, format='json').status_code, 200)
        self.comm.refresh_from_db()
        self.assertIsNone(self.comm.service_centre)
        self.assertEqual(client(self.admin).delete(self.url).status_code, 200)

    def test_can_edit_flag(self):
        self.assertTrue(client(self.officer).get(self.url).json()['can_edit'])
        self.assertFalse(client(self.llw_staff).get(self.url).json()['can_edit'])

    def test_legacy_department_post_stays_editable(self):
        old = Communication.objects.create(title='o', body='b', scope='department', department='Operations', author=self.admin)
        res = client(self.admin).put(f'{URL}{old.id}/', {'body': 'edited'}, format='json')
        self.assertEqual(res.status_code, 200)
        old.refresh_from_db()
        self.assertEqual((old.scope, old.department), ('department', 'Operations'))


class AudienceTests(Base):
    def get(self, user):
        return client(user).get(URL + 'audiences/').json()

    def test_officer(self):
        d = self.get(self.officer)
        self.assertTrue(d['company'])
        self.assertEqual(d['service_centres'], [{'id': self.llw.id, 'name': 'Lilongwe Service Centre'}])
        self.assertEqual(d['home_service_centre'], {'id': self.llw.id, 'name': 'Lilongwe Service Centre'})

    def test_staff_cannot_post_anywhere(self):
        d = self.get(self.llw_staff)
        self.assertEqual((d['company'], d['service_centres']), (False, []))

    def test_admin_gets_every_centre(self):
        self.assertEqual(len(self.get(self.admin)['service_centres']), Branch.objects.count())


class MyServiceCentreTests(Base):
    URL = '/api/user/service-centre/'

    def test_set_own_centre_without_losing_approval(self):
        res = client(self.no_centre).put(self.URL, {'service_centre': self.mzuzu.id}, format='json')
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.json()['user']['service_centre'], self.mzuzu.id)
        self.assertEqual(res.json()['user']['service_centre_name'], 'Mzuzu Service Centre')
        p = EmployeeProfile.objects.get(user=self.no_centre)
        self.assertTrue(p.is_approved)
        self.assertEqual(p.service_centre, self.mzuzu)

    def test_invalid_centre(self):
        self.assertEqual(client(self.no_centre).put(self.URL, {'service_centre': 99999}, format='json').status_code, 400)
        self.assertEqual(client(self.no_centre).put(self.URL, {}, format='json').status_code, 400)

    def test_me_includes_centre(self):
        me = client(self.llw_staff).get('/api/user/me/').json()
        self.assertEqual((me['service_centre'], me['service_centre_name']), (self.llw.id, 'Lilongwe Service Centre'))

    def test_onboarding_profile_accepts_centre(self):
        res = client(self.no_centre).put('/api/user/profile/', {'service_centre': self.llw.id}, format='json')
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.json()['user']['service_centre'], self.llw.id)
