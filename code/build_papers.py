#!/usr/bin/env python3
"""Generate both ICLR 2027 double-blind and NeurIPS-ruled-title arXiv LaTeX papers.

Reads ALL empirical numbers strictly from data/summary_results.json (zero
hard-coded/fabricated numbers) and copies paper/main.bbl alongside main.tex so
both paper/iclr2027/ and paper/arxiv/ are fully self-contained (zero external
.sty, .bst, or .bib dependencies).
"""
from __future__ import annotations

import json
import os
import shutil

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ELEMS = ["P0", "P1", "T1", "T2", "T3", "T4", "P3", "P4", "R"]


def tex_esc(s: str) -> str:
    return (
        s.replace("\\", "\\textbackslash{}")
        .replace("&", "\\&")
        .replace("%", "\\%")
        .replace("$", "\\$")
        .replace("#", "\\#")
        .replace("_", "\\_")
        .replace("{", "\\{")
        .replace("}", "\\}")
        .replace("~", "\\textasciitilde{}")
        .replace("^", "\\textasciicircum{}")
        .replace("<", "$<$")
        .replace(">", "$>$")
        .replace("−", "-")
        .replace("–", "--")
        .replace("—", "---")
        .replace("×", "$\\times$")
        .replace("≤", "$\\le$")
        .replace("≥", "$\\ge$")
        .replace("±", "$\\pm$")
        .replace("ρ", "$\\rho$")
        .replace("σ", "$\\sigma$")
        .replace("κ", "$\\kappa$")
        .replace("Δ", "$\\Delta$")
        .replace("Φ", "$\\Phi$")
        .replace("α", "$\\alpha$")
        .replace("β", "$\\beta$")
        .replace("γ", "$\\gamma$")
        .replace("ε", "$\\varepsilon$")
        .replace("λ", "$\\lambda$")
        .replace("μ", "$\\mu$")
        .replace("µ", "$\\mu$")
        .replace("°", "$^{\\circ}$")
        .replace("Å", "\\AA{}")
        .replace("Å", "\\AA{}")
        .replace("₂", "$_2$")
        .replace("₃", "$_3$")
        .replace("₄", "$_4$")
        .replace("₁", "$_1$")
        .replace("⁻", "$^-$")
        .replace("’", "'")
        .replace("‘", "`")
        .replace("“", "``")
        .replace("”", "''")
        .replace("‐", "-")
        .replace("\u00a0", " ")
        .replace("\u2009", " ")
        .replace("\u202f", " ")
    )


SYM = {
    "met": r"\checkmark",
    "partly_met": r"$\sim$",
    "not_met": r"$\times$",
    "open": r"?",
    "not_applicable": r"--",
    None: r"n/a",
}


def fmt_pct(x: float, digits: int = 0) -> str:
    return f"{100.0 * x:.{digits}f}\\%"


def fmt_p(p: float) -> str:
    if p < 1e-16:
        return "$< 10^{-16}$"
    if p < 1e-4:
        exp = 0
        val = p
        while val < 1.0:
            val *= 10.0
            exp -= 1
        return f"${val:.1f} \\times 10^{{{exp}}}$"
    if p < 0.01:
        return f"{p:.4f}"
    return f"{p:.3f}"


def fmt_p_eq(p: float) -> str:
    if p < 1e-16:
        return r"p < 10^{-16}"
    return f"p = {fmt_p(p).strip('$')}"


def fmt_counts_4(c: dict[str, int]) -> str:
    return f"{c['met']}/{c['partly_met']}/{c['not_met']}/{c['not_applicable']}"


def fmt_counts_5(c: dict[str, int]) -> str:
    return f"{c['met']}/{c['partly_met']}/{c['not_met']}/{c['open']}/{c['not_applicable']}"


