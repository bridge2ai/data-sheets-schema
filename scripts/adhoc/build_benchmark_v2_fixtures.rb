# Build the invented benchmark v2 verifier fixtures, 2026-12-11 (verifier PR).
# Input: hand-authored examples and expectations below. Output: the section 8 case tree.
# Run with --plan, --write CASE, or --write all. Existing identical files are left alone.
require 'digest'
require 'fileutils'
require 'json'
require 'yaml'

ROOT = File.expand_path('../..', __dir__)
OUTPUT = File.join(ROOT, 'out/tests/fixtures/benchmark_v2')
PROJECT = 'TUCKLARK'
COMMIT = '2c1e8a34d970fba601c54e7829d36bf05a8c471e'
VERSION = '0.6.2'
BUNDLE = 'data/release_2026-12/TUCKLARK_preprocessed.txt'
CHUNKS = 'data/release_2026-12/TUCKLARK_preprocessed_chunks.yaml'
SCHEMA = 'src/data_sheets_schema/schema/data_sheets_schema_all.yaml'

PAPER_SCHEMA = <<~'YAML'
  id: urn:tucklark:paper-sheet
  name: tucklark_paper_sheet
  version: 0.6.2
  prefixes:
    tl: 'urn:tucklark:'
    xsd: 'http://www.w3.org/2001/XMLSchema#'
  default_prefix: tl
  default_range: string
  types:
    string: {name: string, base: str, uri: 'xsd:string'}
  slots:
    packets: {range: StripPacket}
    sample_packet: {range: StripPacket}
  classes:
    DrawerNote:
      attributes:
        desk_note: {range: string}
    SampleSlip:
      mixin: true
      slots: [sample_packet]
    StripPacket:
      attributes:
        fold: {name: fold}
        holder: {range: string}
    Dataset:
      is_a: DrawerNote
      mixins: [SampleSlip]
      slots: [packets]
      slot_usage:
        packets: {range: StripPacket, multivalued: true}
YAML

def yaml_text(data)
  # Unshare mappings and sequences so a case can be read without following YAML aliases.
  text = YAML.dump(JSON.parse(JSON.generate(data)), line_width: -1)
  text.gsub(/^(\s*historical_(?:transition|slot):) $/, '\\1 null')
end

def file_pin(path, bytes)
  {'path' => path, 'sha256' => Digest::SHA256.hexdigest(bytes), 'bytes' => bytes.bytesize}
end

def auto_pin(path)
  {'path' => path, 'sha256' => 'auto', 'bytes' => 'auto'}
end

def lf_lines(bytes)
  lines = bytes.split("\n", -1)
  lines.pop if lines.last == ''
  lines
end

def write_once(path, bytes)
  if File.exist?(path)
    raise "Existing file differs: #{path}" unless File.binread(path) == bytes.b
    return
  end
  FileUtils.mkdir_p(File.dirname(path))
  File.open(path, 'wbx') { |f| f.write(bytes) }
end

def evidence(lines, quote, chunk = 'press', source = 'press-slip.tlk')
  {'source_id' => source, 'chunk_id' => chunk, 'lines' => lines, 'quote' => quote}
end

FOLD_ID = 'rack.fold'
CUP_ID = 'stamp-cup'
FOLD_QUOTE = '  in Quillfold format   with one notch per strip.  '
CUP_QUOTE = 'The spare stamp rests in a tin cup.'
INDEX_LINE = 'Turn the tab to return to the drawer index.'
COUNTER_LINE = 'The counter copy names Quillfold as the strip format.'
COVER_LINE = 'Tucklark drawer ledger for folded paper tiles.'

def fold_item
  {
    'id' => FOLD_ID, 'origin' => 'source_first', 'split' => 'held_out',
    'disposition' => 'supported_structured', 'operational_status' => 'current',
    'fact_summary' => 'The rack cards leave the desk in Quillfold format.',
    'rationale' => 'The packing slip names the format used for the outgoing cards.',
    'referent_scope' => 'dataset', 'required_qualifiers' => [],
    'allowed_structured_slots' => ['packets[].fold'], 'acceptable_prose_slots' => [],
    'evidence' => [evidence([4, 5], FOLD_QUOTE)],
    'historical_transition' => nil, 'historical_slot' => nil,
    'match_spec' => {'any_terms_all_groups' => [['Quillfold']]}
  }
