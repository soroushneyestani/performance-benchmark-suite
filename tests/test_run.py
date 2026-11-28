"""Check target identity, environment isolation and resource counter interpretation."""
import json
import os
from pathlib import Path
import socket
import unittest
from unittest.mock import patch

from bench.resources import docker_usage, linux_usage
from bench.run import clean_environment, git_provenance, port_of, require_health


class RunnerTests(unittest.TestCase):
    def test_zip_extraction_cannot_inherit_git_parent_revision(self):
        parent = Path.cwd()
        with patch("bench.run.ROOT", parent / "extracted"), patch("bench.run.output", return_value=str(parent)) as git:
            self.assertEqual(git_provenance(), {"source_sha": "unavailable (no Git checkout)", "source_dirty": None})
        git.assert_called_once_with(["git", "rev-parse", "--show-toplevel"])

    def test_literal_loopback_only(self):
        self.assertEqual(port_of("http://127.0.0.1:1234"), 1234)
        for value in ("https://example.com", "http://localhost:80", "http://127.0.0.1:0",
                      "http://127.0.0.1:65536", "http://127.0.0.1:80/", "http://127.0.0.1:80@other"):
            with self.subTest(value=value), self.assertRaises(ValueError):
                port_of(value)

    def test_reject_missing_target(self):
        with socket.socket() as listener:
            listener.bind(("127.0.0.1", 0))
            port = listener.getsockname()[1]
            with self.assertRaises(OSError):
                require_health(f"http://127.0.0.1:{port}", "00" * 24)

    def test_environment_does_not_override_safety_or_output(self):
        variables = {"K6_VUS": "500", "k6_out": "external", "BENCH_TARGET": "https://example.com",
                     "HTTPS_PROXY": "http://proxy.test", "GoDebug": "x=1", "PATH": "bin",
                     "DOCKER_HOST": "ssh://docker.test", "COMPOSE_FILE": "other.yaml"}
        with patch.dict(os.environ, variables, clear=True):
            self.assertEqual(clean_environment(), {"PATH": "bin"})

    def test_linux_cpu_ticks_and_page_rss(self):
        fields = ["S"] + ["0"] * 21
        fields[11], fields[12], fields[21] = "120", "80", "42"
        usage = linux_usage("7 (go ) service) " + " ".join(fields), 100, 4096)
        self.assertEqual((usage.cpu_seconds, usage.rss_bytes), (2.0, 172032))

    def test_docker_memory_units_and_cpu_percent(self):
        sample = {"MemUsage": "1.25MiB / 128MiB", "CPUPerc": "7.5%"}
        self.assertEqual(docker_usage(json.dumps(sample)), (7.5, 1310720))
        sample["MemUsage"] = "unknown / 128MiB"
        with self.assertRaises(ValueError):
            docker_usage(json.dumps(sample))


if __name__ == "__main__":
    unittest.main()
