import json
import os
import subprocess
import sys
from pathlib import Path
from unittest import mock

from django.db.utils import OperationalError
from django.test import SimpleTestCase, TestCase

BASE_DIR = Path(__file__).resolve().parent.parent


def load_settings(**env):
    """Import settings in a fresh interpreter with the given env; return chosen values."""
    code = (
        "import json, stf38.settings as s;"
        "print(json.dumps({'ssl': s.DATABASES['default'].get('OPTIONS', {}).get('sslmode'),"
        "'proxies': s.REST_FRAMEWORK['NUM_PROXIES'],"
        "'csrf': s.CSRF_TRUSTED_ORIGINS,"
        "'proxy_header': list(getattr(s, 'SECURE_PROXY_SSL_HEADER', None) or [])}))"
    )
    clean = {k: v for k, v in os.environ.items()
             if not k.startswith(('DJANGO_', 'DATABASE_', 'CSRF_'))}
    out = subprocess.run([sys.executable, "-c", code], cwd=BASE_DIR, env={**clean, **env},
                         capture_output=True, text=True, check=True)
    return json.loads(out.stdout)


class ProductionSettingsTests(SimpleTestCase):
    PG = "postgres://u:p@db:5432/stf38"

    def test_postgres_container_without_ssl(self):
        s = load_settings(DJANGO_DEBUG="False", DATABASE_URL=self.PG, DATABASE_SSL_REQUIRE="False")
        self.assertIsNone(s["ssl"])

    def test_managed_postgres_keeps_ssl_by_default(self):
        # Railway-style deploy: no DATABASE_SSL_REQUIRE set, DEBUG off -> SSL required.
        s = load_settings(DJANGO_DEBUG="False", DATABASE_URL=self.PG)
        self.assertEqual(s["ssl"], "require")

    def test_trust_proxy_reads_client_ip_and_https(self):
        s = load_settings(DJANGO_TRUST_PROXY="True")
        self.assertEqual(s["proxies"], 1)
        self.assertEqual(s["proxy_header"], ["HTTP_X_FORWARDED_PROTO", "https"])

    def test_proxy_chain_length_from_env(self):
        s = load_settings(DJANGO_TRUST_PROXY="True", DJANGO_NUM_PROXIES="2")
        self.assertEqual(s["proxies"], 2)

    def test_no_proxy_trust_by_default(self):
        s = load_settings()
        self.assertIsNone(s["proxies"])
        self.assertEqual(s["proxy_header"], [])
        self.assertEqual(s["csrf"], [])

    def test_csrf_trusted_origins_from_env(self):
        s = load_settings(CSRF_TRUSTED_ORIGINS="https://a.example,https://b.example")
        self.assertEqual(s["csrf"], ["https://a.example", "https://b.example"])


class HealthTests(TestCase):
    def test_ok_without_login(self):
        res = self.client.get("/api/health/")
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.json(), {"status": "ok"})

    def test_503_when_database_down(self):
        with mock.patch("stf38.health.connection.ensure_connection", side_effect=OperationalError):
            res = self.client.get("/api/health/")
        self.assertEqual(res.status_code, 503)
