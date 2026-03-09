"""
CAMELS component and composite proxy rating using camels_framework.yaml.
Uses UBPR-derived metrics; applies management fallback when governance data unavailable.
"""

from pathlib import Path
from typing import Any

import yaml

from ubpr_data_loader import get_metric


# Scoring scale from framework
RATING_LABELS = {
    1: "Strong",
    2: "Satisfactory",
    3: "Less than satisfactory / needs improvement",
    4: "Deficient",
    5: "Critically deficient",
}


def _score_to_rating(score: float) -> int:
    """Map continuous support score to 1-5 rating per framework."""
    if score <= 1.49:
        return 1
    if score <= 2.49:
        return 2
    if score <= 3.49:
        return 3
    if score <= 4.49:
        return 4
    return 5


def load_framework(path: str | Path) -> dict[str, Any]:
    with open(path, encoding="utf-8") as f:
        return yaml.safe_load(f) or {}


def rate_capital(metrics: dict, framework: dict) -> dict[str, Any]:
    """
    Capital: leverage ratio, total capital ratio. Higher is better.
    Uses percentile when available (higher pct = stronger vs peers); else level thresholds.
    """
    leverage, lev_pct = get_metric(
        metrics,
        "leverage ratio",
        "Leverage Ratio",
    )
    total_cap, cap_pct = get_metric(
        metrics,
        "total capital ratio",
        "Total Capital Ratio",
    )

    support_score = 2.5  # neutral default
    drivers = []

    if leverage is not None:
        # Regulatory well-capitalized: leverage >= 5%; strong often >= 8-9%
        if leverage >= 10:
            support_score = min(support_score, 1.2)
            drivers.append(f"Leverage ratio strong ({leverage:.2f}%)")
        elif leverage >= 8:
            support_score = min(support_score, 1.8)
            drivers.append(f"Leverage ratio adequate ({leverage:.2f}%)")
        elif leverage >= 6:
            support_score = min(support_score, 2.5)
            drivers.append(f"Leverage ratio moderate ({leverage:.2f}%)")
        elif leverage >= 5:
            support_score = min(support_score, 3.2)
            drivers.append(f"Leverage ratio modest ({leverage:.2f}%)")
        else:
            support_score = max(support_score, 4.0)
            drivers.append(f"Leverage ratio low ({leverage:.2f}%)")

    if total_cap is not None:
        if total_cap >= 14:
            support_score = min(support_score, 1.3)
            drivers.append(f"Total capital ratio strong ({total_cap:.2f}%)")
        elif total_cap >= 12:
            support_score = min(support_score, 2.0)
            drivers.append(f"Total capital ratio adequate ({total_cap:.2f}%)")
        elif total_cap >= 10:
            support_score = min(support_score, 2.8)
            drivers.append(f"Total capital ratio moderate ({total_cap:.2f}%)")
        elif total_cap >= 8:
            support_score = min(support_score, 3.5)
            drivers.append(f"Total capital ratio modest ({total_cap:.2f}%)")
        else:
            support_score = max(support_score, 4.2)
            drivers.append(f"Total capital ratio low ({total_cap:.2f}%)")

    # Percentile overlay: low percentile (vs peers) can worsen score
    if lev_pct is not None:
        if lev_pct < 25:
            support_score = min(4.0, support_score + 0.5)
            drivers.append(f"Leverage percentile below peers ({lev_pct:.0f}th)")
        elif lev_pct >= 75:
            support_score = max(1.0, support_score - 0.2)
        if cap_pct is not None and cap_pct < 25:
            support_score = min(4.0, support_score + 0.3)

    rating = _score_to_rating(support_score)
    return {
        "component": "Capital",
        "support_score": round(support_score, 2),
        "rating": rating,
        "rating_label": RATING_LABELS[rating],
        "drivers": drivers,
        "metrics_used": {"leverage_ratio": leverage, "total_capital_ratio": total_cap, "leverage_pct": lev_pct, "capital_pct": cap_pct},
    }


