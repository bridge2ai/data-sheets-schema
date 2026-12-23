#!/usr/bin/env python3
"""Inventory v8/v9 runtime evidence for issues 6524/6525, 2026-12-02.

Inputs: retained production provenance, launch/gate notes, and the exact native
transcript named by each record's resource_root and label. Outputs: a fresh JSON
under notes/v9_coverage_diagnosis_20261202/runtime. No provider calls or mutation
of source evidence. Only structural transcript metadata is emitted, never text.
"""
from __future__ import annotations

import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import subprocess
import sys

sys.dont_write_bytecode = True
import yaml

ROOT = Path(__file__).resolve().parents[2]
PROJECTS = ('AI_READI', 'CHORUS', 'CM4AI', 'VOICE', 'VOICE_PEDIATRIC')
COHORTS = (
    ('v8_api', 'claudecode_api', '2026-09-04*_claude-opus-5-api-generic-v8_rep*', None),
    ('v9_agentic', 'claudecode_agent', '2026-11-22b_claude-opus-5-5-claudecode-generic-v9_rep*', 'final_agentic_2026-11-22'),
    ('v9_release', 'claudecode_release', '2026-11-25c_claude-fable-5-2-claudecode-generic-v9_rep*', 'release_series_2026-11-25'),
)


def identity(path, raw=None):
    if raw is None:
        raw = path.read_bytes()
    return {'path': str(path), 'bytes': len(raw), 'sha256': hashlib.sha256(raw).hexdigest()}


def remember(inventory, path, state):
    key = str(path)
    if key in inventory and inventory[key] != state:
        raise ValueError('input changed between captures: ' + key)
    inventory[key] = state


def capture(path, inventory):
    raw = path.read_bytes()
    state = identity(path, raw)
    remember(inventory, path, {'exists': True, **state})
    return raw, state


def head_identity():
    return subprocess.check_output(['git', '-C', str(ROOT), 'rev-parse', 'HEAD^{commit}'],
                                   text=True).strip()


def verify_inputs(inventory):
    """Re-read every captured file and preserve every missing-path observation."""
    for name, before in inventory.items():
        path = Path(name)
        if before['exists']:
            after = {'exists': True, **identity(path)}
        else:
            after = {'exists': path.exists() or path.is_symlink(), 'path': name}
        if after != before:
            raise ValueError('input identity changed before publication: ' + name)


