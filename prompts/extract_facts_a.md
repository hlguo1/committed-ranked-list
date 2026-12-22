# Full-Text Fact Extraction (Extractor A — Direct Schema Protocol)

Read only the single paper text provided in your packet. Do not use web search or outside knowledge. Extract protocol facts accurately with verbatim quotes (<=40 words each) and section/table/figure locations.

## Definitions
- **Pre-synthesis record (`R`):** A public, timestamped record (public repository commit, registry entry, preregistration, dated prior paper) containing predictions or protocol terms made *before* synthesis/experiments (or before analysis for a validation study). A repository created after synthesis or only containing code released with the paper is `false`. If committed before analysis/synthesis with timestamps but made public only with the paper, set `committed_before_public_after: true`.
- **Selection (`P1`):**
  - `"committed"`: the ranked list was explicitly committed/frozen before synthesis and synthesis followed it.
  - `"uncommitted_ranking"`: a model ranking was used to pick top candidates, but no pre-synthesis commitment is documented.
  - `"non_ranking"`: candidates chosen by diversity sampling, cutoff with exceptions, synthetic feasibility/literature/precursor filter, judgment after ranking, or cluster sampling.
  - `"not_described"`: the text does not explain how synthesized candidates were chosen.
- **Validation tiers (`T1`–`T4`):**
  - `T1`: primary target quantity (e.g., capacity, conductivity, activity, yield, voltage error, stability fraction, phase purity).
  - `T2`: selectivity against a named competing species/phase/reaction (set `applicable: false` if the function has no competing species, e.g., sacrificial H2 evolution).
  - `T3`: stability, durability, cyclability, retention, or degradation over time/cycles/conditions.
  - `T4`: mechanism check (spectroscopy, DFT/explanation, descriptor/SHAP, or family-level bias check in validation studies).
  - `prior_threshold: true` **only** if a numeric threshold was explicitly stated *before* measurement/analysis and results are compared against it. Post-hoc comparisons to benchmarks or literature baselines do **not** count! A cutoff applied only to *predicted* values (not measured outcomes) does **not** count!
  - `measured_in_text_or_table: true` if an observed quantitative value for that tier appears in the text or a table (or caption).
  - `measured_in_figure_only: true` if the observed quantity appears *only* in a figure (not printed numerically in text/table).
- **Falsifier (`P3`):** `true` only if the text explicitly states an observation/outcome *before* results that would count against or withdraw the ranking (or committed failure mode in a validation study).
- **Reporting (`P4`):**
  - `"all"`: every attempted candidate's outcome is reported (failures included).
  - `"declared_exclusions_with_results"`: an exclusion is declared, *and* the excluded row's result is also reported.
  - `"declared_exclusions"`: exclusions/unisolated/failed samples are declared, without reporting their full outcomes.
  - `"missing"`: outcomes are missing with no declared exclusion (or only winners reported).
  - `"open"`: paper text unavailable/insufficient to determine.

## Output Format
Return **only** valid JSON (no markdown commentary outside JSON):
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
