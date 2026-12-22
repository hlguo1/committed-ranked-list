# Rank-Test Candidate Pair Extraction (Extractor B — Strict Audit)

Read only the single paper text in your packet. Extract paired `(predicted, measured)` numbers ONLY when both values appear explicitly as printed text or table entries for the **exact same physical quantity and units** on the **same model-selected candidate**.

## Strict Checks
1. Exclude in-sample training points, validation-split points not synthesized, and figures/bar charts.
2. Separate explicitly labeled negative/low-scoring controls into `negative_controls` (do NOT mix with `candidates`).
3. Verify each candidate is distinct (do not duplicate repeated measurements of one candidate).
4. Set `testable: false` unless at least 3 distinct model-selected candidates have out-of-sample printed `(predicted, measured)` pairs on one shared quantity and unit.

## Output Format
Return **only** valid JSON:
```json
{
  "id": "...",
  "quantity": "name of primary quantity",
  "unit": "unit string",
  "higher_is_better": true,
  "testable": true,
  "reason_if_not_testable": "",
  "candidates": [
    {"name": "...", "predicted": 0.0, "measured": 0.0, "location": "Table X / Sec Y"}
  ],
  "negative_controls": [
    {"name": "...", "predicted": 0.0, "measured": 0.0, "location": "Table X"}
  ]
}
```
