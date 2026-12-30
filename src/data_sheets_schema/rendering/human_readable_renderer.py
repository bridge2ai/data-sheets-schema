#!/usr/bin/env python3
"""
Human-readable HTML renderer for D4D YAML data
Creates natural, document-like HTML without raw JSON structures
"""

import os
import shutil
import yaml
import json
import html
import re
from datetime import datetime
from jinja2 import Template, Environment
from pathlib import Path
from data_sheets_schema.resources import resource_path

class HumanReadableRenderer:
    """Renders D4D data in a human-readable HTML format"""
    
    def __init__(self):
        # Load schema information for required field indicators
        self.schema_info = self._load_schema_info()
        # Section titles + icons stay here as presentation choices; the
        # subtitle question is pulled from each module YAML's
        # annotations.d4d:section_question (canonical D4D paper wording).
        self.d4d_sections = {
            "Motivation":    {"title": "Motivation",                       "module": "D4D_Motivation",   "icon": "🎯"},
            "Composition":   {"title": "Composition",                      "module": "D4D_Composition",  "icon": "📊"},
            "Collection":    {"title": "Collection Process",               "module": "D4D_Collection",   "icon": "🔍"},
            "Preprocessing": {"title": "Preprocessing/Cleaning/Labeling",  "module": "D4D_Preprocessing","icon": "🔧"},
            "Uses":          {"title": "Uses",                             "module": "D4D_Uses",         "icon": "🚀"},
            "Distribution":  {"title": "Distribution",                     "module": "D4D_Distribution", "icon": "📤"},
            "Maintenance":   {"title": "Maintenance",                      "module": "D4D_Maintenance",  "icon": "🔄"},
            "Human":         {"title": "Human Subjects",                   "module": "D4D_Human",        "icon": "👥"},
        }
        self._populate_section_descriptions()

    def _populate_section_descriptions(self):
        """Fill self.d4d_sections[section]['description'] from each module
        YAML's `annotations.d4d:section_question`. Keeps a hardcoded
        fallback only if the schema is unreachable."""
        FALLBACKS = {
            "Motivation":    "Why was the dataset created?",
            "Composition":   "What do the instances represent?",
            "Collection":    "How was the data acquired?",
            "Preprocessing": "Was any preprocessing/cleaning/labeling done?",
            "Uses":          "What (other) tasks could the dataset be used for?",
            "Distribution":  "How will the dataset be distributed?",
            "Maintenance":   "How will the dataset be maintained?",
            "Human":         "Does the dataset relate to people?",
        }
        schema_dir = resource_path("src/data_sheets_schema/schema/data_sheets_schema.yaml").parent
        for section, meta in self.d4d_sections.items():
            module_yaml = os.path.join(schema_dir, f"{meta['module']}.yaml")
            description = FALLBACKS[section]
            try:
                with open(module_yaml, 'r', encoding='utf-8') as f:
                    mod = yaml.safe_load(f)
                ann = (mod or {}).get('annotations') or {}
                # Annotation may parse as plain string or as {tag:..., value:...}
                raw = ann.get('d4d:section_question')
                if isinstance(raw, dict):
                    raw = raw.get('value')
                if isinstance(raw, str) and raw.strip():
                    description = raw.strip()
            except Exception as e:
                print(f"Warning: could not load {module_yaml}: {e}")
            meta['description'] = description
    
    def _load_schema_info(self):
        """Read required fields from the installed canonical LinkML schema."""
        from data_sheets_schema.schema_view import shared_view
        schema = shared_view(resource_path(
            "src/data_sheets_schema/schema/data_sheets_schema.yaml"))
        return {name.lower(): [slot.name for slot in schema.class_induced_slots(name)
                               if slot.required]
                for name in schema.all_classes()}

    def _is_required_field(self, field_name, context_class=None):
        """Check if a field is required based on schema information"""
        field_name = str(field_name)  # a key that is not text is no schema field, and must not stop the page
        if not self.schema_info:
            # Default: only 'id' is considered required if no schema info
            return field_name.lower() == 'id'
        
        # If we have a specific context class, check its requirements
        if context_class and context_class.lower() in self.schema_info:
            return field_name.lower() in [f.lower() for f in self.schema_info[context_class.lower()]]
        
        # Check all classes for this field (more general check)
        for class_name, required_fields in self.schema_info.items():
            if field_name.lower() in [f.lower() for f in required_fields]:
                return True
        
        return False
    
    def categorize_data(self, data):
        """Organize data into D4D sections with intelligent categorization"""
        sections = {section: [] for section in self.d4d_sections.keys()}
        
        def get_section_for_key(key):
            """Determine which D4D section a key belongs to"""
            key_lower = str(key).lower()
            
            # Motivation keywords
            if any(word in key_lower for word in ['purpose', 'goal', 'objective', 'motivation', 'funding', 'funder', 'grantor', 'grant']):
                return "Motivation"
            
            # Composition keywords  
            elif any(word in key_lower for word in ['instance', 'count', 'participant', 'sample', 'subpopulation', 'distribution', 'demographics']):
                return "Composition"
                
            # Collection keywords
            elif any(word in key_lower for word in ['collection', 'acquisition', 'methodology', 'procedure', 'protocol', 'creator', 'issued']):
                return "Collection"
                
            # Uses keywords
            elif any(word in key_lower for word in ['use', 'purpose', 'task', 'application', 'machine learning', 'artificial intelligence']):
                return "Uses"
                
            # Distribution keywords
            elif any(word in key_lower for word in ['license', 'access', 'download', 'doi', 'url', 'availability', 'bytes']):
                return "Distribution"
                
            # Maintenance keywords
            elif any(word in key_lower for word in ['version', 'maintenance', 'update', 'support']):
                return "Maintenance"
                
            # Human subjects keywords
            elif any(word in key_lower for word in ['human', 'participant', 'consent', 'ethics', 'privacy', 'identifier']):
                return "Human"
                
            else:
                return "Collection"  # Default section
        
        def process_item(key, value, parent_context=""):
            """Process a data item and add to appropriate section"""
            section = get_section_for_key(key)
            
            # Check if this field is required
            is_required = self._is_required_field(key)
            
            # Create a structured data item
            item = {
                'key': key,
                'value': value,
                'context': parent_context,
                'type': type(value).__name__,
                'required': is_required
            }
            
            sections[section].append(item)
        
        # Process the data structure
        if isinstance(data, dict):
            for key, value in data.items():
                if key == "DatasetCollection" and isinstance(value, dict) and isinstance(value.get("resources"), list):
                    # A collection is laid out by the fields of its resources. A resources value that
                    # is not a list is shown like any other item, and so is an entry that is not a mapping.
                    for resource in value["resources"]:
                        if isinstance(resource, dict):
                            for res_key, res_value in resource.items():
                                process_item(res_key, res_value, "Dataset Resource")
                    others = [resource for resource in value["resources"] if not isinstance(resource, dict) and self._has(resource)]
                    if others:
                        process_item("resources", others, "Dataset Resource")
                else:
                    process_item(key, value)
        elif isinstance(data, list):
            for i, item in enumerate(data):
                process_item(f"Item {i+1}", item)
        
        # Remove empty sections
        return {k: v for k, v in sections.items() if v}
    
    def format_value(self, value, context="", key=""):
        """Format a value for human-readable display"""
        # Convert None to empty string for HTML display
        if value is None:
            return ""
        elif isinstance(value, dict):
            return self._format_dict(value)
        elif isinstance(value, list):
            return self._format_list(value, key=key)
        elif isinstance(value, str):
            return self._format_string(value, key=key)
        elif isinstance(value, (int, float)):
            return self._format_number(value)
        elif isinstance(value, bool):
            return "Yes" if value else "No"
        else:
            return html.escape(self._plain(value), quote=False)
    
    def format_item(self, key, value):
        """Format a top-level slot. A list is told its slot name, which selects its table (see _formats_values_itself)."""
        if isinstance(value, list) and not self._formats_values_itself():
            return self._format_list(value, key=key)
        return self.format_value(value)

    def _format_dict(self, d):
        """Format dictionary as nested definition list"""
        if not d:
            return ""

        items = []
        for key, value in d.items():
            formatted_key = html.escape(self._plain(self._humanize_key(key)), quote=False)
            formatted_value = self.format_value(value, key=key)
            items.append(f"<dt>{formatted_key}</dt><dd>{formatted_value}</dd>")

        return f"<dl class='nested-dict'>{''.join(items)}</dl>"
    
    def _format_list(self, lst, key=""):
        """Format list as bulleted or numbered list, or as table for structured data"""
        if not lst:
            return ""
        
        # People and funding entries have tables of their own, chosen by slot name
        kind = self._table_kind(lst, key)
        if kind == 'person':
            return self._format_author_table(lst)
        if kind == 'funding':
            return self._format_funding_table(lst)

        # Check if this is demographic distribution data that should be formatted as a table
        if self._is_distribution_data(lst):
            return self._format_distribution_table(lst)
        
        # Check if this is other structured data suitable for table format
        if self._is_tabular_data(lst):
            return self._format_data_table(lst)
        
        # Default list formatting
        is_ordered = all(isinstance(item, dict) and len(item) > 3 for item in lst) if lst else False
        
        list_tag = "ol" if is_ordered else "ul"
        items = []
        
        for item in lst:
            formatted_item = self.format_value(item)
            items.append(f"<li>{formatted_item}</li>")
        
        return f"<{list_tag} class='formatted-list'>{''.join(items)}</{list_tag}>"
    
    # A table is chosen from the slot's name alone, never from the items' text
    # or keys: a consent entry that mentions an "authorization" is not an author,
    # and was rendered as one (#6502), and a list of works whose items have an
    # "author" key is not a list of people. The two slot sets are the schema's
    # multivalued slots whose range is Creator or Person, and FundingMechanism;
    # tests/test_human_readable_tables.py compares them with the schema. A list
    # with no mapping among its items stays a list.
    _PERSON_LIST_SLOTS = frozenset({'creators', 'committee_members'})
    _FUNDING_LIST_SLOTS = frozenset({'funders'})
    # Keys under which an entry of a person table may hold the person it is about.
    _ROLE_KEYS = ('principal_investigator', 'author', 'creator', 'contributor')
    _ORCID = re.compile(
        r'(?P<prefix>https?://orcid\.org/|orcid:\s*)?(?P<id>[0-9]{4}-[0-9]{4}-[0-9]{4}-[0-9]{3}[0-9X])/?',
        re.IGNORECASE)
    _PERSON_COLUMNS = ('Name', 'Identifier', 'Affiliation', 'Details')
    _FUNDING_COLUMNS = ('Grantor', 'Grant Name', 'Grant Number', 'Details')
    _BLANK_CELLS = ('-', '-', '-', '')

    def _table_kind(self, lst, key=""):
        """Which table a list gets, by its slot name: 'funding', 'person' or None."""
        if not isinstance(lst, list) or not isinstance(key, str):
            return None
        if not any(isinstance(item, dict) for item in lst):
            return None
        if key in self._FUNDING_LIST_SLOTS:
            return 'funding'
        if key in self._PERSON_LIST_SLOTS:
            return 'person'
        return None

    def _is_tabular_data(self, lst):
        """Check if list contains structured data suitable for table format"""
        if not lst or not isinstance(lst, list) or len(lst) < 2:
            return False
        
        # Check if most items are dictionaries with similar keys
        dict_items = [item for item in lst if isinstance(item, dict)]
        if len(dict_items) < len(lst) * 0.7:  # At least 70% should be dicts
            return False
        
        # Check if items have similar structure (common keys)
        if dict_items:
            first_keys = set(dict_items[0].keys())
            similar_structure = sum(
                len(set(item.keys()) & first_keys) >= len(first_keys) * 0.5
                for item in dict_items
            )
            return similar_structure >= len(dict_items) * 0.7
        
        return False
    
    def _is_distribution_data(self, lst):
        """Check if list contains demographic distribution data"""
        if not lst or not isinstance(lst, list):
            return False
        
        # Look for patterns like "Train Split:", "Val Split:", "Test Split:", "Total:"
        distribution_indicators = ['split:', 'total:', 'train:', 'val:', 'test:', 'validation:']
        for item in lst:
            if isinstance(item, str):
                item_lower = item.lower()
                if any(indicator in item_lower for indicator in distribution_indicators):
                    # Check if it contains demographic data patterns like "Hispanic (144)"
                    if '(' in item and ')' in item and any(char.isdigit() for char in item):
                        return True
        return False
    
    def _format_distribution_table(self, lst):
        """Format demographic distribution data as a compact table"""
        if not lst:
            return ""
        
        # Parse the distribution data
        rows = []
        for item in lst:
            if isinstance(item, str) and ':' in item:
                # Split on colon to get split type and data
                parts = item.split(':', 1)
                if len(parts) == 2:
                    split_type = parts[0].strip()
                    data_part = parts[1].strip()
                    
                    # Parse demographic groups and counts
                    demographics = self._parse_demographic_data(data_part)
                    rows.append([split_type] + demographics)
        
        if not rows or not self._distribution_keeps_all_text(lst):  # nothing is dropped (#6543)
            return self._format_list_fallback(lst)
        
        # Determine the number of demographic categories
        max_categories = max(len(row) - 1 for row in rows) if rows else 0
        
        # Generate table HTML
        table_html = '<table class="data-table"><thead><tr>'
        table_html += '<th>Split Type</th>'
        
        # Try to infer category names from the data
        category_names = self._infer_category_names(rows)
        for cat_name in category_names:
            table_html += f'<th>{html.escape(self._plain(cat_name), quote=False)}</th>'
        
        table_html += '</tr></thead><tbody>'
        
        for row in rows:
            table_html += '<tr>'
            # First column is split type
            table_html += f'<td><strong>{html.escape(self._plain(row[0]), quote=False)}</strong></td>'
            # Remaining columns are demographic data
            for i in range(1, len(row)):
                if i < len(row):
                    table_html += f'<td>{html.escape(self._plain(row[i]), quote=False)}</td>'
                else:
                    table_html += '<td>-</td>'
            # Fill empty cells if this row has fewer categories
            for i in range(len(row) - 1, max_categories):
                table_html += '<td>-</td>'
            table_html += '</tr>'
        
        table_html += '</tbody></table>'
        return table_html
    
    def _parse_demographic_data(self, data_part):
        """Parse demographic data like 'Hispanic (144), Asian (167)' into structured format"""
        demographics = []
        
        # Split by periods to separate different demographic categories
        sections = data_part.split('.')
        
        for section in sections:
            section = section.strip()
            if not section:
                continue
            
            # Extract groups and counts from this section
            groups = []
            # Find all patterns like "Hispanic (144)"
            import re
            pattern = self._DISTRIBUTION_GROUP  # one pattern for the table and its check (#6543)
            matches = re.findall(pattern, section)
            
            if matches:
                # Format as "Group: count, Group: count"
                group_strs = [f"{group}: {count}" for group, count in matches]
                demographics.append(", ".join(group_strs))
        
        return demographics
    
    def _infer_category_names(self, rows):
        """Infer category names from the distribution data"""
        # Common patterns to identify category types
        category_names = []
        
        if not rows:
            return category_names
        
        # Look at the first row to determine categories
        first_row_data = rows[0][1:] if len(rows[0]) > 1 else []
        
        for i, data in enumerate(first_row_data):
            if isinstance(data, str):
                # Try to infer category type from the data
                data_lower = data.lower()
                if any(term in data_lower for term in ['hispanic', 'asian', 'black', 'white', 'race', 'ethnic']):
                    category_names.append('Race/Ethnicity')
                elif any(term in data_lower for term in ['male', 'female', 'gender', 'sex']):
                    category_names.append('Sex')
                else:
                    category_names.append(f'Category {i+1}')
            else:
                category_names.append(f'Category {i+1}')
        
        return category_names
    
    @staticmethod
    def _has(value):
        """Whether a record value holds anything."""
        if isinstance(value, str):
            return bool(value.strip())
        return value is not None and value != [] and value != {}

    def _text(self, value):
        """A scalar from a record, escaped for HTML; empty for nothing, a blank string included."""
        return html.escape(self._plain(value)) if self._has(value) else ""

    @classmethod
    def _orcid_id(cls, value, bare=False):
        """The ORCID iD that a value is, or None.

        The whole value must be an orcid.org address, or "orcid:" and an iD.
        The iD alone counts only where bare is true: the value of an orcid field.
        """
        if not isinstance(value, str):
            return None
        match = cls._ORCID.fullmatch(value.strip())
        if not match or not (bare or match.group('prefix')):
            return None
        return match.group('id').upper()

    @staticmethod
    def _orcid_link(text, orcid_id):
        """A record's text linked to the ORCID record it names; only the iD reaches the address."""
        return f'<a href="https://orcid.org/{orcid_id}" target="_blank">{html.escape(HumanReadableRenderer._plain(text))}</a>'

    def _scalars(self, *values):
        """Whether every value holds something and none is a list or mapping."""
        return all(self._has(value) and not isinstance(value, (dict, list)) for value in values)

    def _same_name(self, first, second):
        """Whether two names are the same text, apart from case and spacing."""
        if not self._scalars(first, second):
            return False
        return ' '.join(str(first).split()).casefold() == ' '.join(str(second).split()).casefold()

    def _same_id(self, first, second):
        """Whether two identifiers are the same: equal text, or two forms of one ORCID iD."""
        if not self._scalars(first, second):
            return False
        ids = self._orcid_id(str(first), bare=True), self._orcid_id(str(second), bare=True)
        if ids[0] and ids[1]:
            return ids[0] == ids[1]
        return str(first).strip() == str(second).strip()

    @staticmethod
    def _dl(pairs):
        """A definition list from (escaped label, markup) pairs; empty for none."""
        if not pairs:
            return ""
        return "<dl class='nested-dict'>" + "".join(f"<dt>{label}</dt><dd>{inner}</dd>" for label, inner in pairs) + "</dl>"

    def _details_pairs(self, mapping):
        """(escaped label, markup) for each field of a mapping that holds something."""
        pairs = []
        for key, child in mapping.items():
            inner = self._details_html(child, key=key)
            if inner:
                pairs.append((html.escape(self._plain(self._humanize_key(key))), inner))
        return pairs

    def _details_html(self, value, key=None):
        """Any record value as escaped HTML for a table cell, nested where the value is.

        The funding and person tables name a few fields in columns. Everything
        else an entry holds goes through here, so that a table never hides part
        of a record (#6502). Field names and values are escaped. A value that is
        an ORCID is linked (see _orcid_id); any other address is shown as text.
        A boolean reads True or False, as elsewhere on the page.
        """
        if not self._has(value):
            return ""
        if isinstance(value, dict):
            return self._dl(self._details_pairs(value))
        if isinstance(value, list):
            inner = [text for text in (self._details_html(child, key=key) for child in value) if text]
            if not inner:
                return ""
            if not any(isinstance(child, (dict, list)) for child in value):
                return ", ".join(inner)
            return "<ul class='formatted-list'>" + "".join(f"<li>{text}</li>" for text in inner) + "</ul>"
        orcid_id = self._orcid_id(value, bare=(key == 'orcid'))
        if orcid_id:
            return self._orcid_link(value, orcid_id)
        return html.escape(self._plain(value))

    def _cell(self, value):
        """A record value for a table cell: a scalar escaped, a list or mapping laid out."""
        if isinstance(value, (dict, list)):
            return self._details_html(value)
        return self._text(value)

    def _named_parts(self, entry):
        """An organisation or person given as text or as an object: ("Name (id)", markup of its other fields)."""
        if isinstance(entry, dict):
            rest = dict(entry)
            name, ident = rest.pop('name', None), rest.pop('id', None)
            if isinstance(name, (dict, list)) or isinstance(ident, (dict, list)):
                return "", self._details_html(entry)
            label = self._text(name)
            if self._text(ident):
                label = f"{label} ({self._text(ident)})" if label else self._text(ident)
            return label, self._details_html(rest)
        if isinstance(entry, list):
            return "", self._details_html(entry)
        return self._text(entry), ""

    def _named_html(self, value):
        """One or several organisations or people, one per line, the other fields of each beneath it."""
        parts = []
        for entry in (value if isinstance(value, list) else [value]):
            label, extra = self._named_parts(entry)
            if label or extra:
                parts.append(label + extra)
        return "<br>".join(parts)

    def _identifier_html(self, ident, orcid=None):
        """An entry's identifier cell: its id, and its orcid field where that says more. An ORCID is linked."""
        orcid_id = self._orcid_id(orcid, bare=True)
        cells = []
        if self._has(ident):
            ident_orcid = self._orcid_id(ident)
            if ident_orcid is None and orcid_id is not None and self._orcid_id(ident, bare=True) == orcid_id:
                ident_orcid = orcid_id  # an iD alone, which the orcid field confirms
            cells.append(self._orcid_link(ident, ident_orcid) if ident_orcid else self._cell(ident))
            if (ident_orcid is not None and ident_orcid == orcid_id) or self._same_id(ident, orcid):
                orcid = None  # the orcid field repeats the identifier
        if isinstance(orcid, (dict, list)):
            cells.append(self._details_html(orcid, key='orcid'))
        elif self._has(orcid):
            cells.append(self._orcid_link(orcid, orcid_id) if orcid_id else self._text(orcid))
        return "<br>".join(cell for cell in cells if cell)

    def _table(self, columns, rows):
        """A data table from rows of cell markup.

        A column that is empty in every row is left out, except the first. An
        empty cell shows "-", except under Details, where it shows nothing.
        Each cell carries its column name as data-label, which the stylesheet
        prints where it stacks the cells of a row on a narrow screen.
        """
        keep = [index for index in range(len(columns)) if index == 0 or any(row[index] for row in rows)]
        head = "".join(f"<th>{columns[index]}</th>" for index in keep)
        body = "".join(
            "<tr>" + "".join(f'<td data-label="{columns[index]}">{row[index] or self._BLANK_CELLS[index]}</td>'
                             for index in keep) + "</tr>"
            for row in rows)
        return f'<table class="data-table"><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table>'

    def _format_funding_table(self, lst):
        """Funding entries as a table that shows every field, one row per grant.

        Reads the current shape (a grantor given as text and a list of grants,
        D4D_Motivation since #360) and the older one (a grantor object and one
        grant object). Every row of an entry that has a grantor names it, so
        that a row still says who funds it where the stylesheet stacks rows on
        a narrow screen.
        Whatever else the funder entry holds is beneath the grantor in its
        first row, and a grant's other fields are in Details. An entry with no
        grantor is shown under its own name. A grant with no grant_number shows
        its id in that column, and a grant given as text is shown there too.
        """
        rows = []
        for item in lst:
            if not self._has(item):
                continue
            if not isinstance(item, dict):
                rows.append([self._cell(item), "", "", ""])
                continue
            rest = dict(item)
            grantor = rest.pop('grantor', None)
            grants = []
            for key in ('grants', 'grant'):
                value = rest.pop(key, None)
                if isinstance(value, list):
                    grants.extend(value)
                elif self._has(value):
                    grants.append(value)
            grants = [grant for grant in grants if self._has(grant)]
            if not self._has(grantor):
                grantor = rest.pop('name', None)  # the entry's own name stands for a missing grantor
            label, extra = self._named_parts(grantor)
            label = f"<strong>{label}</strong>" if label else ""
            other = self._details_html(rest)
            first = (label or ("" if extra or not other else "-")) + extra + other
            again = label or extra
            for index, grant in enumerate(grants or [None]):
                if isinstance(grant, dict):
                    grant_rest = dict(grant)
                    name = grant_rest.pop('name', None)
                    number = grant_rest.pop('grant_number', None)
                    if not self._has(number):
                        number = grant_rest.pop('id', None)
                    cells = [self._cell(name), self._cell(number), self._details_html(grant_rest)]
                elif isinstance(grant, list):
                    cells = ["", "", self._details_html(grant)]
                else:
                    cells = ["", self._text(grant), ""]
                rows.append([first if index == 0 else again] + cells)

        if not rows:
            return self._format_list_fallback(lst)
        return self._table(self._FUNDING_COLUMNS, rows)

    def _format_author_table(self, lst):
        """People or organisations as a table that shows every field of each entry.

        Name, identifier and affiliation have columns, and whatever else an
        entry holds is in Details. Under a role key (principal_investigator,
        author, creator, contributor) an entry may hold a person. Where that
        person is the entry's own (the entry has no name, or the person has the
        entry's name or id), the person's name, identifier and affiliation fill
        the columns the entry leaves empty, what merely repeats the entry is
        left out, and Details says which role it was. Where the person stands
        for an entry without a name, the Identifier column is the person's (it
        is empty for a person given as text), and an identifier of the entry's
        own stays in Details. Any other role person stays in Details whole,
        and so does a role given as text that names someone else. Names are compared apart from case and
        spacing, so a name written with an initial or a title is another
        person here; identifiers are compared as written, two forms of one
        ORCID iD counting as the same, and no check is made that a shared
        identifier is a real one.
        """
        rows = []
        for item in lst:
            if not self._has(item):
                continue
            if not isinstance(item, dict):
                rows.append([self._cell(item), "", "", ""])
                continue
            rest = dict(item)
            name = rest.pop('name', None)
            if not self._has(name):
                name = None
            ident, role = None, None
            for role_key in self._ROLE_KEYS:
                person = rest.get(role_key)
                if isinstance(person, str):
                    if not person.strip() or not (name is None or self._same_name(name, person)):
                        continue
                    if name is None:
                        name, ident = person, {}  # no identifier is known for a person given as text
                    del rest[role_key]
                elif isinstance(person, dict):
                    stands_for_entry = name is None and self._has(person.get('name'))
                    if not (stands_for_entry or self._same_name(name, person.get('name'))
                            or self._same_id(rest.get('id'), person.get('id'))):
                        continue
                    person = dict(person)
                    if stands_for_entry:
                        name = person.pop('name')
                        ident = {field: person.pop(field) for field in ('id', 'orcid') if self._has(person.get(field))}
                        for field in ('id', 'orcid'):
                            if not self._has(rest.get(field)) or self._same_id(rest.get(field), ident.get(field)):
                                rest.pop(field, None)
                    else:
                        if self._same_name(name, person.get('name')):
                            del person['name']
                        ident = {field: rest.pop(field) for field in ('id', 'orcid') if self._has(rest.get(field))}
                        for field in ('id', 'orcid'):
                            if not self._has(person.get(field)):
                                continue
                            if field not in ident:
                                ident[field] = person.pop(field)
                            elif self._same_id(ident[field], person[field]):
                                del person[field]
                    if not any(self._has(rest.get(field)) for field in ('affiliation', 'affiliations')):
                        for field in ('affiliation', 'affiliations'):
                            if self._has(person.get(field)):
                                rest[field] = person.pop(field)
                    if any(self._has(value) for value in person.values()):
                        rest[role_key] = person
                    else:
                        del rest[role_key]
                else:
                    continue
                role = self._humanize_key(role_key)
                break
            if ident is None:
                ident = {field: rest.pop(field) for field in ('id', 'orcid') if field in rest}
            identifier = self._identifier_html(ident.get('id'), ident.get('orcid'))
            affiliation = "<br>".join(
                text for text in (self._named_html(rest.pop(field))
                                  for field in [key for key in rest if key in ('affiliation', 'affiliations')])
                if text)
            pairs = ([("Role", html.escape(self._plain(role)))] if role else []) + self._details_pairs(rest)
            rows.append([self._cell(name), identifier, affiliation, self._dl(pairs)])

        if not rows:
            return self._format_list_fallback(lst)
        return self._table(self._PERSON_COLUMNS, rows)

    def _format_data_table(self, lst):
        """Format structured data as a compact table"""
        if not lst:
            return ""
        
        dict_items = [item for item in lst if isinstance(item, dict)]
        if not dict_items:
            return self._format_list_fallback(lst)
        
        # Get all unique keys
        all_keys = set()
        for item in dict_items:
            all_keys.update(item.keys())
        
        # Sort keys for consistent column order
        keys = sorted(all_keys, key=str)
        
        # Generate table HTML
        table_html = '<table class="data-table"><thead><tr>'
        for key in keys:
            table_html += f'<th>{html.escape(self._plain(self._humanize_key(key)), quote=False)}</th>'
        table_html += '</tr></thead><tbody>'
        
        for item in dict_items:
            table_html += '<tr>'
            for key in keys:
                value = item.get(key, '')
                formatted_value = self._format_table_cell(value, key=key)
                table_html += f'<td>{formatted_value}</td>'
            table_html += '</tr>'
        
        table_html += '</tbody></table>'
        return table_html
    
    # Fields that should always render with the blue-bar description style
    _DESCRIPTION_FIELDS = {'description', 'response', 'details', 'summary',
                           'abstract', 'rationale', 'justification'}

    def _format_table_cell(self, value, key=None):
        """Format a table cell; a value that holds a mapping or a list is laid out by _nested_cell (#6506).

        Record text (field names and values) is escaped, since the output later
        passes through Jinja's ``|safe`` filter; only the wrapper markup is trusted.
        """
        # Convert None to empty string for HTML table cells
        if value is None:
            return ""
        children = value.values() if isinstance(value, dict) else value if isinstance(value, list) else ()
        if any(isinstance(child, (dict, list)) for child in children):
            return self._nested_cell(value, key)
        elif isinstance(value, dict):
            items = [
                f"<strong>{html.escape(self._plain(self._humanize_key(k)))}:</strong> {html.escape(self._plain(v))}"
                for k, v in value.items()
            ]
            return "<br>".join(items)
        elif isinstance(value, list):
            return ", ".join(html.escape(self._plain(v)) for v in value)
        elif isinstance(value, str):
            escaped = html.escape(self._plain(value))
            # Always wrap description-type fields with blue-bar styling
            if key and str(key).lower() in self._DESCRIPTION_FIELDS:
                return f'<div class="long-description">{escaped}</div>' if value else ""
            if len(value) > 80:
                return f'<div class="long-description">{escaped}</div>'
            return escaped
        else:
            return html.escape(self._plain(value))
    
    def _format_list_fallback(self, lst):
        """Fallback formatting for non-tabular lists"""
        items = []
        for item in lst:
            formatted_item = self.format_value(item)
            items.append(f"<li>{formatted_item}</li>")
        return f"<ul class='formatted-list'>{''.join(items)}</ul>"
    
    def _format_string(self, s, key=""):
        """Format string with proper emphasis and links; record text is escaped (#6520)"""
        # Return empty string for None or empty string (no "Not specified" message)
        if not s or s is None:
            return ""
        s = self._plain(s)  # a built-in string, whatever type of text the caller holds (#6520)
        # Handle URLs: only the address a value starts with is linked, and text after it stays text (#6543)
        if s.startswith(('http://', 'https://', 'doi:')):
            address, rest = self._leading_address(s)
            if address:
                url = f"https://doi.org/{address[4:]}" if address.startswith('doi:') else address
                return (f'<a href="{html.escape(url)}" target="_blank">{html.escape(address, quote=False)}</a>'
                        + html.escape(rest, quote=False))

        # Always wrap description-type fields with blue-bar styling
        if key and str(key).lower() in self._DESCRIPTION_FIELDS:
            return f'<div class="long-description">{html.escape(s, quote=False)}</div>'

        # Wrap other long strings
        if len(s) > 80:
            return f'<div class="long-description">{html.escape(s, quote=False)}</div>'

        return html.escape(s, quote=False)
    
    def _format_number(self, n):
        """Format numbers with appropriate units and separators"""
        if isinstance(n, int) and n > 1000:
            # Add thousand separators for large numbers
            return html.escape(self._plain(f"{n:,}"), quote=False)
        return html.escape(self._plain(n), quote=False)
    
    # Curated human-readable labels for D4D field names
    FIELD_LABEL_MAP = {
        'is_deidentified': 'Deidentification',
        'ip_restrictions': 'Intellectual Property Restrictions',
        'is_tabular': 'Tabular Data',
        'is_sample': 'Sample',
        'is_random': 'Random Sampling',
        'is_representative': 'Representative Sample',
        'addressing_gaps': 'Research Gaps Addressed',
        'known_biases': 'Known Biases',
        'known_limitations': 'Known Limitations',
        'confidential_elements': 'Confidential Elements',
        'content_warnings': 'Content Warnings',
        'sensitive_elements': 'Sensitive Elements',
        'subpopulations': 'Subpopulations',
        'acquisition_methods': 'Acquisition Methods',
        'collection_mechanisms': 'Collection Mechanisms',
        'collection_timeframes': 'Collection Timeframes',
        'data_collectors': 'Data Collectors',
        'missing_data_documentation': 'Missing Data Documentation',
        'raw_data_sources': 'Raw Data Sources',
        'raw_sources': 'Raw Sources',
        'labeling_strategies': 'Labeling Strategies',
        'annotation_analyses': 'Annotation Analyses',
        'machine_annotation_tools': 'Machine Annotation Tools',
        'cleaning_strategies': 'Cleaning Strategies',
        'preprocessing_strategies': 'Preprocessing Strategies',
        'imputation_protocols': 'Imputation Protocols',
        'existing_uses': 'Existing Uses',
        'use_repository': 'Use Repository',
        'other_tasks': 'Other Tasks',
        'discouraged_uses': 'Discouraged Uses',
        'prohibited_uses': 'Prohibited Uses',
        'intended_uses': 'Intended Uses',
        'future_use_impacts': 'Future Use Impacts',
        'distribution_formats': 'Distribution Formats',
        'distribution_dates': 'Distribution Dates',
        'license_and_use_terms': 'License and Use Terms',
        'regulatory_restrictions': 'Regulatory Restrictions',
        'version_access': 'Version Access',
        'extension_mechanism': 'Extension Mechanism',
        'ethical_reviews': 'Ethical Reviews',
        'data_protection_impacts': 'Data Protection Impact Assessments',
        'human_subject_research': 'Human Subject Research',
        'informed_consent': 'Informed Consent',
        'at_risk_populations': 'At-Risk Populations',
        'participant_privacy': 'Participant Privacy',
        'participant_compensation': 'Participant Compensation',
        'sampling_strategies': 'Sampling Strategies',
        'related_datasets': 'Related Datasets',
        'parent_datasets': 'Parent Datasets',
        'external_resources': 'External Resources',
        'retention_limit': 'Retention Limit',
        'conforms_to': 'Conforms To',
        'conforms_to_schema': 'Schema Conformance',
        'conforms_to_class': 'Class Conformance',
        'was_derived_from': 'Derived From',
        'same_as': 'Same As',
        'last_updated_on': 'Last Updated',
        'created_on': 'Date Created',
        'download_url': 'Download URL',
        'file_collections': 'File Collections',
        'distributions': 'Distributions',
        'source_description': 'Source Description',
    }

    def _humanize_key(self, key):
        """Convert key names to human-readable labels (plain text: whoever lays a label out escapes it)"""
        # Check curated label map first (exact match on original key)
        if key in self.FIELD_LABEL_MAP:
            return self.FIELD_LABEL_MAP[key]

        # Convert snake_case and camelCase to Title Case (a key that is not text is shown as text)
        key = str(key).replace('_', ' ').replace('-', ' ')

        # Handle common abbreviations and terms
        replacements = {
            'id': 'ID',
            'url': 'URL',
            'uri': 'URI',
            'doi': 'DOI',
            'orcid': 'ORCID',
            'api': 'API',
            'ai': 'AI',
            'ml': 'ML',
            'nih': 'NIH',
            'irb': 'IRB',
            'phi': 'PHI',
            'pii': 'PII',
        }

        words = key.split()
        for i, word in enumerate(words):
            if word.lower() in replacements:
                words[i] = replacements[word.lower()]
            else:
                words[i] = word.capitalize()

        return ' '.join(words)

    @staticmethod
    def _plain(value):
        """The text of a value as a built-in string.

        str() may hand back another type of text (markupsafe.Markup, say, or what a __str__
        of the caller's returns), and html.escape leaves such text as it is. Every value and
        every label that this class escapes goes through here first (#6520); text it has made
        itself from such a string (the text and the target of a link) is escaped directly.
        """
        return str.__str__(str(value))

    def _formats_values_itself(self):
        """Whether a subclass has its own format_value.

        The page template calls format_item, which gives a list its table by its slot name.
        A class that formats values itself lays lists out its own way, and did so for every
        item before issue 6502 (the Standards Explorer builder in scripts/adhoc is one): it
        keeps doing so, and gets no table from here. It inherits what the page lays out: where
        categorize_data shows what the renderer before issue 6502 left out or stopped on (a
        resources value that is not a list, entries of that list that are not mappings, a key
        that is not text), such a class is handed those values too.
        """
        return type(self).format_value is not HumanReadableRenderer.format_value
    
    def _extract_title_from_data(self, data, fallback_title):
        """Extract the actual dataset title from YAML data"""
        if isinstance(data, dict):
            # Look for DatasetCollection.resources[].title
            if "DatasetCollection" in data:
                collection = data["DatasetCollection"]
                if isinstance(collection, dict) and "resources" in collection:
                    resources = collection["resources"]
                    if isinstance(resources, list) and len(resources) > 0:
                        # Use the first resource's title
                        first_resource = resources[0]
                        if isinstance(first_resource, dict) and "title" in first_resource:
                            title = first_resource["title"]
                            if title and isinstance(title, str):
                                return html.escape(self._plain(title).strip(), quote=False)  # record text
        
        # Fallback to filename-based title with underscores replaced by spaces
        return fallback_title.replace('_', ' ')
    
    def render_to_html(self, data, title, css_file="datasheet-common.css",
                       provenance=None, unverified=None):
        """Render data to human-readable HTML using external CSS.

        Record text is escaped wherever this class formats it: values, the labels of keys, and
        a title taken from the record (#6520). The title given by the caller (its underscores
        become spaces) and the rows of provenance and unverified are inserted as given: the
        caller passes text that is safe in HTML. render_yaml_file escapes what it passes; the
        Standards Explorer builder in scripts/adhoc escapes its own. A label is what
        _humanize_key returns, escaped here: a subclass returns plain text from it.
        """
        
        # Extract actual title from data, fall back to filename-based title
        actual_title = self._extract_title_from_data(data, title)
        
        categorized_data = self.categorize_data(data)
        
        # HTML template for human-readable display using external CSS
        template_str = """
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <link rel="stylesheet" href="{{ css_file }}">
    <style>
        /* A section hides what lies past its right edge, so a wide table scrolls, and long words wrap where it cannot
           (#6506). On paper a column of a table with at most five keeps room for ordinary words. In the page and not in the
           stylesheet: the site serves its own copy of that file, and a change to that copy starts a publication outside
           the site (#6488). */
        .item-value { overflow-x: auto; }
        .nested-cell { min-width: min(20rem, 50vw); overflow-wrap: anywhere; }
        .nested-cell .formatted-list { margin: 0; padding-left: 1.1rem; }
        .nested-cell div > div { padding-left: 1.1rem; }
        .provenance td { overflow-wrap: anywhere; }
        @media print, (max-width: 480px) { .data-table td { overflow-wrap: anywhere; } }
        @media print { .data-table:not(:has(th:nth-child(6))) td { min-width: 5rem; } }
        @media print { .item-value { overflow: visible; } .nested-cell { min-width: 0; } }
        @media (prefers-color-scheme: dark) { .item-value { scrollbar-color: #777 #2d2d2d; } }
    </style>
    <title>{{ title }} - Datasheet for Dataset</title>
</head>
<body>
    <div class="header">
        <h1>{{ title }}</h1>
        <p class="subtitle">Datasheet for Dataset - Human Readable Format</p>
    </div>
    
    {% if categorized_data %}
        {% for section_name, items in categorized_data.items() %}
            {% if items %}
            <div class="section">
                <div class="section-header">
                    <span class="section-icon">{{ sections[section_name].icon }}</span>
                    <div>
                        <h2 class="section-title">{{ sections[section_name].title }}</h2>
                        <p class="section-description">{{ sections[section_name].description }}</p>
                    </div>
                </div>
                <div class="section-content">
                    {% for item in items %}
                    <div class="data-item">
                        {% if item.context %}
                        <div class="item-context">{{ item.context }}</div>
                        {% endif %}
                        <label class="item-label optional-field">
                            {{ humanize_key(item.key)|text }}
                        </label>
                        <div class="item-value">{{ format_item(item.key, item.value)|safe }}</div>
                    </div>
                    {% endfor %}
                </div>
            </div>
            {% endif %}
        {% endfor %}
    {% else %}
        <div class="section">
            <div class="section-content">
                <p><em>No data available to display.</em></p>
            </div>
        </div>
    {% endif %}
    
    {% if provenance %}
    <div class="section">
        <div class="section-header">How this datasheet was generated</div>
        <div class="section-content">
            <p>This record was produced by an automated pipeline. The fields
            below come from its provenance record, which is kept as a separate
            file because embedding it would not validate against the schema.</p>
            <table class="provenance">
            {% for label, value in provenance %}
                <tr><th>{{ label }}</th><td>{{ value }}</td></tr>
            {% endfor %}
            </table>
            {% if unverified %}
            <p><strong>Recorded but not observed.</strong> The run states these
            values and nothing measured them, so they are reported rather than
            relied on:</p>
            <ul>
            {% for field, reason in unverified %}
                <li><code>{{ field }}</code> — {{ reason }}</li>
            {% endfor %}
            </ul>
            {% endif %}
        </div>
    </div>
    {% endif %}

    <div class="timestamp">
        Generated on {{ timestamp }} using Datasheets for Datasets
    </div>
</body>
</html>
"""
        
        # Create Jinja2 environment with custom functions
        env = Environment()
        env.globals['humanize_key'] = self._humanize_key
        env.globals['format_value'] = self.format_value
        env.globals['format_item'] = self.format_item
        env.filters['text'] = lambda value: html.escape(self._plain(value), quote=False)
        
        template = env.from_string(template_str)
        
        return template.render(
            title=actual_title,
            categorized_data=categorized_data,
            sections=self.d4d_sections,
            css_file=css_file,
            provenance=provenance,
            unverified=unverified,
            timestamp=datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        )

    @staticmethod
    def _leading_address(s):
        """The address a linked value starts with, and the text after it (#6543).

        A value without white space is an address as a whole, as before, whatever it ends
        with. In a value with white space the address ends at the first white space; a
        comma, semicolon or full stop that ends it is text, and so is a closing parenthesis
        at its end while the address holds more closing than opening parentheses (they are
        counted, not matched); and an address that is nothing but a scheme or "doi:" is no
        address, so the value is shown as text.
        """
        parts = s.split(None, 1)
        if parts == [s]:
            return s, ''
        address = parts[0].rstrip(',;.')
        while address.endswith(')') and address.count(')') > address.count('('):
            address = address[:-1].rstrip(',;.')
        if address in ('http://', 'https://', 'doi:'):
            return '', s
        return address, s[len(address):]

    _DISTRIBUTION_GROUP = re.compile(r'(\w+(?:\s+\w+)*)\s*\((\d+)\)')

    def _distribution_keeps_all_text(self, lst):
        """Whether the distribution table shows all of a list's text (#6543).

        The table keeps "group (number)" pairs only, so a list qualifies when every item
        that holds text is text with a colon and the part after its colon holds nothing
        but such pairs, white space and separators. Any other list is shown as the list
        it is.
        """
        for item in lst:
            if item is None or (isinstance(item, str) and not item.strip()):
                continue  # the table skips it and loses nothing
            if not isinstance(item, str) or ':' not in item:
                return False
            data_part = self._plain(item).split(':', 1)[1]
            if re.sub(r'[\s,.;]', '', self._DISTRIBUTION_GROUP.sub('', data_part)):
                return False
        return True

    def _nested_cell(self, value, key=None):
        """A generic table cell whose value holds a mapping or a list, laid out and not printed as Python text (#6506).

        The page template gives such a cell a width that can be read and lets its long words wrap.
        """
        inner = self._nested_lines(value, key)
        return f'<div class="nested-cell">{inner}</div>' if inner else ""

    def _nested_lines(self, value, key=None):
        """A mapping as one labelled line per field, a list of entries as a list, anything else as in Details.

        More compact than the definition lists of _details_html, as a cell of the generic table may hold
        dozens of entries. A mapping inside a mapping is lines inside a line, which the page indents. Plain values
        are joined with commas, unless one of them holds a comma: they are then a list too. A field that holds
        nothing is left out, as in Details; text is escaped there or here.
        """
        if isinstance(value, dict):
            lines = [(self._humanize_key(name), self._nested_lines(child, name)) for name, child in value.items()]
            return "".join(f"<div><strong>{html.escape(self._plain(label))}:</strong> {inner}</div>"
                           for label, inner in lines if inner)
        if isinstance(value, list) and any(isinstance(child, (dict, list)) or ',' in self._plain(child) for child in value):
            entries = [entry for entry in (self._nested_lines(child, key) for child in value) if entry]
            return ("<ul class='formatted-list'>" + "".join(f"<li>{entry}</li>" for entry in entries) + "</ul>"
                    if entries else "")
        return self._details_html(value, key=key)


