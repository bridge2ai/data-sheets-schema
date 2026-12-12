"""Version 1 native execution, retired: every command refuses.

The launch (#6615), prepare and read-final (#6618) commands and the launch()
and read_final() functions refuse every call before reading any input. Version 1
is retired; version 2 lives in native_generation (launch, read-final), with
registration in native_shared_registration_orchestration and the execution
helpers in native_shared_execution_support.
"""
from __future__ import annotations

import sys


RETIRED_PREPARE = ('version 1 native preparation is retired (owner decision 2026-12-07, #6618); '
                   'a version 2 registration is produced by native_shared_registration_orchestration.registration '
                   'and written by scripts/native_canary_saved_step.py --step registration '
                   '(docs/native-execution-v1.md gives the order of the steps before it)')
RETIRED_READ_FINAL = ('version 1 native readback is retired (owner decision 2026-12-07, #6618); '
                      'read version 2 attempts with native_generation read-final')
RETIRED_LAUNCH = ('version 1 native launch is retired (owner decision 2026-12-07, #6615); '
                  'launch native attempts through the v2 front door, native_generation launch')


def launch(registration_raw, *, review_path, ci_path, launch_word_path):
    """Retired: refuse every version 1 native launch before reading any input.

    Version 1 CI evidence names only pull-request checks, and pull-request runs
    no longer run the native cases (#6614), so a v1 attempt could not show that
    they passed. The owner retired this route on 2026-12-07 (#6615). The
    arguments are kept so existing callers fail here, not on a signature error.

    RunSpec boundary: validated-caller

    RunSpec precondition: None; the call refuses before it reads, verifies or reserves anything.
    """
    raise ValueError(RETIRED_LAUNCH)


def read_final(registration_raw):
    """Retired: refuse every version 1 readback before reading any input.

    No saved version 1 result outside software tests was found in the searched
    roots (listed in PR 6644), so no saved attempt needs this reader (#6618). The argument is kept so existing callers
    fail here, not on a signature error. Version 2 attempts are read with
    native_generation read-final.

    RunSpec boundary: validated-caller

    RunSpec precondition: None; the call refuses before it reads or verifies anything.
    """
    raise ValueError(RETIRED_READ_FINAL)


def main(argv=None):
    """Every command is retired and refuses (#6615, #6618); nothing is read or written.

    RunSpec boundary: validated-caller

    RunSpec precondition: None; every command refuses before it reads, verifies or writes anything.
    """
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    # The retired commands declare no options. Help is printed only for exactly
    # `-h`/`--help` or a retired command followed by exactly one of them; every
    # other invocation refuses with exit 2 (#6699, #6700). When the arguments name
    # exactly one distinct retired command its message is printed, otherwise (none
    # or several, as with an option value that equals a command name) all three are.
    for name, text in (
            ('prepare', 'retired (#6618): refuses every call; version 2: '
                        'scripts/native_canary_saved_step.py --step registration'),
            ('launch', 'retired (#6615): refuses every call; use native_generation launch'),
            ('read-final', 'retired (#6618): refuses every call; use native_generation read-final')):
        commands.add_parser(name, help=text, description=text)
    tokens = sys.argv[1:] if argv is None else list(argv)
    retired = {'prepare': RETIRED_PREPARE, 'launch': RETIRED_LAUNCH, 'read-final': RETIRED_READ_FINAL}
    helps = ('-h', '--help')
    if tokens in ([h] for h in helps) or (len(tokens) == 2 and tokens[0] in retired and tokens[1] in helps):
        parser.parse_args(tokens)  # prints help and exits 0
    named = {token for token in tokens if token in retired}
    for name in (sorted(named) if len(named) == 1 else retired):
        print(f'native execution refused: ValueError: {retired[name]}', file=sys.stderr)
    return 2


if __name__ == '__main__':
    raise SystemExit(main())
