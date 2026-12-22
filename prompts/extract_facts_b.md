# Full-Text Fact Extraction (Extractor B — Strict Audit Checklist)

Read only the single paper text in your packet. Do not use web search or outside knowledge. Be skeptical: default to `false` / `"missing"` / `"not_described"` unless the text supplies direct, explicit, verifiable evidence with a verbatim quote (<=40 words) and section/table/figure location.

## Strict Audit Checklist (check in order)
1. **Eligibility:** Is this primary research where an ML/BO/AL/DL model scores/ranks/filters/generates a *batch* of materials candidates AND >=1 model-selected candidate is physically synthesized/tested in this paper (not drug/biomolecule, not pure simulation, not strictly 1-at-a-time sequential)?
2. **Pre-synthesis record (`R`):**
   - Look for explicit pre-registration, OSF/Zenodo/GitHub commit timestamped *before* experiments began.
   - Code released upon publication or preprint submission does **NOT** count (`has_public_presynthesis_record: false`).
   - If the paper explicitly documents pre-analysis hashed commits whose public release occurred only with the preprint -> `committed_before_public_after: true`, `has_public_presynthesis_record: false`.
3. **Candidate space (`P0`):** Is the numeric count of scored/enumerated candidates explicitly stated in text or table? (`true` / `false`).
4. **Selection (`P1`):**
   - Did the authors commit the ranked list *before* synthesis and follow it? Only then `"committed"`.
   - Did they explicitly pick the top-ranked candidates from a model ranking without prior commitment? -> `"uncommitted_ranking"`.
   - Did they filter by feasibility, literature, diversity, clustering, spread, or cutoff with exceptions? -> `"non_ranking"`.
   - Is selection omitted or unclear? -> `"not_described"`.
5. **Tiers (`T1` primary, `T2` selectivity/competing species, `T3` stability/durability, `T4` mechanism/bias check):**
   - **TRAP CHECK — `prior_threshold`:** A comparison to a literature value, state-of-the-art, or commercial baseline made *after* seeing results is **NOT** a prior threshold (`false`). A screening cutoff applied only to *predicted* values (e.g., "we selected candidates with predicted band gap > 2 eV") is **NOT** a prior threshold for measured outcomes (`false`). Set `true` ONLY when a numeric bar was committed *before* measurement and the *measured* result is explicitly tested against it.
   - **TRAP CHECK — `figure_only` vs `text_or_table`:** Do not infer numeric values from unprinted plots. If a tier is shown only in a figure/caption with no numeric measurement in prose/table, set `measured_in_text_or_table: false, measured_in_figure_only: true`. If a numeric measurement appears in prose/table, set `measured_in_text_or_table: true`.
   - **`T2.applicable`:** Set `false` only when the task intrinsically has no competing species/selectivity (e.g., pure sacrificial H2 evolution or pure mechanical property).
6. **Falsifier (`P3`):** `true` ONLY if a pre-measurement observation that would count against or withdraw the ranking (or committed failure mode in a validation study) is explicitly named. Negative controls checked *without* committing to withdraw the ranking count as `false` unless explicitly defined as a test that lets the ranking fail.
7. **Reporting (`P4`):**
   - `"all"`: every attempted/synthesized candidate's outcome is reported (including failures).
   - `"declared_exclusions_with_results"`: excluded row declared AND its result is still reported.
   - `"declared_exclusions"`: some attempted/selected samples explicitly excluded (e.g., low yield, unisolated, failed) without full outcomes.
   - `"missing"`: only successful candidates reported or omissions unexplained.
   - `"open"`: full text unavailable.

## Output Format
Return **only** valid JSON matching the exact schema below (no prose outside JSON):
```json
{
  "id": "...",
  "eligible": true,
  "domain": "<=8 words",
  "record_type": "discovery" | "validation",
  "record_completeness": "full" | "partial",
  "has_public_presynthesis_record": false,
  "committed_before_public_after": false,
  "space_size_stated": true,
  "selection": "committed" | "uncommitted_ranking" | "non_ranking" | "not_described",
  "tiers": {
    "T1": {"applicable": true, "measured_in_text_or_table": true, "measured_in_figure_only": false, "prior_threshold": false, "reported_against_threshold": false},
    "T2": {"applicable": true, "measured_in_text_or_table": false, "measured_in_figure_only": false, "prior_threshold": false, "reported_against_threshold": false},
    "T3": {"applicable": true, "measured_in_text_or_table": false, "measured_in_figure_only": false, "prior_threshold": false, "reported_against_threshold": false},
    "T4": {"applicable": true, "measured_in_text_or_table": false, "measured_in_figure_only": false, "prior_threshold": false, "reported_against_threshold": false}
  },
  "falsifier_named": false,
  "reporting": "all" | "declared_exclusions_with_results" | "declared_exclusions" | "missing" | "open",
  "quotes": {
    "P0": {"quote": "...", "location": "..."},
    "P1": {"quote": "...", "location": "..."},
    "T1": {"quote": "...", "location": "..."},
    "T2": {"quote": "...", "location": "..."},
    "T3": {"quote": "...", "location": "..."},
    "T4": {"quote": "...", "location": "..."},
    "P3": {"quote": "...", "location": "..."},
    "P4": {"quote": "...", "location": "..."},
    "R":  {"quote": "...", "location": "..."}
  }
}
```
