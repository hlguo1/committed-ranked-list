# Committing the Ranked List: A Protocol and an Audit for Model-Guided Materials Discovery

Reproducible code, audited datasets, verbatim prompts, deterministic checker, SHA-256 commitment receipts, and self-contained arXiv LaTeX sources for:

> **Committing the Ranked List: A Protocol and an Audit for Model-Guided Materials Discovery**  
> Haolin Guo (Columbia University, `hg2691@columbia.edu`), Zhiruo Zhao (Barnard College), and Shuyan Chen (Barnard College)

## Quick Offline Verification (Pure Python 3 Stdlib)

No network access, API keys, third-party packages, or `data/cache/` files are required to reproduce every table, statistic, example record, five-record audit, and SHA-256 commitment check:

```bash
python3 code/analyze.py
python3 -W error -m unittest discover -s code/tests -v
```

Determinism check:

```bash
python3 code/analyze.py && cp data/summary_results.json /tmp/sr1.json
python3 code/analyze.py && cmp /tmp/sr1.json data/summary_results.json
rm -f /tmp/sr1.json
```

All **47 unit and integration tests** pass under `python3 -W error`, and `code/analyze.py` emits a byte-identical `data/summary_results.json`.

## Summary of Key Results

### 1. Random Sample of 100 Open-Access Discovery Papers (2019–2026)

From a live OpenAlex frame of **2,441** distinct works (`random.Random(20261114)` shuffle; 1,218 examined through cutoff `W4384405860`, 0-based shuffle rank 1,217; 152 unclipped full texts retrieved, 52 excluded at full text, 100 eligible; 2019–2023: *n* = 22, 2024–2026: *n* = 78):

| Element | Met (✓) | Partly met (~) | Not met (×) | N/A (–) | First 40 (✓) | Raw agree. | Cohen's κ | Gwet's AC1 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| P0 Space | 71/100 | 0/100 | 29/100 | 0/100 | 31/40 | 94/100 | 0.85 | 0.90 |
| P1 Ranking | 0/100 | 0/100 | 100/100 | 0/100 | 0/40 | 98/100 | 0.49 | 0.98 |
| T1 Primary | 8/100 | 92/100 | 0/100 | 0/100 | 2/40 | 96/100 | 0.71 | 0.96 |
| T2 Selectivity | 0/100 | 12/100 | 5/100 | 83/100 | 0/40 | 86/100 | 0.56 | 0.83 |
| T3 Stability | 0/100 | 32/100 | 40/100 | 28/100 | 0/40 | 88/100 | 0.82 | 0.82 |
| T4 Mechanism | 0/100 | 84/100 | 12/100 | 4/100 | 0/40 | 76/100 | 0.36 | 0.73 |
| P3 Falsifiers | 1/100 | 0/100 | 99/100 | 0/100 | 0/40 | 100/100 | 1.00 | 1.00 |
| P4 Reporting | 73/100 | 12/100 | 15/100 | 0/100 | 26/40 | 84/100 | 0.72 | 0.80 |
| R Public record | 0/100 | 0/100 | 100/100 | 0/100 | 0/40 | 100/100 | — | 1.00 |

- **Overall raw pre-adjudication agreement:** `822/900` (`91.3%`, κ = `0.8725`, AC1 = `0.8956`). Both blind extraction passes used isolated subagent sessions with distinct instruction protocols on the same underlying model family.
- **20-paper full-text spot check** (`random.Random(20261115)`, 180 grades): `1/180` error corrected (`0.56%`, 95% Clopper–Pearson CI `0.01%–3.06%`), `7` debatable grades.
- **Original-three-routes sensitivity** (`99` shared + `W4407258550` replacing `W4387025417`): identical counts on all 9 elements.
- **Rank-order test** (10 unanimously testable papers with ≥3 printed out-of-sample pairs; 0 missing digits): `10/10` positive (one-sided sign test *p* = `0.000977`, median ρ = `0.8881`, `6.25` tie-split top-1 hits vs. `1.886` expected chance).

### 2. Four Committed Computational Cycles (SHA-256 Receipts Verified `all_ok=true`)

| Cycle | Testbed | Top | Random | Bottom | T1 | T2 (MAE eV/at) | F1 | F2 (ρ) | F3 |
| ---: | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | WBM (E\_form) | 13/50 | 13/50 | 0/20 | missed (0.26) | met (0.045) | fired (*p* = 0.590) | fired (0.18) | held |
| 2 | WBM (E\_hull) | 40/50 | 4/50 | 0/20 | met (0.80) | missed (0.101) | held (*p* = 4.9×10⁻¹⁴) | held (0.29) | held |
| 3 | Ternaries (396, GPAW) | 10/30 | 1/30 | 0/10 | met (0.33) | met (0.045) | held (*p* = 0.0028) | held (0.88) | held |
| 4 | Ternaries (978, GPAW) | 30–34/80 | 2–3/80 | 0/30 | met (0.38) | met (0.053) | held (*p* ≤ 4.3×10⁻⁸) | held (0.89) | held (*p* = 2.9×10⁻¹⁵) |

