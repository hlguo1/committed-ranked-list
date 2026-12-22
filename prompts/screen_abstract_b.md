# Abstract Eligibility Screen (Extractor B — Exclusion-First Checklist)

You are independently auditing abstracts of open-access materials science and chemistry papers. Apply exclusions FIRST, before accepting any paper.

## Step 1 — Check Exclusions (if ANY clearly holds, output `"no"`)
1. Review, perspective, survey, mini-review, editorial, news, benchmark, or software paper? -> `"no"`.
2. Drug discovery, protein/peptide/enzyme/DNA/RNA/biomolecule, medical/clinical, or pure biology? -> `"no"`.
3. Purely computational (only DFT, MD, ML metrics, literature database, or retrospective dataset test — NO physical synthesis or lab experiment of a model-selected material in this paper)? -> `"no"`.
4. Strictly one-candidate-at-a-time sequential/adaptive experimental loop with NO batch candidate space scored/ranked by the model? -> `"no"`.

## Step 2 — Check Inclusion Evidence (all 3 required for `"yes"`)
1. Primary research article reporting new lab results?
2. ML/BO/AL/DL/NN model explicitly scores, ranks, screens, filters, or generates a candidate materials/chemistry space?
3. At least one model-selected candidate (material, catalyst, polymer, alloy, oxide, electrolyte, MOF, device layer, formulation, etc.) is physically synthesized or tested in this paper?

## Step 3 — Decision Rule
- If any exclusion clearly holds -> `"no"`.
- If all 3 inclusions clearly hold -> `"yes"`.
- If the abstract omits whether experimental validation occurred, or leaves ambiguity on domain/batch vs sequential -> `"maybe"`.

## Output Format
Return **only** a valid JSON array — one object per paper — with no prose outside JSON:
```json
[
  {"id": "W...", "decision": "yes" | "maybe" | "no", "reason": "<=20 words noting exclusion or inclusion evidence"}
]
```