end

def metadata_item(id, slot)
  fold_item.merge(
    'id' => id, 'disposition' => 'supported_prose_or_structured',
    'operational_status' => 'unstated', 'referent_scope' => 'datasheet_metadata',
    'fact_summary' => "The paper sheet defines the #{slot} field on a strip packet.",
    'rationale' => 'The paper sheet declares this field on its packet class.',
    'allowed_structured_slots' => ["packets[].#{slot}"], 'evidence' => [],
    'schema_evidence' => {'class' => 'StripPacket', 'attribute' => slot},
    'match_spec' => {'any_terms_all_groups' => [[slot]]}
  )
end

def trap_item
  item = fold_item.merge(
    'id' => CUP_ID, 'origin' => 'negative_trap',
    'disposition' => 'must_omit_inference', 'operational_status' => 'unstated',
    'fact_summary' => 'A tin cup holds the spare stamp.',
    'rationale' => 'The storage place for a desk tool does not establish how the cards are packed.',
    'allowed_structured_slots' => [], 'evidence' => [evidence([6, 6], CUP_QUOTE)],
    'trap_spec' => {
      'forbid_slot_populated' => ['sample_packet'],
      'forbid_nested_key_populated' => ['packets[].holder'],
      'forbid_slot_values' => {'sample_packet.fold' => ['tin cup']},
      'forbid_terms_in_slot' => {'desk_note' => ['tin-packed']},
      'forbid_terms_in_nested_key' => {'packets[].fold' => ['tin cup']},
      'forbid_route_only_distribution_format' => false
    }
  )
  item.delete('match_spec')
  item
end

def paper_sources(corroborated)
  tab = if corroborated
          ['tab', 'counter-slip.tlk', ['FILE: counter-slip.tlk', 'ROLE: counter copy', COUNTER_LINE]]
        else
          ['tab', 'turn-tab.tlk', ['FILE: turn-tab.tlk', 'ROLE: drawer index', INDEX_LINE]]
        end
  [
    ['cover', '<preamble>', [COVER_LINE]],
    ['press', 'press-slip.tlk', ['FILE: press-slip.tlk', 'ROLE: sorting desk',
      'Rack cards leave the sorting desk in    Quillfold', "\tformat with one notch per strip.", CUP_QUOTE]],
    tab
  ]
end

def make_bundle(corroborated, unusual_lines)
  parts = paper_sources(corroborated)
  parts[1][2][1] = "ROLE: sorting desk\u2028drawer\rslip" if unusual_lines
  bundle = +''
  chunks = []
  line = 1
  parts.each_with_index do |(id, source, lines), i|
    bytes = lines.join("\n")
    bytes << "\n" unless unusual_lines && i == parts.size - 1
    bundle << bytes
    chunks << {'id' => id, 'source' => source, 'lines' => [line, line + lines.size - 1],
               'bytes' => bytes.bytesize, 'sha256' => Digest::SHA256.hexdigest(bytes)}
    line += lines.size
  end
  [bundle, chunks]
end

# Only this table sets expected answers. The writer never reads verifier output.
CaseSpec = Struct.new(:id, :mode, :description, :status, :codes, :ambiguity)
CASES = []
def example(id, description, codes = {}, mode: 'items', status: 1, ambiguity: nil)
  codes = {codes => 1} if codes.is_a?(String)
  CASES << CaseSpec.new(id, mode, description, status, codes, ambiguity)
end

