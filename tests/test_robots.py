from urllib.robotparser import RobotFileParser

import pytest

from property_signals.ingest.robots import require_robots_permission


def test_robots_disallow_is_enforced():
    policy = RobotFileParser()
    policy.parse(["User-agent: *", "Disallow: /private", "Allow: /"])
    require_robots_permission(policy, "https://example.org/public")
    with pytest.raises(PermissionError):
        require_robots_permission(policy, "https://example.org/private")
