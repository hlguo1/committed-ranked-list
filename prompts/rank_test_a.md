# Rank-Test Candidate Pair Extraction (Extractor A)

Read only the single paper text in your packet. List **every** model-selected candidate for which **both** a model-predicted value AND an experimentally measured value of the **same primary quantity** (same units) are **printed numerically in text or tables**.

## Rules
- **NEVER** read values off figures/plots.
- **NEVER** include negative controls or baseline/literature compounds inside `candidates`; list negative controls separately under `negative_controls`.
- Skip if predictions are only in-sample training fits, or only class labels/probabilities without a continuous measured quantity (unless comparing predicted probability with binary outcome).
- Record whether higher predicted/measured value is better (`higher_is_better`: `true` or `false`).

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
