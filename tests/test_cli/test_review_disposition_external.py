"""`d4d review disposition` for a finding that no review item carries, and the
saved evaluations and reviews an amendment predates (#7205, #6494).

The project, labels and texts are invented; the layout is the repository's own,
built under a temporary working directory."""
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import yaml
from click.testing import CliRunner

LABEL = "2031-01-02b_model-x-generic_rep2"
RECORD = """# D4D Datasheet for DEMO
id: https://example.org/ds
name: demo
source_caveats: The agreement asks users to cite the data and
  to report problems.
keywords:
- first term
- second term
"""


def evaluation(path: Path, **fields):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(fields), encoding="utf-8")
    return str(path)


class Fixture(unittest.TestCase):
    def setUp(self):
        from data_sheets_schema.cli import review as review_cli
        self.cli = review_cli.review
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.addCleanup(os.chdir, os.getcwd())
        os.chdir(tmp.name)
        manifest = Path("manifest.yaml").resolve()
        manifest.write_text(yaml.safe_dump({"projects": {"DEMO": [], "DEMO_TWO": []}}), encoding="utf-8")
        self.full = Path("data/d4d_concatenated/arm") / LABEL / "DEMO_d4d.yaml"
        core = Path("data/d4d_concatenated/arm_core") / LABEL
        self.core = core / "DEMO_d4d_core.yaml"
        self.prov = core / "DEMO_provenance.yaml"
        self.review = core / "DEMO_review.yaml"
        for path in (self.full, self.core):
            path.parent.mkdir(parents=True)
            path.write_text(RECORD, encoding="utf-8")
        self.prov.write_text("# header\n" + yaml.safe_dump(
            {"run": {"label": LABEL, "project": "DEMO", "method": "arm"}}), encoding="utf-8")
        for target, new in (("data_sheets_schema.registry.selected_manifest", lambda ctx: str(manifest)),
                            ("data_sheets_schema.api_runner.validate_outputs", lambda spec: []),
                            ("data_sheets_schema.api_runner.validation_block",
                             lambda spec, problems, recorded_by, prior=None: {"valid": True}),
                            ("data_sheets_schema.backfill_checks.compute", lambda p: {})):
            patch = mock.patch(target, new)
            patch.start()
            self.addCleanup(patch.stop)

    def run_cli(self, *args):
        return CliRunner().invoke(self.cli, ["disposition", "--method", "arm", "--label", LABEL,
                                             "--project", "DEMO", "--note", "why", *args])

    def entries(self):
        return yaml.safe_load(self.prov.read_text(encoding="utf-8")).get("dispositions") or []

    AMEND = ("--issue", "12", "--found-by", "source check", "--disposition", "amend", "--path", "source_caveats",
             "--replace", "cite the data and to report problems", "--with", "cite the data, to report problems")


class TestFindingFromOutsideTheReview(Fixture):
    def test_it_is_recorded_under_its_issue_and_never_as_a_review_item(self):
        self.review.write_text(yaml.safe_dump({"items": [{"id": "rule-01", "verdict": "violated"}]}), encoding="utf-8")
        out = self.run_cli("--issue", "12", "--found-by", " source check ", "--disposition", "retain", "--execute")
        self.assertEqual(out.exit_code, 0, out.output)
        entry, = self.entries()
        self.assertEqual(entry["finding"], {"issue": 12, "found_by": "source check"})
        self.assertNotIn("item", entry)
        self.assertNotIn("verdict", entry)
        self.assertEqual((entry["disposition"], entry["note"]), ("retain", "why"))

    def test_a_record_without_a_review_can_be_amended(self):
        out = self.run_cli(*self.AMEND, "--execute")
        self.assertEqual(out.exit_code, 0, out.output)
        for path in (self.full, self.core):
            self.assertIn("cite the data, to report problems", path.read_text(encoding="utf-8"))
        entry, = self.entries()
        self.assertEqual(entry["finding"], {"issue": 12, "found_by": "source check"})
        self.assertEqual(set(entry["files"]), {"full", "core"})
        self.assertEqual(entry["reviews_predating"], [])

    def test_the_recorded_file_sizes_are_those_of_the_amended_files(self):
        from data_sheets_schema.runs import stale_output_sizes
        sizes = {name: {"path": str(path), "bytes": path.stat().st_size}
                 for name, path in (("full", self.full), ("core", self.core))}
        self.prov.write_text("# header\n" + yaml.safe_dump({"outputs": sizes}), encoding="utf-8")
        edit = self.AMEND[:-1] + ("cite the data, and to report problems at once",)
        self.assertEqual(self.run_cli(*edit).exit_code, 0)                   # a dry run writes nothing
        self.assertEqual(yaml.safe_load(self.prov.read_text(encoding="utf-8"))["outputs"], sizes)
        out = self.run_cli(*edit, "--execute")
        self.assertEqual(out.exit_code, 0, out.output)
        record = yaml.safe_load(self.prov.read_text(encoding="utf-8"))
        self.assertNotEqual(record["outputs"], sizes)
        self.assertEqual(stale_output_sizes(record), [])

    def test_a_review_item_still_needs_the_review(self):
        out = self.run_cli("--item", "rule-01", "--disposition", "retain", "--execute")
        self.assertNotEqual(out.exit_code, 0)
        self.assertIn("no review at", out.output)

    def test_the_finding_is_named_exactly_one_way(self):
        self.review.write_text(yaml.safe_dump({"items": [{"id": "rule-01", "verdict": "violated"}]}), encoding="utf-8")
        for args in ((), ("--item", "rule-01", "--issue", "12", "--found-by", "x"), ("--issue", "12"),
                     ("--issue", "12", "--found-by", "  "), ("--item", "rule-01", "--found-by", "x")):
            with self.subTest(args=args):
                out = self.run_cli(*args, "--disposition", "retain", "--execute")
                self.assertNotEqual(out.exit_code, 0, out.output)
                self.assertIn("name the finding with", out.output)
        self.assertEqual(self.entries(), [])


