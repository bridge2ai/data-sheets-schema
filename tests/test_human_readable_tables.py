"""The datasheet page's funding and person tables show every field of an entry (#6502).

The release pages showed "-" in every Funders cell although each record named its
funders, grants and grant numbers: the table read a grantor object and a single grant,
and the schema has had a grantor string and a list of grants since #360. The person
table left out affiliations, emails, descriptions and caveats, and it was chosen
whenever an entry's text contained "author", "creator" or "affiliation", so a consent
entry that mentions an "authorization" lost its fields too. These tests hold the
properties of the fix: both record shapes are read; a table is chosen by slot name,
never by the items' text or keys; nothing an entry holds is left off its row; record
text is escaped and only an ORCID is linked.

Every value here was written for these tests: the renderer and its tests hold no content
of any study. The last test checks this file against the project's study-token pattern,
which knows study names and nothing else; the rest rests on review.
"""
import html
from pathlib import Path
import re

from markupsafe import Markup
import pytest

from data_sheets_schema.rendering.human_readable_renderer import HumanReadableRenderer

ROOT = Path(__file__).resolve().parents[1]
OID_1, OID_2 = "0000-0000-0000-0001", "0000-0000-0000-0002"


@pytest.fixture(scope="module")
def renderer():
    return HumanReadableRenderer()


def cell(column, content):
    return f'<td data-label="{column}">{content}</td>'


def header(*columns):
    return "<thead><tr>" + "".join(f"<th>{column}</th>" for column in columns) + "</tr></thead>"


def page_text(markup):
    return " ".join(html.unescape(re.sub(r"<[^>]+>", " ", markup)).split())


def leaves(value):
    if isinstance(value, dict):
        for child in value.values():
            yield from leaves(child)
    elif isinstance(value, list):
        for child in value:
            yield from leaves(child)
    elif value is not None:
        yield str(value)


def orcid_link(text, orcid_id):
    return f'<a href="https://orcid.org/{orcid_id}" target="_blank">{text}</a>'


FUNDERS = [
    {
        "grantor": "Fund A",
        "description": "Text about fund A.",
        "grants": [
            {"grant_number": "EX-0001", "name": "Award One", "description": "Text about award one."},
            {"grant_number": "EX-0002", "source_caveats": "Caveat about award two."},
        ],
        "source_caveats": "Caveat about fund A.",
    },
    {"grantor": "Fund B", "source_caveats": "Caveat about fund B."},
    {"name": "Programme C", "grantor": "Fund C", "grants": [{"name": "Award Three", "grant_number": "EX-0003"}]},
]

CREATORS = [
    {"name": "Group A", "description": "Text about group A.",
     "principal_investigator": {"id": f"ORCID:{OID_1}", "name": "Person A", "orcid": OID_1,
                                "email": "contact-address", "is_contact": True,
                                "affiliation": [{"id": "example:org-a", "name": "Org A"}],
                                "source_caveats": "Caveat about person A."}},
    {"id": f"ORCID:{OID_2}", "name": "Person B", "affiliations": [{"id": "example:org-b"}],
     "source_caveats": "Caveat about person B."},
    {"name": "Person C", "affiliations": [{"name": "Org C"}, {"name": "Org D", "description": "Text about org D."}]},
]


def test_funding_table_reads_a_grantor_string_and_a_list_of_grants(renderer):
    markup = renderer.format_item("funders", FUNDERS)
    text = page_text(markup)
    assert header("Grantor", "Grant Name", "Grant Number", "Details") in markup
    for value in leaves(FUNDERS):
        assert value in text, value
    # one row per grant; a funder without a grant has one row
    assert markup.count("<tr>") == 1 + 2 + 1 + 1
    assert cell("Grant Name", "Award One") + cell("Grant Number", "EX-0001") in markup
    assert cell("Grant Name", "-") + cell("Grant Number", "EX-0002") in markup
    assert cell("Grant Name", "-") + cell("Grant Number", "-") in markup
    # every row names its grantor; what else the funder entry holds is in its first row only
    assert markup.count('<td data-label="Grantor"><strong>Fund A</strong>') == 2
    assert cell("Grantor", "<strong>Fund A</strong>") in markup
    assert markup.count("Text about fund A.") == 1
    assert "<strong>Fund C</strong><dl class='nested-dict'><dt>Name</dt><dd>Programme C</dd></dl>" in markup


def test_funding_table_reads_the_older_shape(renderer):
    older = [{"grantor": {"name": "Fund D", "id": "example:fund-d", "description": "Text about fund D."},
              "grant": {"name": "Award Four", "grant_number": "EX-0004"}}]
    markup = renderer.format_item("funders", older)
    # the label alone is set in bold; the grantor's other fields follow it, laid out
    assert ("<strong>Fund D (example:fund-d)</strong>"
            "<dl class='nested-dict'><dt>Description</dt><dd>Text about fund D.</dd></dl>") in markup
    assert cell("Grant Name", "Award Four") + cell("Grant Number", "EX-0004") in markup
    assert "{" not in markup


def test_a_funding_entry_without_a_grantor_is_shown_under_its_own_name(renderer):
    markup = renderer.format_item("funders", [{"name": "Programme E", "description": "Text about programme E."}])
    assert markup.startswith('<table class="data-table">' + header("Grantor"))
    assert "<strong>Programme E</strong>" in markup
    assert "Text about programme E." in markup


def test_grant_fields_are_shown_as_written_and_an_id_stands_for_a_missing_number(renderer):
    markup = renderer.format_item("funders", [{"grantor": "Fund A", "grants": [
        {"name": "Not specified", "id": "example:grant-1"}, {"name": "Award Two", "grant_number": "EX-0002", "id": "example:grant-2"}]}])
    assert cell("Grant Name", "Not specified") + cell("Grant Number", "example:grant-1") in markup
    assert cell("Grant Number", "EX-0002") in markup
    assert "<dt>ID</dt><dd>example:grant-2</dd>" in markup


def test_person_table_shows_affiliations_and_every_other_field(renderer):
    markup = renderer.format_item("creators", CREATORS)
    text = page_text(markup)
    assert header("Name", "Identifier", "Affiliation", "Details") in markup
    for value in leaves(CREATORS):
        assert value in text, value
    assert cell("Affiliation", "Org C<br>Org D<dl class='nested-dict'><dt>Description</dt><dd>Text about org D.</dd></dl>") in markup
    assert cell("Identifier", orcid_link(f"ORCID:{OID_2}", OID_2)) + cell("Affiliation", "example:org-b") in markup
    # an entry with its own name keeps it: a role person with another name stays in Details, whole
    assert cell("Name", "Group A") + cell("Identifier", "-") + cell("Affiliation", "-") in markup
    assert cell("Name", "Person A") not in markup
    assert "<dt>Principal Investigator</dt><dd><dl class='nested-dict'><dt>ID</dt>" in markup
    assert "<dt>Is Contact</dt><dd>True</dd>" in markup


