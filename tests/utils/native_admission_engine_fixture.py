"""Issue 6453, 2026-11-29: bounded inputs for the stalled-admission engine test.

Inputs: pytest monkeypatch and a fresh private directory. Outputs: invented
registration/review/guard declarations and the REAL engine's lifecycle files,
final.json, published.json and timing trace. No native child may be dispatched.

This fixture replaces semantic admission, source reconstruction, controller
callbacks and scientific gates with explicit test declarations. It is NOT a
source-authority, subscription, schema, or scientific integration fixture.
Transport execute_child, AdmissionTimer, engine reservation/finalization,
durable publication, timing.finish, lifecycle checks and read_final stay real.
"""
from contextlib import nullcontext
from copy import deepcopy
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace
import sys
import threading


class _NoChildSubprocess:
    """Keep process dispatch impossible even if the target's stall regresses."""

    def __init__(self, real):
        self._real = real
        self.calls = []

    def __getattr__(self, name):
        return getattr(self._real, name)

    def Popen(self, argv, *args, **kwargs):
        self.calls.append(tuple(argv))
        raise AssertionError('bounded admission fixture must never dispatch a child')


class _TransportState:
    """Invented empty controller state; the real transport closes admission."""

    def __init__(self):
        self.state = threading.Condition(threading.RLock())
        self.failed = threading.Event()
        self.failure = None
        self.closed = False
        self.unfinished_handlers = 0

    def close_admission(self):
        with self.state:
            self.closed = True


class _Snapshot:
    """Capture only real files produced before admission refused dispatch."""

    def __init__(self, paths):
        from data_sheets_schema.native_shared_evidence import read_regular
        from data_sheets_schema import native_shared_contract as c
        self.raw, self.metadata, self._pins = {}, {}, {}
        self.aliases, self.alias_metadata = {}, {}
        for path in paths:
            member = read_regular(str(path), 'admission_fixture', max_bytes=1024 * 1024)
            self.raw[str(path)] = member.captured.raw
            self.metadata[str(path)] = {
                key: val for key, val in c.strict_json(member.metadata_json).items()
                if key != 'symlink'}
            self._pins[str(path)] = {'sha256': member.captured.pin.sha256,
                'bytes': member.captured.pin.bytes, 'roles': ['admission_fixture']}

    def identity(self):
        return deepcopy(self._pins)

    def verify_unchanged(self):
        fresh = type(self)([Path(path) for path in self.raw])
        if fresh.raw != self.raw or fresh.metadata != self.metadata:
            raise ValueError('admission fixture captured files changed')


