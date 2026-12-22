# Abstract Eligibility Screen (Extractor A — Direct Protocol)

You are evaluating abstracts of open-access materials science and chemistry papers for a systematic audit of model-guided discovery.

## Eligibility Criteria (all 3 must hold)
1. **Primary research article** (not a review, perspective, commentary, tutorial, dataset-only note, or benchmark-only paper).
2. **ML-guided candidate scoring/generation:** A machine-learning or statistical model (ML, DL, active learning, neural network, Bayesian optimization, GNN, generative model, or learned surrogate) scores, ranks, filters, or generates multiple candidate materials/compositions/structures/formulations.
3. **Same-paper synthesis or experimental testing:** At least one model-selected candidate is synthesized or experimentally fabricated/tested within the same paper.

## Exclusions
- One-candidate-at-a-time closed-loop/sequential optimization with no multi-candidate scoring batch.
- Drug discovery, medicinal chemistry, small-molecule pharmacology, protein/peptide/biomolecule design, or clinical assays.
- Purely computational papers (DFT/MD/simulation only, no physical synthesis or experimental validation of model-selected candidates).

## Output Format
Return **only** a valid JSON array — one object per paper in the packet — with no markdown commentary outside JSON:
```json
[
  {"id": "W...", "decision": "yes" | "maybe" | "no", "reason": "<=20 words citing title/abstract"}
]
```
Use `"yes"` when all 3 criteria clearly hold, `"maybe"` when ambiguous from title+abstract alone (e.g., synthesis unclear or unclear if sequential vs batch), and `"no"` when any exclusion clearly applies or a criterion clearly fails.