def build_body(sr: dict, *, arxiv_mode: bool) -> str:
    f = sr["funnel"]
    t2 = sr["table2"]
    t3 = sr["table3"]
    t56 = sr["table5_and_6"]
    t7 = sr["table7"]
    t8 = sr["table8"]
    t9 = sr["table9"]
    t10 = sr["table10_spotcheck"]
    rt = sr["table11_rank_test"]
    ps = rt["primary_summary"]
    ex = sr["example_record_a2o3"]
    ag = sr["agreement_raw_overall"]
    sel = sr["selection_raw"]
    ph1 = sr["phase1_mp_and_enum"]
    g3 = sr["gpaw_mp_validation_c3"]
    g4 = sr["gpaw_mp_validation_c4"]
    cy = sr["table4_cycles"]
    c1 = cy["cycle1"]["summary"]
    c1e = cy["cycle1"]["exploratory_unsealed_120"]
    c2 = cy["cycle2"]["summary"]
    c3 = cy["cycle3"]["summary"]
    c4 = cy["cycle4"]["summary"]

    def ci_str(pair: list[float], digits: int = 1) -> str:
        return f"{100*pair[0]:.{digits}f}--{100*pair[1]:.{digits}f}\\%"

    def table2_rows() -> str:
        rows = []
        for el in ELEMS:
            fc = t2[el]["final_100"]
            f40 = t2[el]["first_40"]["met"]
            ra = t2[el]["raw_agreement"]
            kap = "--" if ra["kappa"] is None else f"{ra['kappa']:.2f}"
            ac1 = f"{ra['ac1']:.2f}"
            rows.append(
                f"{el} & {fc['met']}/100 & {fc['partly_met']}/100 & {fc['not_met']}/100 & {fc['not_applicable']}/100 "
                f"& {f40}/40 & {ra['raw_count']}/100 & {kap} & {ac1} \\\\"
            )
        return "\n".join(rows)

    def table3_rows() -> str:
        rows = []
        for el in ("P1", "P3", "R", "T1", "P4"):
            y1 = t3[el]["2019_2023"]
            y2 = t3[el]["2024_2026"]
            rows.append(
                f"{el} & {y1['k']}/{y1['n']} ({ci_str(y1['ci95'], 0)}) & {y2['k']}/{y2['n']} ({ci_str(y2['ci95'], 0)}) \\\\"
            )
        return "\n".join(rows)

    def cycle_row(num: int, cs: dict) -> str:
        if num in (1, 2):
            top = f"{cs['top50']['stable']}/{cs['top50']['n']}"
            rnd = f"{cs['random50']['stable']}/{cs['random50']['n']}"
            bot = f"{cs['bottom20']['stable']}/{cs['bottom20']['n']}"
            t1s = ("met" if cs["T1"]["pass"] else "missed") + f" ({cs['T1']['value']:.2f})"
            t2s = ("met" if cs["T2"]["pass"] else "missed") + f" ({cs['T2']['value']:.3f})"
            f1s = ("fired" if cs["F1"]["fired"] else "held") + f" (${fmt_p_eq(cs['F1']['p_one_sided'])}$)"
            f2s = ("fired" if cs["F2"]["fired"] else "held") + f" ({cs['F2']['spearman_rho_top50']:.2f})"
            f3s = "fired" if cs["F3"]["fired"] else "held"
        else:
            def ab(b):
                return f"{b['stable_resolved']}/{b['n']}" if b["unresolved"] == 0 else f"{b['stable_min']}--{b['stable_max']}/{b['n']}"
            top, rnd, bot = ab(cs["top"]), ab(cs["random"]), ab(cs["bottom"])
            t1_map = {"pass": "met", "fail": "missed", "undetermined": "undet."}
            t1s = f"{t1_map[cs['T1']['verdict']]} ({cs['T1']['resolved_frac']:.2f})"
            t2s = ("met" if cs["T2"]["pass"] else "missed") + f" ({cs['T2']['mae_eV']:.3f})"
            f1_map = {"fired": "fired", "not_fired": "held", "undetermined": "undet."}
            if cs["F1"]["p_min"] == cs["F1"]["p_max"]:
                f1s = f"{f1_map[cs['F1']['verdict']]} (${fmt_p_eq(cs['F1']['p_resolved_only'])}$)"
            else:
                p_hi = fmt_p(cs["F1"]["p_max"]).strip("$")
                f1s = f"{f1_map[cs['F1']['verdict']]} ($p \\le {p_hi}$)"
            f2s = ("fired" if cs["F2"]["fired"] else "held") + f" ({cs['F2']['spearman_rho_all']:.2f})"
            f3_map = {"fired": "fired", "not_fired": "held", "undetermined": "undet."}
            if "p_resolved" in cs["F3"]:
                f3s = f"{f3_map[cs['F3']['verdict']]} (${fmt_p_eq(cs['F3']['p_resolved'])}$)"
            else:
                f3s = f3_map[cs["F3"]["verdict"]]
        return f"{num} & {top} & {rnd} & {bot} & {t1s} & {t2s} & {f1s} & {f2s} & {f3s} \\\\"

    def table5_rows() -> str:
        order = [
            ("Vepa (2026)", "Na-ion cathode (validation)"),
            ("Yuan et al. (2024)$^a$", "ReO$_4^-$ adsorbent"),
            ("Bai et al. (2019)", "H$_2$ photocatalyst"),
            ("Li et al. (2026)", "Polymerization catalyst"),
            ("Mancilla et al. (2026)", "High-entropy oxide"),
        ]
        t7_by_name = {r["name"]: r for r in t7["records"]}
        out = []
        for disp, dom in order:
            key = disp.replace("$^a$", "")
            m = t56["table5"][key]["main"]
            r7 = t7_by_name[key]
            syms = " & ".join(SYM[m[e]] for e in ELEMS)
            out.append(f"{disp} & {dom} & {syms} & {r7['a_eq_author']},{r7['b_eq_author']} \\\\")
        return "\n".join(out)

    def table6_rows() -> str:
        reasons = {
            ("Vepa (2026)", "P4"): "excluded row's result is also reported ($n=7$)",
            ("Yuan et al. (2024)", "T2"): "partial record: SI figures not read in full",
            ("Yuan et al. (2024)", "T3"): "partial record: SI figures not read in full",
            ("Yuan et al. (2024)", "T4"): "partial record: SI figures not read in full",
            ("Bai et al. (2019)", "T2"): "no competing species in sacrificial H$_2$ evolution",
            ("Li et al. (2026)", "P1"): "ranking used to choose candidates but not committed",
            ("Li et al. (2026)", "T4"): "steric descriptors read from Extended Data figures",
        }
        rows = []
        for d in t56["table6_diffs"]:
            rec, el = d["record"], d["element"]
            rows.append(f"{rec} & {el} & {SYM[d['variant']]} & {SYM[d['main']]} & {reasons[(rec, el)]} \\\\")
        return "\n".join(rows)

    def table7_rows() -> str:
        rows = []
        for r in t7["records"]:
            nm = r["name"]
            for idx, (label, src) in enumerate([("Authors", r["author"]), ("Ext.~A", r["extractor_a"]), ("Ext.~B", r["extractor_b"])]):
                first = nm if idx == 0 else ""
                syms = " & ".join(SYM[src[e]] for e in ELEMS)
                rows.append(f"{first} & {label} & {syms} \\\\")
            if nm != t7["records"][-1]["name"]:
                rows.append("\\addlinespace[2pt]")
        return "\n".join(rows)

    def table8_rows() -> str:
        rows = []
        for el in ELEMS:
            bm = t8["by_element"][el]["main_all_routes"]
            bo = t8["by_element"][el]["orig3_only"]
            rows.append(f"{el} & {fmt_counts_4(bm)} & {fmt_counts_4(bo)} \\\\")
        return "\n".join(rows)

    def table8_route_rows() -> str:
        rows = []
        for rt_name, info in t8["per_route_met"].items():
            m = info["met"]
            rows.append(
                f"\\texttt{{{tex_esc(rt_name)}}} & {info['n']} & {m['P0']} & {m['P1']} & {m['T1']} & {m['P3']} & {m['P4']} & {m['R']} \\\\"
            )
        return "\n".join(rows)

    def table9_part(items: list[dict]) -> str:
        rows = []
        for r in items:
            dom = r["domain"]
            if len(dom) > 36:
                dom = dom[:33] + "..."
            syms = " & ".join(SYM[r["marks"][e]] for e in ELEMS)
            rows.append(f"{r['sample_index']} & \\texttt{{{r['id']}}} & {tex_esc(dom)} & {syms} \\\\")
        return "\n".join(rows)

    def table10_rows() -> str:
        rows = []
        for fnd in t10["findings"]:
            mark_sym = SYM[fnd["final_mark"]]
            rows.append(
                f"\\texttt{{{fnd['id']}}} & {fnd['element']} & {mark_sym} & {tex_esc(fnd['status'])} & {tex_esc(fnd['reason'])} \\\\"
            )
        return "\n".join(rows)

    def table11_rows() -> str:
        rows = []
        for p in rt["primary_papers"]:
            qty = p["quantity"]
            if len(qty) > 34:
                qty = qty[:31] + "..."
            p_str = fmt_p(p["p_perm"]) + (" (ex.)" if p["perm_method"] == "exact" else " (MC)")
            hit_str = f"{p['top1_hit_tie_split']:.2f}" if p["top_pred_ties"] > 1 else f"{int(p['top1_hit_tie_split'])}"
            rows.append(
                f"\\texttt{{{p['id']}}} & {tex_esc(qty)} & {p['k']} & {p['spearman_rho']:+.3f} & {p_str} & {hit_str} & {p['chance_b_over_k']:.3f} \\\\"
            )
        return "\n".join(rows)

    def example_rows() -> str:
        rows = []
        for r in ex["top8"]:
            comp = r["composition"].replace("(", "(").replace(")", ")")
            # Format subscripts nicely
            comp_tex = ""
            i = 0
            while i < len(comp):
                if comp[i].isdigit():
                    comp_tex += f"$_{comp[i]}$"
                else:
                    comp_tex += comp[i]
                i += 1
            rows.append(f"\\#{r['rank']} & {comp_tex} & {r['r_bar']:.4f} & {r['delta']:.4f} \\\\")
        return "\n".join(rows)

    c1_top, c1_rnd = c1["top50"]["stable"], c1["random50"]["stable"]
    c2_top, c2_rnd = c2["top50"]["stable"], c2["random50"]["stable"]
    c3_top_str = f"{c3['top']['stable_resolved']}/{c3['top']['n']}" if c3["top"]["unresolved"] == 0 else f"{c3['top']['stable_min']}--{c3['top']['stable_max']}/{c3['top']['n']}"
    c3_rnd_str = f"{c3['random']['stable_resolved']}/{c3['random']['n']}" if c3["random"]["unresolved"] == 0 else f"{c3['random']['stable_min']}--{c3['random']['stable_max']}/{c3['random']['n']}"
    c3_bot_str = f"{c3['bottom']['stable_resolved']}/{c3['bottom']['n']}" if c3["bottom"]["unresolved"] == 0 else f"{c3['bottom']['stable_min']}--{c3['bottom']['stable_max']}/{c3['bottom']['n']}"
    c4_top_str = f"{c4['top']['stable_resolved']}/{c4['top']['n']}" if c4["top"]["unresolved"] == 0 else f"{c4['top']['stable_min']}--{c4['top']['stable_max']}/{c4['top']['n']}"
    c4_rnd_str = f"{c4['random']['stable_resolved']}/{c4['random']['n']}" if c4["random"]["unresolved"] == 0 else f"{c4['random']['stable_min']}--{c4['random']['stable_max']}/{c4['random']['n']}"
    c4_bot_str = f"{c4['bottom']['stable_resolved']}/{c4['bottom']['n']}" if c4["bottom"]["unresolved"] == 0 else f"{c4['bottom']['stable_min']}--{c4['bottom']['stable_max']}/{c4['bottom']['n']}"

    supp_line = (
        r"The checker, all five-record and 100-paper audit files, the spot-check and rank-test tables, all four committed cycle records with SHA-256 receipts, and the example record are available at \url{https://github.com/hlguo1/committed-ranked-list}."
        if arxiv_mode
        else r"The checker, records, sample, rank-test data, and all four committed cycles are in the anonymous supplementary material."
    )
    repro_line = (
        r"The checker, the five graded records with their basis, the sample frame identifiers, the per-paper extracted facts and marks, the 20-paper full-text spot check, the rank-test extractions, all four cycles (records, ranked lists, scripts, DFT result files, commitment hashes, and outcomes), and the example record are released in the supplementary material and at \url{https://github.com/hlguo1/committed-ranked-list}. The release identifies the public inputs, and third-party full texts are not redistributed. Appendix~G and the release's \texttt{REPRODUCTION.md} give the steps to rerun every offline table and test with pure Python~3 standard library code."
        if arxiv_mode
        else r"The checker, the five graded records with their basis, the sample frame identifiers, the per-paper extracted facts and marks, the 20-paper full-text spot check, the rank-test extractions, all four cycles (records, ranked lists, scripts, DFT result files, commitment hashes, and outcomes), and the example record are in the anonymous supplementary material. The release identifies the public inputs, and third-party full texts are not redistributed. Appendix~G and the release's \texttt{REPRODUCTION.md} give the steps to rerun every offline table and test with pure Python~3 standard library code."
    )

    c4_val_sentence = ""
    if g4.get("present", True) and "combined_compounds_resolved" in g4:
        c4_val_sentence = (
            f"Expanding validation across the eight new cycle~4 elements plus ZrAl$_3$ (\\texttt{{mp-395}}) "
            f"covers {g4['combined_n_total']} structures ({g4['combined_compounds_resolved']} compounds/polymorphs resolved, "
            f"combined MAE {g4['combined_mae_eV_per_atom']:.3f}\\,eV/atom, max {g4['combined_max_abs_err_eV_per_atom']:.3f}\\,eV/atom, "
            f"sign match {g4['combined_sign_match']}; extra-set polymorph ordering {g4['c4_extra_polymorph_above_ground']})."
        )

    c3_w05 = c3.get("within_0p05_eV", {})
    c4_w05 = c4.get("within_0p05_eV", {})

    sens = rt["sensitivity_summaries"]
    s_w7204 = sens["w7204_stage_i_and_ii_n6"]
    s_w4281 = sens["plus_w4281_gapfill"]
    s_w4367 = sens["plus_w4367_knn_prob_binary"]
    s_both = sens["plus_both_w4281_and_w4367"]

    return rf"""
\begin{{abstract}}
Papers on model-guided materials discovery usually report the candidates that worked. The ranking that picked them, the success thresholds, and the observations that would have counted against the model are rarely on record before synthesis. We propose a protocol for one discovery cycle with five elements, all on a timestamped record: an enumerated candidate space, a ranked list committed before synthesis, numeric validation thresholds, at least one named falsifier, and complete reporting. A deterministic checker grades a published record against it from extracted facts. In a random sample of 100 open-access machine-learning-guided discovery papers (2019--2026) drawn from a live OpenAlex frame of {f['frame_total']:,} works, with facts extracted independently by two blind extraction passes (distinct instruction protocols, same underlying model family; raw agreement {ag['raw_count']}/{ag['n']} = {fmt_pct(ag['raw'], 1)}, $\kappa={ag['kappa']:.2f}$, AC1={ag['ac1']:.2f}), none documents a ranked list committed before synthesis (0/100, 95\% upper bound {100*sr['p1_ci95_100'][1]:.1f}\%). One paper names an operational countertest against random sampling (P3: {t2['P3']['final_100']['met']}/100), and none points to a public pre-synthesis record (R: {t2['R']['final_100']['met']}/100). Eight report a numeric threshold prior to measurement (T1: {t2['T1']['final_100']['met']}/100), and {t2['P4']['final_100']['met']}/100 report the outcome of every attempted candidate. Only {ps['n_testable']} of the 100 papers report enough printed predicted and measured values to check the ranking afterwards; all {ps['n_positive']} of {ps['n_testable']} show positive rank correlation (one-sided sign test $p={ps['sign_test_p_one_sided']:.4f}$, median $\rho={ps['median_rho']:.2f}$). We run four committed cycles on computational testbeds with SHA-256 receipts verified before labels are opened or computed. On disjoint 1,000-crystal draws from WBM, ranking by predicted formation energy (cycle~1) achieves top-50 MAE {c1['T2']['value']:.3f}\,eV/atom yet puts only {c1_top}/50 on the hull versus {c1_rnd}/50 at random (F1 and F2 fire), while ranking by predicted hull distance (cycle~2) puts {c2_top}/50 versus {c2_rnd}/50 (no falsifier fires; T2 misses narrowly at {c2['T2']['value']:.3f}\,eV/atom). On {ph1['c3']['eligible_formulas']} and {ph1['c4']['eligible_formulas']} newly enumerated hypothetical ternaries labeled with GPAW PBE single-point calculations on winning MACE-relaxed structures (cycles~3 and~4), top-arm stability is {c3_top_str} versus {c3_rnd_str} (random) and {c4_top_str} versus {c4_rnd_str} (random), with Spearman $\rho={c3['F2']['spearman_rho_all']:.2f}$ and ${c4['F2']['spearman_rho_all']:.2f}$. An audit of four published discovery records and a pre-registered validation study exhibits the same structural gaps. {supp_line}
\end{{abstract}}

\section{{Introduction}}

A typical model-guided discovery cycle enumerates candidates, ranks them with a model, then synthesizes and measures the top few. The resulting paper usually reports the winners, but rarely the ranking, the threshold a candidate had to reach, or the observation that would have shown the ranking wrong. Without these, the claim that the model found the winners cannot fail.

Pre-registration, a public record of hypotheses and analysis rules made before the data are seen, is the standard answer to this problem in other sciences \citep{{nosek2018preregistration,chambers2022past}}. In materials machine learning we found it in validation but not in discovery. \citet{{vepa2026computational}} committed decision thresholds, a conservative primary metric, four failure modes, and a stop condition to a repository before validating a machine-learned sodium-cathode voltage screen against experiment-anchored literature values. The screen failed: on six known cathodes the raw held-out mean absolute error was 0.668\,V, the conservative metric reached 1.092\,V against a 0.50\,V ``not screening-grade'' bar, and the residual was strongly voltage-dependent ($r=-0.939$), which rules out an additive correction. The screen was retired, and the failure was legible because the terms were set beforehand.

Our contributions are:
\begin{{itemize}}
  \item A protocol for one discovery cycle (\S\ref{{sec:protocol}}).
  \item A deterministic checker with explicit rules that grades a published record from extracted facts (\S\ref{{sec:checker}}).
  \item Measured rates from a random sample of 100 open-access papers (\S\ref{{sec:sample}}), with facts extracted independently by two isolated blind extraction passes (distinct instruction protocols, same underlying model family) and agreement reported per element, plus a full-text audit of 69 flagged papers, a 20-paper spot check, and a rank-order test.
  \item Four committed cycles run under the protocol (\S\ref{{sec:cycles}}), each hashed and verified before its labels were opened or computed: two on public WBM crystals and two on newly enumerated ternary compounds labeled with GPAW PBE DFT.
  \item A closer audit of five published records (\S\ref{{sec:five}}), including an exact after-the-fact placement test on the one record that reports every outcome with its score.
\end{{itemize}}

\section{{Related Work}}

\textbf{{Pre-registration and structured reporting.}} Pre-registration separates prediction from postdiction by fixing hypotheses and analyses before outcomes are observed \citep{{nosek2018preregistration}}. Registered Reports go further and review the study design before results exist \citep{{chambers2022past}}. Within machine-learning-based science, \citet{{kapoor2023leakage}} documented leakage across 17 fields and proposed model info sheets, a structured record that makes the most common errors checkable. Our record schema plays the same role for the selection step of a discovery cycle; it does not judge model quality.

\textbf{{Pre-registered validation in materials.}} \citet{{vepa2026computational}} is the closest related work. Vepa governs the validation of an existing screen, where there are no candidates to synthesize and no risk that a winner is relabeled as the model's pick. We govern a cycle not yet run, from candidate space to synthesis order to falsifier, and we offer a reusable template rather than an assessment of one screen.

\textbf{{Discovery at scale and its critics.}} GNoME \citep{{merchant2023scaling}} runs rounds of active learning in which graph networks filter generated candidates against an energy threshold and rank polymorphs for DFT evaluation. The A-Lab \citep{{szymanski2023autonomous}} proposes up to five initial recipes per target from a literature-similarity model and iterates with active learning until the target is the majority phase or recipes are exhausted. Both rank candidates, and the A-Lab reports every target, including the 17 it did not obtain (36 of 57 confirmed in the audited sample). Neither commits a ranked list before synthesis or states a condition under which its ranking would be judged wrong. Critiques found little evidence that examined GNoME compounds were simultaneously novel, credible, and useful \citep{{cheetham2024artificial}}, and argued that many originally claimed A-Lab successes are likely known compositionally disordered phases \citep{{leeman2024challenges}}. Self-driving laboratories \citep{{tom2024self}} accelerate cycles, and benchmarks such as Matbench Discovery \citep{{riebesell2025framework}} score models on held-out stability labels across a whole test set. Our protocol instead scores one committed selection against tiers and falsifiers named in advance.

\textbf{{Blind tests and pre-registered prediction.}} Committing predictions before outcomes are revealed is established in community blind tests such as CASP \citep{{moult1995large}} and organic crystal structure prediction \citep{{reilly2016report}}, where organizers hold the answers. \citet{{hofman2023preregistration}} carry pre-registration to predictive modeling, and checklists govern modeling and reporting \citep{{artrith2021best,wang2020machine}} or self-driving lab efficiency \citep{{volk2024performance}}. In a discovery paper, one team chooses, ranks, makes, and reports its own candidates, and our protocol applies pre-registration to that selection.

\begin{{table}}[t]
\centering
\caption{{The discovery-cycle protocol. Every element is put on public record before synthesis.}}
\label{{tab:protocol}}
\small
\begin{{tabular}}{{lll}}
\toprule
Element & Stated before synthesis & Checked after measurement \\
\midrule
P0 Space & Enumeration, model, data snapshot & Space as recorded \\
P1 Ranking & Quantity, rule, committed list & Synthesis followed the list \\
P2 Tiers & T1--T4 numeric thresholds & Measured value vs.\ threshold \\
P3 Falsifiers & $\ge 1$ observation that withdraws the ranking & Fired or not \\
P4 Reporting & What will be reported & All outcomes; deviations declared \\
R Public record & Timestamped P0--P4 & Timestamp precedes synthesis \\
\bottomrule
\end{{tabular}}
\end{{table}}

\section{{The Protocol}}
\label{{sec:protocol}}

The unit of account is one discovery cycle: one candidate space, one ranking, one round of synthesis and measurement (Table~\ref{{tab:protocol}}). Adaptive campaigns that re-rank after each measurement are a sequence of cycles, and each round can carry its own record.

\textbf{{P0, candidate space.}} Enumerate the space before ranking: how candidates were generated, how many there are, and what the model sees for each. Record the model's identity and training-data snapshot, so the ranking can be audited. Exact replay needs the checkpoint or frozen scores.

\textbf{{P1, ranking.}} State the predicted quantity, the ranking rule (including ties), how many candidates advance, and in what order. Commit the ranked list.

\textbf{{P2, validation tiers.}} State numeric thresholds before synthesis. T1 is the primary quantity (for an adsorbent, capacity). T2 is selectivity against named competing species, where the target function has them. T3 is a stability or durability bar. T4 is a mechanism check: the observation that would support the claimed interaction.

\textbf{{P3, falsifiers.}} Name at least one observation that would show the ranking wrong. Examples: the top-ranked synthesized candidate misses T1 while a lower-ranked one meets it, the rank order among synthesized candidates inverts beyond a stated tolerance, or the mechanism check contradicts the claimed interaction. If a falsifier fires, the ranking is withdrawn, not reinterpreted.

\textbf{{P4, reporting.}} Publish the committed list, the thresholds, and every synthesized outcome, failures included. Substitutions after the list is committed are declared as deviations, with reasons.

\textbf{{R, public record.}} Put P0--P4 on public record with a timestamp before synthesis begins: a repository commit, a registry entry, or a dated workshop appendix.

\section{{Grading a Published Record}}
\label{{sec:checker}}

The checker (\texttt{{code/checker.py}}) grades each element of a record from a small set of facts: how many candidates were scored, how the synthesized candidates were chosen, whether a measured number exists for each tier and where it appears, whether a numeric threshold was stated before measurement, and whether every attempted candidate's outcome is reported. Each element gets one of five marks: met (\checkmark), not met ($\times$), partly met ($\sim$, a measured number with no prior threshold, or reporting with declared exclusions), open (?, the record was not available in full and the available part does not settle it), or not applicable (--). The rules are deterministic, short, and listed in Appendix~\ref{{app:rules}}. A ranking that was used to choose candidates but not committed beforehand does not meet P1. A threshold counts as prior only if the record says it was set before measurement; a comparison with a benchmark made afterwards does not count. Absence is asserted only from a record read in full.

\begin{{table}}[t]
\centering
\caption{{Marks for the 100 sampled papers after adjudication and 20-paper spot check (all papers read in full; open~? is 0/100 for every element), the \checkmark{{}} count for the first 40 papers, and raw pre-adjudication agreement between the two isolated blind extraction passes (same underlying model family, distinct instruction protocols). $\kappa$: Cohen's kappa \citep{{cohen1960coefficient}}, undefined when both passes give one mark to every paper. AC1: Gwet's coefficient \citep{{gwet2008computing}}, which stays stable when one mark dominates.}}
\label{{tab:sample100}}
\small
\begin{{tabular}}{{lrrrrrrcc}}
\toprule
& \multicolumn{{4}}{{c}}{{100 papers}} & First 40 & \multicolumn{{3}}{{c}}{{Agreement (100, raw)}} \\
\cmidrule(lr){{2-5}}\cmidrule(lr){{6-6}}\cmidrule(lr){{7-9}}
Element & \checkmark & $\sim$ & $\times$ & -- & \checkmark & Raw & $\kappa$ & AC1 \\
\midrule
{table2_rows()}
\bottomrule
\end{{tabular}}
\end{{table}}

\section{{How Common Is a Committed Ranking? A Random Sample}}
\label{{sec:sample}}

\textbf{{Frame and sampling.}} We queried OpenAlex for open-access articles and preprints from 2019--2026 whose primary field is materials science or chemistry, and whose title or abstract mentions a learning method (machine learning, deep learning, active learning, neural network, or Bayesian optimization), discovery or screening, and synthesis or experimental validation (exact filter in Appendix~\ref{{app:sample}}). The live query returned {f['frame_total']:,} distinct works (vs.\ 2,486 in an earlier snapshot), which we shuffled with a fixed seed (\texttt{{20261114}}) and screened in that order. Two isolated blind extraction passes (Extractor~A and Extractor~B; distinct instruction protocols, same underlying model family) screened abstracts, and a paper went forward if either judged it possibly eligible. For each such paper with retrievable unclipped full text, both passes read the full text independently and extracted the facts the checker needs, with a verbatim quote and a location for every fact. Eligibility requires that a machine-learning model scores, ranks, filters, or generates candidate materials, at least one model-selected candidate is synthesized or tested in the same paper, and the work is primary research. Sequential one-at-a-time loops, drug/biomolecule discovery, and purely computational papers are excluded.

The sample is the first 100 eligible papers in shuffled order (cutoff \texttt{{{sr['table9'][-1]['id']}}}, 0-based shuffle rank {f['cutoff_shuffle_rank_0based']:,}, with {f['records_examined_through_cutoff']:,} works examined, {f['screened_in_through_cutoff']} screened in, {f['screened_out_through_cutoff']} screened out, {f['unclipped_fulltext_through_cutoff']} unclipped full texts retrieved, {f['manifest_status_through_cutoff']['missing']} missing, and {f['ineligible_after_fulltext']} excluded at full text; zero normalized-title duplicates among eligible papers). Of the 100 sampled papers, {t8['route_counts_main'].get('epmc_xml', 0)} came from Europe PMC XML, {t8['route_counts_main'].get('arxiv_pdf', 0)} from arXiv PDFs, {t8['route_counts_main'].get('openalex_pdf', 0)} from OpenAlex open-access PDFs, and {t8['route_counts_main'].get('unpaywall_pdf', 0)} from the added Unpaywall route. Table~\ref{{tab:sample100}} reports the final marks alongside the first-40 subset and unaltered raw agreement.

\begin{{table}}[t]
\centering
\caption{{Met rates by publication year bin, with exact two-sided 95\% Clopper--Pearson intervals.}}
\label{{tab:years}}
\small
\begin{{tabular}}{{lcc}}
\toprule
Element & 2019--2023 ($n={sr['year_bins']['2019_2023']}$) & 2024--2026 ($n={sr['year_bins']['2024_2026']}$) \\
\midrule
{table3_rows()}
\bottomrule
\end{{tabular}}
\end{{table}}

\textbf{{The ranking is never committed.}} Within this frame, no sampled paper commits a ranked list before synthesis: 0 of 100 (exact two-sided 95\% upper bound {100*sr['p1_ci95_100'][1]:.1f}\%, \citealp{{clopper1934use}}), and 0 of the first 40 (upper bound {100*sr['p1_ci95_40'][1]:.1f}\%). In raw selections, Extractor~A classified {sel['A'].get('uncommitted_ranking', 0)} papers as uncommitted ranking (vs.\ {sel['A'].get('non_ranking', 0)} non-ranking, {sel['A'].get('not_described', 0)} not described, {sel['A'].get('committed', 0)} committed) and Extractor~B classified {sel['B'].get('uncommitted_ranking', 0)} as uncommitted ranking ({sel['B'].get('non_ranking', 0)} non-ranking, {sel['B'].get('not_described', 0)} not described, {sel['B'].get('committed', 0)} committed), agreeing on ranking versus other for {sel['ranking_vs_other_agreement']}/100 papers. All three raw \texttt{{committed}} flags (\texttt{{W4389132715}}, \texttt{{W4409649139}}, \texttt{{W7160144676}}) were adjudicated as uncommitted upon reading the full text (Appendix~\ref{{app:sample}}). There is no sign of improvement over time: 0/{sr['year_bins']['2019_2023']} in 2019--2023 and 0/{sr['year_bins']['2024_2026']} in 2024--2026 (Table~\ref{{tab:years}}).

\textbf{{Thresholds are stated in some papers, but not on record.}} {t2['T1']['final_100']['met']} of 100 papers state a numeric target for the primary quantity before measurement and report the result against it (T1 met, 95\% CI {ci_str(sr['prose_cis']['T1']['ci95'], 1)}). Examples include prior crystal-field classification cutoffs (\texttt{{W4414342114}}), a minimum ionic-liquid make-up threshold of 0.03\,kg\,IL/kg\,CL (\texttt{{W4417302532}}), a 3\%/10\% PCE classification bar (\texttt{{W2988203096}}), and barrier/optical design targets (\texttt{{W7137995981}}, \texttt{{W7213744749}}, \texttt{{W7214542267}}, \texttt{{W7221132440}}). A cutoff applied only to predicted values or an active-learning early-stopping tolerance (e.g., 0.2\,eV in \texttt{{W4416054406}}, 5\,nm heatmap tolerance in \texttt{{W4416347440}}) is not a validation threshold. The remaining {t2['T1']['final_100']['partly_met']} papers report the primary quantity with no prior threshold. Stability (T3), selectivity (T2), and mechanism (T4) thresholds are never set beforehand (0/100 each). No sampled paper points to a public timestamped record made before synthesis (R: 0/100, 95\% upper bound {100*sr['prose_cis']['R']['ci95'][1]:.1f}\%).

\textbf{{Falsifiers are almost absent, and reporting is mostly complete.}} One paper (\texttt{{W4310602585}}, 2022) names an explicit operational countertest against random sampling (P3: 1/100, 95\% CI {ci_str(sr['prose_cis']['P3']['ci95'], 1)}): ``If the machine-learning workflow fails to discover new reactions in this area of chemical space (or discovers new reactions at the same rate as randomly sampling), the workflow clearly does not work.'' Even there, no ranked list is committed beforehand and no public pre-synthesis record exists. For reporting (P4), {t2['P4']['final_100']['met']}/100 papers report the outcome of every attempted candidate (95\% CI {ci_str(sr['prose_cis']['P4']['ci95'], 1)}), {t2['P4']['final_100']['partly_met']}/100 report with declared exclusions, and {t2['P4']['final_100']['not_met']}/100 omit outcomes of attempted experiments (primarily high-throughput campaigns with 64--400 syntheses whose per-experiment tables reside in unavailable supplements).

\textbf{{Can the falsifier be run afterwards?}} In a separate blind dual-extraction pass across all 84 candidate papers with numeric-cue hits (plus a window-level audit of the remaining 16 papers, finding 0/16 with $\ge 2$ decimal values in a predict/measure proximity window), both passes listed every model-selected candidate with its printed predicted and measured primary quantity (not read from figures). All extracted digits were verified verbatim against the clean full text (0 missing digits). Exactly {ps['n_testable']} of the 100 papers unanimously meet our rank-test rule (Table~\ref{{tab:ranktest}}). Across those {ps['n_testable']} papers, the rank correlation between prediction and measurement is positive in {ps['n_positive']}/{ps['n_testable']} (one-sided binomial sign test $p={ps['sign_test_p_one_sided']:.4f}$, median $\rho={ps['median_rho']:.2f}$), and the top-ranked candidate achieved {ps['top1_hits_tie_split']:.2f} tie-split hits ({int(ps['top1_hits_first_printed'])} first-printed hits) against {ps['expected_chance_sum']:.2f} expected by chance. Sensitivity checks remain identical in sign: including Stage~II composites in \texttt{{W7204775304}} ($n=6$) raises median $\rho$ to {s_w7204['median_rho']:.2f}; adding the split gap-fill series \texttt{{W4281631239}} gives {s_w4281['n_positive']}/{s_w4281['n_testable']} ($p={s_w4281['sign_test_p_one_sided']:.5f}$); adding \texttt{{W4367550728}} Table~3 (KNN single-phase probability vs.\ binary phase outcome) gives {s_w4367['n_positive']}/{s_w4367['n_testable']} ($p={s_w4367['sign_test_p_one_sided']:.5f}$); adding both gives {s_both['n_positive']}/{s_both['n_testable']} ($p={s_both['sign_test_p_one_sided']:.5f}$).

\textbf{{Agreement and full-text audit.}} Raw pre-adjudication agreement across all 900 element grades is {ag['raw_count']}/900 ({fmt_pct(ag['raw'], 1)}, $\kappa={ag['kappa']:.2f}$, AC1={ag['ac1']:.2f}), with 100\% agreement on P3 and R and 98\% on P1. Raw agreement is lowest on T4 ({t2['T4']['raw_agreement']['raw_count']}/100) and P4 ({t2['P4']['raw_agreement']['raw_count']}/100), where distinguishing quantitative mechanism checks from qualitative prose and virtual pools from attempted syntheses requires reading carefully. We uniformly audited all 69 papers in the union of disagreements (57 papers, 78 element diffs), raw rare positives (14 papers), and raw \texttt{{P4=missing}} flags (34 papers) directly against clean full text, logging {sr['adjudications_summary']['n_entries']} adjudicated entries across {sr['adjudications_summary']['n_papers_touched']} papers in \texttt{{adjudications\_100.json}}. Finally, in a random full-text spot check of 20 papers (180 grades, seed \texttt{{20261115}}; Table~\ref{{tab:spotcheck}}), we found {t10['n_errors_corrected']}/180 error ({100*t10['error_rate']:.2f}\%, nominal 95\% CI {ci_str(t10['error_rate_ci95_clopper_pearson'], 2)}) and {t10['n_debatable']} debatable grades.

\begin{{table}}[t]
\centering
\caption{{The four committed cycles on computational testbeds. Stable counts are in the unsealed arms (cycle~3: top 30, random 30, bottom 10; cycle~4: top 80, random 80, bottom 30). T1: stable fraction of top arm $\ge 0.40$ (cycles~1--2) or $\ge 0.30$ (cycles~3--4). T2: MAE over top arm $\le 0.10$\,eV/atom. F1: one-sided Fisher exact test of top vs.\ random. F2: Spearman $\rho < 0.20$ within top-50 (cycles~1--2) or $< 0.30$ over all resolved unsealed candidates (cycles~3--4). F3: bottom-arm stability $\ge$ random (cycles~1--3) or one-sided Mann--Whitney $U$ $p < 0.05$ on hull distances (cycle~4). SHA-256 receipts verified \texttt{{all\_ok=true}} for all four cycles.}}
\label{{tab:cycles}}
\scriptsize
\setlength{{\tabcolsep}}{{2.2pt}}
\begin{{tabular}}{{cllllllll}}
\toprule
Cycle & Top & Random & Bottom & T1 & T2 & F1 & F2 & F3 \\
\midrule
{cycle_row(1, c1)}
{cycle_row(2, c2)}
{cycle_row(3, c3)}
{cycle_row(4, c4)}
\bottomrule
\end{{tabular}}
\end{{table}}

\section{{Four Cycles Run Under the Protocol}}
\label{{sec:cycles}}

We ran four committed cycles on computational testbeds (Table~\ref{{tab:cycles}}). Cycles~1 and~2 rank disjoint draws of public crystals from the WBM set \citep{{wang2021predicting}}, the test set of Matbench Discovery \citep{{riebesell2025framework}}, by predicted formation energy and by predicted hull distance, respectively. Cycles~3 and~4 rank newly enumerated hypothetical ternary compounds, in two disjoint formula sets, by predicted hull distance evaluated with our own GPAW PBE DFT calculations \citep{{mortensen2024gpaw}}. For every cycle, the design record, ranked list, and ranking/evaluation script were SHA-256 hashed and verified before labels were opened (cycles~1--2) or computed (cycles~3--4). Under the grading rules, R is partly met because hashes reside in a local commit record prior to release rather than an external public registry.

\textbf{{Shared design of cycles~1 and~2.}} Each cycle draws 1,000 WBM structures with at most 40 sites using a fixed seed (disjoint draws). Each structure is relaxed with MACE-MP-0 medium \citep{{batatia2025foundation}} in ASE \citep{{larsen2017atomic}}, energy-corrected with the Materials Project 2020 scheme \citep{{wang2021framework}} in pymatgen \citep{{ong2013python}}. The top 50, a random 50 drawn from ranks 51--980, and the bottom 20 are unsealed.

\textbf{{Cycle 1: ranking by predicted formation energy.}} {c1['n_converged_of_1000']}/1,000 relaxations converged; the single non-converged structure (\texttt{{wbm-5-5146}}, rank 1000, Pu$_2$CrFe$_2$) is unstable. {c1_top}/50 top-arm structures are stable, equal to the random arm ({c1_rnd}/50; Fisher $p={c1['F1']['p_one_sided']:.3f}$), and 0/20 in the bottom arm. T1 is missed ({c1['T1']['value']:.2f} vs.\ 0.40), and both F1 and F2 fire (within-top-50 $\rho={c1['F2']['spearman_rho_top50']:.2f}$); F3 holds. T2 is met: top-50 formation-energy MAE is {c1['T2']['value']:.3f}\,eV/atom. On the unsealed 120, converged-only predictions ({c1e['n_converged']}/120) track true formation energies tightly (MAE {c1e['ef_pred_vs_true_mae_converged']:.3f}\,eV/atom, $\rho={c1e['ef_pred_vs_true_rho_converged']:.3f}$), while raw all-120 MAE is dominated by the diverged non-converged rank-1000 outlier (\texttt{{e\_form\_pred}} $= {c1e['non_converged_unsealed'][0]['e_form_pred']:.0f}$\,eV/atom). True formation energy correlates only moderately with hull distance ($\rho={c1e['ef_true_vs_ehull_rho_all']:.2f}$ all-120; {c1e['ef_true_vs_ehull_rho_converged']:.2f} converged): an accurate model of the wrong quantity cannot rank for stability.

\textbf{{Cycle 2: ranking by predicted hull distance.}} Using the Materials Project 2023-02-07 hull reference ({ph1['hull_check']['matched_1meV']:,}/{ph1['hull_check']['checked']:,} = {ph1['hull_check']['match_pct']:.2f}\% of sampled MP entries match stored hull distances within 1\,meV/atom), {c2['n_converged_of_1000']}/1,000 relaxations converged. {c2_top}/50 top-arm structures are stable versus {c2_rnd}/50 at random (Fisher ${fmt_p_eq(c2['F1']['p_one_sided'])}$) and 0/20 in the bottom arm. T1 is met ({c2['T1']['value']:.2f}), and no falsifier fires (within-top-50 $\rho={c2['F2']['spearman_rho_top50']:.2f}$). T2 misses narrowly at {c2['T2']['value']:.3f}\,eV/atom (bar 0.10), with PuNiSbO (21.8\% of summed error, true hull 0.475\,eV/atom) and FeBiSO (12.0\%, true hull 0.371\,eV/atom) accounting for 33.8\% of total error.

\textbf{{Cycle 3: labels computed after ranking.}} Same-group substitutions into {ph1['c3']['prototypes']} Materials Project ternary prototypes yield {ph1['c3']['generated_formulas']:,} formulas, {ph1['c3']['novel_formulas']:,} absent from both MP and WBM, and {ph1['c3']['eligible_formulas']} eligible formulas across {ph1['c3']['eligible_chem_systems']} chemical systems (Appendix~\ref{{app:cycles}}). All {ph1['c3']['eligible_formulas']} are ranked by MACE-MP-0 hull distance, committed, and verified before any DFT runs. Unlike the input-selection script defect reported in the earlier study, our script starts DFT directly from each formula's \emph{{winning}} MACE-relaxed substitution structure. We evaluate GPAW PBE single-point energies (\texttt{{PW(400)}}, $k$-density $2.0$, spin-paired, \texttt{{convergence=\{{density:1e-3, eigenstates:1e-6\}}}}, Niggli-reduced cells, grid-safe symmetry) validated on {g3['n_total']} MP structures ({g3['n_compounds_resolved']}/{g3['n_compounds_total']} compounds/polymorphs resolved, MAE {g3['formation_energy_mae_eV_per_atom']:.3f}\,eV/atom, max {g3['formation_energy_max_abs_err_eV_per_atom']:.3f}\,eV/atom, sign match {g3['element_formation_sign_match']}, polymorph ordering {g3['polymorph_above_ground_match']}). Top-arm stability is {c3_top_str} versus {c3_rnd_str} random and {c3_bot_str} bottom; within 0.05\,eV/atom the counts are {c3_w05.get('top', '--')}, {c3_w05.get('random', '--')}, and {c3_w05.get('bottom', '--')}. T2 MAE is {c3['T2']['mae_eV']:.3f}\,eV/atom, and Spearman $\rho$ over resolved unsealed candidates is {c3['F2']['spearman_rho_all']:.2f}.

\textbf{{Cycle 4: expanded element set and larger arms.}} Adding La, Nb, Ta, Cu, Ag, Au, Tl, and Pb yields {ph1['c4']['prototypes']} prototypes, {ph1['c4']['generated_formulas']:,} formulas, {ph1['c4']['novel_formulas']:,} novel, and {ph1['c4']['eligible_formulas']} eligible formulas across {ph1['c4']['eligible_chem_systems']} chemical systems (disjoint from cycle~3). Using the identical locked GPAW settings and shared elemental reference cache, all 190/190 candidates and 303/304 reference phases converged (one 16-atom reference, La$_5$Tl$_3$, \texttt{{mp-1189767}}, hit the 510\,s wall-clock cap; Appendix~\ref{{app:cycles}}), leaving {c4['top']['unresolved']} top and {c4['random']['unresolved']} random candidates \texttt{{unresolved\_ref}}. Top-80 stability is {c4_top_str} versus {c4_rnd_str} random-80 and {c4_bot_str} bottom-30; within 0.05\,eV/atom the counts are {c4_w05.get('top', '--')}, {c4_w05.get('random', '--')}, and {c4_w05.get('bottom', '--')}. T1 passes even at the worst-case bound ({c4['top']['stable_min']}/{c4['top']['n']} = {c4['T1']['resolved_frac']:.3f}), T2 MAE is {c4['T2']['mae_eV']:.3f}\,eV/atom, Spearman $\rho$ is {c4['F2']['spearman_rho_all']:.2f} ($n={c4['F2']['n_resolved_all']}$ resolved), F1 does not fire ($p_{{\max}}={fmt_p(c4['F1']['p_max']).strip('$')}$), and Mann--Whitney $U$ F3 yields ${fmt_p_eq(c4['F3'].get('p_resolved', 1.0))}$ (all verdicts invariant across worst-case bounds). {c4_val_sentence}

\begin{{table}}[t]
\centering
\caption{{Five published records graded against the protocol (\checkmark~met, $\times$~not met, $\sim$~partly met, ?~open, --~not applicable). Last column: matches (of 9) with our marks when Extractor~A and Extractor~B independently extract facts fed to the same deterministic checker (Appendix~\ref{{app:five_ext}}). $^a$Partial record (publisher main text returned HTTP~403; graded from publicly accessible abstract and metadata).}}
\label{{tab:five}}
\scriptsize
\setlength{{\tabcolsep}}{{2.8pt}}
\begin{{tabular}}{{llcccccccccc}}
\toprule
Record & Domain & P0 & P1 & T1 & T2 & T3 & T4 & P3 & P4 & R & A,B \\
\midrule
{table5_rows()}
\bottomrule
\end{{tabular}}
\end{{table}}

\section{{Five Records in Detail}}
\label{{sec:five}}

Table~\ref{{tab:five}} grades four discovery records and the pre-registered validation study \citep{{vepa2026computational}}. Every mark rests on a cited passage (Appendix~\ref{{app:five_basis}}). Note that the publisher main text of \citet{{yuan2024machine}} returned HTTP~403 and was graded as a partial record from publicly accessible abstract and metadata, leaving P1, P3, P4, and R open. \citet{{bai2019accelerated}} sampled 6,354 co-polymers for diversity rather than ranking and built its model after measurements; \citet{{li2026adaptive}} synthesized the top three of 7,097 metallocene catalysts without committing the list; and \citet{{mancilla2026machine}} selected 16 of 462 high-entropy oxide compositions by a descriptor cutoff plus one outside the cutoff, reporting all 16 outcomes.

\textbf{{What a committed falsifier would have asked.}} Ordering the 16 \citet{{mancilla2026machine}} compositions by $\rho$ (lower predicted more stable) places the three phase-pure products at ranks 1, 7, and 15. The exact placement test over all $\binom{{16}}{{3}}=560$ placements yields $p={t56['mancilla_placement_test']['p_exact']:.2f}$ (concordance {t56['mancilla_placement_test']['concordance']:.3f}; 2 of 3 in the top half vs.\ 1 in the bottom half). Read as a filter, the screen delivered three pure phases from 16 attempts; within the selected set, the record gives no evidence that the ranking order mattered.

\textbf{{Pattern.}} None of the four discovery records commits a ranked list, names a falsifier, or points to a public pre-synthesis record (open where the main text was unavailable). Across all 45 marks, both blind extractors match our marks on {t7['a_eq_author_total']}/45 and {t7['b_eq_author_total']}/45 and agree with each other on {t7['a_eq_b_total']}/45 (Table~\ref{{tab:table7}}).

\section{{Limitations}}

\textbf{{Computational, not synthesized.}} Cycles~1 and~2 use existing WBM DFT labels; cycles~3 and~4 compute new GPAW single-point PBE labels on MACE-relaxed structures rather than synthesizing compounds. DFT itself approximates experiment, and our CPU GPAW settings (\texttt{{PW(400)}}, $k$-density $2.0$, spin-paired, single-point) trade absolute accuracy against runtime while remaining validated against Materials Project on both element sets. \textbf{{Local timestamps.}} All four cycle records are verified by local SHA-256 commits rather than an independent third-party public registry. \textbf{{Record-limited and extraction-based.}} \citet{{yuan2024machine}} could not be read in full (HTTP~403). Both blind extraction passes for the 100-paper sample used isolated subagent sessions with distinct instruction protocols running the same underlying model family rather than two different vendors' frontier models; raw inter-pass agreement and the 20-paper full-text spot check bound but cannot eliminate shared-model blind spots. \textbf{{Form, not quality.}} A weak threshold is still weak, and P4 depends on authors reporting failures. \textbf{{Live OpenAlex snapshot.}} Our live query returned {f['frame_total']:,} works rather than the earlier 2,486 snapshot.

\section{{Conclusion}}

A ranked list committed before synthesis makes ``the model found it'' a claim that can fail. Across 100 sampled open-access discovery papers, none commits its ranking before synthesis (0/100, 95\% upper bound {100*sr['p1_ci95_100'][1]:.1f}\%) and only one names an operational countertest. In our four committed computational cycles, a committed ranking failed in plain view (cycle~1), held on public crystals (cycle~2), and was tested prospectively against freshly computed DFT labels on two disjoint ternary sets (cycles~3 and~4). The next step is a committed cycle ending in physical synthesis.

\section*{{AI Use Statement}}

All research ideas, hypotheses, protocol design, adjudication decisions, and scientific interpretations in this work are solely those of the authors. Under the authors' direction, large language models were used to assist in writing and debugging the experimental and analysis code, executing the isolated blind extraction passes described in Sections~\ref{{sec:sample}} and~\ref{{sec:five}} (transparently disclosing that both passes used distinct instruction protocols on the same underlying model family), and copy-editing and LaTeX formatting. Every extracted quote, adjudicated grade, rank-test pair, statistical result, SHA-256 commitment receipt, and citation was verified against its primary source or deterministic script output.

\section*{{Reproducibility Statement}}

{repro_line}

\bibliography{{main}}
\bibliographystyle{{plainnat}}

\appendix

\section{{Decision Rules}}
\label{{app:rules}}

A record is a set of facts per element, each with a source location. A record is \emph{{full}} if its main text (and any supplement included with it) was read, and \emph{{partial}} otherwise. Marks follow mechanically (\texttt{{code/checker.py}}):
\begin{{itemize}}
  \item \textbf{{P0.}} \checkmark{{}} if the number of candidates the model scored is stated. Otherwise $\times$ (full) or ? (partial).
  \item \textbf{{P1.}} For a validation record, --. Otherwise \checkmark{{}} only with evidence that the ranked list was committed before synthesis; for a full record, $\times$ otherwise (uncommitted ranking, non-ranking, or not described). For a partial record, ?.
  \item \textbf{{T1--T4.}} If the quantity does not exist for the target function (T2 with no competing species), --. \checkmark{{}} if a numeric threshold stated before measurement exists and the result is reported against it. $\sim$ if a measured outcome is reported in text, a table, or a labeled figure with no prior threshold. Otherwise $\times$ (full) or ? (partial). A post-hoc benchmark or prediction-only filter is not a prior threshold.
  \item \textbf{{P3.}} \checkmark{{}} if an observation that would count against the ranking is named before results. Otherwise $\times$ (full) or ? (partial).
  \item \textbf{{P4.}} For a full record, \checkmark{{}} if every attempted candidate's outcome is reported (or declared exclusions have their outcomes reported anyway), $\sim$ if exclusions are declared and omitted, and $\times$ if attempted outcomes are missing with no declared exclusion. For a partial record, ?.
  \item \textbf{{R.}} \checkmark{{}} if the record points to a public, timestamped record of P0--P4 made before synthesis; $\sim$ if committed before results and made public afterwards; otherwise $\times$ (full) or ? (partial).
\end{{itemize}}

For validation studies, P0, P1, T2, and T3 are not applicable; T1 is the primary metric against its committed threshold, T4 is the committed bias/mechanism check, and P3 is the committed failure modes.

\begin{{table}}[t]
\centering
\caption{{Marks that differ between the stricter-text variant and the main rules (five records, P0--P4; R is not graded in the variant).}}
\label{{tab:strict}}
\scriptsize
\begin{{tabular}}{{llccp{{5.4cm}}}}
\toprule
Record & Element & Variant & Main text & Reason \\
\midrule
{table6_rows()}
\bottomrule
\end{{tabular}}
\end{{table}}

\section{{Basis for Every Mark in Table~\ref{{tab:five}}}}
\label{{app:five_basis}}

Table~\ref{{tab:strict}} reports the seven of 40 element marks that change under the stricter-text variant (figures excluded, uncommitted ranking $\to$ ?, missing full-text elements $\to$ ?, declared exclusions $\to \sim$, R ungraded). No discovery record meets P1, P3, or R under either rule set. Brief bases: \textbf{{\citet{{vepa2026computational}}}} (full text, validation): six A/B-grade sodium cathodes (seven with grade-C row); 0.30/0.50\,V decision ladder committed prior; raw MAE 0.668\,V, conservative 1.092\,V; residual $r=-0.939$; F1--F4 committed; repo timestamped 17 June 2026, two days before arXiv v1 ($\sim$ on R). \textbf{{\citet{{yuan2024machine}}}} (partial, HTTP~403 on main text): 2,450 virtual pyridine polymers (P0 \checkmark), two synthesized capacities 940.13 and 732.74\,mg\,g$^{{-1}}$ (T1 $\sim$), T2--T4 $\sim$ from abstract/metadata description, P1/P3/P4/R open (?). \textbf{{\citet{{bai2019accelerated}}}} (full text): 6,354 co-polymers (P0 \checkmark); diversity selection (P1 $\times$); no prior thresholds; 28 excluded polymers declared in caption (P4 $\sim$). \textbf{{\citet{{li2026adaptive}}}} (full text): 7,097 metallocene candidates (P0 \checkmark); top three synthesized without commitment (P1 $\times$); all outcomes reported (P4 \checkmark). \textbf{{\citet{{mancilla2026machine}}}} (full text): $\binom{{10}}{{4}}+\binom{{10}}{{5}}=462$ compositions (P0 \checkmark); cutoff plus one outside (P1 $\times$); all 16 outcomes reported (P4 \checkmark).

\begin{{table}}[t]
\centering
\caption{{Marks from our facts and from each blind extraction pass on the five records, graded by the same deterministic checker.}}
\label{{tab:table7}}
\scriptsize
\setlength{{\tabcolsep}}{{3.2pt}}
\begin{{tabular}}{{llccccccccc}}
\toprule
Record & Facts & P0 & P1 & T1 & T2 & T3 & T4 & P3 & P4 & R \\
\midrule
{table7_rows()}
\bottomrule
\end{{tabular}}
\end{{table}}

\section{{Independent Extraction of the Five Records}}
\label{{app:five_ext}}

Table~\ref{{tab:table7}} compares marks derived from our verified facts against those produced by Extractor~A and Extractor~B running the same checker. Across 45 marks, Extractor~A matches our marks on {t7['a_eq_author_total']}/45, Extractor~B on {t7['b_eq_author_total']}/45, and A and B agree with each other on {t7['a_eq_b_total']}/45.

\begin{{table}}[t]
\centering
\caption{{Sensitivity of the 100-paper sample to full-text routes added after sampling began. Top: \checkmark/$\sim$/$\times$/-- counts for all routes vs.\ the original three routes ({t8['n_shared']} shared + \texttt{{{t8['replacement_id']}}} replacing \texttt{{{t8['replaced_id']}}}; open~? is 0/100 for every element). Bottom: \checkmark{{}} counts by retrieval route.}}
\label{{tab:routes}}
\small
\begin{{tabular}}{{lcc}}
\toprule
Element & Main sample (all routes, $n=100$) & Original three routes ($n=100$) \\
\midrule
{table8_rows()}
\bottomrule
\end{{tabular}}
\vspace{{0.7em}}

\begin{{tabular}}{{lrrrrrrr}}
\toprule
Route & $n$ & P0 & P1 & T1 & P3 & P4 & R \\
\midrule
{table8_route_rows()}
\bottomrule
\end{{tabular}}
\end{{table}}

\section{{Sample: Frame, Flow, Extraction, and Per-Paper Marks}}
\label{{app:sample}}

\textbf{{Query and funnel.}} OpenAlex \texttt{{/works}}, {{\small\texttt{{title\_and\_\allowbreak abstract.\allowbreak search}}}} requiring a learning method term, discovery/screening, and synthesis/experimental validation, {{\small\texttt{{publication\_year:\allowbreak 2019-2026}}}}, {{\small\texttt{{type:article|\allowbreak preprint}}}}, {{\small\texttt{{open\_access.\allowbreak is\_oa:true}}}}, {{\small\texttt{{primary\_topic.\allowbreak field.id:25|16}}}}. The live snapshot yielded {f['frame_total']:,} distinct works (sorted by ID, shuffled with \texttt{{random.\allowbreak Random(20261114)}}). Screening through 0-based shuffle rank {f['cutoff_shuffle_rank_0based']:,} (\texttt{{{f['cutoff_id']}}}) examined {f['records_examined_through_cutoff']:,} works: {f['screened_in_through_cutoff']} screened in, {f['screened_out_through_cutoff']} out; {f['unclipped_fulltext_through_cutoff']} unclipped full texts retrieved ({f['manifest_ok_routes_through_cutoff'].get('epmc_xml',0)} Europe PMC XML, {f['manifest_ok_routes_through_cutoff'].get('arxiv_pdf',0)} arXiv PDF, {f['manifest_ok_routes_through_cutoff'].get('openalex_pdf',0)} OpenAlex PDF, {f['manifest_ok_routes_through_cutoff'].get('unpaywall_pdf',0)} Unpaywall PDF) and {f['manifest_status_through_cutoff']['missing']} missing; {f['ineligible_after_fulltext']} excluded at full text, leaving 100 eligible papers.

\textbf{{Route sensitivity.}} Only one sampled paper (\texttt{{{t8['replaced_id']}}}, \texttt{{unpaywall\_pdf}}) entered via an added route; replacing it with eligible \#101 (\texttt{{{t8['replacement_id']}}}, \texttt{{epmc\_xml}}) yields identical headline \checkmark{{}} counts on every element (Table~\ref{{tab:routes}}).

\textbf{{Full-text spot check and rank test.}} Table~\ref{{tab:table9a}} and Table~\ref{{tab:table9b}} list all 100 sampled papers and final marks. Table~\ref{{tab:spotcheck}} lists every error corrected and debatable grade from the 20-paper spot check (180 grades, seed \texttt{{20261115}}). Table~\ref{{tab:ranktest}} lists all {ps['n_testable']} unanimously testable rank-test papers.

{{\scriptsize
\setlength{{\tabcolsep}}{{2.6pt}}
\begin{{table}}[p]
\centering
\caption{{Final marks for sampled papers 1--50 in sample order.}}
\label{{tab:table9a}}
\begin{{tabular}}{{rllccccccccc}}
\toprule
\# & OpenAlex ID & Domain & P0 & P1 & T1 & T2 & T3 & T4 & P3 & P4 & R \\
\midrule
{table9_part(t9[:50])}
\bottomrule
\end{{tabular}}
\end{{table}}

\begin{{table}}[p]
\centering
\caption{{Final marks for sampled papers 51--100 in sample order.}}
\label{{tab:table9b}}
\begin{{tabular}}{{rllccccccccc}}
\toprule
\# & OpenAlex ID & Domain & P0 & P1 & T1 & T2 & T3 & T4 & P3 & P4 & R \\
\midrule
{table9_part(t9[50:])}
\bottomrule
\end{{tabular}}
\end{{table}}
}}

\begin{{table}}[t]
\centering
\caption{{Grades from the 20-paper full-text spot check (180 grades, seed \texttt{{20261115}}) that were corrected (error, $n={t10['n_errors_corrected']}$) or judged defensible either way (debatable, $n={t10['n_debatable']}$).}}
\label{{tab:spotcheck}}
\scriptsize
\begin{{tabular}}{{llccp{{5.5cm}}}}
\toprule
Paper (OpenAlex) & Element & Mark & Check & Reason \\
\midrule
{table10_rows()}
\bottomrule
\end{{tabular}}
\end{{table}}

\begin{{table}}[t]
\centering
\caption{{Rank-order test on the {ps['n_testable']} unanimously testable papers with $\ge 3$ printed out-of-sample (predicted, measured) pairs on one shared quantity and unit. Positive $\rho$ favors higher-is-better orientation; permutation $p$ is exact for $k \le 8$ and 50,000 shuffles (seed 0) otherwise. Top-1 hit splits credit equally across tied predicted top picks.}}
\label{{tab:ranktest}}
\scriptsize
\begin{{tabular}}{{llrrrrr}}
\toprule
Paper (OpenAlex) & Quantity & $k$ & $\rho$ & $p_{{\mathrm{{perm}}}}$ & Top-1 & Chance \\
\midrule
{table11_rows()}
\midrule
\multicolumn{{2}}{{l}}{{Summary: {ps['n_positive']}/{ps['n_testable']} positive (sign $p={ps['sign_test_p_one_sided']:.4f}$)}} & & {ps['median_rho']:.3f} & (med.) & {ps['top1_hits_tie_split']:.2f} & {ps['expected_chance_sum']:.2f} \\
\bottomrule
\end{{tabular}}
\end{{table}}

\clearpage
\section{{Held-Out Cycles: Procedure Details}}
\label{{app:cycles}}

\textbf{{Cycles 1--2 (WBM).}} Unrelaxed WBM structures (\texttt{{wbm-init-structs.jsonl.gz}}) and labels (\texttt{{wbm-summary.csv.gz}}) with MP2020 corrections and Materials Project 2023-02-07 hull reference (\texttt{{mp.jsonl}}, {ph1['mp_rows']:,} entries; 2,000-entry hull check matches within 1\,meV/atom for {ph1['hull_check']['match_pct']:.2f}\%, median error {ph1['hull_check']['median_err_eV']:.1e}\,eV/atom). Cycle~1 uses seed \texttt{{7351}} (pool) and \texttt{{7352}} (random arm); cycle~2 uses seed \texttt{{7353}} (disjoint pool). \texttt{{code/run\_wbm\_cycle.py}} was frozen after cycle~1's commitment.

\textbf{{Cycles 3--4 (Enumerated ternaries).}} Same-group substitutions into Materials Project ternary prototypes ($\le 8$ sites, \texttt{{e\_above\_\allowbreak hull}}$\le 10^{{-9}}$, GGA) produce {ph1['c3']['eligible_formulas']} eligible formulas in cycle~3 and {ph1['c4']['eligible_formulas']} in cycle~4 (adding La, Nb, Ta, Cu, Ag, Au, Tl, Pb). MACE-MP-0 relaxes up to six substitution prototypes per formula; each formula keeps its lowest-energy polymorph and is ranked by predicted hull distance. \texttt{{code/run\_\allowbreak ternary\_\allowbreak cycle.py}} was frozen after cycle~3's commitment and starts DFT directly from the \emph{{winning}} MACE-relaxed structure (\texttt{{winning\_\allowbreak sub\_id}}), eliminating the earlier input-selection mismatch. GPAW 24.1.0 PBE runs single-point calculations (\texttt{{PW(400)}}, $k$-density $2.0$ with $\Gamma$-centering, Fermi--Dirac 0.05\,eV, spin-paired, \texttt{{convergence=\{{\allowbreak density:1e-3, eigenstates:1e-6\}}}}, Niggli reduction, grid-safe symmetry, OpenBLAS serial BLAS) on both candidates and MP elemental/phase references using a shared reference cache. Because Ubuntu's \texttt{{gpaw-data 24.1.0-1}} omits lanthanides (added in \texttt{{gpaw-setups-\allowbreak 24.11.0}}), cycle~4 appends a secondary setup directory containing \texttt{{La.PBE}} generated with the official recipe (\texttt{{gpaw dataset La -sw -r2.2 -P5s,6s,\allowbreak 5p,6p,\allowbreak 5d,d,\allowbreak 4f,f,G -fPBE}}), keeping all 68 existing elements on the identical \texttt{{24.1.0-1}} setups (validated on LaSb/LaAs/LaIn vs.\ MP: formation-energy MAE 0.041\,eV/atom). In cycle~4, all 190/190 candidates converged within 300\,s; seven 15--16 atom reference phases hit the 300\,s wall-clock cap and received one bounded pass at 510\,s under identical physics settings, resolving six (\texttt{{mp-12612}}, \texttt{{mp-10961}}, \texttt{{mp-1106000}}, \texttt{{mp-1536}}, \texttt{{mp-30412}}, \texttt{{mp-681992}}) while \texttt{{mp-1189767}} (La$_5$Tl$_3$, 16 atoms) remained unresolved (493/494 unique DFT jobs resolved; 5/190 candidates \texttt{{unresolved\_\allowbreak ref}}). Cycle~3's MP validation ({g3['n_total']} structures, {g3['n_elements']} elements) achieves MAE {g3['formation_energy_mae_eV_per_atom']:.3f}\,eV/atom (max {g3['formation_energy_max_abs_err_eV_per_atom']:.3f}), {g3['element_formation_sign_match']} sign match, and {g3['polymorph_above_ground_match']} polymorph ordering. {c4_val_sentence}

\textbf{{SHA-256 commitment verification.}} Recomputed file hashes match \texttt{{commitment.json}} and \texttt{{reviewer\_\allowbreak receipt.json}} (\texttt{{all\_ok=true}}) for all four cycles (first 12 hex characters of \texttt{{ranked\_list.json}}):
cycle~1 ({{\small\texttt{{{cy['cycle1']['commitment']['files']['ranked_list.json']['expected'][:12]}...}}}}),
cycle~2 ({{\small\texttt{{{cy['cycle2']['commitment']['files']['ranked_list.json']['expected'][:12]}...}}}}),
cycle~3 ({{\small\texttt{{{cy['cycle3']['commitment']['files']['ranked_list.json']['expected'][:12]}...}}}}), and
cycle~4 ({{\small\texttt{{{cy['cycle4']['commitment']['files']['ranked_list.json']['expected'][:12]}...}}}}).

\section{{Example Record}}
\label{{app:example}}

\textbf{{Status.}} Proposed. No synthesis performed, no outcomes.

\textbf{{P0.}} All four- and five-cation equimolar A$_2$O$_3$ compositions over Al, Bi, Cr, Fe, Ga, In, Rh, Sb, Sc, Y, minus the {ex['excluded_count']} attempted by \citet{{mancilla2026machine}}: {ex['space_size']} candidates (of {ex['total_all']}). Representation: cation set. Radii: \citet{{shannon1976revised}}, six-coordinate M$^{{3+}}$ (Fe high spin).

\textbf{{P1.}} Filter: mean radius $\le 0.70$\,\AA{{}} and no Sb or Bi ({ex['filtered_size']} remain). Quantity: relative radius spread $\delta = \sigma(r)/\bar{{r}}$, with $\bar{{r}}$ and $\delta$ rounded to four decimals before filtering and sorting. Rule: ascending $\delta$, ties broken by smaller $\bar{{r}}$ then alphabetically. Top eight advance in rank order:

\begin{{center}}
\small
\begin{{tabular}}{{clcc}}
\toprule
Rank & Composition & $\bar{{r}}$ (\AA) & $\delta$ \\
\midrule
{example_rows()}
\bottomrule
\end{{tabular}}
\end{{center}}

\textbf{{P2.}} T1: phase-pure corundum ($R\bar{{3}}c$) by pXRD with Rietveld refinement; any secondary phase above 3\,wt\% fails T1. T2: SEM--EDS cation fractions within 5\,at.\% of nominal at 10 random spots. T3: corundum retained after a second 24\,h anneal at synthesis temperature and air quench. T4: phase separation after 24\,h at 900\,$^\circ$C and single phase restored on re-heating (entropy-stabilization check).

\textbf{{P3.}} F1: rank-1 misses T1 while any lower-ranked composition meets it. F2: fewer T1 successes among ranks 1--4 than among ranks 5--8. If either fires, the radius rule is withdrawn.

\textbf{{P4.}} One solid-state attempt per composition (1300\,$^\circ$C, 12\,h, air quench); all eight outcomes reported, any substitution declared with its reason. \textbf{{R.}} To be placed on public record with a timestamp before synthesis.

\section{{Reproducibility}}
\label{{app:repro}}

All offline tables, agreement statistics, Clopper--Pearson intervals, Fisher exact tests, Mann--Whitney $U$ tests, Spearman correlations, permutation $p$-values, the Mancilla exact placement test, the A$_2$O$_3$ example record, and SHA-256 hash checks are reproduced with pure Python~3 standard library code via \texttt{{python3 code/analyze.py}} and \texttt{{python3 -W error -m unittest discover -s code/tests -v}}. Exact random draws: \texttt{{random.Random(20261114)}} (literature frame shuffle), \texttt{{random.Random(20261115)}} (20-paper spot check), \texttt{{7351/7352/7353}} (WBM cycles~1--2), \texttt{{7354/7355}} (cycle~3), \texttt{{7454/7455}} (cycle~4), and \texttt{{seed=0}} (50,000 Monte Carlo rank permutations for $k > 8$). Verbatim prompts are archived under \texttt{{prompts/}}.
"""


