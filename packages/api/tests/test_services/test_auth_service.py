"""Tests for AuthService (auth_login handler logic)."""

import hashlib
import json
import os
from unittest.mock import MagicMock, patch


def test_api_key_hash_comparison():
    """Verify SHA-256 hashing matches expected behavior."""
    key = "my-secret-key"
    expected = hashlib.sha256(key.encode()).hexdigest()
    assert len(expected) == 64
    assert hashlib.sha256(key.encode()).hexdigest() == expected


def test_different_keys_produce_different_hashes():
    h1 = hashlib.sha256(b"key-1").hexdigest()
    h2 = hashlib.sha256(b"key-2").hexdigest()
    assert h1 != h2


def test_user_id_is_stable_and_prefixed():
    """user_id is derived deterministically and prefixed with 'user-'."""
    from src.services.api_key_auth import derive_user_id

    key = "test-key"
    user_id_1 = derive_user_id(key)
    user_id_2 = derive_user_id(key)
    assert user_id_1 == user_id_2
    assert user_id_1.startswith("user-")
    assert len(user_id_1) == 17


def test_user_id_does_not_leak_sha256_hash():
    """The user_id must NOT be derivable from the SHA-256 of the API key."""
    from src.services.api_key_auth import derive_user_id

    key = "test-key"
    sha = hashlib.sha256(key.encode()).hexdigest()
    user_id = derive_user_id(key)
    user_id_suffix = user_id[len("user-"):]
    assert user_id_suffix not in sha


def test_validate_returns_none_for_unset_env():
    """If neither secret ARN nor env hash is set, validation must fail closed."""
    from src.services import api_key_auth

    api_key_auth._invalidate_cache()
    with patch.dict(os.environ, {"API_KEY_HASH": "", "API_KEY_HASH_SECRET_ARN": ""}, clear=False):
        assert api_key_auth.validate_api_key("anything") is None


def test_validate_returns_none_for_empty_key():
    from src.services import api_key_auth

    assert api_key_auth.validate_api_key("") is None


def test_validate_returns_user_id_for_correct_key_via_env():
    """Env-var fallback path (test/local)."""
    from src.services import api_key_auth

    api_key_auth._invalidate_cache()
    key = "the-real-key"
    expected_hash = hashlib.sha256(key.encode()).hexdigest()
    with patch.dict(
        os.environ,
        {"API_KEY_HASH": expected_hash, "API_KEY_HASH_SECRET_ARN": ""},
        clear=False,
    ):
        result = api_key_auth.validate_api_key(key)
    assert result == api_key_auth.derive_user_id(key)


def test_validate_uses_constant_time_comparison():
    """Sanity-check that the module imports hmac.compare_digest."""
    import inspect
    from src.services import api_key_auth

    source = inspect.getsource(api_key_auth)
    assert "hmac.compare_digest" in source


def test_validate_reads_hash_from_secrets_manager_json():
    """Production path: secret string is JSON {"apiKeyHash": "<hex>"}."""
    from src.services import api_key_auth

    api_key_auth._invalidate_cache()

    key = "prod-key"
    expected_hash = hashlib.sha256(key.encode()).hexdigest()
    fake_client = MagicMock()
    fake_client.get_secret_value.return_value = {
        "SecretString": json.dumps({"apiKeyHash": expected_hash})
    }

    with patch.object(api_key_auth, "_secrets_client", fake_client), patch.dict(
        os.environ,
        {"API_KEY_HASH_SECRET_ARN": "arn:aws:secretsmanager:us-east-1:1:secret:test-XYZ"},
        clear=False,
    ):
        result = api_key_auth.validate_api_key(key)
    assert result == api_key_auth.derive_user_id(key)
    fake_client.get_secret_value.assert_called_once()


def test_validate_caches_secret_value_across_calls():
    """Repeated validations on the same warm Lambda should not re-fetch."""
    from src.services import api_key_auth

    api_key_auth._invalidate_cache()

    key = "prod-key"
    expected_hash = hashlib.sha256(key.encode()).hexdigest()
    fake_client = MagicMock()
    fake_client.get_secret_value.return_value = {
        "SecretString": json.dumps({"apiKeyHash": expected_hash})
    }

    with patch.object(api_key_auth, "_secrets_client", fake_client), patch.dict(
        os.environ,
        {"API_KEY_HASH_SECRET_ARN": "arn:aws:secretsmanager:us-east-1:1:secret:test-XYZ"},
        clear=False,
    ):
        for _ in range(5):
            assert api_key_auth.validate_api_key(key) is not None

    assert fake_client.get_secret_value.call_count == 1


def test_validate_accepts_raw_hex_secret_value():
    """Backwards compat: secret string is a bare hex hash."""
    from src.services import api_key_auth

    api_key_auth._invalidate_cache()

    key = "prod-key"
    expected_hash = hashlib.sha256(key.encode()).hexdigest()
    fake_client = MagicMock()
    fake_client.get_secret_value.return_value = {"SecretString": expected_hash}

    with patch.object(api_key_auth, "_secrets_client", fake_client), patch.dict(
        os.environ,
        {"API_KEY_HASH_SECRET_ARN": "arn:aws:secretsmanager:us-east-1:1:secret:test-XYZ"},
        clear=False,
    ):
        assert api_key_auth.validate_api_key(key) is not None


def test_validate_fails_closed_when_secret_fetch_errors():
    """If Secrets Manager throws, treat as no hash available (401)."""
    from src.services import api_key_auth

    api_key_auth._invalidate_cache()

    fake_client = MagicMock()
    fake_client.get_secret_value.side_effect = RuntimeError("boom")

    with patch.object(api_key_auth, "_secrets_client", fake_client), patch.dict(
        os.environ,
        {"API_KEY_HASH_SECRET_ARN": "arn:aws:secretsmanager:us-east-1:1:secret:test-XYZ"},
        clear=False,
    ):
        assert api_key_auth.validate_api_key("anything") is None