def transcript_metadata(path, inventory):
    result = {'path': str(path), 'exists': path.is_file()}
    if not result['exists']:
        if path.exists() or path.is_symlink():
            raise ValueError('transcript exists but is not a regular file: ' + str(path))
        remember(inventory, path, dict(result))
        return result
    digest = hashlib.sha256()
    kinds, subtypes, reasons, stream_reasons = Counter(), Counter(), Counter(), Counter()
    messages, compactions, endings = {}, [], []
    size, malformed = 0, 0
    with path.open('rb') as handle:
        for number, raw in enumerate(handle, 1):
            size += len(raw)
            digest.update(raw)
            try:
                event = json.loads(raw)
            except (ValueError, UnicodeError):
                malformed += 1
                continue
            if not isinstance(event, dict):
                malformed += 1
                continue
            kind = event.get('type')
            kinds[str(kind)] += 1
            if event.get('subtype') is not None:
                subtypes[str(event['subtype'])] += 1
            if kind == 'assistant' and isinstance(event.get('message'), dict):
                message = event['message']
                key = message.get('id') or 'missing-id-line-' + str(number)
                previous = messages.setdefault(key, {'stop_reason': None, 'output_tokens': None})
                if message.get('stop_reason') is not None:
                    previous['stop_reason'] = message['stop_reason']
                usage = message.get('usage') or {}
                if type(usage.get('output_tokens')) is int:
                    previous['output_tokens'] = max(previous['output_tokens'] or 0, usage['output_tokens'])
            if kind == 'stream_event':
                delta = (event.get('event') or {}).get('delta') or {}
                if delta.get('stop_reason') is not None:
                    stream_reasons[str(delta['stop_reason'])] += 1
            if event.get('subtype') == 'compact_boundary' or 'compact_metadata' in event:
                compact = event.get('compact_metadata') or {}
                compactions.append({'line': number, 'type': kind, 'subtype': event.get('subtype'),
                    'trigger': compact.get('trigger'), 'pre_tokens': compact.get('pre_tokens')})
            if kind == 'result':
                endings.append({'line': number, **{key: event.get(key) for key in
                    ('subtype', 'is_error', 'num_turns', 'duration_ms', 'stop_reason')}})
    for message in messages.values():
        reasons[str(message['stop_reason'])] += 1
    result.update(bytes=size, sha256=digest.hexdigest(), event_types=dict(kinds),
        event_subtypes=dict(subtypes), malformed_lines=malformed,
        unique_message_count=len(messages), unique_message_stop_reasons=dict(reasons),
        largest_observed_message_snapshot_output_tokens_lower_bound=max((row['output_tokens'] or 0 for row in messages.values()), default=0),
        stream_delta_stop_reasons=dict(stream_reasons), explicit_compaction_events=compactions,
        terminal_results=endings)
    remember(inventory, path, {key: result[key] for key in ('path', 'exists', 'bytes', 'sha256')})
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--project', choices=PROJECTS)
    parser.add_argument('--replicate', type=int, choices=(1, 2, 3))
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    destination = args.out.resolve()
    allowed = ROOT / 'notes/v9_coverage_diagnosis_20261202/runtime'
    if not destination.is_relative_to(allowed) or destination.exists() or args.out.is_symlink():
        parser.error('output must be a fresh file inside the dedicated runtime evidence directory')
    rows, inventory, provenance_rosters = [], {}, []
    source_head = head_identity()
    _script_raw, script_identity = capture(Path(__file__).resolve(), inventory)
    for cohort, method, label_pattern, note_dir in COHORTS:
        base = ROOT / 'data/d4d_concatenated' / (method + '_core')
        pattern = label_pattern + '/*_provenance.yaml'
        selected_paths = sorted(base.glob(pattern))
        provenance_rosters.append((base, pattern, selected_paths))
        for provenance in selected_paths:
            provenance_raw, provenance_identity = capture(provenance, inventory)
            record = yaml.safe_load(provenance_raw)
            run = record['run']
            project, label, replicate = run['project'], run['label'], run['replicate']
            if args.project and project != args.project or args.replicate and replicate != args.replicate:
                continue
            if cohort == 'v8_api':
                accepted = '2026-09-04g_' if project in ('AI_READI', 'CM4AI') else '2026-09-04f_'
                if not label.startswith(accepted):
                    continue
            prompts, inputs = record.get('prompts') or {}, record.get('inputs') or {}
            phase_log = record.get('phase_log') or {}
            row = {'cohort': cohort, 'run': run, 'provenance_file': provenance_identity,
                'model': record.get('model'), 'schema': record.get('schema'),
                'prompt_files': prompts.get('files'),
                'rendered_request': {key: (prompts.get('request') or {}).get(key) for key in ('sha256', 'bytes')},
                'render_spec': (prompts.get('request') or {}).get('spec'),
                'assembly': prompts.get('assembly'), 'playbooks': record.get('playbooks'),
                'input_identity': {key: inputs.get(key) for key in ('bundle_md5', 'bundle_bytes', 'chunks', 'source_manifest')},
                'declared_phase_log': phase_log, 'api_usage': record.get('api_usage'),
                'repo': {key: (record.get('repo') or {}).get(key) for key in ('commit', 'resource_root')},
                'output_metadata': record.get('outputs')}
            if note_dir:
                stem = project + '_' + label
                notes = ROOT / 'notes' / note_dir
                launch = notes / 'launch' / (stem + '.launch.txt')
                instruction = notes / 'launch' / (stem + '.md')
                gate = notes / 'gates' / (stem + '.txt')
                _launch_raw, row['launch_file'] = capture(launch, inventory)
                _instruction_raw, row['instruction_file'] = capture(instruction, inventory)
                row['instruction_matches_provenance'] = row['instruction_file']['sha256'] == row['rendered_request']['sha256']
                gate_raw, row['gate_file'] = capture(gate, inventory)
                row['gate_metadata'] = [line for line in gate_raw.decode('utf-8').splitlines() if line.startswith(
                    ('Gates for ', 'transcript result:', 'GATES:', 'observed:', 'runs_check_exit ', 'validate_full_exit ', 'validate_core_exit '))]
                resource = Path(record['repo']['resource_root'])
                row['transcript'] = transcript_metadata(resource / '.temp/launch/transcripts' / label / (project + '.stream.jsonl'), inventory)
            rows.append(row)
    summaries = {}
    for cohort, _method, _pattern, _notes in COHORTS:
        members = [row for row in rows if row['cohort'] == cohort]
        summary = {'records': len(members), 'schema_pins': [], 'prompt_file_pins': [],
            'playbook_file_pins': [], 'native_terminal_results': {}, 'read_coverage_gaps': [],
            'explicit_compaction_records': [], 'source_audit_not_attested': [],
            'missing_transcripts': [], 'instruction_hash_mismatches': []}
        terminal = Counter()
        for row in members:
            label = row['run']['project'] + '/' + row['run']['label']
            schema = {key: (row['schema'] or {}).get(key) for key in (
                'declared_version', 'core_declared_version', 'full_sha256', 'core_sha256', 'digest_md5')}
            if schema not in summary['schema_pins']:
                summary['schema_pins'].append(schema)
            for field, source in (('prompt_file_pins', row['prompt_files'] or []),
                                  ('playbook_file_pins', (row['playbooks'] or {}).get('files') or [])):
                for item in source:
                    if item not in summary[field]:
                        summary[field].append(item)
            if 'transcript' not in row:
                continue
            transcript = row['transcript']
            if not transcript['exists']:
                summary['missing_transcripts'].append(label)
            if not row['instruction_matches_provenance']:
                summary['instruction_hash_mismatches'].append(label)
            for result in transcript.get('terminal_results', []):
                terminal[str(result['subtype']) + '/' + str(result['is_error']) + '/' + str(result['stop_reason'])] += 1
            if transcript.get('explicit_compaction_events'):
                summary['explicit_compaction_records'].append({'record': label, 'events': transcript['explicit_compaction_events']})
            phases = row['declared_phase_log']
            if not any(phase.get('phase') == 'source_audit' and phase.get('completed') is True
                       for phase in phases.get('phases', [])):
                summary['source_audit_not_attested'].append(label)
            observed = phases.get('run_observed') or {}
            if observed.get('bundle_lines_read') != observed.get('bundle_lines_total') or observed.get('receipt_chunks_unopened') != 0:
                summary['read_coverage_gaps'].append({'record': label, 'observed': observed})
        summary['native_terminal_results'] = dict(terminal)
        summaries[cohort] = summary
    payload = {'kind': 'v9_coverage_runtime_inventory', 'version': 3,
        'script': script_identity, 'records': rows,
        'research_checkout': {'path': str(ROOT), 'head': source_head},
        'input_capture': {'files': list(inventory.values()),
            'provenance_rosters': [{'root': str(base), 'pattern': pattern,
                'files': [str(path) for path in paths]} for base, pattern, paths in provenance_rosters],
            'final_identity_recheck_passed': True,
            'basis': 'Parsed values and hashes share captured bytes; every input, including the helper and each streaming transcript, is rehashed immediately before publication; missing inputs and provenance rosters must remain unchanged.'},
        'cohort_summary': summaries,
        'limitations': [
            'Phase logs are attestations; their presence does not independently establish semantic audit quality.',
            'Explicit compaction markers and stop reasons are reported only where retained transcript metadata exposes them.',
            'Zero explicit compaction events does not exclude compaction: complete capture of those events is not established.',
            'A missing stop reason is unknown, not evidence that output was untruncated.',
            'Per-message output-token snapshots are lower bounds that can remain partial; their maximum is neither a cap nor proof of small turns.',
            'Native shared_config.max_tokens is not the headless-session token limit.',
            'Aggregate native token observations cannot be compared directly with a single API phase.',
            'Read coverage attests successful file-reading windows, not semantic use of every supported fact.',
        ]}
    destination.parent.mkdir(parents=True, exist_ok=True)
    verify_inputs(inventory)
    for base, pattern, paths in provenance_rosters:
        if sorted(base.glob(pattern)) != paths:
            raise ValueError('provenance input roster changed before publication: ' + str(base))
    if head_identity() != source_head:
        raise ValueError('research checkout HEAD changed before publication')
    with destination.open('x') as handle:
        json.dump(payload, handle, indent=2, sort_keys=True)
        handle.write('\n')
    print(json.dumps({'records': len(rows), 'output': identity(destination)}, sort_keys=True))


if __name__ == '__main__':
    main()
