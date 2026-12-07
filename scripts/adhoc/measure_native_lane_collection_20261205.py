"""Measure one native CI lane's collection on the current checkout, 2026-12-05.

For the queue follow-up to PRs #6564 and #6570. Inputs are the existing
lane manifest and the checkout's pytest environment. Each invocation writes a
private command, log, selected node IDs and result under a new output directory.
Use a separate bytecode directory for each cold condition, then reuse it for
the corresponding warm condition. Execution is opt-in.
The FAIRSCAPE checkout must match the commit pinned by the parent revision.
The source_dirty and fairscape_dirty fields flag tracked changes and untracked
files separately in the parent and submodule.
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

# The collection canary lane: native-capacity-02 when this was written; #6615
# (2026-12-07) dropped that lane with the v1 launch and moved the canary to -05.
LANE = "native-capacity-05"


def checkout_identity(root):
    def git(directory, *args):
        result = subprocess.run(["git", "--no-optional-locks", "-C", str(directory), *args],
                                capture_output=True, text=True)
        if result.returncode:
            raise ValueError(result.stderr.strip())
        return result.stdout.strip()

    root = root.resolve()
    fairscape = root / "fairscape_models"
    if (not fairscape.is_dir()
            or Path(git(fairscape, "rev-parse", "--show-toplevel")).resolve() != fairscape):
        raise ValueError("Initialize the fairscape_models submodule before measuring.")
    head = git(root, "rev-parse", "HEAD")
    subhead = git(fairscape, "rev-parse", "HEAD")
    if subhead != git(root, "rev-parse", f"{head}:fairscape_models"):
        raise ValueError("fairscape_models HEAD differs from the pinned submodule revision.")
    source_dirty = git(root, "status", "--porcelain", "--untracked-files=all", "--ignore-submodules=dirty")
    fairscape_dirty = git(fairscape, "status", "--porcelain", "--untracked-files=all", "--ignore-submodules=none")
    return {"head": head, "fairscape": subhead, "source_dirty": bool(source_dirty),
            "fairscape_dirty": bool(fairscape_dirty)}


def measurement_outcome(output, expected, mode, execute, returncode, timed_out):
    negative_control = mode in ("exact", "missing-signal") and not execute
    selected = output / "selected.json"
    nodes = None
    errors = []
    if not negative_control or selected.exists():
        try:
            nodes = json.loads(selected.read_bytes())
            if not isinstance(nodes, list) or not all(isinstance(node, str) for node in nodes):
                raise ValueError("expected a list of node IDs")
        except (OSError, ValueError) as exc:
            nodes = None
            errors.append(f"selected.json: {exc}")
    if execute:
        try:
            cases = ElementTree.parse(output / "case.xml").findall(".//testcase")
        except (OSError, ElementTree.ParseError, LookupError, ValueError) as exc:
            cases = []
            errors.append(f"case.xml: {exc}")
        accepted = (returncode == 0 and nodes == [expected] and len(cases) == 1
                    and cases[0].get("name") == expected.split("::")[-1] and not list(cases[0]))
    else:
        stdout = (output / "pytest.log").read_text(errors="replace")
        if negative_control:
            diagnostic = ("dedicated target exactly once" if mode == "exact"
                          else "dedicated file nonempty, disjoint")
            accepted = returncode == 4 and diagnostic in stdout
        else:
            accepted = (returncode == 1 and nodes == [expected]
                        and "dedicated CI case did not pass setup, call and teardown" in stdout)
    outcome = {"selected": nodes, "accepted": accepted and not timed_out and not errors}
    if errors:
        outcome["artifact_error"] = "; ".join(errors)
    return outcome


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
    try:
        identity = checkout_identity(ROOT)
    except ValueError as exc:
        parser.error(str(exc))
    from scripts.adhoc.audit_stalled_admission_lanes_6458_20261129 import CAPTURE_ENV, MODULE
    from utils.pytest_shard import DEDICATED_CASE_LANES, DEDICATED_FILE_LANES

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
        **identity,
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
    receipt.update(measurement_outcome(output, expected, args.mode, args.execute,
                                       result.returncode, timed_out))
    (output / "result.json").write_text(json.dumps(receipt, indent=2) + "\n")
    print(json.dumps({key: receipt[key] for key in ("mode", "execute", "seconds", "returncode", "accepted")}))
    return 0 if receipt["accepted"] else 1


if __name__ == "__main__":
    sys.dont_write_bytecode = True
    raise SystemExit(main())
