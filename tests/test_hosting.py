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


def _steps(name):
    wf = yaml.safe_load((ROOT / ".github" / "workflows" / name).read_text(encoding="utf-8"))
    (job,) = wf["jobs"].values()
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
    _, job, script = _steps("ci.yml")
    assert 'pip install -e ".[dev]"' in script and "python -m pytest" in script