def test_an_entry_without_a_name_takes_its_role_persons_name_and_identifier(renderer):
    entries = [{"id": "example:group-7",
                "principal_investigator": {"id": "example:person-a", "name": "Person A"},
                "affiliations": [{"name": "Org A"}], "description": "Text about the entry."}]
    markup = renderer.format_item("creators", entries)
    assert cell("Name", "Person A") + cell("Identifier", "example:person-a") + cell("Affiliation", "Org A") in markup
    details = markup.split('<td data-label="Details">', 1)[1]
    assert details.startswith("<dl class='nested-dict'><dt>Role</dt><dd>Principal Investigator</dd>")
    assert "<dt>ID</dt><dd>example:group-7</dd>" in details
    assert "<dt>Description</dt><dd>Text about the entry.</dd>" in details
    # a role given as text names the entry too
    assert cell("Name", "Person B") in renderer.format_item("creators", [{"author": "Person B", "note": "x"}])


@pytest.mark.parametrize("entry_id, person", [
    # the same name and the same id
    ("example:person-a", {"id": "example:person-a", "name": "Person A"}),
    # the same name alone, written in another case and spacing; the person brings the identifier
    (None, {"name": "PERSON  a", "id": "example:person-a"}),
    # the same id alone: the person's other name stays in Details
    ("example:person-a", {"id": "example:person-a", "name": "Someone Else"}),
])
def test_a_role_person_who_is_the_entry_fills_the_columns_the_entry_leaves_empty(renderer, entry_id, person):
    entry = {"name": "Person A", "principal_investigator": dict(person, affiliation=[{"name": "Org A"}], email="contact-address")}
    if entry_id:
        entry["id"] = entry_id
    markup = renderer.format_item("creators", [entry])
    assert cell("Name", "Person A") + cell("Identifier", "example:person-a") + cell("Affiliation", "Org A") in markup
    assert ("<dl class='nested-dict'><dt>Role</dt><dd>Principal Investigator</dd>"
            "<dt>Principal Investigator</dt><dd><dl class='nested-dict'>") in markup
    assert "<dt>Email</dt><dd>contact-address</dd>" in markup
    # what merely repeats the entry is not shown twice; another name is kept
    assert markup.count("example:person-a") == 1
    assert markup.lower().count("person a") == 1
    assert ("<dt>Name</dt><dd>Someone Else</dd>" in markup) == (person["name"] == "Someone Else")


def test_a_role_person_with_another_name_and_id_is_not_the_entry(renderer):
    entries = [{"name": "Person A", "id": "example:AbC",
                "principal_investigator": {"name": "Person A. Other", "id": "example:abc", "affiliation": "Org B"}}]
    markup = renderer.format_item("creators", entries)
    # a name written differently and an id in another case are someone else's: nothing is lifted or left out
    assert cell("Name", "Person A") + cell("Identifier", "example:AbC") + cell("Details", "<dl class='nested-dict'>"
            "<dt>Principal Investigator</dt><dd><dl class='nested-dict'><dt>Name</dt><dd>Person A. Other</dd>"
            "<dt>ID</dt><dd>example:abc</dd><dt>Affiliation</dt><dd>Org B</dd></dl></dd></dl>") in markup
    assert "<th>Affiliation</th>" not in markup


def test_two_forms_of_one_orcid_are_the_same_identifier(renderer):
    entries = [{"name": "Group A", "id": f"ORCID:{OID_1}",
                "principal_investigator": {"name": "Person A", "id": f"https://orcid.org/{OID_1}", "affiliation": "Org A"}}]
    markup = renderer.format_item("creators", entries)
    assert cell("Identifier", orcid_link(f"ORCID:{OID_1}", OID_1)) + cell("Affiliation", "Org A") in markup
    assert f"https://orcid.org/{OID_1}</" not in markup


def test_a_role_given_as_text_names_an_entry_only_where_it_is_the_entry(renderer):
    # another person named under a role key stays in Details, under that key
    markup = renderer.format_item("creators", [{"name": "Group A", "author": "Person B"}])
    assert cell("Name", "Group A") + cell("Details", "<dl class='nested-dict'><dt>Author</dt><dd>Person B</dd></dl>") in markup
    assert "<dt>Role</dt>" not in markup
    # the entry's own name under a role key is not shown twice, and the entry keeps its own spelling
    markup = renderer.format_item("creators", [{"name": "person a", "author": "Person A"}])
    assert cell("Name", "person a") + cell("Details", "<dl class='nested-dict'><dt>Role</dt><dd>Author</dd></dl>") in markup
    assert "Person A" not in markup
    # a blank role names nobody
    markup = renderer.format_item("creators", [{"author": "  ", "note": "x"}])
    assert cell("Name", "-") in markup and "<dt>Role</dt>" not in markup
    # only the first role key that names the entry is taken
    markup = renderer.format_item("creators", [{"author": "Person A", "contributor": "Person A"}])
    assert cell("Name", "Person A") + cell("Details", "<dl class='nested-dict'><dt>Role</dt><dd>Author</dd>"
                                                         "<dt>Contributor</dt><dd>Person A</dd></dl>") in markup
    # an unnamed entry's own identifier is not passed off as that of a person given as text
    markup = renderer.format_item("creators", [{"id": "example:group-7", "principal_investigator": "Person A"}])
    assert header("Name", "Details") in markup
    assert "<dt>Role</dt><dd>Principal Investigator</dd><dt>ID</dt><dd>example:group-7</dd>" in markup


@pytest.mark.parametrize("role_key, label", [("principal_investigator", "Principal Investigator"), ("author", "Author"),
                                              ("creator", "Creator"), ("contributor", "Contributor")])
def test_each_role_key_can_name_an_entry(renderer, role_key, label):
    as_text = renderer.format_item("creators", [{role_key: "Person A", "note": "x"}])
    assert cell("Name", "Person A") in as_text and f"<dt>Role</dt><dd>{label}</dd>" in as_text
    as_mapping = renderer.format_item("creators", [{role_key: {"name": "Person A", "id": "example:person-a"}}])
    assert cell("Name", "Person A") + cell("Identifier", "example:person-a") in as_mapping
    assert f"<dt>Role</dt><dd>{label}</dd>" in as_mapping


def test_a_role_person_without_a_name_stays_in_details(renderer):
    markup = renderer.format_item("creators", [{"description": "Text one.", "principal_investigator": {"email": "contact-address"}}])
    assert cell("Name", "-") in markup
    assert ("<dt>Principal Investigator</dt><dd><dl class='nested-dict'><dt>Email</dt><dd>contact-address</dd></dl></dd>"
            in markup)
    assert "<dt>Role</dt>" not in markup


def test_a_role_persons_orcid_and_affiliations_are_lifted_like_its_id(renderer):
    person = {"name": "Person A", "orcid": OID_1, "affiliations": ["Org A"]}
    row = cell("Name", "Person A") + cell("Identifier", orcid_link(OID_1, OID_1)) + cell("Affiliation", "Org A")
    assert row in renderer.format_item("creators", [{"principal_investigator": person}])
    assert row in renderer.format_item("creators", [{"name": "Person A", "principal_investigator": person}])
    shared = renderer.format_item("creators", [{"name": "Person A", "orcid": OID_1,
                                               "principal_investigator": {"name": "Person A", "orcid": OID_1}}])
    assert shared.count(OID_1) == 2  # once in the address and once as its text


