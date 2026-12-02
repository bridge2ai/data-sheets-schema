"""Native schema and pair gates over already captured selection and records.

The caller owns capture and chronology. These readers use only the selected
full/core schema closures and immutable final bytes, with no path fallback.
"""
from __future__ import annotations

import hashlib

from linkml.validator import Validator
from linkml.validator.plugins import JsonschemaValidationPlugin

from . import audit_omissions, d4d_pair_consistency as pair
from . import native_shared_contract as contract
from .native_shared_receipts import schema_snapshot
from .schema_view import captured_view


def _records(selection, full_raw, core_raw):
    limit = min(selection.bounds()['max_input_bytes'], contract.HARD_LIMITS['input_bytes'])
    return tuple(audit_omissions._mapping(raw, 'native final ' + kind, limit=limit)
                 for kind, raw in (('full', full_raw), ('core', core_raw)))


def check_schemas(selection, full_raw, core_raw, *, term_conformance=None, term_policy_capture=None):
    """Run the closed LinkML validator against each captured schema closure.

    Unusable input raises; valid mappings that violate the selected schema
    return checked conformance problems. Imports are merged within a fresh
    captured view before handing the definition to LinkML's validator, whose
    own schema reader therefore has no imports to reopen.
    """
    records = _records(selection, full_raw, core_raw)
    problems = []
    for (kind, cls), record in zip((('full', 'Dataset'), ('core', 'CoreDataset')), records):
        with captured_view(schema_snapshot(selection, kind)) as view:
            view.get_class(cls, strict=True)
            view.merge_imports()
            validator = Validator(view.schema, validation_plugins=[JsonschemaValidationPlugin(closed=True)])
            problems.extend(kind + ': ' + result.message
                            for result in validator.iter_results(record, target_class=cls))
    result = {'passed': not problems, 'problems': problems}
    if term_conformance is not None:
        from .term_conformance import check_pair as check_terms, policy_sha256
        if (type(term_conformance) is not dict
                or type(term_conformance.get('term_conformance_version')) is not int
                or term_conformance['term_conformance_version'] != 1):
            raise ValueError('native term conformance requires explicit version 1')
        if policy_sha256(term_policy_capture) != term_conformance['term_conformance_policy']['sha256']:
            raise ValueError('term policy capture differs from the selected native policy')
        inputs = selection.document()['inputs']
        pin = inputs['profile']['vocabulary']
        vocabulary_raw = selection.raw(pin['path']) if pin is not None else b''
        if term_conformance.get('term_conformance_vocabulary') != {
                'raw': vocabulary_raw.decode('utf-8'), 'sha256': hashlib.sha256(vocabulary_raw).hexdigest()}:
            raise ValueError('term vocabulary differs from immutable native selection')
        schemas = tuple(schema_snapshot(selection, kind) for kind in ('full', 'core'))
        identities = {kind: [{'name': name, 'bytes': len(raw), 'sha256': hashlib.sha256(raw).hexdigest()}
                            for name, _path, raw in snapshot.sources]
                      for kind, snapshot in zip(('full', 'core'), schemas)}
        if term_conformance.get('term_conformance_schemas') != identities:
            raise ValueError('term schema authority differs from immutable native selection')
        terms = check_terms(full_raw, core_raw, full_schema=schemas[0], core_schema=schemas[1],
            profile_name=inputs['profile']['name'], vocabulary_raw=vocabulary_raw or None,
            policy_capture=term_policy_capture)
        result.update(checked=terms.get('checked') is True,
            passed=not problems and terms.get('checked') is True and terms.get('passed') is True,
            term_conformance=terms)
    return result


def check_pair(selection, full_raw, core_raw):
    """Compare the same captured records using their selected identity rules."""
    full, core = _records(selection, full_raw, core_raw)
    with captured_view(schema_snapshot(selection, 'full')) as full_view, \
            captured_view(schema_snapshot(selection, 'core')) as core_view:
        schema = pair.pair_schema_from_views(full_view, core_view)
        result = pair.validate_pair_data(full, core, schema, schema_moved=False)
        return {'passed': result.passed, 'schema_moved': False,
                'basis': 'fresh attempt, same captured schemas and exact records',
                'diagnostic': str(result)}
