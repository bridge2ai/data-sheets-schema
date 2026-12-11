# Check the files delivered for the benchmark v2 verifier PR, 2026-12-11.
# Inputs: materialized case directories and the local interface. Outputs: audit counts
# and, with --inventory, a path-by-path inventory. Run with one case id to check a canary.
require 'digest'
require 'find'
require 'json'
require 'set'
require 'yaml'

Dir.chdir(File.expand_path('../..', __dir__))
BASE = 'out/tests/fixtures/benchmark_v2'
INVENTORY = 'out/created-paths.txt'
FATAL = %w[E_AUTH_MISSING E_AUTH_PIN E_AUTH_INCONSISTENT E_INPUT E_PARSE E_OUTPUT].to_set

def check(condition, message)
  raise message unless condition
end

def duplicate_keys(node)
  return [] unless node.respond_to?(:children) && node.children
  found = []
  if node.is_a?(Psych::Nodes::Mapping)
    seen = Set.new
    node.children.each_slice(2) { |key, _| found << key.value unless seen.add?(key.value) }
  end
  node.children.each { |child| found.concat(duplicate_keys(child)) }
  found
end

def pin_for(path, contents)
  {'path' => path, 'sha256' => Digest::SHA256.hexdigest(contents), 'bytes' => contents.bytesize}
end

def data_in(dir, path)
  full = File.expand_path(path, dir)
  check(full.start_with?(File.expand_path(dir) + '/'), "Path outside #{dir}: #{path}")
  check(File.realpath(full) == full, "Unexpected symlink: #{path}")
  File.binread(full).force_encoding('UTF-8')
end

def documents_in(dir, id)
  docs = {}
  duplicates = []
  parse_failures = []
  Find.find(dir) do |path|
    check(!File.symlink?(path), "Unexpected symlink in #{id}")
    next if File.directory?(path)
    name = path.delete_prefix(dir + '/')
    raw = data_in(dir, name)
    check(!raw.empty? && raw.valid_encoding?, "Empty or invalid UTF-8: #{path}")
    case File.extname(name)
    when '.yaml', '.tsv'
      begin
        duplicates.concat(duplicate_keys(Psych.parse(raw)))
        docs[name] = YAML.safe_load(raw)
        check(docs[name].is_a?(Hash), "Expected YAML mapping: #{path}")
      rescue Psych::SyntaxError
        parse_failures << name
      end
    when '.json' then docs[name] = JSON.parse(raw)
    end
  end
  check(duplicates == (id == 'item-duplicate-key' ? ['drawer'] : []), "#{id}: unexpected duplicate keys #{duplicates}")
  check(parse_failures == (id == 'input-parse' ? ['items.yaml'] : []), "#{id}: parse failures #{parse_failures}")
  docs
end

def check_split(dir, manifest, docs, registry, schema_pin, project_pins, id)
  authorities = {'schema' => schema_pin, 'projects' => project_pins}
  check(manifest.fetch('authorities') == authorities, "#{id}: manifest authority bytes")
  commit_matches = manifest.fetch('pinned_authority_commit') == registry.fetch('pinned_authority_commit')
  check(commit_matches == (id != 'manifest-authority'), "#{id}: manifest commit")
  manifest.fetch('files').each do |row|
    role = row.fetch('role')
    path = row.fetch('file')
    bytes = data_in(dir, path)
    expected_bad_hash = id == 'manifest-hash' && role == 'sweep'
    check(row.fetch('bytes') == bytes.bytesize, "#{id}: row size for #{path}")
    check((row.fetch('sha256') != Digest::SHA256.hexdigest(bytes)) == expected_bad_hash, "#{id}: row digest for #{path}")
    valid_parts = path.split('/', -1).none? { |part| part.empty? || part == '..' }
    check(valid_parts == !(id == 'manifest-path' && role == 'items'), "#{id}: row path components for #{path}")
    next unless role == 'items'
    count = docs.fetch('items.yaml').fetch('items').size + (id == 'manifest-count' ? 1 : 0)
    check(row.fetch('item_count') == count, "#{id}: item count")
  end
end

def norm(text)
  text.gsub(/[[:space:]]+/, ' ').strip
end