def test_identifiers_are_the_same_apart_from_surrounding_spaces_and_orcid_form(renderer):
    spaced = renderer.format_item("creators", [{"name": "Group A", "id": "example:g ",
                                               "principal_investigator": {"name": "Person A", "id": "example:g", "affiliation": "Org P"}}])
    assert cell("Affiliation", "Org P") in spaced
    forms = renderer.format_item("creators", [{"name": "Group A", "id": OID_1,
                                              "principal_investigator": {"name": "Person A", "id": f"ORCID:{OID_1}", "affiliation": "Org P"}}])
    assert cell("Affiliation", "Org P") in forms and f"ORCID:{OID_1}" not in forms
    repeated = renderer.format_item("creators", [{"name": "Person A", "id": "example:person-a", "orcid": "example:person-a"}])
    assert repeated.count("example:person-a") == 1


def test_an_empty_mapping_is_nothing(renderer):
    markup = renderer.format_item("funders", [{"grantor": "Fund A", "grants": [{}, {"grant_number": "EX-0001"}]}, {}])
    assert markup.count("<tr>") == 1 + 1
    assert renderer.format_item("creators", [{"name": "Person A"}, {}]).count("<tr>") == 1 + 1


def test_a_name_of_spaces_counts_as_missing(renderer):
    markup = renderer.format_item("creators", [{"name": "   ", "principal_investigator": {"name": "Person A"}}])
    assert cell("Name", "Person A") in markup
    assert "<dt>Role</dt><dd>Principal Investigator</dd>" in markup


def test_an_unnamed_entrys_own_identifier_stays_in_details(renderer):
    # the person has no identifier: the column is empty, and the entry's id is not passed off as the person's
    alone = renderer.format_item("creators", [{"id": "example:group-7", "principal_investigator": {"name": "Person A"}}])
    assert header("Name", "Details") in alone
    assert "<dt>Role</dt><dd>Principal Investigator</dd><dt>ID</dt><dd>example:group-7</dd>" in alone
    # the person has the same identifier: it is shown once, in the column
    same = renderer.format_item("creators", [{"id": "example:person-a", "principal_investigator": {"name": "Person A", "id": "example:person-a"}}])
    assert cell("Name", "Person A") + cell("Identifier", "example:person-a") in same
    assert same.count("example:person-a") == 1


@pytest.mark.parametrize("entry, expected", [
    ({"name": "Person A", "affiliation": "Org One", "affiliations": ["Org Two"]}, "Org One<br>Org Two"),
    ({"name": "Person A", "affiliations": ["Org Two"], "affiliation": "Org One"}, "Org Two<br>Org One"),
])
def test_both_affiliation_fields_are_shown_in_the_records_order(renderer, entry, expected):
    assert cell("Affiliation", expected) in renderer.format_item("creators", [entry])


def test_a_role_person_fills_only_what_the_entry_lacks(renderer):
    entries = [{"name": "Person A", "id": "example:person-a", "affiliations": [{"name": "Org A"}],
                "principal_investigator": {"name": "Person A", "id": "example:other-id", "affiliation": "Org B"}}]
    markup = renderer.format_item("creators", entries)
    assert cell("Identifier", "example:person-a") + cell("Affiliation", "Org A") in markup
    assert "<dt>ID</dt><dd>example:other-id</dd><dt>Affiliation</dt><dd>Org B</dd>" in markup


def test_an_entrys_own_role_field_is_kept_beside_the_role_label(renderer):
    markup = renderer.format_item("creators", [{"principal_investigator": "Person A", "role": "Lead", "listed_as": "Chair"}])
    assert "<dt>Role</dt><dd>Principal Investigator</dd><dt>Role</dt><dd>Lead</dd><dt>Listed As</dt><dd>Chair</dd>" in markup


def test_the_slot_name_decides_the_table(renderer):
    funders = [{"grantor": "Fund A", "grants": [{"grant_number": "EX-0001"}]},
               {"grantor": "Fund B", "contributor": "In-kind support", "principal_investigator": {"name": "Person A"}}]
    markup = renderer.format_item("funders", funders)
    assert "<th>Grantor</th>" in markup and "<th>Name</th>" not in markup
    assert cell("Grant Number", "EX-0001") in markup
    creators = [{"name": "Person A", "grants": [{"grant_number": "EX-0001"}]}]
    markup = renderer.format_item("creators", creators)
    assert "<th>Name</th>" in markup and "<th>Grantor</th>" not in markup
    assert cell("Name", "Person A") in renderer.format_item("committee_members", [{"name": "Person A"}, {"name": "Person B"}])
    assert "<th>Grantor</th>" in renderer.format_item("funders", [{"name": "Programme E"}])
    # a slot name is compared as written
    assert 'data-label="Grantor"' not in renderer.format_item("Funders", [{"grantor": "Fund A"}])


@pytest.mark.parametrize("slot, entries", [
    ("related_publications", [{"title": "Paper one", "author": "Person A", "pages": 12}]),
    ("resources", [{"title": "Part one", "creator": "Person A", "contributor": "Person B"}]),
    ("reviewers", [{"label": "one", "orcid": OID_1}, {"label": "two", "affiliation": "Org A", "affiliations": ["Org B"]}]),
    ("teams", [{"label": "one", "principal_investigator": {"name": "Person A"}}]),
    ("events", [{"title": "Workshop one", "grant": "EX-0001"}, {"title": "Workshop two", "grants": ["EX-0002"]}]),
    ("supporters", [{"grantor": "Fund A", "funder": "Fund B", "sponsor": "Fund C", "funding": "EX-0003"}]),
    ("maintainers", [{"name": "Person A"}, {"name": "Person B"}]),
])
def test_item_keys_do_not_select_a_table(renderer, slot, entries):
    # a list the schema does not declare as people or funding is not read as either, whatever its keys
    markup = renderer.format_item(slot, entries)
    assert 'data-label="Name"' not in markup
    assert 'data-label="Grantor"' not in markup
    for value in leaves(entries):
        assert value in page_text(markup), value


def test_a_list_with_no_mapping_stays_a_list(renderer):
    assert "<table" not in renderer.format_item("creators", ["Person A", "Person B"])
    assert "<table" not in renderer.format_item("funders", ["Fund A"])


@pytest.mark.parametrize("slot, entries", [
    ("informed_consent", [{"consent_type": "An authorization form is signed.",
                           "withdrawal_mechanism": "A request ends participation."}]),
    ("errata", [{"erratum_details": "The list of authors was corrected."},
                {"erratum_details": "A file list was corrected.", "source_caveats": "Stated in a change note."}]),
    ("prohibited_uses", [{"name": "Contact", "description": "No contact with the dataset creators.",
                          "prohibition_reason": "Stated with the affiliation of each signer."}]),
    ("future_use_impacts", [{"impact_details": "The creators expect no harm."}]),
    ("known_limitations", [{"description": "Funding ended early, and no grant from the grantor covers the rest."}]),
])
def test_a_table_is_never_chosen_from_an_entrys_text(renderer, slot, entries):
    markup = renderer.format_item(slot, entries)
    text = page_text(markup)
    assert 'data-label="Name"' not in markup
    assert 'data-label="Grantor"' not in markup
    for value in leaves(entries):
        assert value in text, value


def test_the_page_template_passes_the_slot_name(renderer):
    # names-only creators and a funder without funding keys are tables through the slot name alone
    record = {"id": "example:dataset", "name": "Example dataset",
              "creators": [{"name": "Person A"}, {"name": "Person B"}], "funders": [{"name": "Programme E"}]}
    page = renderer.render_to_html(record, "Example dataset")
    assert cell("Name", "Person A") in page
    assert cell("Grantor", "<strong>Programme E</strong>") in page