def get_default_css_source():
    """Return the canonical stylesheet path for human-readable HTML output."""
    return Path(__file__).with_name("datasheet-common.css")



def provenance_for(record_path):
    """The generation provenance beside a datasheet, ready to render (#505).

    Camille Nebeker's review asked whether a metadata record exists for the
    generation process — input docs, model, parameters, reproducibility
    context. It does, and has since #353: every run writes one. The review's
    other instinct was right too, that appending it to the D4D might break
    LinkML, which is exactly why it is a separate file.

    So the gap was never capture. It was that a reviewer reading a datasheet
    had no way to reach it: a sibling directory, a filename they have no reason
    to guess, and a run-label scheme they would have to already know.

    Returns (rows, unverified) or (None, None) when no record is found — an
    absent record is reported by omitting the section rather than by rendering
    an empty one, because a datasheet with no provenance and one whose
    provenance failed to load should not look alike.
    """
    import yaml as _yaml

    record = Path(record_path)
    # A datasheet lives in {method}/{label}/{P}_d4d.yaml; its provenance lives
    # in {method}_core/{label}/{P}_provenance.yaml.
    stem = record.stem.replace("_d4d_core", "").replace("_d4d", "")
    label_dir = record.parent
    method_dir = label_dir.parent
    core = method_dir.parent / (method_dir.name.removesuffix("_core") + "_core")
    candidate = label_dir / f"{stem}_provenance.yaml"
    if not candidate.exists():
        candidate = core / label_dir.name / f"{stem}_provenance.yaml"
    if not candidate.exists():
        return None, None
    try:
        data = _yaml.safe_load(candidate.read_text(encoding="utf-8")) or {}
    except Exception:                                        # noqa: BLE001
        return None, None

    model = data.get("model") or {}
    inputs = data.get("inputs") or {}
    schema = data.get("schema") or {}
    prompts = data.get("prompts") or {}
    run = data.get("run") or {}

    rows = [
        ("Generated", data.get("record_generated_at")),
        ("Run label", run.get("label")),
        ("Provenance mode", data.get("record_mode")),
        ("Model", model.get("model")),
        ("Runtime", model.get("agent_runtime")),
        ("Provider", model.get("provider")),
        ("Temperature", model.get("temperature")),
        ("Reasoning effort", model.get("reasoning_effort")),
        ("Input bundle", inputs.get("bundle_path")),
        ("Input bundle md5", inputs.get("bundle_md5")),
        ("Source manifest", (inputs.get("source_manifest") or {}).get("path")),
        ("Schema digest", schema.get("digest_md5")),
        ("Prompt files", ", ".join(
            f.get("path", "") for f in (prompts.get("files") or [])) or None),
        ("Validated", (data.get("validation") or {}).get("passed")),
        ("Provenance record", str(candidate)),
    ]
    rows = [(k, v) for k, v in rows if v not in (None, "", [])]

    unverified = [(e.get("field"), e.get("reason"))
                  for e in (data.get("unverified") or [])
                  if isinstance(e, dict) and e.get("field")]
    return rows, unverified