def rate_asset_quality(metrics: dict, framework: dict) -> dict[str, Any]:
    """
    Asset quality: NPL ratio, net charge-offs, ACL coverage. Lower NPL/NCO is better.
    """
    npl, npl_pct = get_metric(
        metrics,
        "total ln&ls-90+ days pd & nonaccrual",
        "total ln&ls 90+ days pd & nonaccrual (% total ln&ls)",
        "Non-Curr Lns+OREO to Lns+OREO",
        "noncurr lns+oreo to lns+oreo",
    )
    net_loss, net_loss_pct = get_metric(
        metrics,
        "net loss to average total ln&ls",
        "Net Loss to Average Total LN&LS",
    )
    acl_to_nonaccr, _ = get_metric(
        metrics,
        "acl on ln&ls hfi to nonaccrual ln&ls (x)",
        "ACL on LN&LS HFI to Nonaccrual LN&LS (X)",
    )

    support_score = 2.5
    drivers = []

    if npl is not None:
        # NPL as % of loans; lower is better
        if npl <= 0.5:
            support_score = min(support_score, 1.2)
            drivers.append(f"NPL ratio low ({npl:.2f}%)")
        elif npl <= 1.0:
            support_score = min(support_score, 1.8)
            drivers.append(f"NPL ratio favorable ({npl:.2f}%)")
        elif npl <= 2.0:
            support_score = min(support_score, 2.5)
            drivers.append(f"NPL ratio moderate ({npl:.2f}%)")
        elif npl <= 3.5:
            support_score = min(support_score, 3.3)
            drivers.append(f"NPL ratio elevated ({npl:.2f}%)")
        else:
            support_score = max(support_score, 4.0)
            drivers.append(f"NPL ratio high ({npl:.2f}%)")
        if npl_pct is not None and npl_pct > 90:
            support_score = min(support_score + 0.4, 4.5)
            drivers.append(f"NPL percentile high vs peers ({npl_pct:.0f}th)")

    if net_loss is not None:
        if net_loss <= 0.05:
            support_score = min(support_score, 1.5)
            drivers.append(f"Net charge-offs low ({net_loss:.2f}%)")
        elif net_loss <= 0.15:
            support_score = min(support_score, 2.2)
            drivers.append(f"Net charge-offs moderate ({net_loss:.2f}%)")
        elif net_loss <= 0.35:
            support_score = min(support_score, 3.2)
            drivers.append(f"Net charge-offs elevated ({net_loss:.2f}%)")
        else:
            support_score = max(support_score, 4.0)
            drivers.append(f"Net charge-offs high ({net_loss:.2f}%)")

    if acl_to_nonaccr is not None:
        if acl_to_nonaccr >= 1.0:
            support_score = max(1.0, support_score - 0.2)
            drivers.append(f"ACL coverage of nonaccrual adequate ({acl_to_nonaccr:.2f}x)")
        elif acl_to_nonaccr < 0.5:
            support_score = min(4.0, support_score + 0.4)
            drivers.append(f"ACL coverage of nonaccrual thin ({acl_to_nonaccr:.2f}x)")

    rating = _score_to_rating(support_score)
    return {
        "component": "Asset Quality",
        "support_score": round(support_score, 2),
        "rating": rating,
        "rating_label": RATING_LABELS[rating],
        "drivers": drivers,
        "metrics_used": {"npl_pct": npl, "net_loss_pct": net_loss, "acl_to_nonaccrual_x": acl_to_nonaccr, "npl_pctile": npl_pct},
    }


def rate_earnings(metrics: dict, framework: dict) -> dict[str, Any]:
    """
    Earnings: ROA proxy (Net Income / Avg Assets from ratios or levels), PPNR trend.
    """
    # Ratio form: "Net Income" as % of assets in table 001
    net_inc_ratio, _ = get_metric(metrics, "net income", "Net Income")
    ppnr, ppnr_pct = get_metric(
        metrics,
        "pre-provision net revenue (te)",
        "Pre-Provision Net Revenue (TE)",
    )
    # Net operating income as % of assets
    net_oper_inc, _ = get_metric(metrics, "net operating income", "Net Operating Income")

    support_score = 2.5
    drivers = []

    roa = net_inc_ratio if net_inc_ratio is not None else net_oper_inc
    if roa is not None:
        if roa >= 1.2:
            support_score = min(support_score, 1.2)
            drivers.append(f"ROA strong ({roa:.2f}%)")
        elif roa >= 0.9:
            support_score = min(support_score, 1.7)
            drivers.append(f"ROA good ({roa:.2f}%)")
        elif roa >= 0.5:
            support_score = min(support_score, 2.4)
            drivers.append(f"ROA adequate ({roa:.2f}%)")
        elif roa >= 0.2:
            support_score = min(support_score, 3.2)
            drivers.append(f"ROA modest ({roa:.2f}%)")
        else:
            support_score = max(support_score, 3.8)
            drivers.append(f"ROA low ({roa:.2f}%)")

    if ppnr is not None:
        if ppnr >= 1.5:
            support_score = min(support_score, 1.5)
            drivers.append(f"PPNR strong ({ppnr:.2f}%)")
        elif ppnr >= 1.0:
            support_score = min(support_score, 2.2)
            drivers.append(f"PPNR adequate ({ppnr:.2f}%)")
        elif ppnr < 0.5:
            support_score = min(4.0, support_score + 0.4)
            drivers.append(f"PPNR weak ({ppnr:.2f}%)")
        if ppnr_pct is not None and ppnr_pct < 25:
            support_score = min(4.0, support_score + 0.2)

    rating = _score_to_rating(support_score)
    return {
        "component": "Earnings",
        "support_score": round(support_score, 2),
        "rating": rating,
        "rating_label": RATING_LABELS[rating],
        "drivers": drivers,
        "metrics_used": {"roa_proxy": roa, "ppnr": ppnr, "ppnr_pct": ppnr_pct},
    }