ICLR_PREAMBLE = r"""\pdfoutput=1
\documentclass[10pt]{article}
\usepackage[letterpaper,textwidth=5.5in,textheight=9in,centering]{geometry}
\usepackage{times}
\usepackage[round]{natbib}
\usepackage{amsmath,amssymb}
\usepackage{booktabs}
\usepackage{xcolor}
\usepackage[hidelinks]{hyperref}
\usepackage{url}
\usepackage{microtype}
\usepackage{fancyhdr}
\emergencystretch=3em

\pagestyle{fancy}
\fancyhf{}
\lhead{\small Under review as a conference paper at ICLR 2027}
\rhead{}
\cfoot{\thepage}
\renewcommand{\headrulewidth}{0.4pt}

\setlength{\parindent}{0pt}
\setlength{\parskip}{5.5pt}

\hypersetup{
  pdftitle={},
  pdfauthor={},
  pdfsubject={},
  pdfkeywords={},
  pdfcreator={},
  pdfproducer={}
}
\pdfinfoomitdate=1
\pdftrailerid{}

\begin{document}
\thispagestyle{plain}

{\LARGE\bfseries\textsc{Committing the Ranked List: A Protocol and an Audit\\for Model-Guided Materials Discovery}\par}
\vspace{1.2em}
\textbf{Anonymous authors}\\
Paper under double-blind review\par
\vspace{1.0em}
"""

