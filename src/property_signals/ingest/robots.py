"""Fail-closed robots checks for sources that require them."""

from urllib.parse import urlsplit
from urllib.robotparser import RobotFileParser

from property_signals.ingest.http import USER_AGENT, fetch


def robot_policy(url: str) -> RobotFileParser:
    parts = urlsplit(url)
    robots_url = f"{parts.scheme}://{parts.netloc}/robots.txt"
    status, _, body = fetch(robots_url)
    if status != 200:
        raise RuntimeError(f"Cannot verify robots policy: HTTP {status}")
    parser = RobotFileParser()
    parser.set_url(robots_url)
    parser.parse(body.decode("utf-8", errors="replace").splitlines())
    return parser


def require_robots_permission(policy: RobotFileParser, url: str) -> None:
    if not policy.can_fetch(USER_AGENT, url):
        raise PermissionError(f"Robots policy disallows {url}")
