"""Chapter 17: what the deployment script packs, and what it must never pack."""

import ast
import os
import subprocess
from pathlib import Path

ROOT = Path(__file__).parents[2]
SCRIPT = ROOT / "deploy" / "cloud_run.sh"
VARIABLES = {
    "GOOGLE_CLOUD_PROJECT": "demo",
    "GOOGLE_CLOUD_LOCATION": "eu",
    "WENDLOW_REGION": "europe-west2",
    "WENDLOW_SQL_CONNECTION": "demo:europe-west2:wendlow-sessions",
    "WENDLOW_SESSION_URI": "postgresql+asyncpg://wendlow@/wendlow?host=/cloudsql/x",
    "WENDLOW_ARTIFACT_URI": "gs://demo",
}


def local_packages(package: str, seen: set[str]) -> set[str]:
    """Every package of ours that this one imports, directly or through another."""
    seen.add(package)
    for file in (ROOT / package).rglob("*.py"):
        for node in ast.walk(ast.parse(file.read_text(encoding="utf-8"))):
            names = [a.name for a in node.names] if isinstance(node, ast.Import) else []
            if isinstance(node, ast.ImportFrom) and node.level == 0:
                names = [node.module]
            for name in (n.split(".")[0] for n in names):
                if name not in seen and (ROOT / name / "__init__.py").exists():
                    local_packages(name, seen)
    return seen


def run_script(tmp_path, **changes):
    """Run the script with a stand-in for `adk` that only prints its arguments."""
    adk = tmp_path / "adk"
    adk.write_text("#!/bin/sh\nprintf '%s\\n' \"$@\"\n")
    adk.chmod(0o755)
    env = {**VARIABLES, **changes, "PATH": f"{tmp_path}:{os.environ['PATH']}"}
    return subprocess.run(["sh", str(SCRIPT)], env=env, capture_output=True, text=True)


def test_every_package_the_bot_imports_is_deployed(tmp_path):
    args = run_script(tmp_path).stdout.splitlines()
    packed = {a.split("=")[1] for a in args if a.startswith("--extra_packages=")}
    assert packed == local_packages("wendlow_support", set()) - {"wendlow_support"}


def test_a_password_in_the_session_address_stops_the_script(tmp_path):
    address = "postgresql+asyncpg://wendlow:secret@/wendlow?host=/cloudsql/x"
    result = run_script(tmp_path, WENDLOW_SESSION_URI=address)
    assert result.returncode == 1 and result.stdout == ""
    assert "secret" not in result.stderr
    assert "--update-secrets=PGPASSWORD=wendlow-db-password:latest" in run_script(tmp_path).stdout


def test_memory_address_is_passed_only_when_set(tmp_path):
    assert "--memory_service_uri" not in run_script(tmp_path).stdout
    result = run_script(tmp_path, WENDLOW_MEMORY_URI="agentengine://123")
    assert "--memory_service_uri=agentengine://123" in result.stdout.splitlines()