def test_a_nested_list_knows_its_slot_name(renderer):
    markup = renderer.format_item("resources", [{"title": "Part one", "description": "a", "version": "1",
                                                 "creators": [{"name": "Person A"}],
                                                 "funders": [{"name": "Programme E"}]}])
    assert cell("Name", "Person A") in markup
    assert cell("Grantor", "<strong>Programme E</strong>") in markup


def test_a_column_that_is_empty_in_every_row_is_left_out(renderer):
    markup = renderer.format_item("creators", [{"name": "Person A", "id": "example:person-a"}, {"name": "Person B"}])
    assert header("Name", "Identifier") in markup
    assert cell("Name", "Person B") + cell("Identifier", "-") in markup
    markup = renderer.format_item("funders", [{"grantor": "Fund A", "grants": [{"grant_number": "EX-0001"}]}])
    assert header("Grantor", "Grant Number") in markup
    # the first column stays, and an empty Details cell shows nothing
    markup = renderer.format_item("creators", [{"description": "Text one."}, {"name": "Person B"}])
    assert header("Name", "Details") in markup
    assert cell("Name", "-") + cell("Details", "<dl class='nested-dict'><dt>Description</dt><dd>Text one.</dd></dl>") in markup
    assert cell("Name", "Person B") + cell("Details", "") in markup
    assert header("Name") in renderer.format_item("creators", [{"name": ""}, {"note": ""}])
    assert header("Name", "Details") in renderer.format_item("creators", [{"description": "Text one."}])


def test_blank_text_is_nothing(renderer):
    markup = renderer.format_item("creators", [{"name": "Person A", "affiliation": " ", "note": "   ", "id": ""}])
    assert markup == '<table class="data-table">' + header("Name") + "<tbody><tr>" + cell("Name", "Person A") + "</tr></tbody></table>"
    markup = renderer.format_item("funders", [{"grantor": "  ", "name": "Programme E", "grants": [{"name": " ", "grant_number": "EX-0001"}]}])
    assert cell("Grantor", "<strong>Programme E</strong>") + cell("Grant Number", "EX-0001") in markup
    assert "<th>Grant Name</th>" not in markup


def test_funding_rows_for_unusual_grants(renderer):
    # one grant given as a mapping, a grant given as text, an empty grant, and a funder without a grantor
    markup = renderer.format_item("funders", [{"grantor": "Fund A", "grants": {"grant_number": "EX-0001"}}])
    assert cell("Grantor", "<strong>Fund A</strong>") + cell("Grant Number", "EX-0001") in markup
    markup = renderer.format_item("funders", [{"grantor": "Fund A", "grants": ["EX-0001", None, {"name": "Award Two"}]}])
    assert markup.count("<tr>") == 1 + 2
    assert cell("Grant Name", "-") + cell("Grant Number", "EX-0001") in markup
    assert cell("Grant Name", "Award Two") + cell("Grant Number", "-") in markup
    markup = renderer.format_item("funders", [{"description": "Text about the funder."}])
    assert cell("Grantor", "-<dl class='nested-dict'><dt>Description</dt><dd>Text about the funder.</dd></dl>") in markup


def test_entries_that_are_not_mappings_keep_a_row_and_empty_ones_get_none(renderer):
    markup = renderer.format_item("creators", [{"name": "Person A"}, "Person B (text only)", None, ""])
    assert cell("Name", "Person B (text only)") in markup
    assert markup.count("<tr>") == 1 + 2
    markup = renderer.format_item("funders", [{"grantor": "Fund A"}, "Fund B (text only)", None])
    assert cell("Grantor", "Fund B (text only)") in markup
    assert markup.count("<tr>") == 1 + 2


def test_table_text_and_field_names_are_escaped(renderer):
    hostile = '<img src=x onerror="p()">'
    funders = [{"grantor": hostile, hostile: hostile,
                "grants": [{"name": hostile, "grant_number": hostile, "description": hostile, hostile: hostile}]},
               {"grantor": {"name": hostile, "id": hostile, hostile: hostile}}, hostile]
    creators = [{"name": hostile, "id": 'x" onmouseover="y', "orcid": hostile, hostile: hostile,
                 "affiliations": [{"name": hostile, "id": hostile, hostile: hostile}, hostile],
                 "principal_investigator": {"name": hostile, "id": hostile, hostile: [hostile]}}, hostile]
    for markup in (renderer.format_item("funders", funders), renderer.format_item("creators", creators)):
        assert "<img" not in markup
        assert 'onmouseover="y' not in markup
        assert "&lt;img" in markup
        assert "<a " not in markup


@pytest.mark.parametrize("value, orcid_id", [
    (f"ORCID:{OID_1}", OID_1),
    (f"orcid:{OID_1[:-1]}x", OID_1[:-1] + "X"),
    (f"https://orcid.org/{OID_1}", OID_1),
    (f"http://orcid.org/{OID_1}/", OID_1),
])
def test_an_orcid_in_an_accepted_form_is_linked(renderer, value, orcid_id):
    markup = renderer.format_item("creators", [{"name": "Person A", "id": value}])
    assert cell("Identifier", orcid_link(value, orcid_id)) in markup


def test_an_orcid_alone_is_linked_only_where_an_orcid_field_gives_it(renderer):
    in_field = renderer.format_item("creators", [{"name": "Person A", "orcid": OID_1}])
    assert cell("Identifier", orcid_link(OID_1, OID_1)) in in_field
    as_id = renderer.format_item("creators", [{"name": "Person A", "id": OID_1}])
    assert cell("Identifier", OID_1) in as_id
    # the same iD as id and as orcid is shown once, linked
    twice = renderer.format_item("creators", [{"name": "Person A", "id": OID_1, "orcid": OID_1}])
    assert cell("Identifier", orcid_link(OID_1, OID_1)) in twice
    both = renderer.format_item("creators", [{"name": "Person A", "id": f"ORCID:{OID_1}", "orcid": OID_1}])
    assert cell("Identifier", orcid_link(f"ORCID:{OID_1}", OID_1)) in both
    # an identifier that is not an ORCID keeps its line, and the orcid field has its own
    other = renderer.format_item("creators", [{"name": "Person A", "id": "example:person-a", "orcid": OID_1}])
    assert cell("Identifier", "example:person-a<br>" + orcid_link(OID_1, OID_1)) in other


def test_an_orcid_is_recognised_with_spaces_around_it_and_in_a_list(renderer):
    spaced = renderer.format_item("creators", [{"name": "Person A", "orcid": f" {OID_1} "}])
    assert f'href="https://orcid.org/{OID_1}"' in spaced
    after_colon = renderer.format_item("creators", [{"name": "Person A", "id": f"ORCID: {OID_1}"}])
    assert cell("Identifier", orcid_link(f"ORCID: {OID_1}", OID_1)) in after_colon
    several = renderer.format_item("creators", [{"name": "Person A", "orcid": [OID_1, OID_2]}])
    assert cell("Identifier", orcid_link(OID_1, OID_1) + ", " + orcid_link(OID_2, OID_2)) in several


