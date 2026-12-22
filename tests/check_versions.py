"""Fail when workflows, requirements-dev.txt or infra/ drift from versions.yaml."""
import re
import sys
from pathlib import Path

import yaml

# Actions that download a tool: the input naming the version, and the tool it installs.
TOOL_INPUTS = {
    "opentofu/setup-opentofu": ("tofu_version", "tofu"),
    "go-task/setup-task": ("version", "task"),
    "actions/setup-python": ("python-version", "python"),
    "azure/setup-helm": ("version", "helm"),
    "azure/setup-kubectl": ("version", "kubectl"),
}

# Environment variables that pin a tool, and where versions.yaml has its value.
ENV_PINS = {"TRIVY_VERSION": ("trivy", "version"), "TRIVY_SHA256": ("trivy", "linux_amd64_sha256")}

EXACT_VERSION = re.compile(r"v?\d+\.\d+\.\d+([.+-][\w.+-]+)?")


def mappings(node, seen=None):
    """Yield every mapping in a composed YAML tree as {key: value node} pairs."""
    seen = set() if seen is None else seen
    if id(node) in seen:  # Aliases point back to nodes already visited.
        return
    seen.add(id(node))
    if isinstance(node, yaml.MappingNode):
        yield [(key.value, value) for key, value in node.value]
        for _, value in node.value:
            yield from mappings(value, seen)
    elif isinstance(node, yaml.SequenceNode):
        for item in node.value:
            yield from mappings(item, seen)


def check_uses(uses, comment, actions):
    """Return what is wrong with one `uses:` value and the comment after it."""
    if uses.startswith("./"):
        return []
    if uses.startswith("docker://"):
        if re.search(r"@sha256:[0-9a-f]{64}$", uses):
            return []
        return [f"{uses}: docker:// image must be pinned by sha256 digest"]
    path, _, ref = uses.partition("@")
    if not re.fullmatch(r"[0-9a-f]{40}", ref):
        return [f"{uses}: must be pinned to a full 40-character commit SHA"]
    name = "/".join(path.split("/")[:2])  # owner/repo/sub/dir -> owner/repo
    if name not in actions:
        return [f"{uses}: {name} is not listed under actions in versions.yaml"]
    pinned = actions[name]
    problems = []
    if ref != pinned["sha"]:
        problems.append(f"{uses}: SHA differs from versions.yaml ({pinned['sha']})")
    if not re.match(rf"\s*#\s*{re.escape(pinned['version'])}(\s|$)", comment):
        problems.append(f"{uses}: needs the comment '# {pinned['version']}' on the same line")
    return problems


def check_workflow(path, versions):
    text = path.read_text(encoding="utf-8")
    try:
        documents = list(yaml.compose_all(text, Loader=yaml.SafeLoader))
    except yaml.YAMLError as error:
        return [f"invalid YAML: {error}"]
    lines = text.split("\n")
    problems = []
    for pairs in (found for document in documents for found in mappings(document)):
        step = dict(pairs)
        for key in ("runs-on", "container", "image"):
            value = str(step[key].value) if key in step else ""
            if value.endswith(("-latest", ":latest")):
                problems.append(f"{key}: '{value}' must be pinned, never latest")
        for variable, (tool, field) in ENV_PINS.items():
            if variable in step and step[variable].value != versions["ci"][tool][field]:
                problems.append(f"{variable} is '{step[variable].value}', versions.yaml: {versions['ci'][tool][field]}")
        if "uses" not in step:
            continue
        # PyYAML drops comments, so read the rest of the line after the value.
        end = step["uses"].end_mark
        uses = str(step["uses"].value)
        problems += check_uses(uses, lines[end.line][end.column:], versions["actions"])

        name = "/".join(uses.partition("@")[0].split("/")[:2])
        if name not in TOOL_INPUTS:
            continue
        key, tool = TOOL_INPUTS[name]
        expected = versions["tools"][tool]["version"]
        inputs = step.get("with")
        given = dict((k.value, v.value) for k, v in inputs.value) if inputs else {}
        if (given.get(key) or "").removeprefix("v") != expected:
            problems.append(f"{name}: '{key}' must be {expected}, found {given.get(key)}")
    return problems