def check_citations(id, items, sweep, spans, lines, codes)
  cited = Set.new
  listed = Set.new
  bad_quote = empty_quote = bad_span = outside = 0
  items.each do |item|
    item.fetch('evidence').each do |entry|
      chunk = entry.fetch('chunk_id')
      cited << [item.fetch('id'), chunk]
      coords = entry.fetch('lines')
      unless coords.size == 2 && coords.all? { |n| n.is_a?(Integer) } && 1 <= coords[0] && coords[0] <= coords[1]
        bad_span += 1
        next
      end
      first, last = coords
      outside += 1 if spans.key?(chunk) && !(spans.fetch(chunk).cover?(first) && spans.fetch(chunk).cover?(last))
      excerpt = lines[first - 1..last - 1].join(' ')
      quote = entry.fetch('quote')
      empty_quote += 1 if quote.empty?
      bad_quote += 1 unless norm(excerpt).include?(norm(quote))
      if id == 'clean-items'
        check(!excerpt.include?(quote.strip), 'The normalization control also matches literally')
        check(!excerpt.include?(norm(quote)) && !norm(excerpt).include?(quote.strip), 'Both sides should require normalization')
      end
    end
  end
  check([bad_quote, empty_quote, bad_span, outside] == %w[E_QUOTE_NOT_VERBATIM E_QUOTE_EMPTY E_LINES_INVALID E_LINES_OUTSIDE_CHUNK].map { |c| codes.fetch(c, 0) }, "#{id}: quote or span counts")
  sweep.fetch('chunks').each { |row| row.fetch('items', []).each { |item| listed << [item, row.fetch('chunk_id')] } }
  missing = {'link-not-listed' => [['rack.fold', 'press']], 'evidence-unknown-unlisted' => [['rack.fold', 'loose']],
             'evidence-preamble-unlisted' => [['rack.fold', 'cover']]}
  surplus = {'link-not-cited' => [['rack.fold', 'tab']], 'sweep-unknown-item' => [['unbound.ribbon', 'press']]}
  check(cited - listed == missing.fetch(id, []).to_set, "#{id}: unlisted citation pairs")
  check(listed - cited == surplus.fetch(id, []).to_set, "#{id}: uncited listing pairs")
end

def check_case(id)
  dir = "#{BASE}/cases/#{id}"
  docs = documents_in(dir, id)
  spec = docs.fetch('case.yaml')
  codes = spec.fetch('expected_codes')
  expected_status = if codes.empty? then 0 elsif (codes.keys.to_set & FATAL).empty? then 1 else 2 end
  check(codes.values.all? { |n| n.is_a?(Integer) && n.positive? } && spec.fetch('expected_exit') == expected_status, "#{id}: expected counts or exit")
  check(spec.fetch('case_version') == 1 && spec.fetch('description').lines.size == 1, "#{id}: case header")
  check(!spec['ambiguous'] || spec.fetch('ambiguity').lines.size == 1, "#{id}: ambiguity note")
  registry = spec.fetch('registry')
  project, pins = registry.fetch('projects').first
  check(project == 'TUCKLARK' && registry.fetch('pinned_authority_commit').match?(/\A[0-9a-f]{40}\z/), "#{id}: project or pin")
  bundle_path = pins.fetch('bundle').fetch('path')
  chunk_path = pins.fetch('chunk_manifest').fetch('path')
  bundle = data_in(dir, bundle_path)
  # Retaining LF in each slice permits a second, byte-for-byte hash of every chunk.
  physical = bundle.lines("\n")
  lines = physical.map { |s| s.delete_suffix("\n") }
  check(lines.size == 9, "#{id}: expected nine logical lines")
  check(bundle.end_with?("\n") == (id != 'clean-lf-lines'), "#{id}: final line ending")
  check(id != 'clean-lf-lines' || (lines[2].include?("\r") && lines[2].include?("\u2028")), "#{id}: embedded separators")
  bundle_pin = pin_for(bundle_path, bundle)
  chunk_pin = pin_for(chunk_path, data_in(dir, chunk_path))
  md5 = Digest::MD5.hexdigest(bundle)
  manifest = docs.fetch(chunk_path)
  check(manifest.fetch('bundle') == File.basename(bundle_path) && manifest.fetch('bundle_sha256') == bundle_pin.fetch('sha256'), "#{id}: bundle identity in chunk manifest")
  check(manifest.fetch('bundle_bytes') == bundle.bytesize && manifest.fetch('bundle_lines') == lines.size, "#{id}: bundle dimensions")
  check((manifest.fetch('bundle_md5') != md5) == (id == 'auth-inconsistent'), "#{id}: bundle md5")
  spans = {}
  chunks = manifest.fetch('chunks')
  check(chunks.size == manifest.fetch('chunk_count'), "#{id}: chunk count")
  chunks.each do |chunk|
    start_line, end_line = chunk.fetch('lines')
    bytes = physical[start_line - 1..end_line - 1].join
    check(chunk.fetch('bytes') == bytes.bytesize && chunk.fetch('sha256') == Digest::SHA256.hexdigest(bytes), "#{id}: chunk bytes")
    spans[chunk.fetch('id')] = start_line..end_line
  end
  check(spans.size == chunks.size && spans.values.flat_map(&:to_a) == (1..lines.size).to_a, "#{id}: chunk partition")

  schema_ref = registry.fetch('schema')
  schema_path = schema_ref.fetch('path')
  schema_pin = nil
  if schema_path == '@repo'
    check(id == 'clean-items', "#{id}: repository schema")
    schema = YAML.safe_load(data_in('reference', 'data_sheets_schema_all.yaml'))
    classes = schema.fetch('classes')
    slot = classes.fetch('Dataset').fetch('attributes').fetch('distribution_formats')
    check(slot.fetch('multivalued') && classes.fetch(slot.fetch('range')).fetch('attributes').key?('format'), 'Repository schema control')
  elsif id == 'auth-missing'
    check(!File.exist?(File.join(dir, schema_path)) && schema_ref.fetch('sha256').match?(/\A[a-f0-9]{64}\z/) && schema_ref.fetch('bytes').positive?, "#{id}: missing schema must have explicit pins")
  else
    schema_pin = pin_for(schema_path, data_in(dir, schema_path))
    if id == 'auth-pin'
      check(schema_ref.fetch('bytes') == schema_pin.fetch('bytes') && schema_ref.fetch('sha256') != schema_pin.fetch('sha256'), "#{id}: bad schema digest")
    end
    check(docs.fetch(schema_path).fetch('version') == registry.fetch('schema_version'), "#{id}: schema version")
  end

  sweep_path = spec.fetch('sweep', 'sweep.yaml')
  sweep = docs.fetch(sweep_path)
  chunk_ref = {'path' => chunk_path, 'sha256' => chunk_pin.fetch('sha256')}
  check((sweep.fetch('chunk_manifest') == chunk_ref) == (id != 'sweep-pin'), "#{id}: sweep pin")
  check((sweep_path == 'diagnostics.tsv') == (id == 'output-collision'), "#{id}: diagnostics collision")
  item_path = spec.fetch('items', 'items.yaml')
  check(File.file?(File.join(dir, item_path)) == (id != 'input-missing'), "#{id}: command-line input presence")
  if docs.key?(item_path)
    item_doc = docs.fetch(item_path)
    check(item_doc.fetch('bundle') == bundle_pin.merge('md5' => md5, 'lines' => lines.size), "#{id}: items bundle pin")
    check(item_doc.fetch('chunk_manifest') == chunk_ref.merge('chunk_count' => chunks.size), "#{id}: items chunk pin")
    check(item_doc.fetch('schema_version') == registry.fetch('schema_version') && item_doc.fetch('pinned_authority_commit') == registry.fetch('pinned_authority_commit'), "#{id}: items version")
    check_citations(id, item_doc.fetch('items'), sweep, spans, lines, codes)
  end
  if spec.fetch('mode') == 'manifest'
    actual_project_pins = {project => {'bundle' => bundle_pin, 'chunk_manifest' => chunk_pin}}
    check_split(dir, docs.fetch(spec.fetch('split_manifest')), docs, registry, schema_pin, actual_project_pins, id)
  end
  spec