@pytest.mark.parametrize("entry", [
    {"name": "Person A", "orcid": "1" + OID_1},
    {"name": "Person A", "orcid": chr(0xFF10) * 3 + OID_1[3:]},  # digits that are not ASCII
    {"name": "Person A", "id": "https://example.org/orcid-mirror/" + OID_1},
    {"name": "Person A", "id": "https://example.org/people/" + OID_1},
    {"name": "Person A", "orcid": "not an identifier"},
])
def test_a_value_that_is_not_an_orcid_is_not_linked(renderer, entry):
    markup = renderer.format_item("creators", [entry])
    assert "<a " not in markup
    for value in leaves(entry):
        assert value in page_text(markup)


def test_an_orcid_in_details_is_linked(renderer):
    entries = [{"name": "Group A", "principal_investigator": {"name": "Person A", "id": f"https://orcid.org/{OID_1}"}},
               {"name": "Group B", "contributor": {"name": "Person B", "orcid": OID_2}}]
    markup = renderer.format_item("creators", entries)
    assert "<dt>ID</dt><dd>" + orcid_link(f"https://orcid.org/{OID_1}", OID_1) + "</dd>" in markup
    assert "<dt>ORCID</dt><dd>" + orcid_link(OID_2, OID_2) + "</dd>" in markup


def test_a_list_or_mapping_in_a_scalar_position_is_laid_out(renderer):
    funders = [{"grantor": ["Fund A", "Fund B"], "grants": [{"name": ["Award One", "Award Two"],
                                                              "grant_number": {"first": "EX-0001"}}]}]
    creators = [{"name": ["Person A", "Person B"], "id": {"scheme": "example", "value": "person-a"}},
                ["Person C", "Person D"]]
    for slot, entries in (("funders", funders), ("creators", creators)):
        markup = renderer.format_item(slot, entries)
        assert "&#x27;" not in markup and "{" not in markup and "[" not in markup
        for value in leaves(entries):
            assert value in page_text(markup), value
    assert cell("Grantor", "Fund A, Fund B") in renderer.format_item("funders", funders)


def test_false_and_zero_are_values(renderer):
    markup = renderer.format_item("creators", [{"name": "Person A", "is_contact": False, "prior_releases": 0}])
    assert "<dt>Is Contact</dt><dd>False</dd><dt>Prior Releases</dt><dd>0</dd>" in markup
    markup = renderer.format_item("funders", [{"grantor": "Fund A", "is_public": False, "grants": [{"grant_number": 0}]}])
    assert "<dt>Is Public</dt><dd>False</dd>" in markup
    assert cell("Grant Number", "0") in markup


def test_a_key_that_is_not_text_does_not_stop_the_page(renderer):
    assert "numbered note" in renderer.format_item("informed_consent", [{"consent_type": "A form is signed.", 1: "numbered note"}])
    assert "numbered note" in renderer.format_item("creators", [{"name": "Person A", 1: "numbered note"}])
    assert "numbered note" in renderer.format_item("creators", {1: "numbered note"})
    # keys of mixed types in a generic table
    mixed = renderer.format_item("maintainers", [{"label": "one", 1: "numbered note"}, {"label": "two", 2: "another"}])
    assert "numbered note" in mixed and "another" in mixed
    # whole pages: such a key at the top level, one level down, and inside a collection's resource
    for record in ({"id": "example:dataset", 1: "numbered note"},
                   {"id": "example:dataset", "notes_by_number": {1: "numbered note"}},
                   {"DatasetCollection": {"resources": [{"title": "Part one", 1: "numbered note"}]}}):
        assert "numbered note" in renderer.render_to_html(record, "Example dataset")


@pytest.mark.parametrize("resources, shown", [
    (None, []), (5, ["<dt>Resources</dt><dd>5</dd>"]), (True, ["<dt>Resources</dt><dd>True</dd>"]),
    ("marker text", ["marker text"]), ({"title": "marker text"}, ["marker text"]),
    (["marker text", {"title": "Part one"}], ["marker text", "Part one"]),
])
def test_a_collection_is_shown_whatever_its_resources_value_is(renderer, resources, shown):
    page = renderer.render_to_html({"DatasetCollection": {"resources": resources}}, "Example dataset")
    assert "<html" in page
    for text in shown:
        assert text in page, text


def test_empty_entries_of_a_resource_list_make_no_item_and_zero_and_false_are_shown(renderer):
    resources = [{"title": "Part one"}, None, "", "  ", [], {}]
    page = renderer.render_to_html({"DatasetCollection": {"resources": resources}}, "Example dataset")
    assert "Part one" in page and page.count('class="data-item"') == 1
    page = renderer.render_to_html({"DatasetCollection": {"resources": resources + [0, False]}}, "Example dataset")
    assert page.count('class="data-item"') == 2 and "<li>0</li><li>False</li>" in page


class OwnFormatter(HumanReadableRenderer):
    """A subclass that formats every value itself, as a publication script of this repository does."""

    def format_value(self, value, context="", key=""):
        if isinstance(value, dict):
            return "{" + ", ".join(f"{html.escape(str(k))}={self.format_value(v)}" for k, v in value.items()) + "}"
        if isinstance(value, list):
            return "[" + ", ".join(self.format_value(v) for v in value) + "]"
        return "own:" + html.escape(str(value))


def test_a_subclass_with_its_own_format_value_formats_every_item():
    # The page template calls format_item, which gives a list its table by its slot name. A class
    # that formats values itself formatted every item before #6502, lists included, and still does.
    record = {"id": "example:dataset", "creators": [{"name": "Person A"}], "funders": [{"grantor": "Fund A"}],
              "keywords": ["first", "second"], "informed_consent": [{"consent_type": "A form is signed."}]}
    page = OwnFormatter().render_to_html(record, "Example dataset")
    for text in ("[{name=own:Person A}]", "[{grantor=own:Fund A}]", "[own:first, own:second]",
                 "[{consent_type=own:A form is signed.}]", "own:example:dataset"):
        assert text in page, text
    assert "<table" not in page and "<ul" not in page
    # the class itself keeps its tables and lists
    page = HumanReadableRenderer().render_to_html(record, "Example dataset")
    assert page.count("<table") == 2 and "<ul" in page
    # a collection is laid out by the fields of its resources, and each of them is the class's own to format
    collection = {"DatasetCollection": {"resources": [{"title": "Part one", "creators": [{"name": "Person B"}]}]}}
    page = OwnFormatter().render_to_html(collection, "Example dataset")
    assert "own:Part one" in page and "[{name=own:Person B}]" in page and "<table" not in page
    # what the page newly lays out is handed to such a class as well: an entry of a resources list that is no mapping
    mixed = {"DatasetCollection": {"resources": [{"title": "Part one"}, "text entry"]}}
    page = OwnFormatter().render_to_html(mixed, "Example dataset")
    assert "own:Part one" in page and "[own:text entry]" in page


def test_only_a_class_with_a_format_value_of_its_own_formats_lists_itself(renderer):
    class Plain(HumanReadableRenderer):
        """A subclass that changes nothing."""

    class Child(OwnFormatter):
        """A subclass of a class that formats values itself."""

    creators = [{"name": "Person A"}]
    assert "<table" in renderer.format_item("creators", creators)
    assert "<table" in Plain().format_item("creators", creators)
    assert Child().format_item("creators", creators) == "[{name=own:Person A}]"


MARKUP = "<img src=x onerror=alert(1)>"
QUOTED_ADDRESS = 'https://example.invalid/" onmouseover="alert(1)'


