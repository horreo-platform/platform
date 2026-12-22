import contextlib
import io
import tempfile
import unittest
from pathlib import Path

import check_versions

REPO_ROOT = Path(__file__).resolve().parent.parent

CHECKOUT = "a" * 40
SETUP_TOFU = "b" * 40
SETUP_TASK = "c" * 40

VERSIONS = f"""\
tools:
  tofu:
    version: "1.2.3"
  task:
    version: "3.4.5"
ci:
  trivy:
    version: "5.0.0"
    linux_amd64_sha256: abc
providers:
  helm:
    version: "4.0.0"
linters:
  yamllint: "1.0.0"
  zizmor: "2.0.0"
  pyyaml: "6.0.0"
actions:
  actions/checkout:
    version: v1.0.0
    sha: {CHECKOUT}
  opentofu/setup-opentofu:
    version: v2.0.0
    sha: {SETUP_TOFU}
  go-task/setup-task:
    version: v3.0.0
    sha: {SETUP_TASK}
"""

WORKFLOW = f"""\
on: push
jobs:
  build:
    runs-on: ubuntu-24.04
    steps:
      - uses: actions/checkout@{CHECKOUT} # v1.0.0
      - uses: "opentofu/setup-opentofu@{SETUP_TOFU}"  # v2.0.0
        with:
          tofu_version: "1.2.3"
      - uses: go-task/setup-task@{SETUP_TASK} # v3.0.0
        with:
          version: 3.4.5
      - uses: ./.github/actions/local
"""

REQUIREMENTS = """\
# comment
yamllint==1.0.0
zizmor==2.0.0  # trailing comment
pyyaml==6.0.0
"""

TOFU = """\
terraform {
  # required_version = "= 0.0.1"
  required_version = "= 1.2.3"
  required_providers {
    helm = {
      source  = "hashicorp/helm"
      version = "= 4.0.0"
    }
  }
}
"""

WORKFLOW_PATH = ".github/workflows/ci.yml"


class CheckTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.write("versions.yaml", VERSIONS)
        self.write("requirements-dev.txt", REQUIREMENTS)
        self.write("infra/versions.tf", TOFU)
        self.write(WORKFLOW_PATH, WORKFLOW)
        self.write("README.md", "winget install --id Task.Task --version 3.4.5\n")

    def write(self, path, text):
        target = self.root / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding="utf-8")

    def replace(self, path, old, new):
        text = (self.root / path).read_text(encoding="utf-8")
        self.assertIn(old, text)
        self.write(path, text.replace(old, new, 1))

    def assert_problem(self, *fragments):
        problems = check_versions.check(self.root)
        self.assertEqual(len(problems), 1, problems)
        for fragment in fragments:
            self.assertIn(fragment, problems[0])

    def add_step(self, uses_line):
        self.write(WORKFLOW_PATH, WORKFLOW + f"      - {uses_line}\n")

    def test_matching_tree_passes(self):
        self.assertEqual(check_versions.check(self.root), [])

    def test_tag_instead_of_sha(self):
        self.add_step("uses: actions/checkout@v1 # v1.0.0")
        self.assert_problem("ci.yml", "40-character")

    def test_short_sha(self):
        self.add_step(f"uses: actions/checkout@{CHECKOUT[:7]} # v1.0.0")
        self.assert_problem("40-character")

    def test_missing_ref(self):
        self.add_step("uses: actions/checkout")
        self.assert_problem("40-character")

    def test_unlisted_action(self):
        self.add_step(f"uses: someone/else@{CHECKOUT} # v1.0.0")
        self.assert_problem("someone/else", "not listed")

    def test_different_sha(self):
        self.add_step(f"uses: actions/checkout@{'d' * 40} # v1.0.0")
        self.assert_problem("SHA", CHECKOUT)

    def test_missing_version_comment(self):
        self.add_step(f"uses: actions/checkout@{CHECKOUT}")
        self.assert_problem("comment", "v1.0.0")

    def test_different_version_comment(self):
        self.add_step(f"uses: actions/checkout@{CHECKOUT} # v1.0.1")
        self.assert_problem("comment", "v1.0.0")

    def test_action_subpath_uses_repository_entry(self):
        self.add_step(f"uses: actions/checkout/sub/dir@{CHECKOUT} # v1.0.0")
        self.assertEqual(check_versions.check(self.root), [])

    def test_quoted_value_is_checked(self):
        self.add_step("uses: 'actions/checkout@v1' # v1.0.0")
        self.assert_problem("40-character")

    def test_flow_style_step_is_checked(self):
        self.add_step("{uses: actions/checkout@v1}")
        self.assert_problem("40-character")

    def test_job_level_reusable_workflow_is_checked(self):
        self.write(".github/workflows/call.yaml",
                   "on: push\njobs:\n  call:\n    uses: o/r/.github/workflows/w.yml@main\n")
        self.assert_problem("call.yaml", "40-character")

    def test_composite_action_is_checked(self):
        self.write(".github/actions/local/action.yml",
                   "runs:\n  using: composite\n  steps:\n    - uses: actions/checkout@v1\n")
        self.assert_problem("action.yml", "40-character")

    def test_docker_without_digest(self):
        self.add_step("uses: docker://alpine:3.20")
        self.assert_problem("docker://", "digest")

    def test_docker_with_digest(self):
        self.add_step(f"uses: docker://alpine@sha256:{'e' * 64}")
        self.assertEqual(check_versions.check(self.root), [])

    def test_unparseable_workflow(self):
        self.write(WORKFLOW_PATH, "jobs: [\n")
        self.assert_problem("ci.yml", "invalid YAML")

    def test_different_tofu_version_in_workflow(self):
        self.replace(WORKFLOW_PATH, 'tofu_version: "1.2.3"', 'tofu_version: "1.2.4"')
        self.assert_problem("tofu_version", "1.2.3")

    def test_missing_tofu_version_in_workflow(self):
        self.replace(WORKFLOW_PATH, '        with:\n          tofu_version: "1.2.3"\n', "")
        self.assert_problem("tofu_version", "1.2.3")

    def test_different_task_version_in_workflow(self):
        self.replace(WORKFLOW_PATH, "version: 3.4.5", "version: 3.x")
        self.assert_problem("version", "3.4.5")

    def test_requirements_different_version(self):
        self.replace("requirements-dev.txt", "zizmor==2.0.0", "zizmor==2.0.1")
        self.assert_problem("zizmor", "2.0.0")

    def test_requirements_missing_package(self):
        self.replace("requirements-dev.txt", "yamllint==1.0.0\n", "")
        self.assert_problem("yamllint", "missing")

    def test_requirements_extra_package(self):
        self.replace("requirements-dev.txt", "pyyaml", "other==1.0\npyyaml")
        self.assert_problem("other", "not listed")

    def test_requirements_unpinned_line(self):
        self.replace("requirements-dev.txt", "# comment", "other>=1.0")
        self.assert_problem("other>=1.0", "==")

    def test_missing_requirements_file(self):
        (self.root / "requirements-dev.txt").unlink()
        self.assert_problem("requirements-dev.txt", "not found")

    def test_different_required_version(self):
        self.replace("infra/versions.tf", '  required_version = "= 1.2.3"', '  required_version = ">= 1.2.3"')
        self.assert_problem("versions.tf", "= 1.2.3")

    def test_missing_required_version(self):
        self.replace("infra/versions.tf", '  required_version = "= 1.2.3"\n  req', "  req")
        self.assert_problem("required_version", "= 1.2.3")

    def test_different_pin_in_an_environment_variable(self):
        self.replace(WORKFLOW_PATH, "    steps:", '    env:\n      TRIVY_VERSION: "4.0.0"\n    steps:')
        self.assert_problem("TRIVY_VERSION", "5.0.0")

    def test_different_provider_version(self):
        self.replace("infra/versions.tf", "= 4.0.0", "~> 4.0")
        self.assert_problem("provider helm", "= 4.0.0")

    def test_unlisted_provider(self):
        self.write("infra/modules/a/main.tf", 'terraform {\n  required_providers {\n    aws = { version = "= 1.0.0" }\n  }\n}\n')
        self.assert_problem("provider aws", "not listed")

    def test_different_task_version_in_readme(self):
        self.replace("README.md", "3.4.5", "3.4.4")
        self.assert_problem("README.md", "3.4.5")

    def test_floating_version_in_versions(self):
        for floating in ("5.x", ">=96", "1.2"):
            with self.subTest(floating):
                self.write("versions.yaml", VERSIONS + f'charts:\n  loki:\n    version: "{floating}"\n')
                self.assert_problem("charts: loki", floating)

    def test_latest_runner(self):
        self.replace(WORKFLOW_PATH, "ubuntu-24.04", "ubuntu-latest")
        self.assert_problem("runs-on", "ubuntu-latest")

    def test_latest_container(self):
        self.replace(WORKFLOW_PATH, "    steps:", "    container: node:latest\n    steps:")
        self.assert_problem("container", "node:latest")

    def test_latest_in_versions(self):
        self.replace("versions.yaml", "linters:", "cluster:\n  k3s:\n    version: v1.0.0\n    image: rancher/k3s:latest\nlinters:")
        self.assert_problem("versions.yaml", "latest")

    def test_all_problems_are_listed_and_exit_code_is_1(self):
        self.replace("requirements-dev.txt", "zizmor==2.0.0", "zizmor==2.0.1")
        self.add_step("uses: actions/checkout@v1")
        output = io.StringIO()
        with contextlib.redirect_stdout(output), contextlib.redirect_stderr(output):
            code = check_versions.main(self.root)
        self.assertEqual(code, 1)
        self.assertIn("zizmor", output.getvalue())
        self.assertIn("40-character", output.getvalue())

    def test_exit_code_is_0_when_clean(self):
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(check_versions.main(self.root), 0)


class RepositoryTest(unittest.TestCase):
    def test_this_repository_passes(self):
        self.assertEqual(check_versions.check(REPO_ROOT), [])


if __name__ == "__main__":
    unittest.main()