class TestWhatAnAmendmentPredates(Fixture):
    LLM, REPEATS = Path("data/evaluation_llm"), Path("data/evaluation_repeats")

    def amend(self):
        out = self.run_cli(*self.AMEND, "--execute")
        self.assertEqual(out.exit_code, 0, out.output)
        return self.entries()[0], out.output

    def test_every_saved_evaluation_of_the_record_is_named(self):
        full, core = str(self.full), str(self.core)
        name = f"DEMO_{LABEL}_evaluation.json"
        want = sorted([
            evaluation(self.LLM / "r10/label_aware" / name, d4d_file=full),
            evaluation(self.LLM / "r10/label_aware/instrument-a" / name, d4d_file=full),
            evaluation(self.LLM / "r20/other_place/DEMO_short-name_evaluation.json", d4d_file=full),
            evaluation(self.LLM / "r20/label_aware/instrument-a/core" / name, d4d_file=core),
            evaluation(self.REPEATS / "instrument-a/scoring_rep2/r10" / name, d4d_file=full),
            evaluation(self.REPEATS / "instrument-a/scoring_rep3/r20" / name,
                       project="DEMO", method="arm", label=LABEL),
        ])
        entry, output = self.amend()
        self.assertEqual(entry["evaluations_predating"], want)
        self.assertNotIn("evaluations_unreadable", entry)
        self.assertIn("6 saved evaluation(s)", output)

    def test_an_evaluation_of_another_record_is_not(self):
        base = self.LLM / "r10/label_aware"
        run = "data/d4d_concatenated/{}/{}/{}_d4d.yaml"
        series = LABEL.rsplit("_", 1)[0]
        # the file-name pattern of #903 took the first three: the sibling project's
        # name starts with this one's, and date and replicate are the same
        evaluation(base / f"DEMO_TWO_{LABEL}_evaluation.json", project="DEMO_TWO", method="arm", label=LABEL,
                   d4d_file=run.format("arm", LABEL, "DEMO_TWO"))
        evaluation(base / "DEMO_2031-01-02b_model-y_rep2_evaluation.json", project="DEMO", method="arm",
                   label="2031-01-02b_model-y_rep2", d4d_file=run.format("arm", "2031-01-02b_model-y_rep2", "DEMO"))
        evaluation(base / f"DEMO_other-arm_{LABEL}_evaluation.json", project="DEMO", method="other_arm", label=LABEL,
                   d4d_file=run.format("other_arm", LABEL, "DEMO"))
        evaluation(base / f"DEMO_{series}_rep1_evaluation.json", project="DEMO", method="arm",
                   label=f"{series}_rep1", d4d_file=run.format("arm", f"{series}_rep1", "DEMO"))
        evaluation(base / "DEMO_unnamed_evaluation.json", project="DEMO")
        # the file it names decides over the project, method and label it states
        other = Path(run.format("arm", f"{series}_rep1", "DEMO"))
        other.parent.mkdir(parents=True)
        other.write_text(RECORD, encoding="utf-8")
        evaluation(base / "DEMO_mislabelled_evaluation.json", project="DEMO", method="arm", label=LABEL,
                   d4d_file=str(other))
        entry, _ = self.amend()
        self.assertEqual(entry["evaluations_predating"], [])

    def test_an_evaluation_whose_file_has_moved_is_matched_on_what_it_states(self):
        moved = evaluation(self.LLM / "r10" / "moved_evaluation.json", project="DEMO", method="arm", label=LABEL,
                           d4d_file="elsewhere/DEMO_d4d.yaml")
        entry, _ = self.amend()
        self.assertEqual(entry["evaluations_predating"], [moved])

    def test_the_search_follows_the_corpus_not_the_working_directory(self):
        root = Path.cwd()
        manifest = root / "data/preprocessed/source_manifest.yaml"
        manifest.parent.mkdir(parents=True)
        manifest.write_text((root / "manifest.yaml").read_text(encoding="utf-8"), encoding="utf-8")
        scored = evaluation(self.LLM / "r10" / "a_evaluation.json", d4d_file=str(self.full))
        self.prov = root / self.prov
        (root / "aside").mkdir()
        os.chdir(root / "aside")
        with mock.patch.dict(os.environ, {"D4D_MANIFEST": str(manifest)}):
            entry, _ = self.amend()
        self.assertEqual([Path(p).resolve() for p in entry["evaluations_predating"]], [(root / scored).resolve()])

    def test_a_file_that_cannot_be_read_is_reported_not_counted_as_none(self):
        bad = self.REPEATS / "instrument-a" / f"DEMO_{LABEL}_evaluation.json"
        bad.parent.mkdir(parents=True)
        bad.write_text("{", encoding="utf-8")
        listed = evaluation(self.LLM / "r10" / "LIST_evaluation.json")
        Path(listed).write_text("[]", encoding="utf-8")
        unnameable = evaluation(self.LLM / "r10" / "NULL_evaluation.json", d4d_file="a" + chr(0) + "b")
        odd = evaluation(self.LLM / "r10" / "ODD_evaluation.json", project="DEMO", label=LABEL, method=["arm"])
        entry, output = self.amend()
        self.assertEqual(entry["evaluations_predating"], [])
        self.assertEqual(entry["evaluations_unreadable"], sorted([str(bad), listed, unnameable, odd]))
        self.assertIn("could not be read", output)

    def test_the_reviews_of_the_earlier_text_are_named(self):
        self.review.write_text(yaml.safe_dump({"items": [{"id": "rule-01", "verdict": "violated"}]}), encoding="utf-8")
        entry, _ = self.amend()
        self.assertEqual(entry["reviews_predating"], [str(self.review)])


