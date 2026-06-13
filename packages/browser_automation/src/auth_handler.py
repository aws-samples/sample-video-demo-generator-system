"""Authentication handling — Secrets Manager credentials, session injection."""

import asyncio
import json

import boto3
from aws_lambda_powertools import Logger

from .browser_manager import BrowserManager

logger = Logger()
secrets = boto3.client("secretsmanager")


class AuthHandler:
    """Handles authentication for browser automation via Playwright."""

    async def authenticate(self, browser: BrowserManager, auth_config: dict) -> bool:
        """Perform authentication based on config type."""
        auth_type = auth_config.get("type", "NONE")

        if auth_type == "NONE":
            return True
        if auth_type == "CREDENTIALS":
            return await self._credential_auth(browser, auth_config)
        if auth_type == "SESSION":
            return await self._session_auth(browser, auth_config)

        logger.warning("Unknown auth type", auth_type=auth_type)
        return False

    async def _credential_auth(self, browser: BrowserManager, config: dict) -> bool:
        """Authenticate using credentials from Secrets Manager."""
        cred_config = config.get("credentials", {})
        secret_arn = cred_config.get("secretArn", "")
        login_url = cred_config.get("loginUrl", "")

        if not secret_arn or not login_url:
            logger.error("Missing credential config")
            return False

        try:
            secret = secrets.get_secret_value(SecretId=secret_arn)
            creds = json.loads(secret["SecretString"])
            username = creds.get(cred_config.get("usernameField", "username"))
            password = creds.get(cred_config.get("passwordField", "password"))

            await browser.navigate(login_url)
            await asyncio.sleep(2)  # Wait for login page to load

            # Use Playwright selectors for login form
            username_sel = cred_config.get("usernameSelector", "input[type='text'], input[type='email']")
            password_sel = cred_config.get("passwordSelector", "input[type='password']")
            submit_sel = cred_config.get("submitSelector", "button[type='submit'], input[type='submit']")

            await browser.type_text(username_sel, username)
            await browser.type_text(password_sel, password)
            await browser.click(submit_sel)
            await asyncio.sleep(3)  # Wait for auth to complete

            logger.info("Credential authentication completed")
            return True
        except Exception as e:
            logger.error("Credential auth failed", error=str(e))
            return False

    async def _session_auth(self, browser: BrowserManager, config: dict) -> bool:
        """Authenticate using pre-existing session cookies."""
        cookies = config.get("cookies", [])
        if cookies:
            context = browser.page.context
            await context.add_cookies(cookies)
            logger.info("Session cookies injected", count=len(cookies))
        return True