def render_yaml_file(input_file, output_file):
    """Render a single YAML file to a single HTML file and copy the stylesheet."""
    input_path = Path(input_file)
    output_path = Path(output_file)

    renderer = HumanReadableRenderer()

    with open(input_path, 'r', encoding='utf-8-sig') as f:
        data = yaml.safe_load(f)

    if not data:
        raise ValueError(f"No data found in {input_path}")

    base_name = input_path.stem
    if base_name.endswith('_data'):
        base_name = base_name[:-5]

    output_path.parent.mkdir(parents=True, exist_ok=True)

    css_name = "datasheet-common.css"
    rows, unverified = provenance_for(input_path)
    # render_to_html inserts its title and these rows as given, so they are escaped here (#6520)
    def safe(text):
        return html.escape(HumanReadableRenderer._plain(text), quote=False)
    rows = [(safe(label), safe(value)) for label, value in rows] if rows else rows
    unverified = [(safe(field), safe(reason)) for field, reason in unverified] if unverified else unverified
    html_content = renderer.render_to_html(data, safe(base_name), css_file=css_name,
                                           provenance=rows,
                                           unverified=unverified)

    with open(output_path, 'w', encoding='utf-8') as f:
        f.write(html_content)

    css_source = get_default_css_source()
    css_destination = output_path.parent / css_name
    if css_source.exists() and css_source.resolve() != css_destination.resolve():
        shutil.copy2(css_source, css_destination)

    return output_path

def process_yaml_file(file_path, output_dir):
    """Process a YAML file and generate human-readable HTML"""
    base_name = Path(file_path).stem
    if base_name.endswith('_data'):
        base_name = base_name[:-5]

    output_path = Path(output_dir) / f"{base_name}_human_readable.html"

    try:
        rendered_path = render_yaml_file(file_path, output_path)
    except ValueError as e:
        print(e)
        return False

    print(f"Generated human-readable HTML: {rendered_path}")
    return True


def main():
    """Render caller-selected files through the installed CLI."""
    from data_sheets_schema.cli import cli
    cli()


if __name__ == "__main__":
    main()
