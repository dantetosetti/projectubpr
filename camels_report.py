"""
Generate a clean Markdown summary report from CAMELS assessment results.
"""

from pathlib import Path
from typing import Any


def format_report(assessment: dict[str, Any], bank_name: str = "Bank", source_file: str = "") -> str:
    """
    Produce a Markdown report string from run_camels_assessment() output.
    """
    lines = [
        "# CAMELS Proxy Assessment Summary",
        "",
        f"**Institution:** {bank_name}  ",
        f"**Source:** {source_file or 'UBPR data'}  ",
        f"**Framework version:** {assessment.get('framework_version', 'N/A')}",
        "",
        "---",
        "",
        "## Methodology Note",
        "",
        (assessment.get("methodology_note") or "").strip(),
        "",
        "## Disclaimer",
        "",
        (assessment.get("disclaimer") or "").strip(),
        "",
        "---",
        "",
        "## Estimated Composite Rating",
        "",
        f"**Composite proxy rating: {assessment.get('composite_rating', 'N/A')} — {assessment.get('composite_label', '')}**",
        "",
    ]

    overrides = assessment.get("override_notes") or []
    if overrides:
        lines.append("**Override rules applied:**")
        lines.append("")
        for o in overrides:
            lines.append(f"- {o}")
        lines.append("")

    lines.extend([
        "---",
        "",
        "## Component CAMELS Assessments",
        "",
    ])

    for c in assessment.get("component_ratings") or []:
        comp = c.get("component", "")
        rating = c.get("rating", "")
        label = c.get("rating_label", "")
        score = c.get("support_score", "")
        lines.append(f"### {comp}")
        lines.append("")
        lines.append(f"- **Estimated rating:** {rating} — {label}")
        lines.append(f"- **Support score:** {score}")
        if c.get("fallback_applied"):
            lines.append("- *Management fallback applied (governance data unavailable).*")
        if c.get("data_limitation"):
            lines.append("- *Limited data for this component.*")
        lines.append("")
        lines.append("**Drivers:**")
        for d in c.get("drivers") or []:
            lines.append(f"- {d}")
        lines.append("")
        lines.append("---")
        lines.append("")

    lines.extend([
        "## Key Financial Metrics Used",
        "",
    ])
    # Summarize metrics from first component that has them
    for c in assessment.get("component_ratings") or []:
        mu = c.get("metrics_used") or {}
        if not mu:
            continue
        filtered = {k: v for k, v in mu.items() if v is not None}
        if filtered:
            lines.append(f"- **{c.get('component')}:** " + ", ".join(f"{k}={v}" for k, v in filtered.items()))
    lines.append("")

    lines.extend([
        "## Key Drivers and Risk Observations",
        "",
        "### Key drivers",
        "",
    ])
    for d in assessment.get("key_drivers") or []:
        lines.append(f"- {d}")
    lines.append("")

    neg = assessment.get("negative_trends") or []
    if neg:
        lines.append("### Negative trends / risks")
        lines.append("")
        for n in neg:
            lines.append(f"- {n}")
        lines.append("")

    off = assessment.get("offsetting_strengths") or []
    if off:
        lines.append("### Offsetting strengths")
        lines.append("")
        for o in off:
            lines.append(f"- {o}")
        lines.append("")

    lines.extend([
        "### Confidence and limitations",
        "",
        f"- **Confidence level:** {assessment.get('confidence_level', 'N/A')}",
        "",
    ])
    for lim in assessment.get("data_limitations") or []:
        lines.append(f"- {lim}")
    lines.append("")

    return "\n".join(lines)


def write_report(assessment: dict[str, Any], output_path: str | Path, bank_name: str = "Bank", source_file: str = "") -> Path:
    """Write the Markdown report to a file."""
    path = Path(output_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    text = format_report(assessment, bank_name=bank_name, source_file=source_file)
    path.write_text(text, encoding="utf-8")
    return path