def rate_liquidity(metrics: dict, framework: dict) -> dict[str, Any]:
    """
    Liquidity: loans to deposits, non-core funding dependence. Lower loans/deposits and lower non-core = better.
    """
    loans_to_dep, _ = get_metric(
        metrics,
        "net loans & leases to deposits",
        "Net Loans & Leases to Deposits",
    )
    loans_to_assets, _ = get_metric(
        metrics,
        "net loans & leases to assets",
        "Net Loans & Leases to Assets",
    )
    non_core, non_core_pct = get_metric(
        metrics,
        "net non core fund dep new $250m",
        "Net Non Core Fund Dep New $250M",
    )

    support_score = 2.5
    drivers = []

    if loans_to_dep is not None:
        if loans_to_dep <= 75:
            support_score = min(support_score, 1.5)
            drivers.append(f"Loans/deposits conservative ({loans_to_dep:.1f}%)")
        elif loans_to_dep <= 90:
            support_score = min(support_score, 2.0)
            drivers.append(f"Loans/deposits moderate ({loans_to_dep:.1f}%)")
        elif loans_to_dep <= 100:
            support_score = min(support_score, 2.8)
            drivers.append(f"Loans/deposits elevated ({loans_to_dep:.1f}%)")
        else:
            support_score = min(4.0, support_score + 0.5)
            drivers.append(f"Loans/deposits high ({loans_to_dep:.1f}%)")

    if non_core is not None:
        # Net non-core funding: negative = net provider, positive = dependent; lower dependence is better
        if non_core <= 0:
            support_score = min(support_score, 1.8)
            drivers.append(f"Non-core funding dependence low ({non_core:.1f}%)")
        elif non_core <= 15:
            support_score = min(support_score, 2.5)
            drivers.append(f"Non-core funding moderate ({non_core:.1f}%)")
        else:
            support_score = min(4.0, support_score + 0.4)
            drivers.append(f"Non-core funding dependence elevated ({non_core:.1f}%)")
        if non_core_pct is not None and non_core_pct > 85:
            support_score = min(support_score + 0.3, 4.0)
            drivers.append(f"Non-core percentile high vs peers ({non_core_pct:.0f}th)")

    rating = _score_to_rating(support_score)
    return {
        "component": "Liquidity",
        "support_score": round(support_score, 2),
        "rating": rating,
        "rating_label": RATING_LABELS[rating],
        "drivers": drivers,
        "metrics_used": {"loans_to_deposits": loans_to_dep, "loans_to_assets": loans_to_assets, "net_non_core_pct": non_core, "non_core_pctile": non_core_pct},
    }


