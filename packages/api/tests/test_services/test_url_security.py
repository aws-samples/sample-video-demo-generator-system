"""Tests for SSRF allowlist on user-supplied target_url."""

import os
from unittest.mock import patch

import pytest

from src.utils.url_security import UrlSecurityError, validate_target_url


@pytest.mark.parametrize("url", [
    "http://localhost/",
    "http://localhost:8080/",
    "http://127.0.0.1/",
    "http://10.0.0.1/",
    "http://192.168.1.1/",
    "http://172.16.0.1/",
    "http://169.254.169.254/latest/meta-data/",
    "http://metadata.google.internal/",
])
def test_rejects_private_and_metadata_hosts(url: str) -> None:
    with pytest.raises(UrlSecurityError):
        validate_target_url(url)


@pytest.mark.parametrize("url", [
    "ftp://example.com/",
    "file:///etc/passwd",
    "javascript:alert(1)",
])
def test_rejects_unsupported_schemes(url: str) -> None:
    with pytest.raises(UrlSecurityError):
        validate_target_url(url)


def test_allows_public_url() -> None:
    # We use example.com which always resolves to public addresses.
    validate_target_url("https://example.com/")


def test_allowlist_overrides_denial() -> None:
    """SSRF_ALLOWED_HOSTS lets operators permit specific internal hosts."""
    with patch.dict(os.environ, {"SSRF_ALLOWED_HOSTS": "internal.test.local"}):
        # Allowlisted host bypasses the DNS check.
        validate_target_url("http://internal.test.local/health")