def make_engine_case(root, monkeypatch):
    """Return runner/controls/raw/value/invoke/readback for a FIFO-stall test.

    The caller injects its clock and stalled verification at engine._execute_child
    as before. The fixture itself never manufactures a deadline failure or final
    result. Use the existing isolated_modules fixture to restore bare imports.
    """
    from data_sheets_schema import native_attribution_controller_v2 as controller
    from data_sheets_schema import native_execution_orchestration as engine
    from data_sheets_schema import native_shared_execution_support as legacy
    from data_sheets_schema import native_shared_contract as c
    from data_sheets_schema import native_pre_dispatch_timing as timing
    from data_sheets_schema import native_subscription_admission as subscription
    from data_sheets_schema import native_subscription_capture as capture
    from data_sheets_schema import native_sequence_inputs as sequence
    from data_sheets_schema import native_host_power as power
    from data_sheets_schema.native_attempt_supervisor import durable_new, _sync_directory
    from data_sheets_schema.native_runtime_profiles import SYNTHETIC_PROFILE

    root = Path(root).resolve()
    root.mkdir(parents=True, exist_ok=False)
    attempt, evidence = root / 'native-attempt', root / 'native-evidence'
    instruction = root / 'instruction.txt'
    instruction.write_text('Invented admission-only fixture. No child may run.\n')
    # This loader verifies the small pinned historical controller closure. It
    # does not construct a RunSpec or repeatedly census the current package.
    modules = controller.load_controls()
    runner = modules['run_native_canary']
    dispatch = _NoChildSubprocess(runner.subprocess)
    monkeypatch.setattr(runner, 'subprocess', dispatch)
    # No platform capability can authorize a child; the dispatch interface
    # above refuses unconditionally. Reaching verification is the tested seam.
    monkeypatch.setattr(runner, 'exit_check_available', lambda: True)

    environment = {'HOME': str(root / 'home'), 'PYSTOW_HOME': str(attempt / 'helper-cache')}
    runtime = {'keep_awake': {'policy': 'not_applicable'}, 'deadline_seconds': 1500,
        'environment': environment, 'limits_basis': c.canonical({
            'kind': 'd4d_native_u4b_runtime_basis', 'profile': SYNTHETIC_PROFILE}).decode()}
    value = dict.fromkeys(engine.admission.EXECUTION_KEYS)
    value.update(kind=engine.admission.EXECUTION_KIND, schema_version=engine.admission.VERSION,
        execution=engine.admission.EXECUTION_SCOPE, execution_gates=list(engine.GATES),
        attempt_id=attempt.name, attempt_directory=str(attempt), evidence_directory=str(evidence),
        composition=str(root / 'composition.json'), composition_raw_json='{}',
        composition_sha256=c.sha(b'{}'), system_path=str(instruction),
        permission_probe=str(root / 'invented-permission.json'), runtime=runtime,
        dependencies={'fixture': 'invented static authority'}, environment=environment,
        argv=[str(root / 'FORBIDDEN-NATIVE-CHILD')], working_directory=str(root))
    raw = c.canonical({'authority_version': 2, 'controller_sources_sha256': '0' * 64,
                       'registration': value})
    declarations = {name: c.canonical({'fixture': name}) for name in ('review', 'ci', 'launch_word')}
    inputs = {name: str(root / (name + '.json')) for name in declarations}
    for name, body in declarations.items():
        Path(inputs[name]).write_bytes(body)
    authorization = {'inputs': inputs, 'raw': declarations,
        'identity': {name: {'path': inputs[name], 'sha256': c.sha(body)}
                     for name, body in declarations.items()}}
    identity = {'binary': {'fixture': 'not executed'}, 'version': 'fixture',
                'auth': {'fixture': True}, 'environment_sha256': c.sha(c.canonical(environment))}
    observation = {'checked': True, 'passed': True, **identity}
    checks = []

    def verified(submitted):
        with timing.step('registration.verified'):
            if submitted != raw:
                raise ValueError('fixture registration changed')
            timing.bind(value)
            checks.append('registration')
            return deepcopy(value)

    def unchanged(submitted_value, submitted_raw, submitted_authority):
        if (verified(submitted_raw) != submitted_value
                or submitted_authority != authorization):
            raise ValueError('fixture invocation changed')
        for name, body in declarations.items():
            if Path(inputs[name]).read_bytes() != body:
                raise ValueError('fixture authority bytes changed')

    def declared_authorizations(submitted_raw, submitted_value, **paths):
        assert submitted_raw == raw and submitted_value == value
        return {name: SimpleNamespace(raw=body, pin=SimpleNamespace(
            path=str(Path(paths[name + '_path'])), sha256=c.sha(body), bytes=len(body)))
            for name, body in declarations.items()}

    class Guard:
        raw = b'INVENTED-SUBSCRIPTION-GUARD'
        dispatched = False

        def before_reservation(self):
            checks.append('reservation')

        def before_dispatch(self):
            self.dispatched = True

        def before_process_dispatch(self, refusal=None):
            raise AssertionError('fixture reached process dispatch')

        def observe(self, event):
            raise AssertionError('fixture received a native event')

        def snapshot(self):
            return {'guard_sha256': c.sha(self.raw), 'registration_sha256': c.sha(raw),
                    'dispatched': self.dispatched}

    guard = Guard()

    def join(selected_guard, submitted_raw, submitted_value, submitted_authority, **kwargs):
        assert selected_guard is guard and submitted_raw == raw
        assert submitted_value == value and submitted_authority == authorization
        checks.append('invented-subscription-join')

    def saved_snapshot(guard_raw, snapshot, **kwargs):
        assert guard_raw == guard.raw and snapshot == guard.snapshot()
        assert kwargs['registration_raw'] == raw

    def saved_observations(guard_raw, snapshot, **kwargs):
        saved_snapshot(guard_raw, snapshot, **kwargs)
        assert kwargs['complete'] is False
        assert kwargs['transcript_raw'] == b''
        return {'checked': True, 'passed': True, 'complete': False,
                'basis': 'Invented admission-fixture subscription declarations only.'}

    semantic_guard = SimpleNamespace(validate_saved_snapshot=saved_snapshot,
                                    validate_saved_observations=saved_observations)
    monkeypatch.setattr(subscription, 'context', lambda *args, **kwargs: (semantic_guard, {}))
    monkeypatch.setattr(capture, 'capture_admission_lease', lambda **kwargs: nullcontext(None))
    monkeypatch.setattr(engine, '_join_subscription_authority', join)
    monkeypatch.setattr(engine, '_require_launch_profile',
                        lambda submitted, expected: _require(submitted == runtime and expected == SYNTHETIC_PROFILE))
    monkeypatch.setattr(sequence, 'check_authority', lambda *args: None)
    monkeypatch.setattr(engine.admission, 'admit', lambda submitted, **kwargs: SimpleNamespace(
        registration_raw=submitted, evidence=tuple(SimpleNamespace(
            pin=SimpleNamespace(path=inputs[name]), raw=body) for name, body in declarations.items())))
    monkeypatch.setattr(engine.admission, '_authorizations', declared_authorizations)
    # Supply invented local interface bytes; real power parsers, observations
    # and lifecycle file writes remain active. No host command is launched.
    monkeypatch.setattr(power, '_local', lambda *args, **kwargs: {
        'status': 'read', 'reason': None,
        'text': "Now drawing from 'AC Power'\n -InternalBattery-0 90%; charging;\n"})

    adapter = SimpleNamespace(policy=None, report=lambda **kwargs: {'fixture': True},
        classify=lambda *args: None, observe=lambda *args: None,
        activate_before_dispatch=lambda *args: checks.append('activation'))

    def capture_files(*args, **kwargs):
        return {'snapshot': _Snapshot([attempt / 'transcript.jsonl', attempt / 'stderr.txt']),
                'replay_complete': False}

    def validate_file_basis(submitted, result, **kwargs):
        assert submitted == value
        for path, pin in result['captured_files'].items():
            body = Path(path).read_bytes()
            if c.sha(body) != pin['sha256'] or len(body) != pin['bytes']:
                raise ValueError('fixture publication evidence changed')

    gate_fixture = SimpleNamespace(GATES=engine.GATES, check=lambda *args, **kwargs: {
        name: {'checked': False, 'passed': False, 'reason': 'No child executed; semantic gate not exercised.'}
        for name in engine.GATES})
    replay = SimpleNamespace(capture=capture_files, project=lambda *args: {},
                             validate_file_basis=validate_file_basis)
    registration = SimpleNamespace(verified=verified, execution_paths_v2=lambda *args, **kwargs: (attempt, evidence))
    contract = SimpleNamespace(kind='d4d_native_shared_attempt', registration=registration,
        composition=SimpleNamespace(verified_composition=lambda submitted: {'instruction_path': str(instruction)}),
        authority=None, gates=gate_fixture, replay=replay, shared=replay,
        require_fixed=lambda: None, make_controller=lambda *args: adapter,
        prewarm_controller=lambda selected: None, transport_phase_spec=lambda selected: None,
        activate_before_dispatch=lambda selected, started: selected.activate_before_dispatch(started),
        check_additional_readback=lambda submitted, result: _require(result['additional_report'] is None))

    class Controls(dict):
        gate_members = {}

        def require_complete(self):
            checks.append('controls-complete')
            assert self['run_native_canary'] is runner
            return self

        def loaded_classifier(self):
            return nullcontext(None)

    controls = Controls(run_native_canary=runner,
                        run_direct_canary=SimpleNamespace(NoProxy=_TransportState))
    effects = engine.ExecutionEffects(file=lambda path, label: Path(path).read_bytes(),
        durable_new=durable_new, sync_directory=_sync_directory, mkdir_durable=legacy._mkdir_durable,
        signals=legacy._signals, now=lambda: datetime.now(timezone.utc).isoformat(),
        probe_runtime=lambda submitted: deepcopy(observation),
        expected_runtime_observation=lambda submitted: deepcopy(identity),
        authorizations=lambda *args, **kwargs: deepcopy(authorization),
        unchanged=unchanged, sys=sys, launch_guard=guard)

    def invoke():
        with timing.scope(raw):
            return engine._launch(raw, review_path=inputs['review'], ci_path=inputs['ci'],
                launch_word_path=inputs['launch_word'], contract=contract, effects=effects,
                controls=controls, expected_profile=SYNTHETIC_PROFILE)

    def readback():
        return engine.read_final(raw, contract=contract, effects=effects)

    return {'root': root, 'raw': raw, 'value': value, 'runner': runner, 'controls': controls,
            'invoke': invoke, 'readback': readback, 'checks': checks, 'dispatch': dispatch,
            'contract': contract, 'effects': effects}


def _require(condition):
    if not condition:
        raise ValueError('invented admission fixture declaration changed')