example 'clean-items', 'The repository schema resolves distribution_formats[].format and the two-line quote matches after whitespace normalization.', status: 0
example 'clean-manifest', 'A pinned split manifest opens a three-item key with a fact cited by two chunks, a six-key trap, and a schema-only item.', mode: 'manifest', status: 0
example 'clean-lf-lines', 'A bare CR and U+2028 occur inside line 3. The last cited line ends at EOF without a final LF.', status: 0
example 'item-id-empty', 'A schema-only item has an empty string for its id.', 'E_ID_MISSING'
example 'item-id-duplicate', 'Two schema-only items share one id and cite no chunks.', 'E_ID_DUPLICATE'
example 'item-split', 'A sourced item uses a practice split.', 'E_SPLIT'
example 'item-history-transition', 'The held-out item records a prior transition.', 'E_HISTORICAL_TRANSITION'
example 'item-history-slot', 'The held-out item names a prior slot.', 'E_HISTORICAL_SLOT'
example 'item-origin', 'A supported fact names an unrecognized origin.', 'E_ORIGIN'
example 'item-disposition', 'A source-first item uses an unrecognized disposition.', 'E_DISPOSITION'
example 'item-origin-pair', 'A source-first item has a trap disposition. Both matching specifications are well formed.', 'E_ORIGIN_DISPOSITION'
example 'item-status', 'A structured fact uses a status outside the five permitted values.', 'E_OP_STATUS'
example 'item-conditional', 'A conditional fact carries current status.', 'E_CONDITIONAL_STATUS'
example 'item-resource-doi', 'A nested resource carries an invented identifier with only three registration digits.', 'E_RESOURCE_DOI'
example 'item-text', 'Only the item rationale is empty.', 'E_REQUIRED_TEXT'
example 'item-field-type', 'The required qualifiers are given as a single string.', 'E_FIELD_TYPE'
example 'item-slot-overlap', 'One disallowed slot is also an acceptable prose slot.', 'E_SLOT_OVERLAP'
example 'item-empty-evidence', 'A dataset-scoped item has only schema evidence and has no sweep listings.', 'E_EVIDENCE_EMPTY'
example 'item-evidence-key', 'One evidence mapping adds a fifth key. A second, complete citation backs the same link.', 'E_EVIDENCE_KEY'
example 'item-match-spec', 'The match spec includes an empty term group alongside a valid group.', 'E_MATCH_SPEC'
example 'item-trap-spec', 'The route-only switch is a string in an otherwise valid trap mapping.', 'E_TRAP_SPEC'
example 'item-trap-key', 'A complete trap mapping also contains one unrecognized key.', 'E_TRAP_SPEC_KEY'
example 'item-duplicate-key', 'A nested referent mapping repeats an identical key and value in parseable YAML.', 'E_DUPLICATE_KEY'

example 'evidence-unknown-chunk', 'Evidence and a matching sweep entry name the same invented chunk absent from the manifest.', {'E_CHUNK_UNKNOWN' => 1, 'E_SWEEP_CHUNK_UNKNOWN' => 1}
example 'evidence-preamble', 'Evidence and a matching sweep entry both name the cover chunk.', {'E_CHUNK_PREAMBLE' => 1, 'E_SWEEP_PREAMBLE' => 1}
example 'evidence-unknown-unlisted', 'Only the item cites the absent chunk. Every registered ordinary chunk has a valid sweep entry.', 'E_CHUNK_UNKNOWN',
  ambiguity: 'Section 2 rejects the unknown chunk. Section 4 leaves open whether that rejected citation also incurs E_LINK_NOT_LISTED.'
example 'evidence-preamble-unlisted', 'Only the item cites the cover. The sweep covers exactly the ordinary chunks.', 'E_CHUNK_PREAMBLE',
  ambiguity: 'Section 2 rejects preamble evidence. Section 4 forbids listing the cover and leaves open whether that evidence also incurs E_LINK_NOT_LISTED.'
example 'evidence-line-arity', 'A quote supplies only one of the two required line coordinates.', 'E_LINES_INVALID'
example 'evidence-outside-chunk', 'The tab text is quoted exactly at its actual line number but attributed to the press chunk.', 'E_LINES_OUTSIDE_CHUNK'
example 'evidence-empty-quote', 'One quote is the empty string at an otherwise valid span.', 'E_QUOTE_EMPTY'
example 'evidence-wrong-quote', 'The quote occurs in the cited chunk exactly one line after the cited span.', 'E_QUOTE_NOT_VERBATIM'
example 'two-bad-quotes', 'Two different items each cite one inaccurate quote.', {'E_QUOTE_NOT_VERBATIM' => 2}