class TestAmendingOneMemberOfAList(Fixture):
    def test_quotation_marks_do_not_change_the_proof(self):
        out = self.run_cli("--issue", "12", "--found-by", "source check", "--disposition", "amend",
                           "--path", "keywords", "--replace", "second term", "--with", "the user's second term",
                           "--execute")
        self.assertEqual(out.exit_code, 0, out.output)
        self.assertEqual(yaml.safe_load(self.full.read_text(encoding="utf-8"))["keywords"],
                         ["first term", "the user's second term"])

    def test_a_core_record_that_writes_the_text_differently_is_amended_too(self):
        text = RECORD.replace("- second term", "- the user's term")
        self.full.write_text(text, encoding="utf-8")
        self.core.write_text(text.replace("the user's term", "'the user''s term'"), encoding="utf-8")
        out = self.run_cli("--issue", "12", "--found-by", "source check", "--disposition", "amend",
                           "--path", "keywords", "--replace", "the user's term", "--with", "a user's term", "--execute")
        self.assertEqual(out.exit_code, 0, out.output)
        for path in (self.full, self.core):
            self.assertEqual(yaml.safe_load(path.read_text(encoding="utf-8"))["keywords"][1], "a user's term")
        self.assertEqual(set(self.entries()[0]["files"]), {"full", "core"})

    def test_an_edit_that_changes_a_type_writes_nothing(self):
        before = [p.read_bytes() for p in (self.full, self.core, self.prov)]
        out = self.run_cli("--issue", "12", "--found-by", "source check", "--disposition", "amend",
                           "--path", "keywords", "--replace", "second term", "--with", "2024-01-01", "--execute")
        self.assertNotEqual(out.exit_code, 0)
        self.assertIn("change the type", out.output)
        self.assertEqual([p.read_bytes() for p in (self.full, self.core, self.prov)], before)

    def test_a_value_that_core_holds_only_at_another_path_is_refused(self):
        full = RECORD + "rules:\n- text: Report the data at once.\n- text: Report the data.\n"
        for case, core, at in (
                ("another index", "rules:\n- text: Report the data.\n", "rules[0].text"),
                ("another slot", "terms:\n- text: Report\n    the data.\n", "terms[0].text"),
                ("the index names another entry that holds the text too",
                 "rules:\n- text: Report the data.\n- text: Report the data at once.\n", "rules[0].text")):
            with self.subTest(case=case):
                self.full.write_text(full, encoding="utf-8")
                self.core.write_text(RECORD + core, encoding="utf-8")
                before = [p.read_bytes() for p in (self.full, self.core, self.prov)]
                out = self.run_cli("--issue", "12", "--found-by", "source check", "--disposition", "amend",
                                   "--path", "rules[1].text", "--replace", "the data", "--with", "it", "--execute")
                self.assertNotEqual(out.exit_code, 0, out.output)
                self.assertIn(f"stands at {at}", out.output)
                self.assertEqual([p.read_bytes() for p in (self.full, self.core, self.prov)], before)

    def test_another_entry_of_core_at_the_same_place_is_not_edited(self):
        first = "rules:\n- text: Cite the data in print.\n"
        for case, full, core, path, message in (
                ("another entry at the index", first + "- text: Report the data at once.\n",
                 first + "- text: Delete the data after use.\n", "rules[1].text", "another value at rules[1].text"),
                ("another entry of a plain list", "terms:\n- Cite the data.\n- Report it.\n",
                 "terms:\n- Delete the data.\n- Report it.\n", "terms", "another value at terms"),
                ("another person with the same value", "terms:\n- name: Ann\n  org: the data\n- name: Bob\n  org: the data\n",
                 "terms:\n- name: Eve\n  org: none\n- name: Ann\n  org: the data\n", "terms[1].org",
                 "terms[1] here may be another entry than in the full record; not the same in both: name"),
                ("another entry further out", "terms:\n- name: Ann\n  parts:\n  - org: the data\n",
                 "terms:\n- name: Bob\n  parts:\n  - org: the data\n", "terms[0].parts[0].org",
                 "terms[0] here may be another entry"),
                ("the entry in another list", "terms:\n- Cite the data.\n- Report it.\n",
                 "rules:\n- Cite the data.\n", "terms", "stands at rules")):
            with self.subTest(case=case):
                self.full.write_text("name: demo\n" + full, encoding="utf-8")
                self.core.write_text("name: demo\n" + core, encoding="utf-8")
                before = [p.read_bytes() for p in (self.full, self.core, self.prov)]
                out = self.run_cli("--issue", "12", "--found-by", "source check", "--disposition", "amend",
                                   "--path", path, "--replace", "the data", "--with", "it", "--execute")
                self.assertNotEqual(out.exit_code, 0, out.output)
                self.assertIn(message, out.output)
                self.assertEqual([p.read_bytes() for p in (self.full, self.core, self.prov)], before)

    def test_a_number_or_a_list_that_core_holds_differently_is_not_edited(self):
        for full, core, path, old, new in (
                ("size: 10\n", "size: 100\n", "size", "10", "20"),
                ("tags: ['a', 'b', 'c']\n", "tags: ['a', 'b']\n", "tags", ", 'b'", ""),
                ("tags: ['cite the data.', 'b']\n", "tags: ['delete the data.', 'b']\n", "tags", "the data.'", "it.'"),
                ("terms: Cite the data.\n", "terms: ['Delete the data.', 'b']\n", "terms", "the data", "it")):
            with self.subTest(path=path, old=old):
                self.full.write_text("name: demo\n" + full, encoding="utf-8")
                self.core.write_text("name: demo\n" + core, encoding="utf-8")
                before = [p.read_bytes() for p in (self.full, self.core, self.prov)]
                out = self.run_cli("--issue", "12", "--found-by", "source check", "--disposition", "amend",
                                   "--path", path, "--replace", old, "--with", new, "--execute")
                self.assertNotEqual(out.exit_code, 0, out.output)
                self.assertIn(f"another value at {path}", out.output)
                self.assertEqual([p.read_bytes() for p in (self.full, self.core, self.prov)], before)

    def test_what_core_words_differently_is_corrected_where_it_is_the_same_value(self):
        same = "will be replaced\n"
        apart = "will be replaced; core writes this value differently than the full record\n"
        for full, core, path, old, new, after, says in (
                ("terms: Users cite the data and report problems.\n", "terms: Users cite the data.\n",
                 "terms", "the data", "it", "Users cite it.", apart),
                ("terms: Users cite the data.\n", "terms: >-\n  Users cite\n  the data.\n",
                 "terms", "the data", "it", "Users cite it.", same),
                ("tags: ['a', 'big', 'c']\n", "tags: ['big', 'a']\n", "tags", "big", "small", ["small", "a"], apart),
                ("rules:\n- text: Cite the data.\n  by: Ann\n  conforms_to_class: Rule\n",
                 "rules:\n- text: Cite the data.\n  conforms_to_class: CoreRule\n",
                 "rules[0].text", "the data", "it", "Cite it.", same)):
            with self.subTest(path=path, says=says):
                self.full.write_text("name: demo\n" + full, encoding="utf-8")
                self.core.write_text("name: demo\n" + core, encoding="utf-8")
                out = self.run_cli("--issue", "12", "--found-by", "source check", "--disposition", "amend",
                                   "--path", path, "--replace", old, "--with", new, "--execute")
                self.assertEqual(out.exit_code, 0, out.output)
                self.assertEqual(set(self.entries()[-1]["files"]), {"full", "core"})
                value = yaml.safe_load(self.core.read_text(encoding="utf-8"))
                self.assertEqual(value["rules"][0]["text"] if "[" in path else value[path], after)
                self.assertIn(f"core: one occurrence at {path} → {says}", out.output)
                self.assertIn(f"full: one occurrence at {path} → {same}", out.output)

    def test_blank_text_to_replace_is_refused(self):
        for path in (self.full, self.core):
            path.write_text(RECORD + "title: ''\n", encoding="utf-8")
        out = self.run_cli("--issue", "12", "--found-by", "source check", "--disposition", "amend",
                           "--path", "title", "--replace", " ", "--with", "x", "--execute")
        self.assertNotEqual(out.exit_code, 0)
        self.assertIn("amend needs --path, --replace and --with", out.output)
        self.assertEqual(self.entries(), [])

    def test_without_the_full_record_nothing_is_logged(self):
        self.full.unlink()
        out = self.run_cli(*self.AMEND, "--execute")
        self.assertNotEqual(out.exit_code, 0)
        self.assertIn("no full record at", out.output)
        self.assertEqual(self.entries(), [])

    def test_the_same_words_in_another_value_of_core_do_not_stop_the_edit(self):
        self.full.write_text(RECORD + "rules:\n- text: Report the data.\n", encoding="utf-8")
        self.core.write_text(RECORD + "terms:\n- text: Cite the data.\n", encoding="utf-8")
        out = self.run_cli("--issue", "12", "--found-by", "source check", "--disposition", "amend",
                           "--path", "rules[0].text", "--replace", "the data.", "--with", "it.", "--execute")
        self.assertEqual(out.exit_code, 0, out.output)
        self.assertIn("it stands at terms[0].text; left as it is", out.output)
        self.assertEqual(set(self.entries()[0]["files"]), {"full"})

    def test_text_that_the_core_record_lacks_leaves_it_alone_and_says_so(self):
        self.core.write_text(RECORD.replace("second term", "another"), encoding="utf-8")
        scored = evaluation(Path("data/evaluation_llm/r10/a_evaluation.json"), d4d_file=str(self.full))
        evaluation(Path("data/evaluation_llm/r10/b_evaluation.json"), d4d_file=str(self.core))
        before = self.core.read_bytes()
        out = self.run_cli("--issue", "12", "--found-by", "source check", "--disposition", "amend",
                           "--path", "keywords", "--replace", "second term", "--with", "third term", "--execute")
        self.assertEqual(out.exit_code, 0, out.output)
        self.assertEqual(self.core.read_bytes(), before)
        entry, = self.entries()
        self.assertEqual(set(entry["files"]), {"full"})
        self.assertEqual(entry["evaluations_predating"], [scored])          # the core file is as it was scored
        self.assertIn("core: the value at keywords does not hold the text to replace; left as it is", out.output)


if __name__ == "__main__":
    unittest.main()