def names_on(page):
    """The element names and the attribute names of a page, as an HTML parser reads them."""
    from html.parser import HTMLParser

    class Names(HTMLParser):
        def __init__(self):
            super().__init__(convert_charrefs=True)
            self.tags, self.attributes = set(), set()

        def handle_starttag(self, tag, attrs):
            self.tags.add(tag)
            self.attributes.update(name for name, _ in attrs)

    names = Names()
    names.feed(page)
    return names.tags, names.attributes


class Loud(int):
    """A number whose text is markup, as a caller of the Python interface could pass."""

    def __str__(self):
        return MARKUP

    def __format__(self, spec):
        return MARKUP


class Sticky(Markup):
    """Text of a type whose own conversion hands the same type back."""

    def __str__(self):
        return self


class Marked(int):
    """A number whose text is of a type that html.escape leaves as it is."""

    def __str__(self):
        return Markup(MARKUP)

    def __format__(self, spec):
        return Markup(MARKUP)


class MarkedObject:
    """Any other object whose text is of such a type."""

    def __str__(self):
        return Markup(MARKUP)


@pytest.mark.parametrize("record", [
    # raw on the page before #6520, at main and after #6502 alike
    {"note": MARKUP},
    {"note": "x" * 90 + MARKUP},
    {"note": {"inner": MARKUP}},
    {"note": {"description": MARKUP}},
    {"keywords": [MARKUP]},
    {"page": "https://example.org/" + MARKUP},
    {"doi": "doi:10.1234/x" + MARKUP},
    {"DatasetCollection": {"resources": [{"description": MARKUP}]}},
    {"DatasetCollection": {"resources": [{"title": MARKUP}]}},
    {"DatasetCollection": {"other": MARKUP}},
    {"informed_consent": [{"consent_type": "consent " + MARKUP}]},
    {MARKUP: "labelled"},
    {"note": {MARKUP: "labelled"}},
    {"note": [{MARKUP: "one", "b": "x"}, {MARKUP: "two", "b": "y"}]},
    {"counts": [MARKUP + " total: Group one (144), Group two (167)"]},
    # on no page at main, and raw after #6502
    {"informed_consent": [{"consent_type": "authorization " + MARKUP}]},
    {1: MARKUP},
    {"note": {1: MARKUP}},
    {"DatasetCollection": {"resources": MARKUP}},
    {"DatasetCollection": {"resources": [MARKUP]}},
    {"DatasetCollection": {"resources": 1}, "note": MARKUP},
    {"funders": [{1: "numbered note"}], "note": MARKUP},
    # text and numbers of another type than the plain ones, which only the Python interface can pass
    {"note": Markup(MARKUP)},
    {"page": Markup("https://example.org/" + MARKUP)},
    {"rows": [{"a": Markup(MARKUP), "b": 1}, {"a": "z", "b": 2}]},
    {"counts": [Markup(MARKUP + " total: Group one (144), Group two (167)")]},
    {"DatasetCollection": {"resources": [{"title": Markup(MARKUP)}]}},
    {"count": Loud(5)},
    {"count": Loud(5000)},
    # and types whose conversion to text does not hand back a built-in string
    {"note": Sticky(MARKUP)},
    {"page": Sticky("https://example.org/" + MARKUP)},
    {"count": Marked(5)},
    {"count": Marked(5000)},
    {"note": MarkedObject()},
    {"rows": [{"a": Sticky(MARKUP), "b": 1}, {"a": "z", "b": 2}]},
    {"rows": [{"a": [Sticky(MARKUP)], "b": {"k": "x"}}, {"a": [], "b": {"k": Sticky(MARKUP)}}]},
    {"rows": [{"a": MarkedObject(), "b": 1}, {"a": "z", "b": 2}]},
    {"creators": [{"name": Sticky(MARKUP), "id": Sticky(MARKUP), "note": Sticky(MARKUP)}]},
    {"funders": [{"grantor": Sticky(MARKUP), "grants": [{"grant_number": Marked(5)}]}]},
    {"counts": [Sticky(MARKUP + " total: Group one (144), Group two (167)")]},
    {"DatasetCollection": {"resources": [{"title": Sticky(MARKUP)}]}},
])
def test_record_text_is_escaped_wherever_the_page_shows_it(renderer, record):
    page = renderer.render_to_html(record, "Example dataset")
    tags, attributes = names_on(page)
    assert "img" not in tags and not [name for name in attributes if name.startswith("on")]
    assert MARKUP.lower() not in page.lower()
    if any(isinstance(value, str) and re.match(r"(https?://|doi:)\S*\s", value) for value in record.values()):
        # an address followed by text: the link ends inside the markup's text (#6543), which is shown escaped once
        assert MARKUP.lower() in page_text(page).lower()
    else:
        assert html.escape(MARKUP, quote=False).lower() in page.lower()


def test_the_label_of_an_item_is_escaped_whatever_type_of_text_it_is():
    class MarkupLabels(HumanReadableRenderer):
        """A subclass whose labels are of a text type that html.escape leaves as it is."""

        def _humanize_key(self, key):
            return Sticky(str(key))

    record = {MARKUP: "labelled", "note": {MARKUP: "nested"}, "rows": [{MARKUP: "one", "b": 1}, {MARKUP: "two", "b": 2}],
              "creators": [{"name": "Person A", MARKUP: "detail", "author": "Person B"}],
              "funders": [{"grantor": "Fund A", MARKUP: "detail"}],
              "cells": [{"a": {MARKUP: "in a cell"}, "b": 1}, {"a": {}, "b": 2}]}
    page = MarkupLabels().render_to_html(record, "Example dataset")
    assert "img" not in names_on(page)[0] and page.count(html.escape(MARKUP, quote=False)) == 6


def test_a_distribution_table_escapes_whatever_its_parser_finds(renderer, monkeypatch):
    """The cells are safe without relying on the pattern that reads the groups (#6542)."""
    monkeypatch.setattr(renderer, '_parse_demographic_data', lambda text: [Markup('<b>group</b>')])
    monkeypatch.setattr(renderer, '_infer_category_names', lambda rows: [Markup('<i>category</i>')])
    table = renderer._format_distribution_table(['Train Split: Group (1)'])
    assert '<th>&lt;i&gt;category&lt;/i&gt;</th>' in table
    assert '<td>&lt;b&gt;group&lt;/b&gt;</td>' in table


def test_an_address_is_escaped_inside_its_link(renderer):
    unspaced = QUOTED_ADDRESS.replace(" ", "")
    record = {"note": unspaced, "doi": 'doi:10.1234/x"onmouseover="alert(1)', "page": Markup(unspaced),
              "other": Sticky(unspaced), "spaced": QUOTED_ADDRESS, "spaced_doi": 'doi:10.1234/y" onmouseover="alert(1)'}
    page = renderer.render_to_html(record, "Example dataset")
    assert not [name for name in names_on(page)[1] if name.startswith("on")]
    assert 'href="https://doi.org/10.1234/x&quot;onmouseover=&quot;alert(1)"' in page
    assert page.count('href="https://example.invalid/&quot;onmouseover=&quot;alert(1)"') == 3
    # with white space, the address before it is the link and the rest is text (#6543)
    assert ('<a href="https://example.invalid/&quot;" target="_blank">https://example.invalid/"</a>'
            ' onmouseover="alert(1)') in page
    assert '<a href="https://doi.org/10.1234/y&quot;" target="_blank">doi:10.1234/y"</a> onmouseover="alert(1)' in page


