"""Hosting files stay in step with the CLI: the commands they run must parse."""
from __future__ import annotations

import re
import shlex

import pytest
import yaml

from conftest import ROOT
from tenderradar.cli import build_parser


@pytest.fixture(autouse=True)
def _default_paths(monkeypatch):
    for name in ("PROFILE", "SCORING", "DATA", "STATE", "OUT"):
        monkeypatch.delenv(f"TENDERRADAR_{name}", raising=False)


def test_dockerfile_default_command_is_the_digest():
    text = (ROOT / "Dockerfile").read_text(encoding="utf-8")
    assert 'ENTRYPOINT ["tenderradar"]' in text
    for path in ("config/", "data/", "src/"):
        assert f"COPY {path} {path}" in text
    cmd = re.search(r"^CMD \[(.*)\]$", text, re.M).group(1)
    args = build_parser().parse_args([a.strip().strip('"') for a in cmd.split(",")])
    assert args.cmd == "digest" and args.out == "out" and args.state == "state/seen.sqlite3"


def _steps(name, job_name=None):
    wf = yaml.safe_load((ROOT / ".github" / "workflows" / name).read_text(encoding="utf-8"))
    (job,) = [wf["jobs"][job_name]] if job_name else wf["jobs"].values()
    return wf, job, "\n".join(s.get("run", "") for s in job["steps"])


def test_daily_workflow_is_off_until_enabled_and_runs_a_valid_digest():
    wf, job, script = _steps("daily-digest.yml")
    assert "TENDERRADAR_SCHEDULE_ENABLED == '1'" in job["if"]
    assert "python -m pytest" in script
    line = next(l.strip() for l in script.splitlines() if l.strip().startswith("tenderradar "))
    args = build_parser().parse_args(shlex.split(line.replace('"$RUN_DATE"', "2026-12-27"))[1:])
    assert args.cmd == "digest" and args.out == "out" and not args.no_record
    # state is restored before and saved after the digest, under the folder the CLI uses
    paths = [s["with"]["path"] for s in job["steps"] if "actions/cache" in s.get("uses", "")]
    assert paths == ["state", "state"] and args.state.startswith("state/")


def test_ci_workflow_runs_the_suite():
    _, job, script = _steps("ci.yml", "pytest")
    assert 'pip install -e ".[dev]"' in script and "python -m pytest" in script


def test_ci_workflow_runs_the_web_demo_tests():
    wf = yaml.safe_load((ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8"))
    script = "\n".join(s.get("run", "") for s in wf["jobs"]["web"]["steps"])
    assert "node --test tests/web/*.test.mjs" in script


def test_pages_workflow_builds_site_and_deploys_only_when_public():
    wf = yaml.safe_load((ROOT / ".github" / "workflows" / "pages.yml").read_text(encoding="utf-8"))
    on = wf.get("on", wf.get(True))          # PyYAML reads the key `on` as True
    assert on["push"]["branches"] == ["main"] and "workflow_dispatch" in on
    assert wf["permissions"] == {"contents": "read", "pages": "write", "id-token": "write"}
    build, deploy = wf["jobs"]["build"], wf["jobs"]["deploy"]
    uses = [s.get("uses", "") for s in build["steps"] + deploy["steps"]]
    for action in ("actions/configure-pages@v5", "actions/upload-pages-artifact@v3", "actions/deploy-pages@v4"):
        assert action in uses
    upload = next(s for s in build["steps"] if s.get("uses", "").startswith("actions/upload-pages-artifact"))
    assert upload["with"]["path"] == "site"
    assert deploy["if"] == "${{ !github.event.repository.private }}" and deploy["needs"] == "build"
    # the CLI commands the build runs must parse, and the export must not record state
    for line in (s.get("run", "") for s in build["steps"]):
        if line.startswith("tenderradar "):
            args = build_parser().parse_args(shlex.split(line.replace('"$RUNNER_TEMP', '"/tmp'))[1:])
            assert args.cmd in {"export", "digest"}
            if args.cmd == "digest":
                assert args.no_record


def test_site_digest_copy_matches_the_example(root):
    site = (root / "site" / "digest" / "digest-2026-12-27.html").read_bytes()
    assert site == (root / "examples" / "digest-2026-12-27.html").read_bytes()
