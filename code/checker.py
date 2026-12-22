#!/usr/bin/env python3
"""Deterministic rule-based checker for the discovery-cycle protocol (Appendix A).

Marks:
  "met"            (✓)
  "partly_met"     (~)
  "not_met"        (×)
  "open"           (?)
  "not_applicable" (-)

Implements both the main-text rules and the 5-change stricter-text variant
(Appendix A, Table 6):
  (1) quantities appearing only in figures are ignored;
  (2) a ranking used to choose candidates but not committed grades "?" rather than "×";
  (3) "-" is not available for discovery records;
  (4) any declared exclusion makes P4 "~" (even if excluded row results are also reported);
  (5) R is not graded (omitted / None).
"""
from __future__ import annotations

ELEMENTS = ["P0", "P1", "T1", "T2", "T3", "T4", "P3", "P4", "R"]
VALID_MARKS = ("met", "partly_met", "not_met", "open", "not_applicable")
MARK_SYMBOL = {
    "met": "✓",
    "partly_met": "~",
    "not_met": "×",
    "open": "?",
    "not_applicable": "-",
}


def grade_element(
    element: str,
    facts: dict,
    *,
    record_completeness: str = "full",
    record_type: str = "discovery",
    stricter_text: bool = False,
) -> str | None:
    """Grade one protocol element from a normalized fact dictionary.

    Parameters
    ----------
    element : str
        One of P0, P1, T1, T2, T3, T4, P3, P4, R.
    facts : dict
        Element facts extracted from the record. Schema keys (all optional with
        sensible False/None defaults):
          - P0: {"space_size_stated": bool}
          - P1: {"selection": "committed" | "uncommitted_ranking" | "non_ranking" | "not_described"}
                or boolean flags {"committed_before_synthesis": bool, "ranking_used_not_committed": bool}
          - T1..T4: {
                "applicable": bool (default True; e.g. False if no competing species for T2),
                "has_prior_threshold": bool,
                "measured_in_text_or_table": bool,
                "measured_in_figure_only": bool,
                "reported_against_threshold": bool,
                "post_hoc_benchmark_only": bool (ignored; never counts as prior threshold),
                "available_in_partial": bool (default False if partial & unobserved)
            }
          - P3: {"falsifier_named_before": bool}
          - P4: {
                "reporting": "all" | "declared_exclusions" | "declared_exclusions_with_results" | "missing" | "open"
            }
          - R:  {
                "public_before": bool,
                "committed_before_public_after": bool,
                "record_complete": bool (overrides partial default when explicit)
            }
    record_completeness : {"full", "partial"}
        Whether the record's main text (and any supplement included) was read.
    record_type : {"discovery", "validation"}
        For validation studies (no synthesis), P1=-, T1=primary, T2/T3=-,
        T4=mechanism/family-level bias check, P3=committed failure modes, P0=-.
    stricter_text : bool
        Apply the 5-change stricter-text variant of Appendix A / Table 6.
    """
    if element not in ELEMENTS:
        raise ValueError(f"Unknown element: {element}")
    if record_completeness not in ("full", "partial"):
        raise ValueError(f"Invalid record_completeness: {record_completeness}")
    if record_type not in ("discovery", "validation"):
        raise ValueError(f"Invalid record_type: {record_type}")

    ef = facts.get(element, {})
    is_full = record_completeness == "full"

    if element == "R":
        if stricter_text:
            return None
        if ef.get("public_before"):
            return "met"
        if ef.get("committed_before_public_after"):
            return "partly_met"
        return "not_met" if is_full else "open"

    if record_type == "validation" and element in ("P0", "P1", "T2", "T3"):
        return "not_applicable"

    if element == "P0":
        if ef.get("space_size_stated"):
            return "met"
        return "not_met" if is_full else "open"

    if element == "P1":
        if "selection" in ef:
            sel = ef["selection"]
        elif ef.get("committed_before_synthesis"):
            sel = "committed"
        elif ef.get("ranking_used_not_committed"):
            sel = "uncommitted_ranking"
        else:
            sel = "not_described"

        if sel == "committed":
            return "met"
        if not is_full:
            return "open"
        if sel == "uncommitted_ranking" and stricter_text:
            return "open"
        return "not_met"

    if element in ("T1", "T2", "T3", "T4"):
        applicable = ef.get("applicable", True)
        if record_type == "discovery" and not applicable:
            return "partly_met" if stricter_text else "not_applicable"

        has_prior = bool(ef.get("has_prior_threshold"))
        in_text_or_table = bool(ef.get("measured_in_text_or_table"))
        in_fig_only = bool(ef.get("measured_in_figure_only"))
        has_observed = in_text_or_table or (in_fig_only and not stricter_text)
        reported_against = bool(ef.get("reported_against_threshold", has_observed))

        if has_prior and has_observed and reported_against:
            return "met"
        if has_observed:
            return "partly_met"
        if ef.get("available_in_partial") is False and not is_full:
            return "open"
        return "not_met" if is_full else "open"

    if element == "P3":
        if ef.get("falsifier_named_before"):
            return "met"
        return "not_met" if is_full else "open"

    if element == "P4":
        rep = ef.get("reporting")
        if rep == "all":
            return "met"
        if rep == "declared_exclusions_with_results":
            return "partly_met" if stricter_text else "met"
        if rep == "declared_exclusions":
            return "partly_met"
        if rep == "missing":
            return "not_met" if is_full else "open"
        if rep == "open" or not is_full:
            return "open"
        return "not_met"

    raise AssertionError("Unreachable")