example 'path-syntax', 'A trailing period leaves the final path segment empty.', 'E_PATH_SYNTAX'
example 'path-wrong-owner', 'The second segment names a slot on Dataset that its packet class does not own.', 'E_PATH_UNKNOWN_SLOT'
example 'path-through-scalar', 'The path descends through the inherited string slot desk_note.', 'E_PATH_THROUGH_SCALAR'
example 'path-missing-marker', 'The path omits the list marker on the multivalued packets segment.', 'E_PATH_LIST_MARKER'
example 'path-extra-marker', 'The path marks a single-valued mixin slot as multivalued.', 'E_PATH_LIST_MARKER'
example 'path-final-marker', 'A terminal multivalued slot has a list marker.', 'E_PATH_LIST_MARKER'
example 'path-trap-form', 'A schema-valid nested path occupies a trap field that requires a bare slot.', 'E_PATH_FORM'

example 'sweep-format', 'The sweep version is an unsupported integer.', 'E_SWEEP_FORMAT'
example 'sweep-project', 'The sweep belongs to a different invented project.', 'E_SWEEP_PROJECT'
example 'sweep-pin', 'The sweep gives a different digest for the correct chunk-manifest path.', 'E_SWEEP_PIN'
example 'sweep-missing-chunk', 'The sweep omits only the uncited index tab.', 'E_SWEEP_CHUNK_MISSING'
example 'sweep-duplicate-chunk', 'Two entries mark the same uncited tab as having no items.', 'E_SWEEP_CHUNK_DUPLICATE'
example 'sweep-unknown-chunk', 'An extra no-items entry names a chunk absent from the manifest.', 'E_SWEEP_CHUNK_UNKNOWN'
example 'sweep-preamble', 'The sweep adds a no-items entry for the cover chunk.', 'E_SWEEP_PREAMBLE'
example 'sweep-entry', 'The index tab entry contains only its chunk id.', 'E_SWEEP_ENTRY'
example 'sweep-reason', 'The no-items reason contains an interior line break.', 'E_SWEEP_REASON'
example 'sweep-omission', 'A recorded omission has a two-line reason.', 'E_OMISSION_FORMAT'
example 'sweep-unknown-item', 'A fully covered sweep adds an id absent from the key.', 'E_SWEEP_ITEM_UNKNOWN',
  ambiguity: 'Section 4 assigns E_SWEEP_ITEM_UNKNOWN. It leaves open whether an unresolved id also incurs E_LINK_NOT_CITED.'
example 'link-not-listed', 'Two citations of the same press chunk face a valid no-items entry, giving one finding for the pair.', 'E_LINK_NOT_LISTED'
example 'link-not-cited', 'The tab lists an existing item whose only citation is the press chunk.', 'E_LINK_NOT_CITED'

example 'manifest-format', 'The manifest has an extra top-level key.', 'E_MANIFEST_FORMAT', mode: 'manifest'
example 'manifest-version', 'Only the split manifest version is unsupported.', 'E_MANIFEST_VERSION', mode: 'manifest'
example 'manifest-predecessor', 'One otherwise complete items row carries the forbidden predecessor key tool.', {'E_MANIFEST_PREDECESSOR' => 1, 'E_MANIFEST_FORMAT' => 1}, mode: 'manifest',
  ambiguity: 'Section 5 assigns both the exact-key and predecessor rules to this extra key, without specifying whether the specific diagnostic supersedes E_MANIFEST_FORMAT.'