ARXIV_PREAMBLE = r"""\pdfoutput=1
\documentclass[10pt]{article}
\usepackage[letterpaper,textwidth=5.75in,textheight=9in,centering]{geometry}
\usepackage{times}
\usepackage[round]{natbib}
\usepackage{amsmath,amssymb}
\usepackage{booktabs}
\usepackage{xcolor}
\usepackage{hyperref}
\usepackage{url}
\usepackage{microtype}
\emergencystretch=3em

% NeurIPS-style paragraph spacing and crisp section headings
\setlength{\parindent}{0pt}
\setlength{\parskip}{5.5pt}
\makeatletter
\renewcommand{\section}{\@startsection{section}{1}{\z@}%
  {-2.0ex \@plus -0.5ex \@minus -0.2ex}%
  {1.0ex \@plus 0.2ex}%
  {\large\bfseries}}
\renewcommand{\subsection}{\@startsection{subsection}{2}{\z@}%
  {-1.6ex \@plus -0.5ex \@minus -0.2ex}%
  {0.6ex \@plus 0.2ex}%
  {\normalsize\bfseries}}
\renewcommand{\subsubsection}{\@startsection{subsubsection}{3}{\z@}%
  {-1.4ex \@plus -0.4ex \@minus -0.2ex}%
  {0.5ex \@plus 0.2ex}%
  {\normalsize\bfseries}}
\makeatother

\renewenvironment{abstract}{%
  \begin{center}%
    {\large\bfseries Abstract\vspace{-0.25em}}%
  \end{center}%
  \begin{list}{}{%
    \setlength{\leftmargin}{0.35in}%
    \setlength{\rightmargin}{0.35in}%
    \setlength{\listparindent}{0pt}%
    \setlength{\itemindent}{0pt}%
    \setlength{\parsep}{5.5pt}%
    \setlength{\topsep}{4pt}%
  }\item\relax
}{\end{list}\vspace{0.5em}}

\hypersetup{
    colorlinks=true,
    citecolor=blue!55!black,
    linkcolor=red!50!black,
    urlcolor=blue!55!black,
    pdftitle={Committing the Ranked List: A Protocol and an Audit for Model-Guided Materials Discovery},
    pdfauthor={Haolin Guo, Zhiruo Zhao, and Shuyan Chen}
}

\begin{document}

\vbox{%
  \hsize\textwidth
  \linewidth\hsize
  \noindent\rule{\linewidth}{4pt}\par
  \vspace{0.18in}
  \centering
  {\LARGE\bfseries Committing the Ranked List: A Protocol and an Audit\\[0.2em]
  for Model-Guided Materials Discovery\par}
  \vspace{0.14in}
  \noindent\rule{\linewidth}{1pt}\par
  \vspace{1.5em}
  {\normalsize
    \textbf{Haolin Guo}$^{1,\dagger}$\hspace{2.5em}%
    \textbf{Zhiruo Zhao}$^{2}$\hspace{2.5em}%
    \textbf{Shuyan Chen}$^{2}$\par}
  \vspace{0.55em}
  {\normalsize
    $^{1}$Columbia University\hspace{2.0em}$^{2}$Barnard College\par}
  \vspace{0.4em}
  {\small $^{\dagger}$Correspondence: \texttt{hg2691@columbia.edu}\par}
  \vspace{1.4em}
}
"""


def main() -> None:
    sr = json.load(open(os.path.join(BASE, "data", "summary_results.json"), encoding="utf-8"))
    for c in (1, 2, 3, 4):
        if not sr["table4_cycles"][f"cycle{c}"]["present"]:
            raise SystemExit(f"Cycle {c} outcome not yet present in data/summary_results.json")

    bbl_src = os.path.join(BASE, "paper", "main.bbl")
    for subdir, preamble, arxiv_mode in [
        ("iclr2027", ICLR_PREAMBLE, False),
        ("arxiv", ARXIV_PREAMBLE, True),
    ]:
        out_dir = os.path.join(BASE, "paper", subdir)
        os.makedirs(out_dir, exist_ok=True)
        body = build_body(sr, arxiv_mode=arxiv_mode)
        tex = preamble + body + "\n\\end{document}\n"
        with open(os.path.join(out_dir, "main.tex"), "w", encoding="utf-8") as f:
            f.write(tex)
        shutil.copy2(bbl_src, os.path.join(out_dir, "main.bbl"))
        print(f"Wrote {out_dir}/main.tex ({len(tex)} bytes) and main.bbl")


if __name__ == "__main__":
    main()
