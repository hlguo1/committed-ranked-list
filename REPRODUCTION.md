# Reproduction Guide

This release reproduces every table, statistic, example record, five-record audit,
100-paper literature audit, rank-order test, and committed computational cycle in
*Committing the Ranked List: A Protocol and an Audit for Model-Guided Materials Discovery*.

## 1. Fast Offline Verification (Pure Python 3 Stdlib)

No network access, API keys, third-party packages, or `data/cache/` files are required.

```bash
python3 code/analyze.py
python3 -W error -m unittest discover -s code/tests -v
```

Running `python3 code/analyze.py` reads only released files under `data/` and writes
a deterministic, byte-identical `data/summary_results.json`.

Verify determinism:

```bash
python3 code/analyze.py && cp data/summary_results.json /tmp/sr1.json
python3 code/analyze.py && cmp /tmp/sr1.json data/summary_results.json
rm -f /tmp/sr1.json
```

## 2. Protocol Checker and Example Record

- `code/checker.py`: Deterministic grading rules (Appendix A) for main and stricter-text variants.
- `code/stats_lib.py`: Exact Clopper--Pearson binomial intervals, Cohen's $\kappa$, Gwet's AC1, one-sided Fisher exact test, Spearman $\rho$ with average ranks, exact/Monte Carlo rank permutation test, one-sided binomial sign test, one-sided Mann--Whitney $U$ test with tie and continuity correction, and exact placement test.
- `code/example_record.py`: Generates the proposed $\text{A}_2\text{O}_3$ corundum example record (446 candidates, 61 passing the radius/composition filter, top 8 ranked by $\delta = \sigma(r)/\bar{r}$).

## 3. Literature Audit (Section 5, Tables 2--3, 8--11)

- Query: OpenAlex `/works` (`filter=title_and_abstract.search:("machine learning" OR "deep learning" OR "active learning" OR "neural network" OR "Bayesian optimization") AND (discovery OR screening) AND (synthesized OR "experimental validation" OR experimentally),publication_year:2019-2026,type:article|preprint,open_access.is_oa:true,primary_topic.field.id:25|16`). The live query snapshot yielded 2,441 distinct works (`data/sample/frame_ids_sorted.txt`).
- Shuffle: `random.Random(20261114).shuffle(ids)`.
- Prompts: verbatim extraction, screening, and rank-test prompts are in `prompts/`.
- Raw dual-pass extractions (frozen, unaltered): `data/sample/extractions_a.jsonl`, `data/sample/extractions_b.jsonl`, `data/sample/agreement_raw.json`.
- Note on extractors: both blind extraction passes used separate, isolated read-only subagent sessions with distinct instruction protocols (Extractor A and Extractor B) running the same underlying model family.
- Eligibility adjudications: `data/sample/eligibility_adjudications.json`.
- Sample funnel & frozen 100 eligible IDs: `data/sample/funnel_counts.json`, `data/sample/sample_100_ids.json`.
- Grade adjudications (69-paper union of disagreements, rare positives, and raw `P4=missing`): `data/sample/adjudications_100.json`.
- 20-paper full-text spot check (`random.Random(20261115).sample(sample_100_ids, 20)`): `data/sample/spotcheck_20.json`.
- Final 100-paper marks: `data/sample/sample_100_final.json`.
- Original-three-routes replacement (Table 8): `data/sample/orig3_replacement_W4407258550.json`.
- Rank-test extractions and summary (Table 11): `data/sample/rank_test_a.jsonl`, `data/sample/rank_test_b.jsonl`, `data/sample/rank_test_100.json`.

Third-party paper full texts are **not** redistributed; only OpenAlex identifiers, DOIs, short factual quotes, and grades are included.

## 4. Five-Record Audit (Section 7, Tables 5--7)

- `code/audit_five_records.py` and `code/score_table7.py` reproduce Tables 5--7 and the Mancilla et al. (2026) exact placement test (`p = 0.40`, concordance `0.564`).
- `data/five_records/author_facts.json`, `extractor_a.json`, `extractor_b.json`, `mancilla_16.json`, `audit_summary.json`, `table7_summary.json`.
- Transparency note: Yuan et al. (2024) publisher main text returned HTTP 403; it was graded as a partial record from the publicly accessible abstract and metadata, leaving P1, P3, P4, and R open.

## 5. Committed Computational Cycles (Section 6, Table 4)

