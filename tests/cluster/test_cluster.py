"""Acceptance checks for a cluster created by `task up`.

HORREO_TEST_SERVICE is a registered service (payments-api by default).
HORREO_TEST_REPO is a Git repository with its deploy branch that the tests may change.
Without it, the tests that push commits are skipped.
"""
import copy
import json
import os
import subprocess
import tempfile
import time
import unittest
import urllib.error
import urllib.request
from pathlib import Path

import yaml

SERVICE = os.environ.get("HORREO_TEST_SERVICE", "payments-api")
REPO = os.environ.get("HORREO_TEST_REPO")
DEV = f"{SERVICE}-dev"
PROD = f"{SERVICE}-prod"


def kubectl(*args, stdin=None):
    command = ["kubectl", "--context", "k3d-horreo", *args]
    return subprocess.run(command, input=stdin, capture_output=True, text=True, encoding="utf-8")


def get(host, path="/readyz"):
    """Request through Traefik. Sending Host avoids depending on *.localhost in DNS."""
    request = urllib.request.Request(f"http://127.0.0.1:8080{path}", headers={"Host": f"{host}:8080"})
    try:
        with urllib.request.urlopen(request, timeout=5) as response:
            return response.status
    except urllib.error.HTTPError as error:
        return error.code
    except OSError:
        return 0


def deployment(namespace):
    result = kubectl("-n", namespace, "get", "deployment", SERVICE, "-o", "json")
    return json.loads(result.stdout) if result.returncode == 0 else None


def image(namespace):
    found = deployment(namespace)
    return found and found["spec"]["template"]["spec"]["containers"][0]["image"]


class ClusterTest(unittest.TestCase):
    def wait_for(self, condition, seconds, message):
        deadline = time.monotonic() + seconds
        while time.monotonic() < deadline:
            if condition():
                return
            time.sleep(2)
        self.fail(f"{message} (waited {seconds} s)")


class PlatformTest(ClusterTest):
    def test_service_answers_through_the_ingress(self):
        self.wait_for(lambda: get(f"{SERVICE}.dev.localhost") == 200, 60, f"{DEV} does not answer")

    def test_argo_cd_answers_through_the_ingress(self):
        self.wait_for(lambda: get("argocd.localhost", "/healthz") == 200, 60, "Argo CD does not answer")

    def test_deleted_deployment_is_restored(self):
        before = deployment(DEV)["metadata"]["uid"]
        self.assertEqual(kubectl("-n", DEV, "delete", "deployment", SERVICE).returncode, 0)

        def restored():
            now = deployment(DEV)
            return now and now["metadata"]["uid"] != before and now.get("status", {}).get("availableReplicas")

        self.wait_for(restored, 180, "Argo CD did not restore the Deployment")

    def test_other_namespaces_cannot_reach_the_service(self):
        # The service image has no shell or curl, but it does have Node.
        script = (
            f"fetch('http://{SERVICE}.{DEV}/readyz', {{signal: AbortSignal.timeout(5000)}})"
            ".then(r => console.log('reached', r.status), e => console.log('blocked', e.cause?.code ?? e.name))"
        )
        pod = f"network-probe-{int(time.time())}"
        self.addCleanup(kubectl, "-n", "default", "delete", "pod", pod, "--ignore-not-found", "--wait=false")
        created = kubectl(
            "-n", "default", "run", pod, "--restart=Never", f"--image={image(DEV)}",
            "--command", "--", "/nodejs/bin/node", "-e", script,
        )  # fmt: skip
        self.assertEqual(created.returncode, 0, created.stderr)
        # Read the logs once it has finished: attaching to a pod this short can miss its output.
        done = kubectl(
            "-n", "default", "wait", f"pod/{pod}", "--for=jsonpath={.status.phase}=Succeeded", "--timeout=60s"
        )
        self.assertEqual(done.returncode, 0, done.stderr)
        # Any other reason, such as a DNS error, proves nothing about the network policy.
        self.assertRegex(kubectl("-n", "default", "logs", pod).stdout, r"^blocked (ECONNREFUSED|TimeoutError)")


