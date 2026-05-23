"""API key validation — timing-safe comparison and non-reversible user_id derivation.

Centralizes auth logic so REST handlers, WebSocket $connect, and the API Gateway
Lambda authorizer all use the same semantics.

Security properties:
  * The hash comparison uses ``hmac.compare_digest`` to defeat timing attacks.
  * ``user_id`` is derived from an HMAC of the API key under a separate salt,
    so the value returned to (and stored by) the client is not the SHA-256 of
    the key — disclosing it would not let an attacker probe the stored hash.

Hash storage:
  * Production: read from Secrets Manager via ``API_KEY_HASH_SECRET_ARN``.
    The secret value is a JSON blob ``{"apiKeyHash": "<sha256-hex>"}``. The
    value is fetched lazily on first call and cached for ``_HASH_TTL_SECONDS``
    so rotation propagates without redeploys.
  * Tests / local: ``API_KEY_HASH`` env var is honored as a fallback when no
    secret ARN is configured.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import os
import threading
import time
from typing import Any


_DEFAULT_USER_ID_SALT = b"avdg.user.id.v1"
_HASH_TTL_SECONDS = 300  # 5 min — matches the API Gateway authorizer cache

# Module-level cache so all invocations on a warm Lambda share one fetch.
_cache_lock = threading.Lock()
_cached_hash: str | None = None
_cached_hash_expires_at: float = 0.0

# Lazy import boto3 only when needed — keeps unit tests that mock os.environ
# from incurring botocore import cost.
_secrets_client: Any = None


def _user_id_salt() -> bytes:
    """Return the salt used for user_id derivation.

    Operators may override via the ``USER_ID_SALT`` env var. The default is a
    constant non-secret string — its only purpose is to ensure the user_id is
    not derivable from the SHA-256 of the API key.
    """
    override = os.environ.get("USER_ID_SALT")
    return override.encode() if override else _DEFAULT_USER_ID_SALT


def _get_secrets_client() -> Any:
    global _secrets_client
    if _secrets_client is None:
        import boto3  # noqa: PLC0415 — lazy import for test ergonomics
        _secrets_client = boto3.client("secretsmanager")
    return _secrets_client


def _fetch_hash_from_secret(secret_arn: str) -> str | None:
    """Fetch and parse the apiKeyHash from a Secrets Manager secret.

    Returns the hex hash on success, or ``None`` if the secret is missing or
    malformed.
    """
    try:
        client = _get_secrets_client()
        resp = client.get_secret_value(SecretId=secret_arn)
    except Exception:
        # Surface as "no hash available" rather than raising — caller will
        # treat as 401, which is the safe default.
        return None

    raw = resp.get("SecretString") or ""
    if not raw:
        return None

    # Accept either a raw hex string or a JSON object with apiKeyHash.
    try:
        data = json.loads(raw)
    except json.JSONDecodeError:
        return raw.strip() or None

    if isinstance(data, dict):
        candidate = data.get("apiKeyHash") or data.get("hash") or ""
        return candidate.strip() or None
    return None


def _resolve_stored_hash() -> str | None:
    """Return the hash to compare against, with caching.

    Resolution order:
      1. ``API_KEY_HASH_SECRET_ARN`` (Secrets Manager) — production path.
      2. ``API_KEY_HASH`` env var (test / local fallback).
    """
    global _cached_hash, _cached_hash_expires_at

    # Test/local fallback short-circuits the cache so unit tests can flip
    # the env var per-test with patch.dict and see the new value immediately.
    secret_arn = os.environ.get("API_KEY_HASH_SECRET_ARN", "")
    if not secret_arn:
        env_hash = os.environ.get("API_KEY_HASH", "")
        return env_hash or None

    now = time.monotonic()
    with _cache_lock:
        if _cached_hash and now < _cached_hash_expires_at:
            return _cached_hash
        fetched = _fetch_hash_from_secret(secret_arn)
        if fetched:
            _cached_hash = fetched
            _cached_hash_expires_at = now + _HASH_TTL_SECONDS
        return fetched


def _invalidate_cache() -> None:
    """Reset the in-memory cache. Intended for tests."""
    global _cached_hash, _cached_hash_expires_at
    with _cache_lock:
        _cached_hash = None
        _cached_hash_expires_at = 0.0


def validate_api_key(api_key: str) -> str | None:
    """Validate an API key against the stored hash and return a user_id.

    Returns ``None`` when the key is empty, when the stored hash is unset, or
    when the comparison fails. Callers should treat ``None`` as 401.
    """
    if not api_key:
        return None

    stored_hash = _resolve_stored_hash()
    if not stored_hash:
        return None

    api_key_hash = hashlib.sha256(api_key.encode()).hexdigest()

    # Constant-time comparison defeats timing side-channels on the stored hash.
    if not hmac.compare_digest(api_key_hash, stored_hash):
        return None

    return derive_user_id(api_key)


def derive_user_id(api_key: str) -> str:
    """Derive a stable, non-reversible user_id from an API key.

    Same key → same id (so DynamoDB keys are stable across requests). The id is
    HMAC(salt, api_key) truncated to 12 hex chars, so it does not leak the
    SHA-256 hash of the key.
    """
    digest = hmac.new(_user_id_salt(), api_key.encode(), hashlib.sha256).hexdigest()
    return f"user-{digest[:12]}"
