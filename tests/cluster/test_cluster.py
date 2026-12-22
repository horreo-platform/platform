"""Phase 1 acceptance checks. They need a cluster created by `task up`."""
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

VALUES = "gitops/examples/hello/values-dev.yaml"


def kubectl(*args):
    command = ["kubectl", "--context", "k3d-horreo", *args]
    return subprocess.run(command, capture_output=True, text=True, encoding="utf-8")


def get(host, path="/"):
    """Request through Traefik. Sending Host avoids depending on *.localhost in DNS."""
    request = urllib.request.Request(f"http://127.0.0.1:8080{path}", headers={"Host": f"{host}:8080"})
    try:
        with urllib.request.urlopen(request, timeout=5) as response:
            return response.status, response.read().decode()
    except urllib.error.HTTPError as error:
        return error.code, ""
    except OSError:
        return 0, ""


class ClusterTest(unittest.TestCase):
    def wait_for(self, condition, seconds, message):
        deadline = time.monotonic() + seconds
        while time.monotonic() < deadline:
            if condition():
                return
            time.sleep(2)
        self.fail(f"{message} (waited {seconds} s)")

    def deployment(self):
        result = kubectl("-n", "hello-dev", "get", "deployment", "hello", "-o", "json")
        return json.loads(result.stdout) if result.returncode == 0 else None

    def test_example_service_answers_through_the_ingress(self):
        self.wait_for(lambda: get("hello.dev.localhost", "/readyz")[0] == 200, 60, "hello does not answer")

    def test_argo_cd_answers_through_the_ingress(self):
        self.wait_for(lambda: get("argocd.localhost", "/healthz")[0] == 200, 60, "Argo CD does not answer")

    def test_deleted_deployment_is_restored(self):
        before = self.deployment()["metadata"]["uid"]
        self.assertEqual(kubectl("-n", "hello-dev", "delete", "deployment", "hello").returncode, 0)

        def restored():
            now = self.deployment()
            return now and now["metadata"]["uid"] != before and now.get("status", {}).get("availableReplicas")

        self.wait_for(restored, 180, "Argo CD did not restore the Deployment")

    def test_other_namespaces_cannot_reach_the_service(self):
        image = yaml.safe_load(Path(__file__).parents[2].joinpath(VALUES).read_text(encoding="utf-8"))["image"]
        pod = f"network-probe-{int(time.time())}"
        self.addCleanup(kubectl, "-n", "default", "delete", "pod", pod, "--ignore-not-found", "--wait=false")
        created = kubectl(
            "-n", "default", "run", pod, "--restart=Never",
            f"--image={image['repository']}@{image['digest']}", "--command", "--",
            "sh", "-c", "curl -s -o /dev/null -m 5 http://hello.hello-dev/readyz; echo exit=$?",
        )  # fmt: skip
        self.assertEqual(created.returncode, 0, created.stderr)
        # Read the logs once it has finished: attaching to a pod this short can miss its output.
        done = kubectl(
            "-n", "default", "wait", f"pod/{pod}", "--for=jsonpath={.status.phase}=Succeeded", "--timeout=60s"
        )
        self.assertEqual(done.returncode, 0, done.stderr)
        output = kubectl("-n", "default", "logs", pod).stdout
        # 7 is refused and 28 is timed out. Anything else, such as a DNS error, proves nothing.
        self.assertRegex(output, r"exit=(7|28)\b")

    @unittest.skipUnless(os.environ.get("HORREO_TEST_REPO"), "HORREO_TEST_REPO is not a writable Git repository")
    def test_git_change_reaches_the_cluster(self):
        message = f"Changed at {int(time.time())}"
        with tempfile.TemporaryDirectory() as clone:
            def git(*args):
                subprocess.run(["git", "-C", clone, *args], check=True, capture_output=True)

            git("clone", "-q", os.environ["HORREO_TEST_REPO"], ".")
            path = Path(clone, VALUES)
            values = yaml.safe_load(path.read_text(encoding="utf-8"))
            values["env"]["PODINFO_UI_MESSAGE"] = message
            path.write_text(yaml.safe_dump(values), encoding="utf-8")
            git("-c", "user.name=test", "-c", "user.email=test@example.com", "commit", "-qam", "Change message")
            git("push", "-q", "origin", "HEAD")
        self.wait_for(lambda: message in get("hello.dev.localhost")[1], 240, "The change did not arrive")


if __name__ == "__main__":
    unittest.main()