@pytest.mark.parametrize("value, target, shown", [
    ("https://example.invalid/a - a page about it", "https://example.invalid/a", "https://example.invalid/a"),
    ("https://example.invalid/a, and a second sentence", "https://example.invalid/a", "https://example.invalid/a"),
    ("https://example.invalid/a; and more", "https://example.invalid/a", "https://example.invalid/a"),
    ("http://example.invalid/b\tafter a tab", "http://example.invalid/b", "http://example.invalid/b"),
    ("https://example.invalid/a\n", "https://example.invalid/a", "https://example.invalid/a"),
    ("https://example.invalid/a. A sentence follows", "https://example.invalid/a", "https://example.invalid/a"),
    ("https://example.invalid/a), and more", "https://example.invalid/a", "https://example.invalid/a"),
    ("https://example.invalid/a_(b) and more", "https://example.invalid/a_(b)", "https://example.invalid/a_(b)"),
    ("https://example.invalid/a_(b)) more", "https://example.invalid/a_(b)", "https://example.invalid/a_(b)"),
    ("doi:10.1234/x - a record & more", "https://doi.org/10.1234/x", "doi:10.1234/x"),
])
def test_only_the_address_a_value_starts_with_is_linked(renderer, value, target, shown):
    """A value that continues with text after its address was linked whole, so the link did not work (#6543)."""
    rest = value[len(shown):]
    assert renderer._format_string(value) == (f'<a href="{target}" target="_blank">{shown}</a>'
                                              + html.escape(rest, quote=False))
    page = renderer.render_to_html({"note": value}, "Example dataset")
    assert html.unescape(re.sub(r"<[^>]+>", "", page)).count(value) == 1  # the page shows the value as it is


@pytest.mark.parametrize("value, target", [
    ("https://example.invalid/a", "https://example.invalid/a"),
    ("https://example.invalid/a,", "https://example.invalid/a,"),
    ("doi:10.1234/x", "https://doi.org/10.1234/x"),
])
def test_a_value_without_white_space_is_linked_whole_as_before(renderer, value, target):
    assert renderer._format_string(value) == f'<a href="{target}" target="_blank">{value}</a>'


@pytest.mark.parametrize("value", ["https:// and more", "doi:, see the next entry", "http://; nothing"])
def test_a_scheme_without_an_address_is_text(renderer, value):
    assert renderer._format_string(value) == html.escape(value, quote=False)


@pytest.mark.parametrize("items", [
    ["Total: A-b (3), Male (4)"],
    ["Train Split: Group one (144), Group two (167)", "a note the table cannot hold"],
    ["Train Split: Group one (144). Group two (167)", "Test Split: Group one (1,234)"],
    ["Train Split: Group one (144)", 7],
])
def test_a_list_the_distribution_table_cannot_hold_is_shown_as_a_list(renderer, items):
    """The table keeps "group (number)" pairs only, and dropped the rest of the text (#6543)."""
    assert renderer._is_distribution_data(items)
    markup = renderer.format_value(items)
    assert "<table" not in markup
    for item in items:
        assert str(item) in page_text(markup)


@pytest.mark.parametrize("extra", [[], [None], ["  "], [""]])
def test_a_list_of_group_counts_is_still_a_table(renderer, extra):
    items = ["Train Split: Group one (144), Group two (167). Group three (5)",
             "Test Split: Group one (40),\xa0Group two (40)"] + extra
    markup = renderer.format_value(items)
    assert '<table class="data-table">' in markup
    assert "<td>Group one: 144, Group two: 167</td><td>Group three: 5</td>" in markup


def test_text_is_escaped_once_and_plain_text_is_as_it_was(renderer):
    record = {"note": "plain text", "other": "A & B < C > D", "more": ['"quoted" and it\'s fine'],
              "funders": [{"grantor": "A & B"}], "rows": [{"a": "x & y", "b": 1}, {"a": "z", "b": 2}]}
    page = renderer.render_to_html(record, "Example dataset")
    assert '<div class="item-value">plain text</div>' in page
    assert "A &amp; B &lt; C &gt; D" in page and page.count("A &amp; B") == 2 and "x &amp; y" in page
    assert "&amp;amp;" not in page and "&amp;lt;" not in page
    assert '<li>"quoted" and it\'s fine</li>' in page  # a quote needs no escape in text
    # a value of another type is shown as text too
    assert renderer.format_value({MARKUP}) == html.escape(str({MARKUP}), quote=False)


def test_a_title_from_the_record_is_escaped_and_the_callers_title_is_inserted_as_given(renderer):
    collection = {"DatasetCollection": {"resources": [{"title": "A & B " + MARKUP}]}}
    page = renderer.render_to_html(collection, "Fallback")
    assert "<h1>A &amp; B &lt;img src=x onerror=alert(1)&gt;</h1>" in page and "img" not in names_on(page)[0]
    # the caller answers for the title and the rows it passes: this one has escaped its own
    page = renderer.render_to_html({"note": "plain text"}, "Caller &amp; title",
                                   provenance=[("Label &amp; more", "one &amp; two")],
                                   unverified=[("field &lt; x", "a &lt; b")])
    assert "<h1>Caller &amp; title</h1>" in page and "<th>Label &amp; more</th><td>one &amp; two</td>" in page
    assert "<code>field &lt; x</code> — a &lt; b" in page
    assert "&amp;amp;" not in page and "&amp;lt;" not in page


def test_render_yaml_file_escapes_the_title_and_the_rows_it_passes(tmp_path):
    import yaml
    from data_sheets_schema.rendering.human_readable_renderer import render_yaml_file
    record = tmp_path / "method" / "label" / "A & B <x>_d4d.yaml"
    record.parent.mkdir(parents=True)
    record.write_text("note: plain text\n", encoding="utf-8")
    provenance = tmp_path / "method_core" / "label" / "A & B <x>_provenance.yaml"
    provenance.parent.mkdir(parents=True)
    provenance.write_text(yaml.safe_dump({"run": {"label": "label " + MARKUP},
                                          "unverified": [{"field": "field " + MARKUP, "reason": "why " + MARKUP}]}),
                          encoding="utf-8")
    page = render_yaml_file(record, tmp_path / "out" / "page.html").read_text(encoding="utf-8")
    assert "<h1>A &amp; B &lt;x&gt; d4d</h1>" in page
    assert MARKUP not in page and page.count(html.escape(MARKUP, quote=False)) == 3
    assert "img" not in names_on(page)[0]


def test_a_rendered_page_shows_funders_and_creators_in_their_columns(renderer):
    record = {"id": "example:dataset", "name": "Example dataset", "funders": FUNDERS, "creators": CREATORS,
              "informed_consent": [{"consent_type": "An authorization form is signed."}]}
    page = renderer.render_to_html(record, "Example dataset")
    assert cell("Grant Name", "Award One") + cell("Grant Number", "EX-0001") in page
    assert cell("Name", "Person C") + cell("Identifier", "-") in page
    assert page.count(header("Name", "Identifier", "Affiliation", "Details")) == 1
    assert page.count(header("Grantor", "Grant Name", "Grant Number", "Details")) == 1


