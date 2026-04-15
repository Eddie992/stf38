from datetime import date, time
from unittest.mock import patch, MagicMock

from django.test import TestCase
from rest_framework.test import APIClient
from rest_framework import status

from users.models import CustomUser, EmployeeProfile
from .models import TimeSeries, TasksAccomplished


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def make_user(email, password='Pass1234!', role='employee', department='Engineering'):
    user = CustomUser.objects.create_user(
        email=email,
        password=password,
        first_name='Test',
        last_name='User',
    )
    EmployeeProfile.objects.create(user=user, role=role, is_approved=True, department=department)
    return user


def mock_today(today_date):
    """Replace the `date` class name in timeseries.views."""
    m = MagicMock()
    m.today.return_value = today_date
    return m


def mock_tz(current_time):
    """Replace `timezone` in timeseries.views so timezone.now().time() returns current_time."""
    m = MagicMock()
    m.now.return_value.time.return_value = current_time
    return m


TODAY = date(2026, 4, 15)


# ---------------------------------------------------------------------------
# ClockInView
# ---------------------------------------------------------------------------

class ClockInViewTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.user = make_user('clockin@test.com')
        self.client.force_authenticate(user=self.user)

    def test_clock_in_success(self):
        with patch('timeseries.views.date', mock_today(TODAY)), \
             patch('timeseries.views.timezone', mock_tz(time(9, 0))):
            response = self.client.post('/api/timeseries/clock-in/')

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertIn('time_series', response.data)
        self.assertTrue(TimeSeries.objects.filter(user=self.user, date=TODAY).exists())

    def test_clock_in_duplicate_blocked(self):
        TimeSeries.objects.create(user=self.user, date=TODAY, start_time=time(9, 0))

        with patch('timeseries.views.date', mock_today(TODAY)), \
             patch('timeseries.views.timezone', mock_tz(time(9, 30))):
            response = self.client.post('/api/timeseries/clock-in/')

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('already clocked in', response.data['error'])

    def test_clock_in_unauthenticated(self):
        self.client.force_authenticate(user=None)
        response = self.client.post('/api/timeseries/clock-in/')
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)


# ---------------------------------------------------------------------------
# ClockOutView
# ---------------------------------------------------------------------------

class ClockOutViewTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.user = make_user('clockout@test.com')
        self.client.force_authenticate(user=self.user)

    def test_clock_out_no_record_returns_400(self):
        with patch('timeseries.views.date', mock_today(TODAY)), \
             patch('timeseries.views.timezone', mock_tz(time(17, 0))):
            response = self.client.post('/api/timeseries/clock-out/')

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('No active clock-in', response.data['error'])

    def test_clock_out_double_blocked(self):
        TimeSeries.objects.create(
            user=self.user, date=TODAY,
            start_time=time(9, 0), end_time=time(17, 0), hours_worked=8
        )
        with patch('timeseries.views.date', mock_today(TODAY)), \
             patch('timeseries.views.timezone', mock_tz(time(17, 30))):
            response = self.client.post('/api/timeseries/clock-out/', {'confirm': True})

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('already clocked out', response.data['error'])

    def test_clock_out_early_returns_requires_confirmation(self):
        # 9:00 → 10:00 = 1 hour < 8; no confirm flag sent
        TimeSeries.objects.create(user=self.user, date=TODAY, start_time=time(9, 0))

        with patch('timeseries.views.date', mock_today(TODAY)), \
             patch('timeseries.views.timezone', mock_tz(time(10, 0))):
            response = self.client.post('/api/timeseries/clock-out/')

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertTrue(response.data.get('requires_confirmation'))
        self.assertIn('hours_so_far', response.data)
        self.assertAlmostEqual(response.data['hours_so_far'], 1.0, places=1)
        # Record must NOT have been saved
        record = TimeSeries.objects.get(user=self.user, date=TODAY)
        self.assertIsNone(record.end_time)

    def test_clock_out_early_with_confirm_proceeds(self):
        TimeSeries.objects.create(user=self.user, date=TODAY, start_time=time(9, 0))

        with patch('timeseries.views.date', mock_today(TODAY)), \
             patch('timeseries.views.timezone', mock_tz(time(10, 0))):
            response = self.client.post('/api/timeseries/clock-out/', {'confirm': True})

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIn('time_series', response.data)
        record = TimeSeries.objects.get(user=self.user, date=TODAY)
        self.assertIsNotNone(record.end_time)
        self.assertAlmostEqual(float(record.hours_worked), 1.0, places=1)

    def test_clock_out_full_day_no_confirmation_needed(self):
        # 9:00 → 17:00 = exactly 8 hours — guard should not fire
        TimeSeries.objects.create(user=self.user, date=TODAY, start_time=time(9, 0))

        with patch('timeseries.views.date', mock_today(TODAY)), \
             patch('timeseries.views.timezone', mock_tz(time(17, 0))):
            response = self.client.post('/api/timeseries/clock-out/')

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertNotIn('requires_confirmation', response.data)
        record = TimeSeries.objects.get(user=self.user, date=TODAY)
        self.assertIsNotNone(record.end_time)

    def test_hours_worked_subtracts_break(self):
        # 9:00–17:00 with 12:00–13:00 break → 7 hours net (< 8, so confirm needed)
        TimeSeries.objects.create(
            user=self.user, date=TODAY,
            start_time=time(9, 0),
            break_start_time=time(12, 0),
            break_end_time=time(13, 0),
        )
        with patch('timeseries.views.date', mock_today(TODAY)), \
             patch('timeseries.views.timezone', mock_tz(time(17, 0))):
            response = self.client.post('/api/timeseries/clock-out/', {'confirm': True})

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        record = TimeSeries.objects.get(user=self.user, date=TODAY)
        self.assertAlmostEqual(float(record.hours_worked), 7.0, places=1)

    def test_clock_out_unauthenticated(self):
        self.client.force_authenticate(user=None)
        response = self.client.post('/api/timeseries/clock-out/')
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)


