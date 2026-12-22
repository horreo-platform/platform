"""Check what charts/service and gitops render. Needs helm, not a cluster."""
import subprocess
import unittest
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
DIGEST = "sha256:" + "a" * 64
SERVICE = ["name=payments-api", "owner=someone", "environment=dev", "image.repository=ghcr.io/org/payments-api"]
KINDS = {"Deployment", "Service", "Ingress", "ServiceAccount", "NetworkPolicy"}


def helm_template(chart, *values):
    sets = [arg for value in values for arg in ("--set", value)]
    return subprocess.run(
        ["helm", "template", "test", str(ROOT / chart), *sets], capture_output=True, text=True, encoding="utf-8"
    )


class ServiceChartTest(unittest.TestCase):
    def render(self, *values):
        result = helm_template("charts/service", *SERVICE, *values)
        self.assertEqual(result.returncode, 0, result.stderr)
        documents = [d for d in yaml.safe_load_all(result.stdout) if d]
        return {d["kind"]: d for d in documents}

    def test_renders_nothing_without_a_digest(self):
        self.assertEqual(self.render("monitoring.enabled=true"), {})

    def test_monitoring_is_off_by_default(self):
        self.assertEqual(self.render(f"image.digest={DIGEST}").keys(), KINDS)

    def test_monitoring_switch_adds_the_service_monitor(self):
        rendered = self.render(f"image.digest={DIGEST}", "monitoring.enabled=true")
        self.assertEqual(rendered.keys(), KINDS | {"ServiceMonitor"})

    def test_prometheus_is_only_allowed_in_when_monitoring_is_on(self):
        for enabled, sources in (("false", 1), ("true", 2)):
            with self.subTest(monitoring=enabled):
                policy = self.render(f"image.digest={DIGEST}", f"monitoring.enabled={enabled}")["NetworkPolicy"]
                self.assertEqual(len(policy["spec"]["ingress"][0]["from"]), sources)

    def test_every_resource_has_the_common_labels(self):
        expected = {"service": "payments-api", "env": "dev", "owner": "someone"}
        for kind, resource in self.render(f"image.digest={DIGEST}", "monitoring.enabled=true").items():
            with self.subTest(kind):
                self.assertEqual(resource["metadata"]["labels"], expected)

    def test_image_uses_the_digest(self):
        pod = self.render(f"image.digest={DIGEST}")["Deployment"]["spec"]["template"]["spec"]
        self.assertEqual(pod["containers"][0]["image"], f"ghcr.io/org/payments-api@{DIGEST}")

    def test_host_includes_the_environment(self):
        ingress = self.render(f"image.digest={DIGEST}")["Ingress"]
        self.assertEqual(ingress["spec"]["rules"][0]["host"], "payments-api.dev.localhost")

    def test_invalid_values_are_rejected(self):
        for value in ("image.digest=latest", "name=Bad_Name", "environment=staging", "resources.limits.memory=null"):
            with self.subTest(value):
                self.assertNotEqual(helm_template("charts/service", *SERVICE, value).returncode, 0)


class GitopsChartTest(unittest.TestCase):
    def test_monitoring_switch_reaches_the_services(self):
        for enabled in (False, True):
            with self.subTest(monitoring=enabled):
                result = helm_template("gitops", f"monitoring={str(enabled).lower()}", "repoURL=x", "revision=main")
                self.assertEqual(result.returncode, 0, result.stderr)
                for app in filter(None, yaml.safe_load_all(result.stdout)):
                    self.assertIs(app["spec"]["source"]["helm"]["valuesObject"]["monitoring"]["enabled"], enabled)


if __name__ == "__main__":
    unittest.main()