### Cycles 1 and 2 (WBM / MACE-MP-0 medium)
- Script (frozen after Cycle 1 commitment): `code/run_wbm_cycle.py`.
- Inputs: `wbm-init-structs.jsonl.gz`, `wbm-summary.csv.gz`, `mp-elemental-reference-entries.json.gz`, and `mp.jsonl` (Materials Project 2023-02-07 mirror).
- Random draws: Cycle 1 pool `random.Random(7351)`, random arm `random.Random(7352)`; Cycle 2 disjoint pool `random.Random(7353)`, random arm (via same seeded split).
- Commands:
  ```bash
  python3 code/run_wbm_cycle.py --cycle 1 --chunk 165 --workers 4
  python3 code/run_wbm_cycle.py --cycle 1 --commit
  python3 code/run_wbm_cycle.py --cycle 1 --evaluate
  ```
- Commitments and receipts: `data/cycles/cycle{1,2}/{DESIGN.md,ranked_list.json,commitment.json,reviewer_receipt.json,outcome.json}`.

### Cycles 3 and 4 (Enumerated Ternaries / MACE-MP-0 + GPAW PBE DFT)
- Scripts (frozen after Cycle 3 commitment): `code/enumerate_ternaries.py`, `code/run_ternary_cycle.py`, `code/gpaw_worker.py`.
- Validation scripts: `code/validate_gpaw_mp.py` (Cycle 3, 27 structures), `code/validate_gpaw_mp_c4.py` (Cycle 4 expanded elements + `ZrAl3` `mp-395`).
- Locked CPU GPAW settings (chosen and validated against Materials Project before Cycle 3 DFT labeling): `PW(400)`, `kdens=2.0` (`gamma=True`), `relax_steps=0` (single-point on winning MACE-relaxed structure), `convergence={"density": 1e-3, "eigenstates": 1e-6}`, `FermiDirac(0.05)`, spin-paired, Niggli-reduced cell, grid-safe symmetry (`blowup<=1.5 -> {}` else `{"point_group": False}`), OpenBLAS serial BLAS.
- Lanthanum PAW dataset (Cycle 4): Ubuntu `gpaw-data 24.1.0-1` omits lanthanides (added in `gpaw-setups-24.11.0`). To evaluate Cycle 4 `La` phases while keeping all 68 existing elements on the exact same `24.1.0-1` setups, `La.PBE` was generated into a secondary directory via the official `24.11.0` GPAW command `gpaw dataset La -sw -r2.2 -P5s,6s,5p,6p,5d,d,4f,f,G -fPBE -o <extra_dir>/La.PBE`, invoked with `GPAW_SETUP_PATH=/usr/share/gpaw-setups:<extra_dir>` (validated on `LaSb`, `LaAs`, and `LaIn` vs. Materials Project: formation-energy MAE `0.041 eV/atom`).
- Cycle 4 wall-clock timeout note: All 190/190 candidates converged within `300 s`. Seven large 15--16 atom reference phases hit the `300 s` wall-clock cap and received a single bounded pass at `--timeout 510` with identical physics settings (`PW(400)`, `kdens=2.0`, `relax_steps=0`, `convergence={"density": 1e-3, "eigenstates": 1e-6}`), resolving 6 of 7 (`mp-12612`, `mp-10961`, `mp-1106000`, `mp-1536`, `mp-30412`, `mp-681992`); `mp-1189767` (`La5Tl3`, 16 atoms) remained unresolved (`493/494` unique DFT jobs resolved), leaving 5/190 candidates (`4` top, `1` random) marked `unresolved_ref` with all T1/T2/F1/F2/F3 verdicts invariant across worst-case bounds.
- Unlike the earlier input-selection script issue noted in the original draft, `run_ternary_cycle.py` starts DFT directly from the **winning** MACE-relaxed substitution structure (`winning_sub_id`).
- Commands:
  ```bash
  python3 code/run_ternary_cycle.py --cycle 3 --mace --workers 4 --chunk 250
  python3 code/run_ternary_cycle.py --cycle 3 --commit
  python3 code/run_ternary_cycle.py --cycle 3 --dft --ecut 400 --kdens 2.0 --relax-steps 0 --convergence '{"density": 1e-3, "eigenstates": 1e-6}' --workers 4 --timeout 300 --chunk 60 --ref-cache data/cache/gpaw_refs_shared.jsonl
  python3 code/run_ternary_cycle.py --cycle 3 --evaluate
  ```
- Commitments and receipts: `data/cycles/cycle{3,4}/{DESIGN.md,ranked_list.json,commitment.json,reviewer_receipt.json,dft_config.json,outcome.json}`.
