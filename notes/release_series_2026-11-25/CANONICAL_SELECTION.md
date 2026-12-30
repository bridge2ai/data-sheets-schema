# Canonical selection, release runtime, 2026-11-26

Dates here are UTC. From 2026-11-26 the canonical datasheet of the release runtime (`Claude Code (release)`,
method `claudecode_release`) for each project is one replicate of the series
`2026-11-25c_claude-fable-5-2-claudecode-generic-v9` (generic_v9 prompt, claude-fable-5-2, headless
Claude Code; reasoning effort recorded as high, asserted by the launcher and not observed). No release-runtime canonical existed before.

| Project | Canonical record | Populated slots (rep1 / rep2 / rep3) | Margin | Receipts |
|---|---|---|---|---|
| AI_READI | `2026-11-25c_…_rep1` | 69 / 69 / 65 | 0, the label broke the tie with rep2; marked until 2026-12-25 (below) | 414 of 453 |
| CHORUS | `2026-11-25c_…_rep2` | 30 / 33 / 27 | 3; marked until 2026-12-26 (below) | 99 of 99 |
| CM4AI | `2026-11-25c_…_rep2` | 39 / 43 / 32 | 4; marked until 2026-12-29 (below) | 342 of 342 |
| VOICE | `2026-11-25c_…_rep2` | 65 / 70 / 70 | 0, the label broke the tie with rep3; marked until 2026-12-25 (below) | 914 of 914 |
| VOICE_PEDIATRIC | `2026-11-25c_…_rep2`, until 2026-12-17 (below) | 43 / 44 / 44 | 0, the label broke the tie with rep3 | 378 of 378 |

**VOICE_PEDIATRIC, 2026-12-17:** the release-runtime mark moved to rep1 of
`2026-12-16q_claude-fable-5-2-claudecode-generic-v9`, a series generated from the 2026-12
release bundle (`data/release_2026-12/VOICE_PEDIATRIC_preprocessed.txt`). The 2026-11-25c rep2
record keeps its mark under `canonical_history` and names the new record in
`canonical_superseded_by`. See `notes/release_series_2026-12-16q/CANONICAL_SELECTION.md`. The
other four marks in this table were unchanged by it.

**AI_READI and VOICE, 2026-12-25:** the release-runtime marks moved to rep2 (AI_READI) and rep3
(VOICE) of `2026-12-22b_claude-fable-5-2-claudecode-generic-v9`, a series generated from the
2026-12 release bundles. Both 2026-11-25c records keep their marks under `canonical_history` and
name the new records in `canonical_superseded_by`. See
`notes/release_series_2026-12-22b/CANONICAL_SELECTION.md`. The CHORUS and CM4AI marks were
unchanged by it.

**CHORUS, 2026-12-26:** the release-runtime mark moved to rep2 of
`2026-12-24a_claude-fable-5-2-claudecode-generic-v9`, a series generated from the 2026-12 CHORUS
release bundle. The 2026-11-25c rep2 record keeps its mark under `canonical_history` and names the
new record in `canonical_superseded_by`. See `notes/release_series_2026-12-24a/CANONICAL_SELECTION.md`.
The CM4AI mark was unchanged by it.

**CM4AI, 2026-12-29:** the release-runtime mark moved to rep2 of
`2026-12-29a_claude-fable-5-2-claudecode-generic-v9`, a series generated from the 2026-12 CM4AI
bundle. The 2026-11-25c rep2 record keeps its mark under `canonical_history` and names the new
record in `canonical_superseded_by`. See `notes/release_series_2026-12-29a/CANONICAL_SELECTION.md`.
No record of this series is marked now.

## How it was chosen

Recorded with
`d4d runs select --method claudecode_release --project P --config 2026-11-25c_claude-fable-5-2-claudecode-generic-v9 --execute`.
Each pick is the command's own rule: full and core both validate, then most populated slots,
then lowest label. The command calls every margin here thin or a tie. A mark is scoped to its
runtime: the agentic canonicals (series 2026-11-22b) and the API canonicals are untouched and
are named as kept in the command's output.

