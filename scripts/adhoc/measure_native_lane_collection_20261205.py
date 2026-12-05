"""Measure one native CI lane's collection on the current checkout, 2026-12-05.

For the queue follow-up to PRs #6564 and #6570. Inputs are the existing
lane manifest and the checkout's pytest environment. Each invocation writes a
private command, log, selected node IDs and result under a new output directory.
Use a separate bytecode directory for each cold condition, then reuse it for
the corresponding warm condition. Execution is opt-in.
"""
import argparse
from contextlib import suppress
from hashlib import sha256
from importlib.metadata import distributions
import json
import os
from pathlib import Path
import platform
import signal
import subprocess
import sys
import time
from xml.etree import ElementTree

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from scripts.adhoc.audit_stalled_admission_lanes_6458_20261129 import CAPTURE_ENV, MODULE
from utils.pytest_shard import DEDICATED_CASE_LANES, DEDICATED_FILE_LANES

LANE = "native-capacity-02"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("full", "modules", "canary", "exact", "missing-signal"))
    parser.add_argument("output", type=Path)
    parser.add_argument("cache", type=Path)
    parser.add_argument("--execute", action="store_true")
    args = parser.parse_args()
    output = args.output.resolve()
    cache = args.cache.resolve()
    if ROOT == output or ROOT in output.parents or ROOT == cache or ROOT in cache.parents:
        parser.error("Put output and bytecode outside the checkout.")
    if args.execute and args.mode not in ("full", "modules", "canary"):
        parser.error("Execution requires full, modules or canary.")
    output.mkdir(mode=0o700, parents=True, exist_ok=False)
    expected = DEDICATED_CASE_LANES[LANE]
    modules = {target.split("::", 1)[0] for target in DEDICATED_CASE_LANES.values()}
    paths = {
        "full": ["tests"],
        "canary": ["tests"],
        "modules": sorted(modules.union(DEDICATED_FILE_LANES.values())),
        "exact": [expected],
        "missing-signal": sorted(modules),
    }[args.mode]
    selected = output / "selected.json"
    env = os.environ.copy()
    for name in ("PYTEST_ADDOPTS", "PYTEST_PLUGINS", "PYTEST_DISABLE_PLUGIN_AUTOLOAD",
                 "PYTHONDONTWRITEBYTECODE"):
        env.pop(name, None)
    env.update(PYTHONPYCACHEPREFIX=str(cache),
               PYTHONPATH=os.pathsep.join([str(ROOT), str(ROOT / "src")]))
    env[CAPTURE_ENV] = str(selected)
    command = [sys.executable, "-m", "pytest", *paths, "-q", "-p", "no:cacheprovider",
               "-p", "utils.pytest_shard", "-p", MODULE, "--ci-lane=" + LANE,
               "--basetemp=" + str(output / "pytest-temp")]
    if args.mode == "canary":
        command.append("--ci-collect-dedicated-modules")
    if args.execute:
        command.extend(["--junitxml=" + str(output / "case.xml"), "--durations=5"])
    else:
        command.append("--collect-only")
    packages = sorted((dist.metadata["Name"], dist.version) for dist in distributions())
    receipt = {
        "mode": args.mode, "execute": args.execute, "lane": LANE, "node": expected,
        "command": command, "collected_paths": paths, "pycache": str(cache),
        "cwd": str(ROOT), "system": platform.system(), "python": platform.python_version(),
        "dependencies_sha256": sha256(json.dumps(packages).encode()).hexdigest(),
        "lock_sha256": sha256((ROOT / "poetry.lock").read_bytes()).hexdigest(),
        "head": subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip(),
        "fairscape": subprocess.check_output(["git", "-C", "fairscape_models", "rev-parse", "HEAD"],
                                             cwd=ROOT, text=True).strip(),
        "load_before": os.getloadavg(),
    }
    (output / "input.json").write_text(json.dumps(receipt, indent=2) + "\n")
    log = output / "pytest.log"
    timeout = 900 if args.execute else 300
    timed_out = False
    started = time.monotonic()
    with log.open("xb") as stream:
        with subprocess.Popen(command, cwd=ROOT, env=env, stdout=stream, stderr=subprocess.STDOUT,
                              start_new_session=True) as result:
            try:
                result.wait(timeout=timeout)
            except subprocess.TimeoutExpired:
                timed_out = True
            finally:
                if result.poll() is None:
                    with suppress(ProcessLookupError):
                        os.killpg(result.pid, signal.SIGKILL)
    receipt.update(seconds=round(time.monotonic() - started, 3), timeout_seconds=timeout,
                   timed_out=timed_out, returncode=result.returncode,
                   load_after=os.getloadavg(), log_sha256=sha256(log.read_bytes()).hexdigest())
    nodes = json.loads(selected.read_bytes()) if selected.exists() else None
    receipt["selected"] = nodes
    stdout = log.read_text()
    if args.execute:
        cases = ElementTree.parse(output / "case.xml").findall(".//testcase") if (output / "case.xml").exists() else []
        accepted = (result.returncode == 0 and nodes == [expected] and len(cases) == 1
                    and cases[0].get("name") == expected.split("::")[-1] and not list(cases[0]))
    elif args.mode in ("exact", "missing-signal"):
        diagnostic = ("dedicated target exactly once" if args.mode == "exact"
                      else "dedicated file nonempty, disjoint")
        accepted = result.returncode == 4 and diagnostic in stdout
    else:
        accepted = (result.returncode == 1 and nodes == [expected]
                    and "dedicated CI case did not pass setup, call and teardown" in stdout)
    accepted = accepted and not timed_out
    receipt["accepted"] = accepted
    (output / "result.json").write_text(json.dumps(receipt, indent=2) + "\n")
    print(json.dumps({key: receipt[key] for key in ("mode", "execute", "seconds", "returncode", "accepted")}))
    return 0 if accepted else 1


if __name__ == "__main__":
    raise SystemExit(main())