def rate_sensitivity(metrics: dict, framework: dict) -> dict[str, Any]:
    """
    Sensitivity to market risk using page 9/9A duration (loans and securities >5 years
    vs peers) and page 5A interest rate contracts as offset. Baseline = 2.0.
    """
    # Page 9/9A: duration exposure – long-term assets, loans >5y, securities >5y (vs peers)
    long_term_assets, lta_pct = get_metric(
        metrics,
        "long-term assets to total assets",
        "Long-Term Assets to Total Assets",
    )
    loans_5y, loans_5y_pct = get_metric(
        metrics,
        "loans (> 5 yrs)",
        "Loans (> 5 Yrs)",
        "loans  5 yrs",
    )
    securities_5y, sec_5y_pct = get_metric(
        metrics,
        "securities (> 5 yrs)",
        "Securities (> 5 Yrs)",
        "securities  5 yrs",
    )
    # Page 5A: interest rate contracts (offset to long-duration risk)
    ir_contracts_pct, ir_contracts_pctile = get_metric(
        metrics,
        "interest rate contracts",
        "Interest Rate Contracts",
    )

    support_score = 2.0
    drivers = []
    metrics_used = {
        "long_term_assets_pct": long_term_assets,
        "long_term_assets_pctile": lta_pct,
        "loans_5y_pct": loans_5y,
        "loans_5y_pctile": loans_5y_pct,
        "securities_5y_pct": securities_5y,
        "securities_5y_pctile": sec_5y_pct,
        "ir_contracts_pct_of_deriv": ir_contracts_pct,
    }

    has_duration = long_term_assets is not None or loans_5y is not None or securities_5y is not None
    has_offset = ir_contracts_pct is not None

    if has_duration or has_offset:
        # Long-duration risk (page 9/9A): higher % and higher percentile vs peers = more rate risk
        pct_used = lta_pct if lta_pct is not None else loans_5y_pct
        if long_term_assets is not None:
            drivers.append(f"Long-term assets to total assets: {long_term_assets:.1f}% (page 9/9A).")
        if pct_used is not None:
            if pct_used >= 75:
                support_score = min(4.0, support_score + 0.4)
                drivers.append(f"Long-duration exposure high vs peers ({pct_used:.0f}th percentile).")
            elif pct_used >= 50:
                support_score = min(4.0, support_score + 0.2)
                drivers.append(f"Long-duration exposure above peer median ({pct_used:.0f}th percentile).")
            elif pct_used < 25:
                support_score = max(1.0, support_score - 0.2)
                drivers.append(f"Long-duration exposure below peers ({pct_used:.0f}th percentile).")
        if loans_5y is not None:
            drivers.append(f"Loans >5 years: {loans_5y:.1f}% of assets.")
        if securities_5y is not None:
            drivers.append(f"Securities >5 years: {securities_5y:.1f}% of assets.")

        # Offset (page 5A): material interest rate contracts reduce sensitivity
        if ir_contracts_pct is not None:
            if ir_contracts_pct >= 99.5:
                support_score = 1.0
                drivers.append(f"100% of long-duration risk offset by interest rate contracts (page 5A); Sensitivity rated 1.")
            elif ir_contracts_pct >= 90:
                support_score = max(1.0, support_score - 0.4)
                drivers.append(f"Interest rate contracts (page 5A) materially offset risk: {ir_contracts_pct:.0f}% of derivatives.")
            elif ir_contracts_pct >= 70:
                support_score = max(1.0, support_score - 0.2)
                drivers.append(f"Interest rate contracts (page 5A) provide partial offset: {ir_contracts_pct:.0f}% of derivatives.")
            else:
                drivers.append(f"Interest rate contracts (page 5A): {ir_contracts_pct:.0f}% of derivatives.")
    else:
        drivers.append("Limited rate-sensitivity data in UBPR; assuming neutral sensitivity.")

    rating = _score_to_rating(support_score)
    return {
        "component": "Sensitivity to Market Risk",
        "support_score": round(support_score, 2),
        "rating": rating,
        "rating_label": RATING_LABELS[rating],
        "drivers": drivers,
        "metrics_used": {k: v for k, v in metrics_used.items() if v is not None},
        "data_limitation": not (has_duration or has_offset),
    }


def rate_management_fallback(component_ratings: list[dict]) -> dict[str, Any]:
    """
    Management proxy when governance data unavailable: weaker of the two weakest components.
    """
    exclude = {"Management"}
    others = [c for c in component_ratings if c["component"] != "Management"]
    if len(others) < 2:
        support_score = 2.5
        rating = 2
    else:
        sorted_ratings = sorted(others, key=lambda x: (x["rating"], -x["support_score"]))
        worst, second = sorted_ratings[0], sorted_ratings[1]
        # Management = weaker of the two lowest
        if worst["rating"] >= second["rating"]:
            rating = worst["rating"]
            support_score = worst["support_score"]
        else:
            rating = second["rating"]
            support_score = second["support_score"]
        # Cap at 2.5 support if both are strong
        if rating == 1 and second["rating"] == 1:
            support_score = min(support_score, 1.5)

    return {
        "component": "Management",
        "support_score": round(support_score, 2),
        "rating": rating,
        "rating_label": RATING_LABELS[rating],
        "drivers": [
            "Governance data unavailable; management proxy = weaker of the two weakest CAMELS components (per framework fallback).",
        ],
        "metrics_used": {},
        "fallback_applied": True,
    }