example 'manifest-split', 'Only the sweep row carries a practice split.', 'E_MANIFEST_SPLIT', mode: 'manifest'
example 'manifest-projects', 'The same registered project appears twice in the projects list.', 'E_MANIFEST_PROJECTS', mode: 'manifest'
example 'manifest-files', 'The project has its items row but lacks its sweep row.', 'E_MANIFEST_FILES', mode: 'manifest'
example 'manifest-authority', 'A same-length hexadecimal commit disagrees with the registry.', 'E_MANIFEST_AUTHORITY', mode: 'manifest'
example 'manifest-path', 'An internal parent segment resolves to the real items file with the correct digest and size.', 'E_MANIFEST_PATH', mode: 'manifest'
example 'manifest-hash', 'The sweep row has the correct file size and the wrong digest.', 'E_MANIFEST_HASH', mode: 'manifest'
example 'manifest-count', 'The authenticated items row overstates its count by one.', 'E_MANIFEST_COUNT', mode: 'manifest'
example 'manifest-downstream', 'Every manifest pin agrees, then the referenced sweep fails its one-line reason check.', 'E_SWEEP_REASON', mode: 'manifest'

example 'auth-missing', 'The registry explicitly pins a schema file absent from the case.', 'E_AUTH_MISSING', status: 2
example 'auth-pin', 'The schema has the pinned size but different bytes from the pinned digest.', 'E_AUTH_PIN', status: 2
example 'auth-inconsistent', 'The pinned chunk manifest internally misstates the bundle MD5.', 'E_AUTH_INCONSISTENT', status: 2
example 'input-missing', 'The command line names an absent items file.', 'E_INPUT', status: 2
example 'input-parse', 'The items file contains an unterminated YAML flow sequence.', 'E_PARSE', status: 2
example 'output-collision', 'A valid sweep occupies the fixed diagnostics destination.', 'E_OUTPUT', status: 2

def no_items(id, reason)
  {'chunk_id' => id, 'no_items' => reason}
end