def test_the_slot_sets_are_the_schemas_person_and_funding_lists():
    from linkml_runtime.utils.schemaview import SchemaView
    view = SchemaView(str(ROOT / "src/data_sheets_schema/schema/data_sheets_schema_all.yaml"))

    def list_slots(*roots):
        ranges = set(roots)
        for root in roots:
            ranges.update(view.class_descendants(root))
        return {slot.name for name in view.all_classes() for slot in view.class_induced_slots(name)
                if slot.multivalued and slot.range in ranges}

    assert list_slots("Creator", "Person") == set(HumanReadableRenderer._PERSON_LIST_SLOTS)
    assert list_slots("FundingMechanism") == set(HumanReadableRenderer._FUNDING_LIST_SLOTS)


def test_this_file_names_no_study():
    from tests.test_neutral_generation_schema import PATTERN
    found = PATTERN.search(Path(__file__).read_text(encoding="utf-8"))
    assert found is None, found.group(0)


# The generic table: a list of like entries under any other slot. A cell whose value holds a
# mapping or a list was printed as Python text, with its brackets and quotes (#6506).
NESTED_CELLS = [
    [{"id": "example:file-1", "name": "File one", "format": "CSV"}],
    [{"name": "File one"}, {"name": "File two", "description": "Text about file two."}, "file three"],
    [{"name": "Folder one", "resources": [{"name": "File one", "tags": ["first", "second"]}]}],
    {"tool": {"name": "Tool one", "version": "1.0"}, "count": 3},
    {"tools": ["Tool one", "Tool two"], "checked": True},
    [["first", "second"], ["third"]],
    [{"name": "Person A", "orcid": OID_1, "affiliations": [{"name": "Org A"}]}],
    [{"name": "Folder one", "parts": [{"name": "Part one", "files": [{"name": "File one", "maker": {"name": "Tool one"}}]}]}],
    [{"name": "File one", "description": "A long text about file one. " * 20 + "Its last words."}],
]


def generic_table(renderer, value):
    markup = renderer.format_item("file_collections", [{"name": "Group A", "holds": value}, {"name": "Group B"}])
    assert markup.startswith('<table class="data-table"><thead><tr><th>Holds</th><th>Name</th></tr></thead>')
    return markup


@pytest.mark.parametrize("value", NESTED_CELLS)
def test_a_nested_value_in_a_generic_cell_is_laid_out_not_printed_as_python_text(renderer, value):
    text = page_text(generic_table(renderer, value))
    assert not re.search(r"[\[\]{}'\"]", text), text
    for leaf in leaves(value):
        assert leaf in text


def line(label, content):
    return f"<div><strong>{label}:</strong> {content}</div>"


def nested_cell(content):
    return f'<tbody><tr><td><div class="nested-cell">{content}</div></td><td>Group A</td></tr>'


def test_a_generic_cell_lists_the_entries_it_holds_with_a_labelled_line_for_each_field(renderer):
    markup = generic_table(renderer, [{"name": "File one", "tags": ["first", "second"]},
                                      {"name": "File two", "size": 0, "path": None, "notes": []}])
    assert nested_cell("<ul class='formatted-list'>"
                       "<li>" + line("Name", "File one") + line("Tags", "first, second") + "</li>"
                       "<li>" + line("Name", "File two") + line("Size", "0") + "</li></ul>") in markup


def test_a_list_inside_an_entry_of_a_generic_cell_is_under_its_label(renderer):
    markup = generic_table(renderer, {"name": "Folder one", "files": [{"name": "File one"}, "file two"]})
    assert nested_cell(line("Name", "Folder one") + line("Files", "<ul class='formatted-list'><li>" + line("Name", "File one")
                                                         + "</li><li>file two</li></ul>")) in markup


def test_a_mapping_inside_an_entry_keeps_its_fields_inside_its_own_line(renderer):
    # The page indents a line inside a line, so that the inner name is not read as the entry's own.
    markup = generic_table(renderer, {"maker": {"name": "Tool one", "version": "1.0"}, "name": "File one"})
    assert nested_cell(line("Maker", line("Name", "Tool one") + line("Version", "1.0")) + line("Name", "File one")) in markup


def test_a_list_inside_a_generic_cell_keeps_its_values_apart_when_one_holds_a_comma(renderer):
    markup = generic_table(renderer, {"fields": ["age, sex", "site"], "tags": ["first", "second"], "files": [{"name": "File one"}]})
    assert line("Fields", "<ul class='formatted-list'><li>age, sex</li><li>site</li></ul>") in markup
    assert line("Tags", "first, second") in markup


def test_an_orcid_inside_a_generic_cell_is_linked_as_in_the_person_table(renderer):
    markup = generic_table(renderer, [{"name": "Person A", "orcid": OID_1}])
    assert line("Name", "Person A") + line("ORCID", orcid_link(OID_1, OID_1)) in markup


@pytest.mark.parametrize("value", [[{}], [[]], {"a": {}}, [{"a": None}], [[" "]]])
def test_a_generic_cell_whose_entries_hold_nothing_is_empty(renderer, value):
    assert "<tbody><tr><td></td><td>Group A</td></tr>" in generic_table(renderer, value)


PAGE_RULES = """
        .item-value { overflow-x: auto; }
        .nested-cell { min-width: min(20rem, 50vw); overflow-wrap: anywhere; }
        .nested-cell .formatted-list { margin: 0; padding-left: 1.1rem; }
        .nested-cell div > div { padding-left: 1.1rem; }
        .provenance td { overflow-wrap: anywhere; }
        @media print, (max-width: 480px) { .data-table td { overflow-wrap: anywhere; } }
        @media print { .data-table:not(:has(th:nth-child(7))) td { min-width: 5rem; } }
        @media print { .item-value { overflow: visible; } .nested-cell { min-width: 0; } }
        @media (prefers-color-scheme: dark) { .item-value { scrollbar-color: #777 #2d2d2d; } }
    """


def test_a_page_has_its_own_rules_for_wide_tables_and_nested_cells(renderer):
    # A section hides what lies past its right edge, so a wide table scrolls, and long words wrap where it cannot. The
    # rules are compared whole: one that hides or narrows a cell would leave every value in the page and none readable.
    page = renderer.render_to_html({"file_collections": [{"name": "Group A"}, {"name": "Group B"}]}, "example dataset")
    styles = re.findall(r"<style>(.*?)</style>", page, re.DOTALL)
    assert [re.sub(r"\s*/\*.*?\*/", "", style, flags=re.DOTALL) for style in styles] == [PAGE_RULES]
    assert page.index("<link rel") < page.index("<style>") < page.index("<title>")


def test_nested_text_in_a_generic_cell_is_escaped(renderer):
    hostile = '<img src=x onerror="p()">'
    markup = generic_table(renderer, [{hostile: hostile, "names": [hostile, {hostile: [hostile]}]}])
    assert "<img" not in markup
    assert markup.count("&lt;img") == 5


@pytest.mark.parametrize("value, content", [
    ("short text", "short text"),
    (["first", "second", 3], "first, second, 3"),
    ({"unit": "mm", "size": 5}, "<strong>Unit:</strong> mm<br><strong>Size:</strong> 5"),
    (False, "False"),
    (1500, "1500"),
    ([], ""),
    ({}, ""),
    (None, ""),
    ("x" * 81, '<div class="long-description">' + "x" * 81 + "</div>"),
])
def test_a_generic_cell_without_a_nested_value_is_as_it_was(renderer, value, content):
    assert f"<tbody><tr><td>{content}</td><td>Group A</td></tr>" in generic_table(renderer, value)