# ---------------------------------------------------------------------------
# StartBreakView / EndBreakView
# ---------------------------------------------------------------------------

class BreakViewTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.user = make_user('break@test.com')
        self.client.force_authenticate(user=self.user)

    def test_start_break_without_clock_in_returns_400(self):
        with patch('timeseries.views.date', mock_today(TODAY)), \
             patch('timeseries.views.timezone', mock_tz(time(12, 0))):
            response = self.client.post('/api/timeseries/start-break/')
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_start_break_success(self):
        TimeSeries.objects.create(user=self.user, date=TODAY, start_time=time(9, 0))

        with patch('timeseries.views.date', mock_today(TODAY)), \
             patch('timeseries.views.timezone', mock_tz(time(12, 0))):
            response = self.client.post('/api/timeseries/start-break/')

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        record = TimeSeries.objects.get(user=self.user, date=TODAY)
        self.assertIsNotNone(record.break_start_time)

    def test_start_break_duplicate_blocked(self):
        TimeSeries.objects.create(
            user=self.user, date=TODAY,
            start_time=time(9, 0),
            break_start_time=time(12, 0),
        )
        with patch('timeseries.views.date', mock_today(TODAY)), \
             patch('timeseries.views.timezone', mock_tz(time(12, 30))):
            response = self.client.post('/api/timeseries/start-break/')

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('already in progress', response.data['error'])

    def test_end_break_without_break_started_returns_400(self):
        TimeSeries.objects.create(user=self.user, date=TODAY, start_time=time(9, 0))

        with patch('timeseries.views.date', mock_today(TODAY)), \
             patch('timeseries.views.timezone', mock_tz(time(13, 0))):
            response = self.client.post('/api/timeseries/end-break/')

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('No break has been started', response.data['error'])

    def test_end_break_success(self):
        TimeSeries.objects.create(
            user=self.user, date=TODAY,
            start_time=time(9, 0),
            break_start_time=time(12, 0),
        )
        with patch('timeseries.views.date', mock_today(TODAY)), \
             patch('timeseries.views.timezone', mock_tz(time(13, 0))):
            response = self.client.post('/api/timeseries/end-break/')

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        record = TimeSeries.objects.get(user=self.user, date=TODAY)
        self.assertIsNotNone(record.break_end_time)

    def test_end_break_already_ended_returns_400(self):
        TimeSeries.objects.create(
            user=self.user, date=TODAY,
            start_time=time(9, 0),
            break_start_time=time(12, 0),
            break_end_time=time(13, 0),
        )
        with patch('timeseries.views.date', mock_today(TODAY)), \
             patch('timeseries.views.timezone', mock_tz(time(13, 30))):
            response = self.client.post('/api/timeseries/end-break/')

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('already ended', response.data['error'])


# ---------------------------------------------------------------------------
# TaskAccomplishedView
# ---------------------------------------------------------------------------

class TaskAccomplishedViewTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.user = make_user('taskview@test.com')
        self.other = make_user('other@test.com')
        self.client.force_authenticate(user=self.user)
        self.record = TimeSeries.objects.create(
            user=self.user, date=TODAY, start_time=time(9, 0)
        )

    def test_create_task_success(self):
        response = self.client.post('/api/timeseries/task-accomplished/', {
            'time_series_id': self.record.id,
            'task_description': 'Finished the quarterly report',
        })
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertTrue(TasksAccomplished.objects.filter(time_series=self.record).exists())

    def test_cannot_attach_task_to_another_users_record(self):
        other_record = TimeSeries.objects.create(
            user=self.other, date=TODAY, start_time=time(9, 0)
        )
        response = self.client.post('/api/timeseries/task-accomplished/', {
            'time_series_id': other_record.id,
            'task_description': 'Should be 404',
        })
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_missing_time_series_id_returns_400(self):
        response = self.client.post('/api/timeseries/task-accomplished/', {
            'task_description': 'No ID',
        })
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('time_series_id', response.data['error'])