def alter_items(id, items, entries)
  first = items.first
  case id
  when 'clean-items'
    first['allowed_structured_slots'] = ['distribution_formats[].format']
  when 'clean-manifest', 'clean-lf-lines'
    first['evidence'] << evidence([9, 9], COUNTER_LINE, 'tab', 'counter-slip.tlk')
    entries[1] = {'chunk_id' => 'tab', 'items' => [FOLD_ID]}
    if id == 'clean-manifest'
      items.push(trap_item, metadata_item('paper.field', 'fold'))
      entries[0]['items'] << CUP_ID
    end
  when 'item-id-empty'
    items << metadata_item('', 'holder')
  when 'item-id-duplicate'
    items.push(metadata_item('paper.field', 'fold'), metadata_item('paper.field', 'holder'))
  when 'item-split' then first['split'] = 'practice'
  when 'item-history-transition' then first['historical_transition'] = 'rethreaded'
  when 'item-history-slot' then first['historical_slot'] = 'desk_note'
  when 'item-origin' then first['origin'] = 'drawer_rumor'
  when 'item-disposition' then first['disposition'] = 'drawer_guess'
  when 'item-origin-pair'
    first['disposition'] = 'must_omit_inference'
    first['trap_spec'] = trap_item.fetch('trap_spec')
  when 'item-status' then first['operational_status'] = 'shelved'
  when 'item-conditional' then first['disposition'] = 'supported_conditional_on_status'
  when 'item-resource-doi'
    first['disposition'] = 'supported_nested_resource'
    first['resource_match_doi'] = '10.731/tucklark-paper-slip'
  when 'item-text' then first['rationale'] = ''
  when 'item-field-type' then first['required_qualifiers'] = 'paper only'
  when 'item-slot-overlap'
    first['acceptable_prose_slots'] = ['desk_note']
    first['disallowed_slots'] = ['desk_note']
  when 'item-empty-evidence'
    first['evidence'] = []
    first['schema_evidence'] = {'class' => 'StripPacket', 'attribute' => 'fold'}
    entries[0] = no_items('press', 'The selected item cites only the paper sheet.')
  when 'item-evidence-key', 'evidence-line-arity', 'evidence-outside-chunk',
       'evidence-empty-quote', 'evidence-wrong-quote'
    extra = evidence([4, 5], 'one notch per strip.')
    case id
    when 'item-evidence-key' then extra['desk_number'] = 7
    when 'evidence-line-arity' then extra['lines'] = [5]
    when 'evidence-outside-chunk' then extra.merge!('lines' => [9, 9], 'quote' => INDEX_LINE)
    when 'evidence-empty-quote' then extra['quote'] = ''
    when 'evidence-wrong-quote' then extra['quote'] = CUP_QUOTE
    end
    first['evidence'] << extra
  when 'evidence-unknown-chunk', 'evidence-preamble', 'evidence-unknown-unlisted', 'evidence-preamble-unlisted'
    extra = if id.start_with?('evidence-preamble')
              evidence([1, 1], COVER_LINE, 'cover', '<preamble>')
            else
              evidence([4, 5], FOLD_QUOTE, 'loose', 'lost-slip.tlk')
            end
    first['evidence'] << extra
    entries << {'chunk_id' => extra.fetch('chunk_id'), 'items' => [FOLD_ID]} unless id.end_with?('-unlisted')
  when 'two-bad-quotes'
    items << trap_item
    entries[0]['items'] << CUP_ID
    first['evidence'] << evidence([4, 5], 'three notches per strip.')
    items.last['evidence'] << evidence([6, 6], 'The spare stamp rests in a clay dish.')
  when 'item-match-spec' then first['match_spec']['any_terms_all_groups'] << []
  when 'item-trap-spec', 'item-trap-key', 'path-trap-form'
    items[0] = trap_item
    entries[0]['items'] = [CUP_ID]
    spec = items[0].fetch('trap_spec')
    case id
    when 'item-trap-spec' then spec['forbid_route_only_distribution_format'] = 'occasionally'
    when 'item-trap-key' then spec['forbid_bent_tab'] = true
    when 'path-trap-form' then spec['forbid_slot_populated'] = ['packets[].fold']
    end
  when 'path-syntax' then first['allowed_structured_slots'] = ['packets[].fold.']
  when 'path-wrong-owner' then first['allowed_structured_slots'] = ['packets[].desk_note']
  when 'path-through-scalar' then first['allowed_structured_slots'] = ['desk_note.fold']
  when 'path-missing-marker' then first['allowed_structured_slots'] = ['packets.fold']
  when 'path-extra-marker' then first['allowed_structured_slots'] = ['sample_packet[].fold']
  when 'path-final-marker' then first['allowed_structured_slots'] = ['packets[]']
  when 'link-not-listed'
    first['evidence'] << evidence([5, 5], 'one notch per strip.')
    entries[0] = no_items('press', 'The sorter entered no item on this slip.')
  when 'link-not-cited' then entries[1] = {'chunk_id' => 'tab', 'items' => [FOLD_ID]}
  end
end

def alter_sweep(id, sweep)
  rows = sweep.fetch('chunks')
  case id
  when 'sweep-format' then sweep['sweep_version'] = 8
  when 'sweep-project' then sweep['project'] = 'PLAITWREN'
  when 'sweep-pin' then sweep['chunk_manifest']['sha256'] = 'b' * 64
  when 'sweep-missing-chunk' then rows.pop
  when 'sweep-duplicate-chunk' then rows << rows.last.dup
  when 'sweep-unknown-chunk' then rows << no_items('loose', 'A loose tab points back to the drawer.')
  when 'sweep-preamble' then rows << no_items('cover', 'The cover carries only a drawer label.')
  when 'sweep-entry' then rows[1] = {'chunk_id' => 'tab'}
  when 'sweep-reason', 'manifest-downstream' then rows[1]['no_items'] = "Drawer index.\nReturn tab."
  when 'sweep-omission' then rows[1]['omissions'][0]['reason'] = "Page furniture.\nNavigation only."
  when 'sweep-unknown-item' then rows[0]['items'] << 'unbound.ribbon'
  end
end

