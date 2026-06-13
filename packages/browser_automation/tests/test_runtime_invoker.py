"""Tests for the AgentCore Runtime ARN resolution in runtime_invoker."""

import importlib
import os
from unittest.mock import MagicMock, patch


def _reload_invoker():
    """Import runtime_invoker fresh so module-level env reads are re-evaluated."""
    import src.runtime_invoker as ri
    return importlib.reload(ri)


def test_get_runtime_arn_prefers_env_var():
    """When AGENTCORE_RUNTIME_ARN is set, it is returned without any AWS call."""
    arn = "arn:aws:bedrock-agentcore:us-east-1:123456789012:runtime/avdg_browser_agent-ABC123"
    with patch.dict(os.environ, {"AGENTCORE_RUNTIME_ARN": arn}):
        ri = _reload_invoker()
        with patch("boto3.client") as mock_client:
            assert ri._get_runtime_arn() == arn
            mock_client.assert_not_called()


def test_get_runtime_arn_fallback_uses_control_plane_client():
    """The name-based fallback must call ListAgentRuntimes on the CONTROL-plane
    client (bedrock-agentcore-control) and read the ``agentRuntimes`` key.

    Regression test: previously this used the data-plane ``bedrock-agentcore``
    client, which has no list_agent_runtimes API, so the fallback always failed
    with AttributeError and surfaced a misleading 'could not find runtime' error.
    """
    found_arn = "arn:aws:bedrock-agentcore:us-east-1:123456789012:runtime/avdg_browser_agent-XYZ789"
    with patch.dict(
        os.environ,
        {"AGENTCORE_RUNTIME_ARN": "", "AGENTCORE_AGENT_NAME": "avdg_browser_agent"},
    ):
        ri = _reload_invoker()
        mock_cp = MagicMock()
        mock_cp.list_agent_runtimes.return_value = {
            "agentRuntimes": [
                {"agentRuntimeName": "avdg_browser_agent-XYZ789", "agentRuntimeArn": found_arn},
            ]
        }
        with patch("boto3.client", return_value=mock_cp) as mock_client:
            result = ri._get_runtime_arn()

        assert result == found_arn
        # Must have constructed the control-plane client, not the data plane one.
        called_service = mock_client.call_args_list[0].args[0]
        assert called_service == "bedrock-agentcore-control"


def test_get_runtime_arn_raises_when_not_found():
    """With no env ARN and no matching runtime, a clear RuntimeError is raised."""
    with patch.dict(
        os.environ,
        {"AGENTCORE_RUNTIME_ARN": "", "AGENTCORE_AGENT_NAME": "avdg_browser_agent"},
    ):
        ri = _reload_invoker()
        mock_cp = MagicMock()
        mock_cp.list_agent_runtimes.return_value = {"agentRuntimes": []}
        with patch("boto3.client", return_value=mock_cp):
            try:
                ri._get_runtime_arn()
                assert False, "expected RuntimeError"
            except RuntimeError as e:
                assert "could not find runtime" in str(e)
