"""Chapter 17: what the deployment script packs, and what it must never pack."""

import ast
import os
import shutil
import subprocess
from pathlib import Path

import pytest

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


def run_script(tmp_path, script=SCRIPT, **changes):
    """Run the script with a stand-in for `adk` that only prints its arguments."""
    adk = tmp_path / "adk"
    adk.write_text("#!/bin/sh\nprintf '%s\\n' \"$@\"\n")
    adk.chmod(0o755)
    env = {**VARIABLES, **changes, "PATH": f"{tmp_path}:{os.environ['PATH']}"}
    return subprocess.run(["sh", str(script)], env=env, capture_output=True, text=True)


def test_every_package_the_bot_imports_is_deployed(tmp_path):
    args = run_script(tmp_path).stdout.splitlines()
    packed = {a.split("=")[1] for a in args if a.startswith("--extra_packages=")}
    assert packed == local_packages("wendlow_support", set()) - {"wendlow_support"}


def test_what_keeps_the_service_private_and_its_data_safe(tmp_path):
    args = run_script(tmp_path).stdout.splitlines()
    ours, gcloud = args[: args.index("--")], args[args.index("--") + 1 :]
    assert f"--session_service_uri={VARIABLES['WENDLOW_SESSION_URI']}" in ours
    assert f"--artifact_service_uri={VARIABLES['WENDLOW_ARTIFACT_URI']}" in ours
    assert "ADK_CAPTURE_MESSAGE_CONTENT_IN_SPANS=false" in ours
    assert "OTEL_INSTRUMENTATION_GENAI_CAPTURE_MESSAGE_CONTENT=NO_CONTENT" in ours
    assert "OTEL_TRACES_SAMPLER=always_on" in ours  # or Cloud Run picks a few
    assert "--with_ui" not in ours and "API_KEY" not in " ".join(args)
    assert "--no-allow-unauthenticated" in gcloud
    assert "--service-account=wendlow-support@demo.iam.gserviceaccount.com" in gcloud
    assert "--update-secrets=PGPASSWORD=wendlow-db-password:1" in gcloud


def test_the_image_gets_the_database_driver():
    needs = (ROOT / "wendlow_support" / "requirements.txt").read_text(encoding="utf-8")
    assert "asyncpg==" in needs and "sqlalchemy[asyncio]" in needs


@pytest.mark.parametrize(
    "address",
    [
        "postgresql+asyncpg://wendlow:secret@/wendlow?host=/cloudsql/x",
        "postgresql+asyncpg://wendlow@/wendlow?host=/cloudsql/x&password=secret",
        "postgresql+asyncpg://wendlow%3Asecret@/wendlow?host=/cloudsql/x",
        "postgresql://wendlow@/wendlow?host=/cloudsql/x",  # a synchronous driver
        "memory://",
    ],
)
def test_a_bad_session_address_stops_the_script(tmp_path, address):
    result = run_script(tmp_path, WENDLOW_SESSION_URI=address)
    assert result.returncode == 1 and result.stdout == ""
    assert "secret" not in result.stderr


def test_an_env_file_never_goes_into_the_image(tmp_path):
    (tmp_path / "deploy").mkdir()
    (tmp_path / "wendlow_support").mkdir()
    script = shutil.copy(SCRIPT, tmp_path / "deploy")
    assert run_script(tmp_path, script).returncode == 0
    (tmp_path / "wendlow_support" / ".env.save").write_text("GOOGLE_API_KEY=pretend")
    result = run_script(tmp_path, script)
    assert result.returncode == 1 and result.stdout == ""


def test_memory_address_is_passed_only_when_set(tmp_path):
    assert "--memory_service_uri" not in run_script(tmp_path).stdout
    result = run_script(tmp_path, WENDLOW_MEMORY_URI="agentengine://123")
    assert "--memory_service_uri=agentengine://123" in result.stdout.splitlines()


@pytest.mark.parametrize(
    "region,location,works",
    [
        ("europe-west2", "eu", True),
        ("europe-west1", "eu", True),
        ("us-central1", "eu", False),
        ("europe-west2", "global", False),
    ],
)
def test_only_approved_regions_are_deployed_to(tmp_path, region, location, works):
    run = run_script(tmp_path, WENDLOW_REGION=region, GOOGLE_CLOUD_LOCATION=location)
    assert (run.returncode == 0) is works and bool(run.stdout) is works