def split_manifest(id, files, item_count)
  rows = %w[items sweep].map do |role|
    path = "#{role}.yaml"
    {'project' => PROJECT, 'split' => 'held_out', 'role' => role, 'file' => path,
     'sha256' => Digest::SHA256.hexdigest(files.fetch(path)), 'bytes' => files.fetch(path).bytesize}
  end
  rows.first['item_count'] = item_count
  manifest = {
    'split_manifest_version' => 2, 'benchmark_version' => 2, 'pinned_authority_commit' => COMMIT,
    'projects' => [PROJECT],
    'authorities' => {'schema' => file_pin(SCHEMA, files.fetch(SCHEMA)),
      'projects' => {PROJECT => {'bundle' => file_pin(BUNDLE, files.fetch(BUNDLE)),
                                 'chunk_manifest' => file_pin(CHUNKS, files.fetch(CHUNKS))}}},
    'files' => rows
  }
  case id
  when 'manifest-format' then manifest['desk_color'] = 'apricot'
  when 'manifest-version' then manifest['split_manifest_version'] = 7
  when 'manifest-predecessor' then rows.first['tool'] = 'paper-sifter'
  when 'manifest-split' then rows.last['split'] = 'practice'
  when 'manifest-projects' then manifest['projects'] << PROJECT
  when 'manifest-files' then rows.pop
  when 'manifest-authority' then manifest['pinned_authority_commit'] = 'f' * 40
  when 'manifest-path' then rows.first['file'] = 'data/../items.yaml'
  when 'manifest-hash' then rows.last['sha256'] = 'c' * 64
  when 'manifest-count' then rows.first['item_count'] += 1
  end
  manifest
end

def case_files(spec)
  id = spec.id
  repo_schema = id == 'clean-items'
  version = repo_schema ? '3.3.0' : VERSION
  corroborated = %w[clean-manifest clean-lf-lines].include?(id)
  bundle, chunks = make_bundle(corroborated, id == 'clean-lf-lines')
  facts = file_pin(BUNDLE, bundle).merge('md5' => Digest::MD5.hexdigest(bundle), 'lines' => lf_lines(bundle).size)
  chunk_doc = {
    'bundle' => File.basename(BUNDLE), 'bundle_md5' => facts.fetch('md5'),
    'bundle_sha256' => facts.fetch('sha256'), 'bundle_lines' => facts.fetch('lines'), 'bundle_bytes' => facts.fetch('bytes'),
    'rule' => {'version' => 2, 'unit' => 'drawer-slip', 'boundary' => 'A FILE label opens a slip.',
               'preamble' => 'separate cover slip', 'split' => 'complete slip', 'max_lines' => 24, 'max_bytes' => 2048},
    'chunk_count' => chunks.size, 'chunks' => chunks
  }
  chunk_doc['bundle_md5'] = 'd' * 32 if id == 'auth-inconsistent'
  chunks_yaml = yaml_text(chunk_doc)
  chunk_ref = {'path' => CHUNKS, 'sha256' => Digest::SHA256.hexdigest(chunks_yaml)}

  items = [fold_item]
  entries = [{'chunk_id' => 'press', 'items' => [FOLD_ID]}, no_items('tab', 'The tab only navigates the drawer index.')]
  entries[1]['omissions'] = [{'fact' => 'The tab links back to the index.', 'reason' => 'Page navigation is outside the export description.'}]
  alter_items(id, items, entries)
  item_doc = {'benchmark_version' => 2, 'project' => PROJECT, 'schema_version' => version,
              'pinned_authority_commit' => COMMIT, 'bundle' => facts,
              'chunk_manifest' => chunk_ref.merge('chunk_count' => chunks.size), 'items' => items}
  items_yaml = yaml_text(item_doc)
  items_yaml << "referent:\n  drawer: hazel\n  drawer: hazel\n" if id == 'item-duplicate-key'
  items_yaml = "items: [folded,\n" if id == 'input-parse'
  sweep = {'sweep_version' => 1, 'project' => PROJECT, 'chunk_manifest' => chunk_ref.dup, 'chunks' => entries}
  alter_sweep(id, sweep)
  sweep_path = id == 'output-collision' ? 'diagnostics.tsv' : 'sweep.yaml'
  files = {BUNDLE => bundle, CHUNKS => chunks_yaml, sweep_path => yaml_text(sweep)}
  files[SCHEMA] = PAPER_SCHEMA unless repo_schema || id == 'auth-missing'
  files['items.yaml'] = items_yaml unless id == 'input-missing'

  case_doc = {'case_version' => 1, 'description' => spec.description, 'mode' => spec.mode}
  if spec.mode == 'manifest'
    case_doc['split_manifest'] = 'split.json'
    files['split.json'] = JSON.pretty_generate(split_manifest(id, files, items.size)) + "\n"
  else
    case_doc.merge!('project' => PROJECT, 'items' => 'items.yaml', 'sweep' => sweep_path)
  end
  schema_pin = auto_pin(repo_schema ? '@repo' : SCHEMA)
  schema_pin = file_pin(SCHEMA, PAPER_SCHEMA) if id == 'auth-missing'
  schema_pin = file_pin(SCHEMA, PAPER_SCHEMA).merge('sha256' => 'a' * 64) if id == 'auth-pin'
  case_doc['registry'] = {'pinned_authority_commit' => COMMIT, 'schema_version' => version, 'schema' => schema_pin,
                          'projects' => {PROJECT => {'bundle' => auto_pin(BUNDLE), 'chunk_manifest' => auto_pin(CHUNKS)}}}
  case_doc.merge!('expected_exit' => spec.status, 'expected_codes' => spec.codes)
  case_doc.merge!('ambiguous' => true, 'ambiguity' => spec.ambiguity) if spec.ambiguity
  files['case.yaml'] = yaml_text(case_doc)
  files
