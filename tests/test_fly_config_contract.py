from pathlib import Path
import re
import unittest

ROOT = Path(__file__).resolve().parents[1]


class FlyConfigContractTests(unittest.TestCase):
    def test_fly_internal_port_matches_container_listener(self):
        fly = (ROOT / "fly.toml").read_text(encoding="utf-8")
        docker = (ROOT / "Dockerfile").read_text(encoding="utf-8")
        server = (ROOT / "sentinel" / "server.py").read_text(encoding="utf-8")
        match = re.search(r"^\s*internal_port\s*=\s*(\d+)\s*$", fly, re.M)
        self.assertIsNotNone(match)
        port = match.group(1)
        self.assertIn(f"PORT={port}", docker)
        self.assertIn(f"else {port}", server)

    def test_fly_has_http_readiness_check(self):
        fly = (ROOT / "fly.toml").read_text(encoding="utf-8")
        self.assertIn('path = "/api/health"', fly)
        self.assertIn('method = "GET"', fly)
        self.assertIn('[[http_service.checks]]', fly)


if __name__ == "__main__":
    unittest.main()