- **Materials Project hull reference check:** `1,927/2,000` (`96.35%`) within 1 meV/atom (median error `1.7e-9` eV/atom).
- **GPAW PBE validation vs. MP:** Cycle 3 (27 structures, 13 elements): MAE `0.028` eV/atom (max `0.061`, sign `14/14`, polymorphs `6/6`). Expanded Cycle 4 combined validation (52 structures incl. `ZrAl3` `mp-395`, 29 compounds/polymorphs): MAE `0.033` eV/atom (max `0.087`, sign `28/29`; extra-set polymorphs `4/6`).
- **Cycle 4 transparency notes:** All 190/190 candidates converged within 300 s; one 16-atom reference (`mp-1189767`, `La5Tl3`) exceeded a single bounded 510 s wall-clock pass (493/494 unique DFT jobs resolved; 5/190 candidates marked `unresolved_ref`, all verdicts invariant across worst-case bounds). `La.PBE` was generated via the official `gpaw-setups-24.11.0` command while keeping all 68 existing elements on Ubuntu `gpaw-data 24.1.0-1` (details in [`REPRODUCTION.md`](REPRODUCTION.md)).

### 3. Five-Record Audit & Example Record

- **Five published records** (Tables 5–7): none of the four discovery records meets P1, P3, or R (`Yuan et al. 2024` publisher main text returned HTTP 403 and was graded as a partial record). Dual blind extraction matches author marks `40/45` (A) and `40/45` (B), with `45/45` A–B agreement.
- **Mancilla et al. (2026) exact placement test** over C(16, 3) = 560 placements: *p* = `0.40`, concordance `0.564`.
- **Proposed A₂O₃ corundum example record** (Appendix F): 446 candidates (excluding Mancilla's 16), 61 passing the radius/composition filter, top 8 ranked deterministically by δ = σ(*r*)/r̄.

## Repository Structure

```text
.
├── code/
│   ├── analyze.py                 # Pure-stdlib reproduction -> data/summary_results.json
│   ├── checker.py                 # Deterministic grading rules (main & stricter-text)
│   ├── stats_lib.py               # Exact CI, kappa, AC1, Fisher, Spearman, MWU, placement
│   ├── example_record.py          # Proposed A2O3 corundum example record
│   ├── audit_five_records.py      # Five-record audit (Tables 5–6, Mancilla test)
│   ├── score_table7.py            # Dual-extraction five-record comparison (Table 7)
│   ├── run_wbm_cycle.py           # Frozen Cycles 1–2 WBM/MACE script
│   ├── enumerate_ternaries.py     # Ternary prototype substitution enumeration
│   ├── run_ternary_cycle.py       # Frozen Cycles 3–4 MACE+GPAW script
│   ├── gpaw_worker.py             # Parallel 1-rank GPAW DFT worker pool
│   ├── validate_gpaw_mp.py        # Cycle 3 GPAW vs MP validation (27 structures)
│   ├── validate_gpaw_mp_c4.py     # Cycle 4 expanded GPAW vs MP validation (52 total)
│   ├── build_papers.py            # Generates LaTeX sources from data/summary_results.json
│   └── tests/                     # 47 unit & integration tests (pure stdlib)
├── data/
│   ├── summary_results.json       # Deterministic master output of code/analyze.py
│   ├── sample/                    # 100-paper frame, raw A/B JSONLs, adjudications, spot check, rank test
│   ├── five_records/              # Five-record facts, A/B extractions, Mancilla 16 data
│   └── cycles/                    # Cycles 1–4 DESIGN.md, ranked_list, commitment, receipt, outcome
├── paper/
│   ├── arxiv/                     # Self-contained arXiv sources (main.tex + main.bbl)
│   ├── main.bbl                   # 30-entry bibliography
│   └── README_supp.md             # Anonymous supplementary README template
├── prompts/                       # Verbatim screening, extraction, and rank-test prompts
├── REPRODUCTION.md                # Full step-by-step reproduction guide (incl. DFT & La.PBE notes)
└── LICENSE                        # MIT License
```

Third-party paper full texts and large regenerable computational caches (`data/cache/`) are excluded from version control; every identifier and instruction needed to refetch public inputs is recorded in [`REPRODUCTION.md`](REPRODUCTION.md).

## Citation

```bibtex
@misc{guo2026committing,
  title={Committing the Ranked List: A Protocol and an Audit for Model-Guided Materials Discovery},
  author={Guo, Haolin and Zhao, Zhiruo and Chen, Shuyan},
  year={2026},
  url={https://github.com/hlguo1/committed-ranked-list}
}
```

## License

Released under the [MIT License](LICENSE). Copyright (c) 2026 Haolin Guo, Zhiruo Zhao, and Shuyan Chen.
