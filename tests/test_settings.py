"""Production guards in config/settings.py, checked in a fresh interpreter."""

import os
import subprocess
import sys

from django.conf import settings


def _load_production_settings(code="", **env):
    return subprocess.run(
        [sys.executable, "-c", f"import config.settings as s; {code}"],
        cwd=settings.BASE_DIR,
        env={**os.environ, "DEBUG": "False", **env},
        capture_output=True,
        text=True,
    )


def test_production_rejects_the_public_dev_key():
    result = _load_production_settings(
        SECRET_KEY="dev-only-key-change-this-for-production-xk2p9mq7vc"
    )
    assert result.returncode != 0
    assert "Define SECRET_KEY" in result.stderr


def test_production_secures_cookies_and_allows_the_health_check():
    result = _load_production_settings(
        "print(s.SESSION_COOKIE_SECURE, s.CSRF_COOKIE_SECURE, s.ALLOWED_HOSTS)",
        SECRET_KEY="a-private-key",
        ALLOWED_HOSTS="rates.example.com",
    )
    assert result.stdout.strip() == "True True ['rates.example.com', 'localhost', '127.0.0.1']"
