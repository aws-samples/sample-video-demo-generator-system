"""User settings management."""

from datetime import UTC, datetime

import boto3
from aws_lambda_powertools import Logger

from ..utils.config import get_table_name

logger = Logger()

dynamodb = boto3.resource("dynamodb")

DEFAULT_SETTINGS = {
    "defaultVoice": "Joanna",
    "defaultQuality": "1080p",
    "enableNarration": True,
    "enableEnhancements": True,
    "retentionDays": 90,
    "notificationsEnabled": True,
}


class SettingsService:
    """Manages user settings in DynamoDB."""

    def __init__(self) -> None:
        self._table = dynamodb.Table(get_table_name("user-settings"))

    def get_settings(self, user_id: str) -> dict:
        """Get user settings, returning defaults if none exist."""
        result = self._table.get_item(Key={"userId": user_id})
        return result.get("Item", {"userId": user_id, **DEFAULT_SETTINGS})

    def update_settings(self, user_id: str, updates: dict) -> dict:
        """Update user settings, merging with defaults."""
        allowed = set(DEFAULT_SETTINGS.keys())
        filtered = {k: v for k, v in updates.items() if k in allowed}
        now = datetime.now(UTC).isoformat()
        item = {"userId": user_id, **DEFAULT_SETTINGS, **filtered, "updatedAt": now}
        self._table.put_item(Item=item)
        return item