end

def inventory
  paths = []
  Find.find('out', 'scripts') do |name|
    next if name == 'out' # This empty directory was supplied with the workspace.
    paths << (File.directory?(name) ? name + '/' : name)
  end
  paths << INVENTORY unless paths.include?(INVENTORY)
  content = paths.sort.join("\n") + "\n"
  if File.exist?(INVENTORY)
    check(File.binread(INVENTORY) == content.b, 'Existing inventory differs from the tree')
  else
    File.open(INVENTORY, 'wx') { |f| f.write(content) }
  end
  check(File.binread(INVENTORY) == content.b, 'Inventory was not persisted')
  dirs = paths.count { |p| p.end_with?('/') }
  puts "Inventory: #{paths.size - dirs} files, #{dirs} directories"
end

abort 'Use one case id, no arguments, or --inventory' if ARGV.size > 1
all = ARGV.empty? || ARGV == ['--inventory']
ids = all ? Dir.children("#{BASE}/cases").sort : ARGV
specs = ids.map { |id| check_case(id) }
if all
  interface = File.read('reference/VERIFIER_INTERFACE.md')
  named = interface.scan(/\bE_[A-Z][A-Z_]*[A-Z]\b/).to_set
  covered = specs.flat_map { |s| s.fetch('expected_codes').keys }.to_set
  check(covered == named, "Code coverage differs: missing #{(named - covered).to_a}, extra #{(covered - named).to_a}")
  readme = File.read("#{BASE}/README.md")
  check(readme.scan(/\(cases\/([a-z0-9-]+)\/case\.yaml\)/).flatten.sort == ids, 'README case census')
  histogram = specs.group_by { |s| s.fetch('expected_exit') }.transform_values(&:size)
  puts "#{ids.size} cases; #{covered.size} named codes; exits #{histogram.sort.to_h}; ambiguous #{specs.count { |s| s['ambiguous'] }}"
  inventory if ARGV == ['--inventory']
else
  puts "#{ids.first}: checked materialized documents, pins, chunk slices, quote spans, links and manifest rows"
end
