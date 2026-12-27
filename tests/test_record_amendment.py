"""The one-value edit of `d4d review disposition` (#903, #7205): what it changes and what it refuses."""
import pytest
import yaml

from data_sheets_schema.record_amendment import AmendmentRefused, TextNotThere, amend_text

RECORD = """\
# header kept
title: only term
summary: >-
  The user's duty is to report
  problems within 30 days.
quoted: 'The user''s duty is to report problems within 30 days.'
double: "Say \\"yes\\" to the user's duty."
count: 12
rules:
- name: first
  text: Cite the data.
- name: second
  text: Cite the data.
one:
- only entry
words:
- release of 2024
- release 12
- about 1.5
- 'True'
- '12'
- plain
anchor: &a shared text
alias: *a
"""


def edited(path, old, new, text=RECORD):
    amended, elsewhere = amend_text(text, path, old, new)
    before, after = yaml.safe_load(text), yaml.safe_load(amended)
    assert amended.startswith("# header kept")
    return before, after, elsewhere


@pytest.mark.parametrize("slot", ["summary", "quoted"])
def test_a_value_is_found_however_the_file_writes_it(slot):
    before, after, elsewhere = edited(slot, "user's duty is to report problems", "user's duties are to report problems")
    assert after.pop(slot) == before.pop(slot).replace("duty is", "duties are")
    assert after == before                                   # the same sentence in the other slot is untouched
    assert elsewhere == [{"summary": "quoted", "quoted": "summary"}[slot]]


def test_an_apostrophe_or_quotation_mark_can_be_added():
    assert edited("quoted", "within 30 days", "in the user's time")[1]["quoted"].endswith("problems in the user's time.")
    assert edited("double", '"yes" to', 'a "clear yes" to')[1]["double"] == 'Say a "clear yes" to the user\'s duty.'
    assert edited("words", "plain", "the user's plain")[1]["words"][-1] == "the user's plain"


def test_the_named_place_is_taken_when_the_text_stands_in_several():
    for index, other in ((0, 1), (1, 0)):
        _, after, elsewhere = edited(f"rules[{index}].text", "the data", "the data set")
        assert after["rules"][index]["text"] == "Cite the data set."
        assert after["rules"][other]["text"] == "Cite the data."
        assert elsewhere == [f"rules[{other}].text"]


@pytest.mark.parametrize("path, old, new", [
    ("title", "only term", "[only term]"),                  # text to list
    ("title", "only term", "12"),                           # text to number
    ("words", "release of 2024", "2024-01-01"),             # a member to a date
    ("words", "release 12", "12"),                          # ... to an integer
    ("words", "about 1.5", "1.5"),                          # ... to a float
    ("words", "plain", "true"),                             # ... to a boolean
    ("words", "plain", "null"),                             # ... to nothing
    ("words", "plain", "key: value"),                       # ... to a mapping
    ("words", "plain", "plain\n- another"),                 # a member added
    ("title", "only term", "only term\nadded: x"),          # a slot added
    ("title", "only term", "only # term"),                  # the rest becomes a comment
    ("title", "only term", "'only term"),                   # no longer YAML
    ("anchor", "shared", "changed"),                        # two values share the text
])
def test_an_edit_that_does_more_than_the_replacement_is_refused(path, old, new):
    with pytest.raises(AmendmentRefused):
        amend_text(RECORD, path, old, new)


@pytest.mark.parametrize("old, new", [("- only entry", "only entry"), ("'True'", "true"), ("'12'", "12")])
def test_the_markup_around_a_value_is_not_its_text(old, new):
    for path in ("one", "words"):
        with pytest.raises(AmendmentRefused):
            amend_text(RECORD, path, old, new)


def test_an_edit_of_the_list_itself_can_drop_an_entry_but_not_change_a_type():
    text = "# header kept\nflow: ['a', 'b', '12']\n"
    assert edited("flow", ", 'b'", "", text)[1]["flow"] == ["a", "12"]
    assert edited("flow", "['a', 'b', '12']", "[]", text)[1]["flow"] == []
    for old, new in (("'12'", "12"), (", '12'", ", 12"), ("['a', 'b', '12']", "a b 12")):
        with pytest.raises(AmendmentRefused):
            amend_text(text, "flow", old, new)
    mixed = "# header kept\nflow: [1, 'a', '12']\n"
    assert edited("flow", ", 'a'", "", mixed)[1]["flow"] == [1, "12"]
    assert edited("flow", "'12']", "'12', 'b']", mixed)[1]["flow"] == [1, "a", "12", "b"]
    with pytest.raises(AmendmentRefused):                   # an entry of the new type is there already
        amend_text(mixed, "flow", "'12'", "12")


def test_the_reason_given_is_about_the_named_value():
    with pytest.raises(AmendmentRefused, match="change the type"):
        amend_text("a: the text\nb: the text\n", "a", "the text", "12")
    with pytest.raises(AmendmentRefused, match=r"the edit changes \['words'\], not exactly 'words\[5\]'"):
        amend_text(RECORD, "words[5]", "plain", "other")


def test_a_number_can_become_another_number_but_not_true_or_false():
    assert edited("count", "12", "13")[1]["count"] == 13
    assert edited("count", "12", "12.5")[1]["count"] == 12.5
    assert edited("limit", "0.5", "2", "# header kept\nlimit: 0.5\n")[1]["limit"] == 2
    with pytest.raises(AmendmentRefused, match="change the type"):
        amend_text(RECORD, "count", "12", "true")


def test_a_date_that_does_not_exist_is_refused():
    with pytest.raises(AmendmentRefused, match="does not parse"):
        amend_text(RECORD, "title", "only term", "2024-13-45")
    with pytest.raises(AmendmentRefused, match="does not parse"):
        amend_text("a: 2024-13-45\nb: text\n", "b", "text", "word")


def test_text_that_the_value_does_not_hold_is_refused_and_located():
    with pytest.raises(TextNotThere) as caught:
        amend_text(RECORD, "title", "Cite the data", "x")
    assert caught.value.elsewhere == ["rules[0].text", "rules[1].text"]
    for path in ("absent", "rules[7].text", "title.deeper"):
        with pytest.raises(TextNotThere):
            amend_text(RECORD, path, "only term", "x")


def test_text_that_the_value_holds_twice_is_refused():
    with pytest.raises(AmendmentRefused, match="occurs 2 times"):
        amend_text(RECORD, "words", "release", "issue")


def test_a_spelling_that_cannot_be_matched_is_refused_not_passed_over():
    escaped = '# header kept\ntitle: "caf\\x65 hours"\n'       # reads "cafe hours"
    with pytest.raises(AmendmentRefused, match="can match") as caught:
        amend_text(escaped, "title", "cafe hours", "opening hours")
    assert not isinstance(caught.value, TextNotThere)