def check_requirements(root, linters):
    path = root / "requirements-dev.txt"
    if not path.is_file():
        return ["requirements-dev.txt: not found"]
    problems = []
    found = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.split("#")[0].strip()
        if not line:
            continue
        match = re.fullmatch(r"([A-Za-z0-9._-]+)==([A-Za-z0-9.+!]+)", line)
        if match:
            found[match[1].lower()] = match[2]
        else:
            problems.append(f"requirements-dev.txt: '{line}' must be 'name==version'")
    for name, version in linters.items():
        if name not in found:
            problems.append(f"requirements-dev.txt: {name} is missing")
        elif found[name] != version:
            problems.append(f"requirements-dev.txt: {name} is {found[name]}, versions.yaml says {version}")
    for name in sorted(found.keys() - linters.keys()):
        problems.append(f"requirements-dev.txt: {name} is not listed under linters in versions.yaml")
    return problems


def check_tofu(root, version, providers):
    expected = f"= {version}"
    problems = []
    declared = False
    found = {}
    for path in sorted(p for p in (root / "infra").rglob("*.tf") if ".terraform" not in p.parts):
        code = re.sub(r"/\*.*?\*/", "", path.read_text(encoding="utf-8"), flags=re.DOTALL)
        for value in re.findall(r'^\s*(?:terraform\s*\{\s*)?required_version\s*=\s*"([^"]*)"', code, re.MULTILINE):
            declared = True
            if value != expected:
                problems.append(f"infra/{path.name}: required_version is '{value}', must be '{expected}'")
        for name, value in re.findall(r'^\s*(\w+)\s*=\s*\{[^{}]*?\bversion\s*=\s*"([^"]*)"', code, re.MULTILINE):
            found[name] = value
    for name in sorted(found.keys() | providers.keys()):
        wanted = f"= {providers[name]['version']}" if name in providers else "not listed in versions.yaml"
        if found.get(name) != wanted:
            problems.append(f"infra/: provider {name} is '{found.get(name)}', versions.yaml: {wanted}")
    if not declared:
        problems.append(f"infra/: no required_version found, expected '{expected}'")
    return problems


def check_readme(root, version):
    """The README tells how to install Task before `task doctor` can run."""
    command = f"--id Task.Task --version {version}"
    lines = (root / "README.md").read_text(encoding="utf-8").splitlines()
    if any(line.endswith(command) for line in lines):
        return []
    return [f"README.md: the Task install command must end in '{command}'"]


def check_exact_versions(versions):
    """Reject ranges such as `5.x` or `>=96`."""
    found = {f"linters: {name}": version for name, version in versions["linters"].items()}
    for section in ("tools", "ci", "cluster", "providers", "charts", "actions"):
        for name, entry in versions.get(section, {}).items():
            found[f"{section}: {name}"] = entry.get("version")
    return [
        f"versions.yaml: {name} is '{version}', must be an exact version"
        for name, version in found.items()
        if not EXACT_VERSION.fullmatch(str(version))
    ]


def check_no_latest(value, key="versions.yaml"):
    if isinstance(value, dict):
        return [p for k, v in value.items() for p in check_no_latest(v, f"{key}: {k}")]
    text = str(value).strip().lower()
    if text == "latest" or text.endswith(":latest"):
        return [f"{key} is '{value}': pin an exact version, never latest"]
    return []


def check(root):
    """Return every problem found in the repository at `root`."""
    root = Path(root)
    versions = yaml.safe_load((root / "versions.yaml").read_text(encoding="utf-8"))
    problems = check_no_latest(versions) + check_exact_versions(versions)
    github = root / ".github"
    for path in sorted([*github.rglob("*.yml"), *github.rglob("*.yaml")]):
        name = path.relative_to(root).as_posix()
        problems += [f"{name}: {problem}" for problem in check_workflow(path, versions)]
    problems += check_requirements(root, versions["linters"])
    problems += check_tofu(root, versions["tools"]["tofu"]["version"], versions.get("providers", {}))
    problems += check_readme(root, versions["tools"]["task"]["version"])
    return problems


def main(root=Path(__file__).resolve().parent.parent):
    problems = check(root)
    for problem in problems:
        print(problem, file=sys.stderr)
    if problems:
        print(f"{len(problems)} problem(s) found", file=sys.stderr)
        return 1
    print("Versions match versions.yaml")
    return 0


if __name__ == "__main__":
    sys.exit(main())