end

def readme
  rows = CASES.map do |c|
    codes = c.codes.map { |code, n| "`#{code}`" + (n == 1 ? '' : " × #{n}") }.join(', ')
    note = c.ambiguity ? " **Ambiguous.** #{c.ambiguity}" : ''
    "| [#{c.id}](cases/#{c.id}/case.yaml) | #{c.status} | #{codes.empty? ? '∅' : codes} | #{c.description}#{note} |"
  end
  <<~TEXT + rows.join("\n") + "\n"
    # Benchmark v2 verifier fixtures

    Tucklark is an invented paper-tile ledger. Each directory is an independent workspace. The clean items case requests the supplied repository schema through `@repo`. All other cases pin a small paper-sheet schema, including an explicit pin for the missing schema test.

    Expectations follow sections 2–6 of the verifier interface. Counts default to one per displayed code. The cover and unknown-chunk evidence cases with matching sweep entries satisfy both link directions. Each necessarily has two findings because section 4 forbids those entries. Their unlisted variants exercise the same evidence faults with an otherwise clean sweep.

    Four rows flag an unresolved diagnostic count. For rejected references the table records the explicit reference finding. Each note names the additional pair finding if section 4 includes the rejected reference. A predecessor key necessarily violates the closed row-key set, so its row records both section 5 rules and flags possible suppression of the generic code. The interface also describes a usage error without a diagnostic code. Section 8 supplies valid invocation modes and fixes the diagnostics name, which the output-collision case uses as its sweep filename.

    | Case | Exit | Expected codes | What it exercises |
    | --- | ---: | --- | --- |
  TEXT
end

action, selection = ARGV
abort 'Expected --plan or --write <case-id|all>' unless (action == '--plan' && ARGV.size == 1) || (action == '--write' && ARGV.size == 2)
selected = (selection.nil? || selection == 'all') ? CASES : CASES.select { |c| c.id == selection }
abort 'Unknown or duplicate case id' if selected.empty? || CASES.map(&:id).uniq.size != CASES.size
file_count = 0
selected.each do |spec|
  files = case_files(spec)
  file_count += files.size
  files.each { |path, bytes| write_once(File.join(OUTPUT, 'cases', spec.id, path), bytes) } if action == '--write'
end
write_once(File.join(OUTPUT, 'README.md'), readme) if action == '--write' && selection == 'all'
puts "#{action}: #{selected.size} cases, #{file_count} case files"