The owner approved these five on 2026-11-26 after seeing the semantic rubric scores of all
fifteen replicates. The scores are reported only and did not decide a pick; no selection
policy for rubric scores existed then (`score_gap_v1` came later, see below).

## Rubric scores

`rubric_scores_root_scope_v6.tsv` (written by
`scripts/adhoc/tabulate_root_scope_scores_20261126.py`) has one row per evaluation file with
its sha256. Rubric10 is out of 50, rubric20 out of 88. The canonical record is in bold.

| Project | rep1 | rep2 | rep3 |
|---|---|---|---|
| AI_READI | **45, 70** | 45, 68 | 42, 68 |
| CHORUS | 28, 51 | **26, 55** | 21, 50 |
| CM4AI | 32, 64 | **32, 61** | 27, 64 |
| VOICE | 42, 66 | **45, 72** | 46, 70 |
| VOICE_PEDIATRIC | 35, 61 | **38, 65** | 39, 59 |

- Instrument: `2026-11-25_codex-gpt-6-astra-ultra-fast_root-scope-v6` (scorer gpt-6-astra
  through the Codex CLI at effort ultra). It scores the whole record as one unit, whether or
  not the record lists component resources (#6358).
- The 30 evaluation files were not in the change that recorded the marks (PR #6373). They are
  on main since PR #6372 (merged 2026-11-27, after the instrument's own PR #6366): each
  `sha256` of the table is scoring 1 of its cell in
  `data/evaluation_repeats/2026-11-25_codex-gpt-6-astra-ultra-fast_root-scope-v6/scorings.tsv`,
  and the file that row names has that hash.
- The table shows one scoring per record, the only one that existed when the marks were
  recorded. Each record has since been scored three times per rubric (PR #6372), and
  `notes/root_scope_v6_scoring_variation_2026-11-26.md` measures the run-to-run variation: a
  pooled standard deviation of 1.26 percentage points for one scoring of the combined score
  (the mean of the two rubric percentages), which gives the `score_gap_v1` rule
  (`notes/score_selection_policy_2026-11-26.md`) a threshold of 2.05 percentage points for a
  gap between two means of three scorings. The table holds single scorings in rubric points;
  a difference of a few points in it is not evidence that one replicate is better.
- No canonical record is the lowest of its project on both rubrics. CM4AI rep2 is the lowest
  on rubric20 (61 against 64 and 64) and ties for the highest on rubric10.
- These scores are not comparable with the 2026-11-22b series' scores: another instrument,
  and for CM4AI another unit of scoring (that series' CM4AI records were scored as
  collections, minimum per component).

## What a reader should know

- When the marks were recorded no one had reviewed these records for content. All 15 were
  reviewed afterwards (see "Content reviews" below); no record was changed in response.
  One finding has a recorded disposition: VOICE rep2's rule 01, retained on 2026-12-01 (see
  "Questions of 2026-12-01" below).
- AI_READI rep1 has 39 receiptable values without a receipt (README, item 1). When the marks
  were recorded, only the four free-text statements among them had been looked up in the
  bundle, by the session that prepared that change. The content review then sampled 25 of the
  39 and judged 24 supported by the bundle and one exempt by nature. On 2026-12-01 the lead
  read the other 14 against the bundle the record hashed and found each supported by the
  lines it cites: five appear there as written, and nine are labels the record gives to what
  those lines state.
  `ai_readi_rep1_values_without_receipt.tsv` lists all 39 with the bundle lines; the lead's
  reading is not an independent review. Rep2, which ties rep1 on populated slots, has a
  receipt on every receiptable value.
- Three of the five picks were decided by the label alone. On the command's criterion the
  choice between the tied replicates is arbitrary. On the repeated rubric scores (three
  scorings per record, `notes/root_scope_v6_scoring_variation_2026-11-26.md`), each of the
  three is also the replicate with the highest mean in its project, so `score_gap_v1` keeps
  it, and each is at least equal to the replicate it tied with on each rubric's mean: AI_READI
  rep1 84.8 against rep2 83.0, VOICE rep2 86.5 against rep3 85.8, VOICE_PEDIATRIC rep2 75.6
  against rep3 73.7. These gaps are also below the rule's threshold of 2.05 points, so the rule
  would have kept the other replicate had the label chosen it: the scores agree with the
  label's choice without showing that the pick is the better record. CHORUS rep2 is also its
  project's highest mean. CM4AI rep2 is not: rep1's mean is 67.3 against 66.0, and rep1 is at
  least equal on each rubric's mean, but the gap of 1.3 is below the threshold, so the rule
  keeps rep2. No registered rule moves any of the five picks.
- CM4AI rep1 and rep3 list component `resources`; rep2, the canonical until 2026-12-29, does not.

The statements above on canonical records describe the marks of 2026-11-26. All five have moved since (see the entries under the table).

## Content reviews (after the marks)

Each of the 15 records has one `d4d-review-record` review: `<PROJECT>_review.yaml` beside the
core record, its pack and instruction, and a `review` block in the provenance record.
`content_reviews.tsv` lists the verdict counts and the pack, review and reviewer-definition
hashes for each. Adverse verdicts, rep1 / rep2 / rep3:

| Project | rep1 | rep2 | rep3 |
|---|---|---|---|
| AI_READI | 3 | 1 | 2 |
| CHORUS | 4 | 4 | 4 |
| CM4AI | 0 | 1 | 1 |
| VOICE | 2 | 4 | 6 |
| VOICE_PEDIATRIC | 0 | 4 | 4 |

- Every item of every pack was answered and no verdict is `cannot_tell`. No sampled slot got the
  verdict `unsupported`, `misread` or `not_in_bundle`. That is a statement about those labels
  only: several rule verdicts do charge a specific value. Rule 01 was ruled violated for VOICE
  rep2 (`versions_available` lists 1.1, whose files the source says are gone; retained on
  2026-12-01, see "Questions of 2026-12-01") and VOICE rep3
  (`language: English`, stated in the source for an earlier version only); rule 21 for VOICE
  rep3 (a maintainer taken from the hosting site's footer) and VOICE_PEDIATRIC rep3 (SenseLab,
  below); rule 27 for AI_READI rep3 (a caveat that attributes a funding acknowledgement to both
  publications); and one chunk the VOICE rep3 run set aside as irrelevant was ruled
  `missed_content`.
- A review samples its record (25 receipted values, and 25 of the 39 values without a receipt
  in AI_READI rep1, the only record that has any; the rules; the chunks set aside). It does
  not show that each value is right. The defect of README item 8 (VOICE rep3, "OpenAI Whisper
  Large unknown") was not among the sampled items and no review mentions it.
- The table counts adverse verdicts, not defects: one defect can be charged under two rules
  (CHORUS rep2 under rules 05 and 22; VOICE rep3's six verdicts are four defects by its
  reviewer's own count).
- **The counts are not comparable between replicates.** Each review samples its own record, and
  the same value was judged differently by different reviews. Checked against the sibling
  records: all three VOICE records list version 1.1 under `versions_available` (the source says
  its files are no longer available; rep3 says so in the entry) and only rep2 was charged; VOICE
  rep2 and rep3 both state `language: English` and only rep3 was charged; the
  `relationship_type: references` of the related dataset is the same in all three
  VOICE_PEDIATRIC records and was ruled a violation in rep2 and followed in rep1 and rep3, and
  the VOICE reviews split the same way on the same rule (rep2 violated, rep1 and rep3 followed).
  That split comes from two generation rules that pull against each other (#6417).
  The counts are no more comparable between projects. The reviews split on rule 29: VOICE
  rep1 is charged for `confidential_elements[0]`, an entry that says only that the dataset
  has no confidential data (`confidential_elements_present: false`), while all three AI_READI
  records carry a `confidential_elements_present: false` entry (rep1's also names the data
  held under controlled access) and all three AI_READI reviews judge that encoding the
  slot's designed form and read rule 29 followed.
  The counts are reported only, as the review policy says (#835); they were not used to
  choose or to revisit a mark. `notes/score_selection_policy_2026-11-26.md` (section
  "Content-review findings"), merged after these reviews were written, says how a charged
  finding may count against a replicate where its siblings differ, by the owner's ruling. The
  owner has ruled on one finding listed here, VOICE rep2's rule 01: it does not count against
  rep2 ("Questions of 2026-12-01" below).
- One finding was checked as a difference between records: VOICE_PEDIATRIC rep3 names the
  SenseLab software on the strength of passages about the adult dataset; rep1 and rep2 do not
  name it.
- The reviews were given the reviewer definition as a file to follow
  (`.claude/agents/d4d-review-record.md` at main `483bed03b`) and ran as a general subagent on
  claude-opus-5-5, not as the typed agent whose front matter names another model. That is the
  launching session's statement; each review said so itself when it was written, in its
  `reviewer`, `reviewer_identity`, `model` or `notes` field. Eleven reviews wrote the model
  id followed by a description in their `model` field, and the 15 files held eleven distinct
  values there (ten descriptive strings and the bare id); the field was reduced to the bare
  id by a script after the reviews were written
  (`tests/test_reviewer_basis.py`, #1058). `review_model_field_as_written.tsv` keeps what each
  review wrote. For AI_READI rep3 the `model` field was the only place the review said how it
  ran, so its file no longer says so and the table is where that statement is kept. The
  `model_basis: self-reported by the reviewing agent` of the provenance blocks describes the
  id, not the edit. The arm's reviewer is declared in `tests/data/reviewer_basis.json`.
- The packs committed are not byte for byte the packs the reviewers read: two absolute paths
  were removed by regenerating each pack with the fixed generator (#6379, PR #6380), after
  checking that nothing else differs; `review_pack_repin.tsv` gives both hashes and the
  generator behind each. Since PR #6380 (merged 2026-11-27, `d808ff563`) main's generator
  reproduces the committed packs byte for byte. The `definition_sha256` column of
  `content_reviews.tsv` is the hash of the definition file when the table was made. That it
  is the file every review was given is the launching session's statement; nothing in a
  review file attests it.

## Presence evaluation

`data/evaluation/label_aware_release_2026-11-25c/` holds the presence-based scores (field
existence, deterministic, no model) of the full and core records, made with
`scripts/adhoc/run_presence_evaluation_release_series_20261126.sh`. 28 of 30 records are
scored. The full records of CM4AI rep1 and rep3 list component `resources`; the presence
evaluator validates them as a collection, the validation fails, and it skips them (#6377);
the output's own files do not list the two skips, so the README beside them does. The run
directory's name carries a local-time stamp (2026-11-25 19:12 Pacific, 2026-11-26 03:12 UTC).
These scores are not comparable with the semantic rubric scores above.

## HTML

- Canonical pages: `data/d4d_html/concatenated/claudecode_release/<label>/<PROJECT>_d4d.html`
  and the flat `data/d4d_html/concatenated/claudecode_release/<PROJECT>_d4d.html`
  (`d4d render generate-all --method claudecode_release --label L --project P --publish --execute`).
- Since issue 6499 each flat `<PROJECT>_d4d.html` also carries a marked note after its header
  that links to this record on main (none of them since 2026-12-29: see the bullets of
  2026-12-20, 2026-12-28 and 2026-12-29) (`scripts/adhoc/link_selection_record_from_release_pages_6499_20261201.py`), so the
  per-label copy is the page as rendered. Any `--publish` of this method that includes a project
  rewrites that project's flat page and removes its note. Rerunning the script restores the
  note as long as the rendered page still has the header the script looks for; if a renderer
  change alters that header, the script exits 2 and writes nothing. No test checks that the
  notes are present (issue 6500); the script's `--check` does, when it is run.
- On 2026-12-02 UTC the five canonical pages were rendered again, from the same five
  records, with the renderer fix of issue 6502 (their own line "Generated on" reads
  2026-12-01, the local date of the render). Their Funders and Creators tables now show what the
  records hold, and the lists that the earlier renderer took for lists of people are shown
  in full. The command above published them to the flat path, and the link script put the
  notes back. No record changed.
- Previews of all 15 runs: `html/` (see its README). They were not rendered again: they are
  the pages as rendered at the commit their README names, with the earlier tables.
- The documentation build (`make gendoc`) now copies the flat release pages after the flat
  agentic pages, so the site's `html_output/<PROJECT>_d4d.html` is this series' page
  (none since 2026-12-29: see the bullets of 2026-12-20, 2026-12-28 and 2026-12-29) and no
  longer the 2026-11-22b agentic page (the owner's decision of 2026-11-26). The agentic pages
  stay in `data/d4d_html/concatenated/claudecode_agent/`. The site's home page links the
  `curated` pages and is unchanged.
- The site is deployed by `.github/workflows/deploy-docs.yaml` on every push to main. The
  merge of the change that recorded the marks (PR #6373) put these five pages into the site
  build; its own Pages deployment failed, and the live site has shown them since the
  deployment of 2026-11-27 19:00 UTC (main at `da0eecdc4`).
- When the marks were recorded, beside each `<PROJECT>_d4d.html` the site's `html_output/`
  still held older pages of the same project from earlier runs (`_d4d_human_readable`,
  `_d4d_interleaved`, `_evaluation_rubric10`, `_evaluation_rubric20`). They were not of this
  series, and the change that recorded the marks left them as they were.
- Since PR 6483 (merged 2026-12-01) the site's `<PROJECT>_evaluation.html`,
  `_evaluation_rubric10.html` and `_evaluation_rubric20.html` show the root-scope v6 rubric
  evaluations of these five canonical records
  (none since 2026-12-29: see the bullets of 2026-12-20, 2026-12-28 and 2026-12-29)
  (`scripts/adhoc/render_release_evaluation_pages_20261130.py`, which reads the label on each
  `<PROJECT>_d4d.html`). PR 6486 marked the older `_d4d_interleaved` pages and the v5
  evaluation pages as historical. The four older `_d4d_human_readable` pages are still served
  without such a mark (issue 6492).
- On 2026-12-20 UTC the VOICE_PEDIATRIC page and its three evaluation pages were rendered again
  from the record now canonical for that project, rep1 of
  `2026-12-16q_claude-fable-5-2-claudecode-generic-v9` (see the VOICE_PEDIATRIC paragraph under
  the table above), so they now show 2026-12-16q rep1. The page's selection-record note now links
  to `notes/release_series_2026-12-16q/CANONICAL_SELECTION.md`, which records that selection and
  the commands and checks of the render. The 2026-11-25c rep2 per-label copy is kept as it was
  rendered; the other four pages and their notes are unchanged.
- On 2026-12-21 UTC the CM4AI and VOICE pages were rendered again from the same label,
  `2026-11-25c_claude-fable-5-2-claudecode-generic-v9_rep2`, with the current renderer (issue
  7166), which had changed after the render of 2026-12-02 (issues 6520 and 6543). On each of the
  two flat pages and their two per-label copies, two items change: one by its HTML character
  references alone, and the line "Generated on" (now 2026-12-21); no link changes, and these pages
  hold no distribution table (`scripts/adhoc/classify_rerender_changes_7166_20261221.py`). The link
  script put the two notes back, byte for byte as they were. No record changed, and the evaluation
  pages were not rendered again. Checks on all five pages: 0 of 2,708 record values absent, 0
  table problems, and each per-label copy equal to a render made now apart from its line
  "Generated on" (5 of 5); the notes' verifier passes on 5 of 5 pages and 21 of 21 negative
  cases fail as expected; the evaluation pages pass (15 of 15, 6,378 checks); no tracked file
  names a digest of the pages as they were.
- On 2026-12-28 UTC the AI_READI, VOICE and CHORUS pages and their nine evaluation pages were
  rendered again from the records now canonical for those projects, with the corrections of
  2026-12-27: rep2 and rep3 of `2026-12-22b_claude-fable-5-2-claudecode-generic-v9` and rep2 of
  `2026-12-24a_claude-fable-5-2-claudecode-generic-v9`. Their selection-record notes link to those
  series' own records, which give the commands. Of the five pages only CM4AI still showed this series.
  The per-label copies of 2026-11-25c are kept as they were, no record changed, and the CM4AI and
  VOICE_PEDIATRIC pages are byte for byte as before. The three new pages' own line
  "Generated on" reads 2026-12-27, the local date. The evaluation pages show scores made before the corrections, and a note
  at the top of each of the nine says so
  (`scripts/adhoc/note_corrections_on_release_evaluation_pages_20261228.py`). Checks on all five
  datasheet pages: 3,118 of 3,120 record values are on the pages, and the other two, integers of
  AI_READI, are there with thousands separators (compared in lower case with whitespace collapsed;
  booleans, nulls and the two `conforms_to` keys are not counted); 0 table problems; each per-label
  copy equals a render made now apart from its line "Generated on" (5 of 5); the notes' verifier
  passes on 5 of 5 pages and 75 of 75 negative cases fail as expected; the evaluation pages pass (15
  of 15, 6,275 checks); no tracked file names a digest of the pages as they were. The verifier and its
  negative cases now read each of the four selection records by its own form and look for the
  canonical mark in each record's provenance (issue 7243), and the evaluation-page verifier no longer
  fails on an issue type that holds an underscore (issue 7242).
- On 2026-12-29 UTC the VOICE and VOICE_PEDIATRIC pages, their two per-label copies and their six
  evaluation pages were rendered again from the same labels, after the corrections of that date (issues
  7236 and 7249; the two series' own records list them). The VOICE_PEDIATRIC selection-record note now
  mentions the corrections, and its three evaluation pages now say that their scores predate them. The
  other three projects' pages are byte for byte as before. The two pages' own line "Generated on" reads
  2026-12-28, the local date. Checks as in the entry above, on all five pages: 3,118 of 3,120 record
  values, the same two integers with separators; 0 table problems; copies equal to a render made now
  5 of 5; notes 5 of 5 and negative cases 75 of 75; evaluation pages 15 of 15, 6,275 checks; broken
  chains of logged corrections refused 42 of 42; no tracked file names a digest of the pages as they
  were.
- Later on 2026-12-29 UTC the CM4AI page and its three evaluation pages were rendered again from the
  record now canonical for that project, rep2 of `2026-12-29a_claude-fable-5-2-claudecode-generic-v9`,
  with its corrections of that date (issue 7253). Its selection-record note links to that series' own
  record, which gives the commands. **No page shows this series any more.** The per-label copies of
  2026-11-25c are kept as they were, and the other four projects' pages are byte for byte as before.
  Checks on all five pages: 3,419 of 3,421 record values, the same two integers with separators; 0
  table problems; copies equal to a render made now 5 of 5; notes 5 of 5 and negative cases 80 of 80;
  evaluation pages 15 of 15, 6,199 checks; broken chains of logged corrections refused 50 of 50; no
  tracked file names a digest of the pages as they were. The notes' verifier no longer reads this
  record, and its negative cases of this record's table are gone.
- Later still on 2026-12-29 UTC the five flat pages and their per-label copies were rendered again from
  the same records with a changed renderer (issue 6506, item 1). 30 table cells that hold entries of
  their own (files, folders or software: AI_READI 10, CHORUS 1, CM4AI 4, VOICE 8, VOICE_PEDIATRIC 7) had
  been printed as Python text; they are now lists with a labelled line for each field. Tables wider than
  the page, which were cut off at the right edge of their section, now scroll, and long words wrap where
  a table cannot scroll. In a window of 1,300 pixels text was cut off in four tables, on the AI_READI,
  CM4AI (two) and VOICE pages; at 375, 400, 500, 768 and 1,000 pixels it was on every page. At these six
  widths no text in the cells of a table is cut off now. At 375 and 400 pixels, where the cells of a row stand
  below each other, 89 tables do not show their column names, before and after this change (issue 6506, item 5).
  With the rules for printing, at the width of A4 and of Letter, eight and seven tables were cut off and three
  are now (AI_READI one, CM4AI two). There 324 plain words break at the end of a line on A4, none before, in
  seven tables; 267 of them are in one CM4AI table of 13 columns. At 375 and 400 pixels 65 and 49 plain words
  break, none before, in one table of each page (`scripts/adhoc/measure_page_tables_6506_20261229.py`,
  headless Chrome). Apart from those cells, the new style block and the line "Generated on", each page is byte for byte as before
  (`scripts/adhoc/compare_nested_table_cells_6506_20261229.py --pages`). No record, score,
  evaluation page or selection-record note changed. Checks as in the entry above, on all five pages:
  3,419 of 3,421 record values, the same two integers with separators; 0 table problems; copies equal to
  a render made now 5 of 5; notes 5 of 5 and negative cases 80 of 80; evaluation pages 15 of 15, 6,199
  checks; no tracked file names a digest of the pages as they were.
- On 2026-12-30 UTC the 15 evaluation pages were rendered again. They now show scoring 1 of the corrected texts, by another
  evaluator (gpt-6.3-astra at xhigh, instrument `2026-12-30_codex-gpt-6.3-astra-xhigh_root-scope-v6`), so these
  scores cannot be compared with the ones the pages showed before (`notes/corrected_december_scores_2026-12-30/README.md`).
  The notes that said the scores predate the corrections are gone. The five datasheet pages are byte for byte as before, no
  record changed and no selection changed. Checks: evaluation pages 15 of 15, 6,758 checks; no page needs a correction note;
  selection-record notes 5 of 5.

## Questions of 2026-12-01

On 2026-12-01 the owner asked whether the VOICE record should be corrected and whether the
AI_READI pick should be revisited, and asked the lead to address both. This section is the
lead's answer. It changes no datasheet (full or core record) and no mark. PR 6491, which
added this section, also added one disposition entry to the VOICE rep2 provenance record.
One question in the section was put to the owner, who ruled on it the same day.

**VOICE rep2 keeps 1.1 in `versions_available`; the finding stands.** The content review
charged this under rule 01: the version 1.1 page in the bundle says "The files for this
version of the project (1.1) are no longer available" (bundle line 3829), and the slot asks
for available versions. The reviewer saw the record's own `version_details` sentence about
1.1 and charged the list anyway, and the lead does not dispute the finding. The value is kept
as generated and recorded as `retain` under `dispositions` in the record's provenance,
because no recorded route can correct it today: `d4d review disposition --disposition amend`
cannot remove an item from a block list, and cannot change this item, whose text 1.1 occurs
four times in the full record and whose quoted form fails the command's value check (issue
6490). A hand edit is what that command exists to prevent. A correction would also leave the
six rubric scorings and the content review describing earlier bytes, and the command would
not list them: its `evaluations_predating` looks only directly under
`data/evaluation_llm/*/label_aware/`, while these scorings are in a subdirectory there and
under `data/evaluation_repeats/` (issue 6494). For the two amendments already in the corpus
(labels 2026-09-01, generic v7) it did list their rubric evaluations.

No note about this finding was added to the page. The page shows the list and then
`version_details`, whose fourth sentence says that the files of 1.1 are no longer available.
If a note is wanted, PR 6486's marking and verifying scripts are the precedent.

**The owner's ruling of 2026-12-01: the finding does not count against rep2.** VOICE's pick
was rep2 over rep3 by label (70 populated slots each). rep1 lists 1.1 the same way as rep2;
rep3 lists it with "the files for this version are no longer available". Because rep3, the
replicate rep2 tied with, differs, the finding could count against rep2 under the
content-review rule of `notes/score_selection_policy_2026-11-26.md`, but only by the owner's
ruling. The lead recommended that it not move the pick, and the owner ruled that it does not
(issue 6495); VOICE stays rep2.

The ruling was given in the lead's session on 2026-12-01, in the second of two messages from
the owner (times in UTC). Each quotes a question the lead had asked; the first leaves it
unanswered.

- 18:42:46Z. The owner's message was about another matter. It quoted the first two items of
  a list that the lead had written at 18:30:48Z. Item 1 held this question, and the message
  did not answer it:

  > […] Is your ruling no, meaning the finding doesn't count and VOICE stays replicate 2? If
  > you say no, I'll record it […]

- 19:56:50Z. The owner's message was this paragraph, which the lead had written at
  18:44:57Z, with the answer under it:

  > VOICE (#6495): with the email out, a "no" keeps every VOICE link consistent. Switching to
  > replicate 3 would change the VOICE pages in place, but the pinned VOICE YAML and JSON
  > links would still show replicate 2. Is your ruling no?

  The owner's answer, in full: "no".

This record reads the answer by the first question's definition: "no" means that the finding
does not count and that VOICE stays rep2. The second question's wording agrees with the
second half (it sets a "no" against switching to replicate 3) and does not mention the
finding. Taken alone, one word in answer to "Is your ruling no?" could be read either way,
which is why the questions are quoted here (review of PR 6501, issue 6503).

The lead's reasons for the recommendation (the values compared are printed by
`scripts/adhoc/compare_voice_release_replicates_charged_slots_20261201.py`):

- rep3 carries differing defects of its own: its maintainer is taken from the hosting site's
  footer (rule 21, a finding its reviewer called borderline; rep2 names no maintainer), and
  it names the tool "OpenAI Whisper Large unknown" (README, item 8, a defect seen when the
  records were merged, not a review finding; rep2 writes "OpenAI Whisper Large").
- The other findings the two reviews charged are shared in substance. Both records state
  `language: English` and the same relationship to the pediatric dataset, and both leave out
  the roster affiliations of the feasibility article (rep3's missed chunk, and its rules 02
  and 13). rep2's two merged entries (rules 05 and 22) are in rep3 too: its
  `collection_mechanisms[0]` names both platforms in one entry, and its only subpopulation
  holds the same five dimensions in one unnamed entry; rep3's review judged both rules
  followed without citing either entry.
- The scores do not favour rep3: rep2's mean is 86.5 against rep3's 85.8, a gap below the
  threshold, so they do not show rep2 to be better either.

Merging PR 6491 recorded the `retain` of the value only; the ruling is recorded here and in
issue 6495. It moves no mark: `d4d runs select` takes owner rulings only with
`--score-policy score_gap_v1` and records them "without automatic ranking effects", and that
rule, like the label rule, picks rep2. VOICE's selection block is unchanged: recording the
ruling there would mean re-recording the mark under `score_gap_v1`, which the owner has not
asked for. No registered command would mark rep3 (issue 6497); after this ruling none is
needed for VOICE.

Two texts written before the ruling do not match how it is recorded, and both are left as
they are. The note of the `retain` entry in the VOICE rep2 provenance record still calls the
question open: it ends "is for the owner to rule (issue 6495); this disposition is not that
ruling". `d4d review disposition` recorded it at 10:19Z on 2026-12-01, before the ruling, and
the entry is kept as the command wrote it. And `notes/score_selection_policy_2026-11-26.md`
says that the selection block records an owner's ruling; this one is recorded outside the
selection block, here and in issue 6495, for the reason given in the paragraph before this
one.

**AI_READI keeps rep1.**

- The 39 values without a receipt are a gap in traceability, not values found wrong. The
  content review sampled 25 (24 supported, one exempt by nature). The lead read the other 14
  and found each supported by the lines it cites: five appear there as written, and nine are
  labels the record gives to what those lines state
  (`ai_readi_rep1_values_without_receipt.tsv`). The lead's reading is not an independent
  review.
- On the repeated scorings rep1 has the higher mean (84.8 against 83.0) and is at least
  equal to rep2 on each rubric's mean. The gap is below the 2.05 threshold, so this does not
  show rep1 to be better; it shows that the scores do not favour rep2.
- Rep2 carries more values (508 receiptable against 453), each with a receipt. No registered
  rule ranks on receipt coverage, and the registered policy changes a mark only on the
  owner's word.
- A new pick would change the site's AI_READI page, its evaluation pages and every link to
  the record.

The other two picks the label decided, VOICE rep2 and VOICE_PEDIATRIC rep2, each have a
receipt on every receiptable value, as do the replicates they tied with; their scores are
under "What a reader should know".
