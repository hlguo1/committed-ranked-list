# Cycle 2 Protocol Record (Pre-Label Commitment)

- **P0 (Space):** 1,000 WBM structures with ≤40 initial sites drawn without labels (`random.Random(7352)`, Cycle 2 disjoint from Cycle 1). Model: `MACE-MP-0` medium (`2023-12-03-mace-128-L1_epoch-199.model`, SHA-256 `01bfe22100139f424713cf921144e5509cbe353d67aa9fa1be9c6e1e0ed35845`, `float64`), ASE `FIRE` on `FrechetCellFilter` (`fmax = 0.05 eV/A`, max 500 steps), MP2020 compatibility (`GGA+U` for O/F oxides with standard MP U values).
- **P1 (Ranking):** Ranked ascending by predicted energy above hull (MP 2023-02-07 reference, MP2020 corrected); ties broken by WBM ID; non-converged structures ranked last. Arms: top 50 (ranks 1–50), random 50 drawn from 0-based ranks 50–979 (`random.Random(7353)`), bottom 20 (ranks 981–1000).
- **P2 (Tiers):**
  - **T1:** Stable fraction (`e_above_hull_mp2020_corrected_ppd_mp <= 0`) among top 50 ≥ 0.40.
  - **T2:** MAE over top 50 ≤ 0.10 eV/atom (Cycle 1: formation energy; Cycle 2: hull distance).
- **P3 (Falsifiers):**
  - **F1:** One-sided Fisher exact test (top 50 stable > random 50 stable) fails to reach `p < 0.05`.
  - **F2:** Within-top-50 Spearman ρ between predicted and DFT hull distance < 0.20.
  - **F3:** Bottom 20 stable fraction ≥ random 50 stable fraction.
- **P4 (Reporting):** All 120 arm outcomes and all 1,000 relaxation convergence counts reported.
- **R (Commitment):** Local commit hash & UTC timestamp recorded in `commitment.json` before WBM labels are opened.
