"""Choose full CI or the validated prose report profile from immutable PR commits."""

import argparse
import re
import subprocess

REPORT = "notes/phase3_diagnostic_pilot/README.md"
COMMIT = re.compile(r"(?:[0-9a-f]{40}|[0-9a-f]{64})")
# Match the repository's large-file ceiling before loading the report blob.
MAX_BYTES = 16 * 1024 * 1024


def git(*args):
    return subprocess.run(
        ["git", "--no-replace-objects", *args], check=True,
        capture_output=True, timeout=30,
    ).stdout


def report_only(base, head):
    """Return true only for one non-executable report added or edited by the PR."""
    if not COMMIT.fullmatch(base) or not COMMIT.fullmatch(head):
        return False
    try:
        ancestor = git("merge-base", "--all", base, head).decode("ascii").strip()
        if not COMMIT.fullmatch(ancestor):
            return False
        # Keep every status. With rename detection disabled, a rename has both
        # an addition and a deletion, and therefore cannot match the sole path.
        delta = git("diff", "--raw", "--no-abbrev", "-z", "--no-renames",
                    "--no-ext-diff", "--ignore-submodules=none", ancestor, head, "--")
        fields = delta.split(b"\0")
        if len(fields) != 3 or fields[1:] != [REPORT.encode(), b""]:
            return False
        old_mode, new_mode, _, _, status = fields[0].split()
        if (old_mode, new_mode, status) not in (
            (b":000000", b"100644", b"A"), (b":100644", b"100644", b"M")
        ):
            return False
        blob = f"{head}:{REPORT}"
        if int(git("cat-file", "-s", blob)) > MAX_BYTES:
            return False
        report = git("cat-file", "blob", blob).decode("utf-8")
        if not report.strip() or any((ord(c) < 32 or 127 <= ord(c) <= 159)
                                     and c not in "\t\r\n" for c in report):
            return False
        git("diff", "--no-ext-diff", "--check", ancestor, head, "--")
        return True
    except (subprocess.SubprocessError, OSError, ValueError):
        return False


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base", required=True)
    parser.add_argument("--head", required=True)
    args = parser.parse_args()
    print("report" if report_only(args.base, args.head) else "full")
