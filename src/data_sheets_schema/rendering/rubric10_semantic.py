#!/usr/bin/env python3
"""
Render rubric10-semantic evaluation JSON files to HTML
"""
import json
from html import escape
from pathlib import Path
from data_sheets_schema.semantic_comparison import ScoreBases, score_bases
from data_sheets_schema.rendering.normalization import for_rendering


def _text(value):
    """Display source values as text, including legacy lists of fields."""
    if isinstance(value, (list, tuple)):
        return ", ".join(_text(item) for item in value)
    return escape(str(value))


def _source_label(source_path):
    """Keep repository provenance without exposing an external absolute path."""
    path = Path(source_path)
    try:
        return path.resolve().relative_to(Path(__file__).resolve().parents[3]).as_posix()
    except ValueError:
        return path.name


def _sub_element(sub, name):
    """Normalize old layouts without dropping current evidence or qualifications."""
    return {
        **sub,
        "name": name,
        "fields": sub.get("fields_found", sub.get("fields", sub.get("field", []))),
        "score": sub.get("score", 0),
        "rationale": sub.get("rationale", "N/A"),
        "semantic_notes": sub.get("semantic_note", sub.get("semantic_notes", "")),
    }


def generate_evaluation_html(eval_data, output_path, *, source_path=None):
    """Generate HTML from evaluation JSON data"""

    eval_data = for_rendering(eval_data)
    model = eval_data.get("model") or {}
    metadata = eval_data.get("evaluation_metadata") or {
        "dataset_id": eval_data.get("project", "Unknown"),
        "method": eval_data.get("method", "Unknown"),
        "evaluator": model.get("name", "Unknown"),
        "rubric_type": eval_data.get("rubric", "rubric10"),
        "temperature": model.get("temperature", "N/A"),
        "evaluation_timestamp": eval_data.get("evaluation_timestamp", "Unknown"),
    }
    element_scores = eval_data.get("element_scores", eval_data.get("elements", []))
    semantic = eval_data.get("semantic_analysis", {})
    assessment = eval_data.get("assessment", {})
    semantic.setdefault("strengths", assessment.get("strengths", []))
    semantic.setdefault("weaknesses", assessment.get("weaknesses", []))
    recommendations = eval_data.get("recommendations", assessment.get("recommendations", {}))
    temperature = metadata.get("temperature", model.get("temperature", "N/A"))
    temperature = "Not exposed" if temperature is None else temperature
    header_details = [
        ("Record Label", eval_data.get("label", metadata.get("label"))),
        ("Instrument ID", eval_data.get("instrument_id", metadata.get("instrument_id"))),
        ("Evaluation JSON", _source_label(source_path) if source_path is not None else None),
        ("Temperature Note", metadata.get("temperature_note", model.get("temperature_note"))),
    ]
    extra_metadata = "".join(
        f'<div class="metadata-item"><div class="metadata-label">{label}</div>'
        f'<div class="metadata-value">{_text(value)}</div></div>'
        for label, value in header_details if value is not None
    )

    bases = score_bases(eval_data, 50)
    fixed_label, adjusted_label = bases.labels()

    # Start HTML
    html = f"""<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Rubric10-Semantic Evaluation: {_text(metadata.get('dataset_id', 'Unknown'))}</title>
    <style>
        * {{
            margin: 0;
            padding: 0;
            box-sizing: border-box;
        }}

        body {{
            font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, 'Helvetica Neue', Arial, sans-serif;
            line-height: 1.6;
            color: #333;
            background: #f5f5f5;
            padding: 20px;
        }}

        .container {{
            max-width: 1200px;
            margin: 0 auto;
            background: white;
            padding: 40px;
            border-radius: 8px;
            box-shadow: 0 2px 8px rgba(0,0,0,0.1);
        }}

        h1 {{
            color: #1a1a1a;
            margin-bottom: 10px;
            font-size: 2em;
        }}

        h2 {{
            color: #2c3e50;
            margin-top: 30px;
            margin-bottom: 15px;
            padding-bottom: 8px;
            border-bottom: 2px solid #3498db;
        }}

        h3 {{
            color: #34495e;
            margin-top: 20px;
            margin-bottom: 10px;
        }}

        .metadata {{
            background: #f8f9fa;
            padding: 20px;
            border-radius: 6px;
            margin-bottom: 30px;
            border-left: 4px solid #3498db;
        }}

        .metadata-grid {{
            display: grid;
            grid-template-columns: repeat(auto-fit, minmax(250px, 1fr));
            gap: 15px;
        }}

        .metadata-item {{
            display: flex;
            flex-direction: column;
        }}

        .metadata-label {{
            font-size: 0.85em;
            color: #7f8c8d;
            margin-bottom: 4px;
        }}

        .metadata-value {{
            font-weight: 500;
            color: #2c3e50;
            overflow-wrap: anywhere;
        }}

        .score-card {{
            background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
            color: white;
            padding: 30px;
            border-radius: 8px;
            text-align: center;
            margin-bottom: 30px;
        }}

        .score-large {{
            font-size: 3em;
            font-weight: bold;
            margin-bottom: 10px;
        }}

        .score-subtitle {{
            font-size: 1.2em;
            opacity: 0.9;
        }}

        .element {{
            background: #fff;
            border: 1px solid #e1e8ed;
            border-radius: 6px;
            margin-bottom: 20px;
            overflow: hidden;
        }}

        .element-header {{
            background: #f8f9fa;
            padding: 15px 20px;
            border-bottom: 1px solid #e1e8ed;
            display: flex;
            justify-content: space-between;
            align-items: center;
        }}

        .element-title {{
            font-weight: 600;
            color: #2c3e50;
        }}

        .element-score {{
            font-size: 1.1em;
            font-weight: bold;
            padding: 5px 15px;
            border-radius: 20px;
            background: #ecf0f1;
        }}

        .score-high {{ background: #2ecc71; color: white; }}
        .score-medium {{ background: #f39c12; color: white; }}
        .score-low {{ background: #e74c3c; color: white; }}

        .sub-element {{
            padding: 15px 20px;
            border-bottom: 1px solid #f1f3f5;
        }}

        .sub-element:last-child {{
            border-bottom: none;
        }}

        .sub-element-name {{
            font-weight: 500;
            color: #34495e;
            margin-bottom: 8px;
        }}

        .sub-element-score {{
            display: inline-block;
            padding: 2px 8px;
            border-radius: 3px;
            font-size: 0.85em;
            font-weight: 600;
            margin-left: 10px;
        }}

        .score-1 {{ background: #2ecc71; color: white; }}
        .score-0 {{ background: #e74c3c; color: white; }}

        .detail {{
            margin-top: 8px;
            padding: 10px;
            background: #f8f9fa;
            border-radius: 4px;
            font-size: 0.9em;
        }}

        .detail-label {{
            font-weight: 600;
            color: #7f8c8d;
            margin-right: 5px;
        }}

        .semantic-section {{
            background: #fff3cd;
            border: 1px solid #ffc107;
            border-radius: 6px;
            padding: 20px;
            margin-bottom: 20px;
        }}

        .validation-grid {{
            display: grid;
            grid-template-columns: repeat(auto-fit, minmax(200px, 1fr));
            gap: 15px;
            margin-top: 15px;
        }}

        .validation-item {{
            background: white;
            padding: 12px;
            border-radius: 4px;
            border-left: 3px solid #3498db;
        }}

        .gap-list {{
            list-style: none;
            padding: 0;
        }}

        .gap-item {{
            padding: 10px;
            margin-bottom: 8px;
            background: #f8f9fa;
            border-radius: 4px;
            border-left: 3px solid #e74c3c;
        }}

        .gap-item.medium {{
            border-left-color: #f39c12;
        }}

        .gap-item.low {{
            border-left-color: #95a5a6;
        }}

        .strength {{
            background: #d4edda;
            border-left-color: #28a745;
        }}

        .weakness {{
            background: #f8d7da;
            border-left-color: #dc3545;
        }}

        .recommendation-section {{
            margin-top: 20px;
        }}

        .recommendation-item {{
            padding: 12px;
            margin-bottom: 10px;
            background: #e7f3ff;
            border-radius: 4px;
            border-left: 3px solid #2196f3;
        }}

        .recommendation-item.critical {{
            background: #fee;
            border-left-color: #e74c3c;
        }}

        .recommendation-item.important {{
            background: #fff3cd;
            border-left-color: #ffc107;
        }}

        .timestamp {{
            text-align: center;
            margin-top: 40px;
            padding-top: 20px;
            border-top: 1px solid #e1e8ed;
            color: #7f8c8d;
            font-size: 0.9em;
        }}

        .badge {{
            display: inline-block;
            padding: 3px 8px;
            border-radius: 3px;
            font-size: 0.8em;
            font-weight: 600;
            margin-left: 8px;
        }}

        .badge-success {{ background: #d4edda; color: #155724; }}
        .badge-warning {{ background: #fff3cd; color: #856404; }}
        .badge-danger {{ background: #f8d7da; color: #721c24; }}
    </style>
</head>
<body>
    <div class="container">
        <h1>Rubric10-Semantic Evaluation Report</h1>
        <div class="metadata">
            <div class="metadata-grid">
                <div class="metadata-item">
                    <div class="metadata-label">Dataset</div>
                    <div class="metadata-value">{_text(metadata.get('dataset_id', 'Unknown'))}</div>
                </div>
                <div class="metadata-item">
                    <div class="metadata-label">Generation Method</div>
                    <div class="metadata-value">{_text(metadata.get('method', 'Unknown'))}</div>
                </div>
                <div class="metadata-item">
                    <div class="metadata-label">Evaluator</div>
                    <div class="metadata-value">{_text(metadata.get('evaluator', 'Unknown'))}</div>
                </div>
                <div class="metadata-item">
                    <div class="metadata-label">Rubric Type</div>
                    <div class="metadata-value">{_text(metadata.get('rubric_type', 'Unknown'))}</div>
                </div>
                <div class="metadata-item">
                    <div class="metadata-label">Temperature</div>
                    <div class="metadata-value">{_text(temperature)}</div>
                </div>
                <div class="metadata-item">
                    <div class="metadata-label">Evaluation Date</div>
                    <div class="metadata-value">{_text(metadata.get('evaluation_timestamp', 'Unknown'))}</div>
                </div>
                {extra_metadata}
            </div>
        </div>

        <div class="score-card">
            <div class="score-large">{fixed_label}</div>
            <div class="score-subtitle">{adjusted_label}</div>
            <p>Compare excluded items as well as denominators. Neither percentage alone establishes a quality difference.</p>
        </div>
"""

    # Add element scores
    html += """
        <h2>Element Scores</h2>
"""

    # Handle both list and dict formats for element_scores
    if isinstance(element_scores, dict):
        # Convert dict to list format
        element_list = []
        for key, value in sorted(element_scores.items()):
            if isinstance(value, dict):
                # Extract element number from key
                elem_num = key.split('_')[1] if '_' in key else '0'

                # Convert sub_elements to sub_element_scores format
                sub_element_scores = []
                if 'sub_elements' in value:
                    # Format with nested sub_elements dict
                    for sub_key, sub_value in sorted(value['sub_elements'].items()):
                        if isinstance(sub_value, dict):
                            # Extract sub-element name from key (e.g., "1.1_persistent_identifier" -> "Persistent Identifier")
                            sub_name = sub_key.split('_', 1)[1].replace('_', ' ').title() if '_' in sub_key else sub_key.replace('_', ' ').title()

                            sub_element_scores.append(_sub_element(sub_value, sub_name))

                element_list.append({
                    'element_id': elem_num,
                    'element_name': value.get('element_name', value.get('name', key.replace('_', ' ').title())),
                    'element_score': value.get('element_score', value.get('score', 0)),
                    'element_max_score': value.get('max_score', 5),
                    'element_percentage': value.get('element_score_percentage', value.get('percentage', 0)),
                    'sub_element_scores': sub_element_scores
                })
            else:
                # Value is just a number
                element_list.append({
                    'element_id': key.split('_')[1] if '_' in key else '0',
                    'element_name': key.replace('_', ' ').title(),
                    'element_score': value,
                    'element_max_score': 5,
                    'element_percentage': (value / 5) * 100,
                    'sub_element_scores': []
                })
        element_scores = element_list

    # Also handle array format elements that have sub_elements instead of sub_element_scores
    for element in element_scores:
        element.setdefault('element_id', element.get('id'))
        element.setdefault('element_name', element.get('name'))
        element.setdefault('element_max_score', element.get('element_max', 5))
        # If element has sub_elements but empty sub_element_scores, convert it
        if 'sub_elements' in element and not element.get('sub_element_scores'):
            sub_elem = element['sub_elements']
            converted_subs = []

            if isinstance(sub_elem, list):
                # Format: sub_elements is an array
                for sub in sub_elem:
                    if isinstance(sub, dict):
                        converted_subs.append(_sub_element(sub, sub.get('name', '')))
            elif isinstance(sub_elem, dict):
                # Already handled in dict conversion above, but check again for hybrid formats
                for sub_key, sub_value in sorted(sub_elem.items()):
                    if isinstance(sub_value, dict):
                        sub_name = sub_key.split('_', 1)[1].replace('_', ' ').title() if '_' in sub_key else sub_key.replace('_', ' ').title()
                        converted_subs.append(_sub_element(sub_value, sub_name))

            element['sub_element_scores'] = converted_subs

    for element in element_scores:
        elem_score = element.get('element_score', 0)
        elem_max = element.get('element_max_score', 5)
        element_bases = ScoreBases(elem_score, 5, elem_max)
        elem_pct = element_bases.adjusted_percentage
        fixed_element, adjusted_element = element_bases.labels()

        # Determine score class
        if elem_pct is None:
            score_class = "score-na"
        elif elem_pct >= 80:
            score_class = "score-high"
        elif elem_pct >= 50:
            score_class = "score-medium"
        else:
            score_class = "score-low"

        html += f"""
        <div class="element">
            <div class="element-header">
                <div class="element-title">Element {_text(element.get('element_id'))}: {_text(element.get('element_name'))}</div>
                <div class="element-score {score_class}">{fixed_element}<br>{adjusted_element}</div>
            </div>
"""

        # Add sub-elements
        for raw_sub in element.get('sub_element_scores', []):
            sub = _sub_element(raw_sub, raw_sub.get('name', ''))
            score = sub.get('score', 0)
            score_class = f"score-{score}"
            score_label = "N/A (excluded)" if score is None else f"{score}/1"
            fields = sub.get('fields', [])
            if isinstance(fields, str):
                fields = [fields]

            html += f"""
            <div class="sub-element">
                <div class="sub-element-name">
                    {_text(sub.get('name'))}
                    <span class="sub-element-score {score_class}">{score_label}</span>
                </div>
                <div class="detail">
                    <span class="detail-label">Fields:</span> {_text(fields)}
                </div>
                <div class="detail">
                    <span class="detail-label">{'Evidence' if 'evidence' in sub else 'Rationale'}:</span> {_text(sub.get('evidence', sub.get('rationale', 'N/A')))}
                </div>
"""

            for key, label in (("quality_note", "Quality Note"),
                               ("applicability_status", "Applicability Status"),
                               ("applicability_evidence", "Applicability Evidence")):
                if key in sub:
                    html += f"""
                <div class="detail">
                    <span class="detail-label">{label}:</span> {_text(sub[key])}
                </div>
"""

            if sub.get('semantic_notes'):
                html += f"""
                <div class="detail">
                    <span class="detail-label">Semantic Notes:</span> {_text(sub.get('semantic_notes'))}
                </div>
"""

            html += """
            </div>
"""

        html += """
        </div>
"""

    # Add semantic analysis
    html += """
        <h2>Semantic Analysis</h2>
"""

    # Current semantic issue records, alongside the older semantic sections.
    if semantic.get("issues_detected"):
        html += "<h3>Issues Detected</h3>\n"
        for issue in semantic["issues_detected"]:
            html += '<div class="semantic-issue">\n'
            if isinstance(issue, dict):
                details = (
                    ("Type", issue.get("type")),
                    ("Severity", issue.get("severity")),
                    ("Field(s)", issue.get("field", issue.get("fields_involved", issue.get("fields")))),
                    ("Description", issue.get("description")),
                    ("Recommendation", issue.get("recommendation", issue.get("recommendations"))),
                )
                for label, value in details:
                    if value is not None:
                        html += (f'<div class="detail"><span class="detail-label">{label}:</span> '
                                 f'{_text(value)}</div>\n')
            else:
                html += f"<p>{_text(issue)}</p>\n"
            html += "</div>\n"

    # Identifier validation
    if 'identifier_validation' in semantic:
        id_val = semantic['identifier_validation']
        html += """
        <div class="semantic-section">
            <h3>Identifier Validation</h3>
            <div class="validation-grid">
"""
        for key, value in id_val.items():
            if isinstance(value, str):
                html += f"""
                <div class="validation-item">
                    <strong>{_text(key)}:</strong><br>{_text(value)}
                </div>
"""
        html += """
            </div>
        </div>
"""

    # Completeness gaps
    if 'completeness_gaps' in semantic:
        gaps = semantic['completeness_gaps']

        html += """
        <h3>Completeness Gaps</h3>
"""

        for priority, gap_list in [('high_priority_missing', 'High Priority'),
                                     ('medium_priority_missing', 'Medium Priority'),
                                     ('low_priority_missing', 'Low Priority')]:
            if priority in gaps and gaps[priority]:
                priority_class = priority.split('_')[0]
                html += f"""
        <h4>{gap_list} Missing Fields</h4>
        <ul class="gap-list">
"""
                for gap in gaps[priority]:
                    html += f"""
            <li class="gap-item {priority_class}">{_text(gap)}</li>
"""
                html += """
        </ul>
"""

    # Strengths and weaknesses - check both semantic and top-level
    strengths_list = semantic.get('strengths', eval_data.get('strengths', []))
    weaknesses_list = semantic.get('weaknesses', eval_data.get('weaknesses', []))

    if strengths_list:
        html += """
        <h3>Strengths</h3>
        <ul class="gap-list">
"""
        for strength in strengths_list[:10]:  # Top 10
            html += f"""
            <li class="gap-item strength">{_text(strength)}</li>
"""
        html += """
        </ul>
"""

    if weaknesses_list:
        html += """
        <h3>Weaknesses</h3>
        <ul class="gap-list">
"""
        for weakness in weaknesses_list[:10]:  # Top 10
            html += f"""
            <li class="gap-item weakness">{_text(weakness)}</li>
"""
        html += """
        </ul>
"""

    # Recommendations - check both recommendations dict and top-level
    if not recommendations:
        recommendations = eval_data.get('recommendations', {})

    if recommendations:
        html += """
        <h2>Recommendations</h2>
"""

        # Check if recommendations is a simple list or a dict with priorities
        if isinstance(recommendations, list):
            html += """
        <div class="recommendation-section">
            <h3>Recommendations</h3>
"""
            for rec in recommendations:
                html += f"""
            <div class="recommendation-item">{_text(rec)}</div>
"""
            html += """
        </div>
"""
        elif isinstance(recommendations, dict):
            for priority, rec_list in [('critical', 'Critical'),
                                         ('important', 'Important'),
                                         ('optional', 'Optional')]:
                if priority in recommendations and recommendations[priority]:
                    html += f"""
        <div class="recommendation-section">
            <h3>{rec_list} Recommendations</h3>
"""
                    for rec in recommendations[priority]:
                        html += f"""
            <div class="recommendation-item {priority}">{_text(rec)}</div>
"""
                    html += """
        </div>
"""

    # Close HTML
    html += """
        <div class="timestamp">
            Rendered using Datasheets for Datasets
        </div>
    </div>
</body>
</html>
"""

    # Write HTML file
    with open(output_path, 'w', encoding='utf-8') as f:
        f.write(html)

    return output_path


def render_evaluation_file(input_file, output_path):
    """Render a single rubric10 evaluation JSON file to HTML."""
    input_path = Path(input_file)
    html_output_path = Path(output_path)
    html_output_path.parent.mkdir(parents=True, exist_ok=True)

    with open(input_path, 'r', encoding='utf-8') as f:
        eval_data = json.load(f)

    return generate_evaluation_html(eval_data, html_output_path, source_path=input_path)



def main():
    """Render caller-selected files through the installed CLI."""
    from data_sheets_schema.cli import cli
    cli()


if __name__ == "__main__":
    main()