class PolicyTest(ClusterTest):
    """The API server evaluates policies in a server-side dry run, and nothing gets created."""

    def setUp(self):
        template = deployment(DEV)["spec"]["template"]
        self.pod = {
            "apiVersion": "v1", "kind": "Pod",
            "metadata": {"name": "policy-check", "namespace": DEV}, "spec": template["spec"],
        }  # fmt: skip

    def create(self, change=None):
        pod = copy.deepcopy(self.pod)
        if change:
            change(pod["spec"], pod["spec"]["containers"][0])
        return kubectl("create", "--dry-run=server", "-f", "-", stdin=json.dumps(pod))

    def test_a_pod_from_the_chart_is_accepted(self):
        result = self.create()
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_pods_that_break_a_rule_are_rejected(self):
        digest = image(DEV).partition("@")[2]
        cases = {
            "other registry": (lambda s, c: c.update(image=f"docker.io/library/nginx@{digest}"), "Images must come"),
            "tag": (lambda s, c: c.update(image=image(DEV).partition("@")[0] + ":main"), "Images must come"),
            "no limits": (lambda s, c: c.pop("resources"), "CPU and memory limits"),
            "no memory limit": (lambda s, c: c["resources"]["limits"].pop("memory"), "CPU and memory limits"),
            "writable": (lambda s, c: c["securityContext"].update(readOnlyRootFilesystem=False), "read-only root"),
            "init container": (
                lambda s, c: s.update(initContainers=[
                    # Init containers cannot have probes: Kubernetes would reject the pod before the policy does.
                    {k: v for k, v in c.items() if not k.endswith("Probe")} | {"name": "init", "image": "busybox"}
                ]),
                "Images must come",
            ),
            "root": (lambda s, c: s["securityContext"].update(runAsNonRoot=False, runAsUser=0), "PodSecurity"),
            "privileged": (
                lambda s, c: c["securityContext"].update(privileged=True, allowPrivilegeEscalation=True), "PodSecurity",
            ),
        }  # fmt: skip
        for name, (change, reason) in cases.items():
            with self.subTest(name):
                result = self.create(change)
                self.assertNotEqual(result.returncode, 0, "the pod was accepted")
                self.assertIn(reason, result.stderr)


@unittest.skipUnless(REPO, "HORREO_TEST_REPO is not set")
class DeliveryTest(ClusterTest):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.clone = Path(tmp.name)
        self.git("clone", "-q", "--branch", "deploy", REPO, ".")

    def git(self, *args):
        identity = ["-c", "user.name=test", "-c", "user.email=test@example.com"]
        subprocess.run(["git", "-C", str(self.clone), *identity, *args], check=True, capture_output=True)

    def values(self, environment):
        return yaml.safe_load((self.clone / f"values-{environment}.yaml").read_text(encoding="utf-8"))

    def push(self, environment, values):
        (self.clone / f"values-{environment}.yaml").write_text(yaml.safe_dump(values), encoding="utf-8")
        self.git("commit", "-qam", f"Change {environment}")
        self.git("push", "-q", "origin", "deploy")

    def test_git_change_reaches_dev(self):
        values = self.values("dev")
        values["env"]["TEST_MARK"] = mark = str(int(time.time()))
        self.push("dev", values)

        def arrived():
            env = deployment(DEV)["spec"]["template"]["spec"]["containers"][0].get("env", [])
            return {"name": "TEST_MARK", "value": mark} in env

        self.wait_for(arrived, 240, "The change did not arrive")

    def test_promotion_and_rollback(self):
        previous, promoted = image(PROD), image(DEV)
        self.assertNotEqual(previous, promoted, "prod must start with another version")
        self.push("prod", {**self.values("prod"), "image": self.values("dev")["image"]})
        self.wait_for_prod(promoted)

        self.git("revert", "--no-edit", "HEAD")
        self.git("push", "-q", "origin", "deploy")
        self.wait_for_prod(previous)

    def wait_for_prod(self, expected):
        """Send requests during the whole change: none may fail."""
        # Not /readyz: a pod that is shutting down answers 503 there while it still serves requests.
        failed, finished = [], None
        deadline = time.monotonic() + 300
        # Keep going for 15 s after the change, until the old pod has stopped.
        while finished is None or time.monotonic() < finished + 15:
            self.assertLess(time.monotonic(), deadline, f"{PROD} did not change to {expected}")
            for _ in range(10):
                status = get(f"{SERVICE}.prod.localhost", "/healthz")
                if status != 200:
                    failed.append(status)
                time.sleep(0.1)
            if finished is None and image(PROD) == expected:
                rollout = kubectl("-n", PROD, "rollout", "status", f"deployment/{SERVICE}", "--watch=false")
                if "successfully rolled out" in rollout.stdout:
                    finished = time.monotonic()
        self.assertEqual(failed, [], "Some requests failed during the change")


if __name__ == "__main__":
    unittest.main()
