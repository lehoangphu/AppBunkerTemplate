"""Server-side GitHub App delivery for feedback issues.

Only an installation token minted for the configured App installation can reach the fixed repository;
the browser never sees the private key, token, repository, or labels.
"""

from __future__ import annotations

import os
import time
from dataclasses import dataclass

import requests

try:
    import jwt
except ImportError:  # pragma: no cover - dependency is installed in deployment
    jwt = None

GITHUB_API = "https://api.github.com"
TIMEOUT = (5, 15)


class DeliveryUnknown(RuntimeError):
    """The provider may have accepted a request before the connection failed."""


class ProviderError(RuntimeError):
    """GitHub rejected the request or is not configured."""


def configured() -> bool:
    return bool(
        jwt
        and os.environ.get("GITHUB_FEEDBACK_REPOSITORY", "").strip()
        and os.environ.get("GITHUB_APP_ID")
        and os.environ.get("GITHUB_APP_INSTALLATION_ID")
        and os.environ.get("GITHUB_APP_PRIVATE_KEY")
    )


def _private_key() -> str:
    return os.environ["GITHUB_APP_PRIVATE_KEY"].replace("\\n", "\n")


def _app_jwt() -> str:
    issued = int(time.time())
    return jwt.encode(
        {"iat": issued - 30, "exp": issued + 540, "iss": os.environ["GITHUB_APP_ID"]},
        _private_key(),
        algorithm="RS256",
    )


def _installation_token() -> str:
    url = f"{GITHUB_API}/app/installations/{os.environ['GITHUB_APP_INSTALLATION_ID']}/access_tokens"
    try:
        response = requests.post(
            url,
            headers={"Authorization": f"Bearer {_app_jwt()}", "Accept": "application/vnd.github+json"},
            timeout=TIMEOUT,
        )
    except requests.RequestException as exc:
        raise DeliveryUnknown("GitHub token request did not settle") from exc
    if response.status_code not in (200, 201):
        raise ProviderError(f"GitHub App installation rejected ({response.status_code})")
    try:
        token = response.json().get("token")
    except ValueError as exc:
        raise ProviderError("GitHub App returned invalid token data") from exc
    if not token:
        raise ProviderError("GitHub App returned no installation token")
    return token


@dataclass(frozen=True)
class IssueReceipt:
    number: int
    url: str


def create_issue(*, title: str, body: str, labels: list[str]) -> IssueReceipt:
    """Create one issue, with a bounded request and no retry after uncertainty."""
    if not configured():
        raise ProviderError("GitHub App delivery is not configured")
    repository = os.environ["GITHUB_FEEDBACK_REPOSITORY"].strip()
    token = _installation_token()
    try:
        response = requests.post(
            f"{GITHUB_API}/repos/{repository}/issues",
            headers={
                "Authorization": f"Bearer {token}",
                "Accept": "application/vnd.github+json",
                "X-GitHub-Api-Version": "2022-11-28",
            },
            json={"title": title[:200], "body": body[:60000], "labels": ["feedback"] if labels else []},
            timeout=TIMEOUT,
        )
    except requests.RequestException as exc:
        raise DeliveryUnknown("GitHub issue request did not settle") from exc
    if response.status_code not in (200, 201):
        raise ProviderError(f"GitHub issue creation rejected ({response.status_code})")
    try:
        data = response.json()
        number = int(data["number"])
        url = str(data["html_url"])
    except (KeyError, TypeError, ValueError) as exc:
        raise ProviderError("GitHub returned invalid issue data") from exc
    return IssueReceipt(number=number, url=url)