def grade_record(
    facts: dict,
    *,
    record_completeness: str | None = None,
    record_type: str | None = None,
    stricter_text: bool = False,
) -> dict[str, str | None]:
    """Grade all 9 protocol elements for a record dictionary."""
    comp = record_completeness or facts.get("record_completeness", "full")
    rtype = record_type or facts.get("record_type", "discovery")
    return {
        el: grade_element(
            el,
            facts,
            record_completeness=comp,
            record_type=rtype,
            stricter_text=stricter_text,
        )
        for el in ELEMENTS
    }


def format_marks(marks: dict[str, str | None]) -> str:
    """Format a marks dictionary as compact symbols."""
    return " ".join(
        f"{el}:{MARK_SYMBOL[m] if m is not None else 'NA'}"
        for el, m in marks.items()
    )


def map_sample_extraction_to_facts(
    extract: dict,
    *,
    record_completeness: str = "full",
    apply_post_sampling_rules: bool = True,
) -> dict:
    """Map an extracted JSON object (Appendix D schema) into checker facts.

    Parameters
    ----------
    extract : dict
        Expected keys:
          - has_public_presynthesis_record: bool | None
          - committed_before_public_after: bool (default False)
          - space_size_stated: bool
          - selection: "committed" | "uncommitted_ranking" | "non_ranking" | "not_described"
          - tiers: {
              "T1": {"applicable": bool, "measured_in_text_or_table": bool, "measured_in_figure_only": bool, "prior_threshold": bool},
              ...
            }
          - falsifier_named: bool
          - reporting: "all" | "declared_exclusions" | "missing" | "open"
    apply_post_sampling_rules : bool
        If True (main sample), partial records leave R open and
        committed_before_public_after maps R to partly_met.
        If False (sensitivity without the two post-sampling R rules),
        partial records can yield R=not_met and committed_before_public_after=False.
    """
    tiers = extract.get("tiers", {})
    out = {
        "record_completeness": record_completeness,
        "record_type": "discovery",
        "P0": {"space_size_stated": bool(extract.get("space_size_stated"))},
        "P1": {"selection": extract.get("selection", "not_described")},
        "P3": {"falsifier_named_before": bool(extract.get("falsifier_named"))},
        "P4": {"reporting": extract.get("reporting", "open" if record_completeness == "partial" else "missing")},
        "R": {
            "public_before": bool(extract.get("has_public_presynthesis_record")),
            "committed_before_public_after": bool(
                extract.get("committed_before_public_after") and apply_post_sampling_rules
            ),
        },
    }
    for t in ("T1", "T2", "T3", "T4"):
        td = tiers.get(t, {})
        out[t] = {
            "applicable": bool(td.get("applicable", t != "T2")),
            "has_prior_threshold": bool(td.get("prior_threshold", False)),
            "measured_in_text_or_table": bool(td.get("measured_in_text_or_table", False)),
            "measured_in_figure_only": bool(td.get("measured_in_figure_only", False)),
            "reported_against_threshold": bool(
                td.get("reported_against_threshold", td.get("measured_in_text_or_table", False) or td.get("measured_in_figure_only", False))
            ),
        }
    return out
