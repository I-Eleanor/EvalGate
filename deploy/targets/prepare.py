"""Prepare a NEW local Windows lab, then run the two upstream control suites."""
import os
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

from run import REPOS


def prepare(lab):
    lab.mkdir()
    for app, (repo, sha) in REPOS.items():
        src = lab/repo
        subprocess.run(["git", "init", "-q", src], check=True)
        subprocess.run(["git", "fetch", "--depth=1", f"https://github.com/I-Eleanor/{repo}.git", sha],
                       cwd=src, check=True)
        subprocess.run(["git", "checkout", "--detach", sha], cwd=src, check=True)
        trip = app == "tourism"
        work = src/"backend" if trip else src
        deps = work/"requirements.txt" if trip else Path(__file__).with_name("handoff-win.txt").resolve()
        subprocess.run(["uv", "venv", "--python", "3.12"], cwd=work, check=True)
        python = work/".venv/Scripts/python.exe"
        subprocess.run(["uv", "pip", "install", "--python", python, "-r", deps], cwd=work, check=True)
        suite = "test_trip_graph" if trip else "test_handoff_diagnosis_link"
        with TemporaryDirectory() as temp:
            env = {k: os.environ[k] for k in ("SYSTEMROOT", "WINDIR", "PATH") if k in os.environ}
            env.update(HF_HUB_OFFLINE="1", ANONYMIZED_TELEMETRY="False", TEMP=temp, TMP=temp,
                       HOME=temp, USERPROFILE=temp, PYTHONUTF8="1")
            subprocess.run([python, "-m", "pytest", "-q", "--disable-warnings", "--tb=no",
                            f"tests/{suite}.py"], cwd=work, check=True, env=env)


if __name__ == "__main__":
    prepare(Path(sys.argv[1]).resolve())
