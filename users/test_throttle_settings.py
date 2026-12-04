import json
import os
import subprocess
import sys
from pathlib import Path

from django.test import SimpleTestCase

BASE_DIR = Path(__file__).resolve().parent.parent
PRINT_RATES = (
    "import django, json; django.setup(); from django.conf import settings; "
    "print(json.dumps(settings.REST_FRAMEWORK['DEFAULT_THROTTLE_RATES']))"
)


def rates_with_env(**env):
    full_env = {k: v for k, v in os.environ.items() if not k.startswith("DJANGO_THROTTLE_")}
    full_env.update(env, DJANGO_SETTINGS_MODULE="stf38.settings")
    out = subprocess.run(
        [sys.executable, "-c", PRINT_RATES], cwd=BASE_DIR, env=full_env,
        capture_output=True, text=True, check=True,
    )
    return json.loads(out.stdout.strip().splitlines()[-1])


class ThrottleSettingsTests(SimpleTestCase):
    def test_production_defaults_unchanged(self):
        self.assertEqual(rates_with_env(), {"anon": "10/minute", "user": "300/minute"})

    def test_env_overrides_rates(self):
        rates = rates_with_env(DJANGO_THROTTLE_ANON="1000/minute", DJANGO_THROTTLE_USER="5000/minute")
        self.assertEqual(rates, {"anon": "1000/minute", "user": "5000/minute"})