def apply_composite_and_overrides(
    component_ratings: list[dict], framework: dict
) -> tuple[int, str, list[str]]:
    """
    Composite = worse of the two lowest component ratings; then apply override rules.
    Returns (composite_rating, composite_label, override_notes).
    """
    ratings = [c["rating"] for c in component_ratings]
    sorted_asc = sorted(ratings)
    composite = max(sorted_asc[0], sorted_asc[1]) if len(sorted_asc) >= 2 else (sorted_asc[0] if sorted_asc else 3)
    override_notes = []

    # Override: If any component = 5, composite_proxy_floor = 4
    if any(r == 5 for r in ratings):
        if composite < 4:
            composite = 4
            override_notes.append("Override: at least one component rated 5 → composite floor = 4.")
    # If capital = 5 or liquidity = 5, composite_proxy_floor = 5
    cap_rating = next((c["rating"] for c in component_ratings if c["component"] == "Capital"), 0)
    liq_rating = next((c["rating"] for c in component_ratings if c["component"] == "Liquidity"), 0)
    if cap_rating == 5 or liq_rating == 5:
        if composite < 5:
            composite = 5
            override_notes.append("Override: Capital or Liquidity = 5 → composite floor = 5.")
    # If asset_quality >= 4 and earnings >= 4, composite_proxy_floor = 4
    aq = next((c["rating"] for c in component_ratings if c["component"] == "Asset Quality"), 0)
    ear = next((c["rating"] for c in component_ratings if c["component"] == "Earnings"), 0)
    if aq >= 4 and ear >= 4 and composite < 4:
        composite = 4
        override_notes.append("Override: Asset Quality and Earnings both ≥ 4 → composite floor = 4.")
    # If three or more components rated 3 or worse, composite_proxy_floor = 3
    if sum(1 for r in ratings if r >= 3) >= 3 and composite < 3:
        composite = 3
        override_notes.append("Override: Three or more components rated 3 or worse → composite floor = 3.")

    return composite, RATING_LABELS[composite], override_notes


def run_camels_assessment(
    metrics: dict,
    framework_path: str | Path,
    use_management_fallback: bool = True,
) -> dict[str, Any]:
    """
    Run full CAMELS assessment: rate all components, apply management fallback if requested,
    compute composite and overrides. Returns a dict suitable for report generation.
    """
    framework = load_framework(framework_path)
    fw = framework.get("camels_framework") or framework

    component_ratings = [
        rate_capital(metrics, fw),
        rate_asset_quality(metrics, fw),
        rate_earnings(metrics, fw),
        rate_liquidity(metrics, fw),
        rate_sensitivity(metrics, fw),
    ]

    if use_management_fallback:
        management = rate_management_fallback(component_ratings)
        component_ratings.append(management)
    else:
        # Placeholder if governance data were available
        component_ratings.append({
            "component": "Management",
            "support_score": 2.5,
            "rating": 2,
            "rating_label": RATING_LABELS[2],
            "drivers": ["Management not assessed (no governance data)."],
            "metrics_used": {},
        })

    # Order: C A M E L S
    order = ["Capital", "Asset Quality", "Management", "Earnings", "Liquidity", "Sensitivity to Market Risk"]
    component_ratings = sorted(component_ratings, key=lambda c: order.index(c["component"]) if c["component"] in order else 99)

    composite, composite_label, override_notes = apply_composite_and_overrides(component_ratings, fw)

    # Key drivers and risk observations
    key_drivers = []
    negative = []
    offsets = []
    for c in component_ratings:
        for d in c.get("drivers", [])[:2]:
            key_drivers.append(f"[{c['component']}] {d}")
        if c["rating"] >= 4:
            negative.extend(c.get("drivers", []))
        if c["rating"] <= 2:
            positive_drivers = [d for d in (c.get("drivers") or []) if any(w in d.lower() for w in ("strong", "adequate", "low", "favorable", "conservative", "good"))]
            if positive_drivers:
                offsets.append(f"{c['component']}: {positive_drivers[0]}")
            else:
                offsets.append(f"{c['component']}: {c.get('rating_label', 'Satisfactory or better')}")

    return {
        "framework_version": fw.get("version", "1.0"),
        "methodology_note": fw.get("methodology_note", ""),
        "disclaimer": fw.get("disclaimer", ""),
        "component_ratings": component_ratings,
        "composite_rating": composite,
        "composite_label": composite_label,
        "override_notes": override_notes,
        "key_drivers": key_drivers,
        "negative_trends": negative,
        "offsetting_strengths": offsets,
        "confidence_level": "low" if use_management_fallback else "medium",
        "data_limitations": [
            "Assessment based on UBPR/call report style data only.",
            "Management component uses fallback (weakest of two components) when governance data unavailable.",
            "Sensitivity to market risk has limited UBPR data; rating is neutral.",
        ],
    }
