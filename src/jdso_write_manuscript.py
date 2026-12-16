"""
Generate plain-English, solo-author JDSO manuscript files:
  - `outputs/JDSO_MANUSCRIPT_DRAFT.md`
  - `outputs/JDSO_MANUSCRIPT_DRAFT.tex`
  - `outputs/JDSO_MANUSCRIPT_DRAFT.docx`
using strictly local cached data (`outputs/jdso_novel_catalog.csv`,
`outputs/jdso_polish_notes.json`, `data_cache/gaia_cones/*.csv.gz`).
Zero network queries and zero cutout re-downloads.
"""

import glob
import json
from pathlib import Path

import pandas as pd
from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.shared import Inches, Pt

ROOT_DIR = Path(__file__).resolve().parent.parent
OUT_DIR = ROOT_DIR / "outputs"
PLOTS_DIR = OUT_DIR / "plots"


def load_local_ruwe_map() -> dict[int, float]:
    frames = [
        pd.read_csv(p, usecols=["source_id", "ruwe"])
        for p in sorted(glob.glob(str(ROOT_DIR / "data_cache" / "gaia_cones" / "*.csv.gz")))
    ]
    cones = pd.concat(frames, ignore_index=True)
    return {int(r.source_id): round(float(r.ruwe), 3) for r in cones.itertuples(index=False)}


def main():
    df = pd.read_csv(
        OUT_DIR / "jdso_novel_catalog.csv",
        dtype={"source_id_A": "Int64", "source_id_B": "Int64", "source_id_Aa": "Int64", "source_id_Ab": "Int64"},
    )
    notes = json.loads((OUT_DIR / "jdso_polish_notes.json").read_text(encoding="utf-8"))["physics_notes"]
    ruwe_map = load_local_ruwe_map()

    n22434 = notes["22434+2751"]
    n22422 = notes["22422+2603"]
    n18569 = notes["18569+4926"]
    n00388 = notes["00388+3813"]
    n18463 = notes["18463+4638"]
    n07406 = notes["07406+4217"]

    title_str = "Eleven Uncatalogued Common-Proper-Motion Double and Triple Star Systems from Gaia DR4"

    abstract_plain = (
        "This paper reports astrometric and photometric measurements for 11 previously uncatalogued "
        "common-proper-motion (CPM) double and triple star systems found in ESA Gaia Data Release 4 (DR4). "
        "Starting from 24,318 stars across 14 mid-latitude fields (10.0 <= G <= 17.5, parallax >= 2.5 mas, "
        "parallax/error >= 15, total proper motion >= 15 mas/yr, RUWE <= 1.4), I paired stars separated by "
        "2.0\" to 20.0\" within a projected separation of 4,000 AU. That search yielded 354 bound CPM pairs. "
        "Cross-matching against nine double-star and wide-binary catalogs—the live USNO Washington Double Star "
        "(WDS) summary file, VizieR B/wds/wds, El-Badry et al. (2021), El-Badry & Rix (2018), Tian et al. (2020), "
        "SUPERWIDE, the Tokovinin Multiple Star Catalog, Jimenez-Esteban et al. (2019), and SIMBAD binary types—"
        "removed 341 previously listed pairs, leaving 13 pairs across 11 physical systems. Nine binaries and two "
        "resolved hierarchical triples (J18569+4926 and J00388+3813) have zero matches in all nine catalogs. "
        "All 11 systems show tight proper-motion agreement (Harshaw ratio rPM <= 0.0374) and archival Pan-STARRS1 "
        "r-band image confirmations. Their J2000.0 coordinates and Gaia DR4 identifiers are provided "
        "here for inclusion in the WDS."
    )

    sec1_p1 = (
        "I queried gaiadr4.gaia_source across 14 non-overlapping Northern fields of 2.5 deg radius "
        "(Dec +22 deg to +56 deg, Galactic latitude |b| = 15.5 deg to 29.6 deg), fetching 24,318 stars with "
        "high-precision parallaxes and clean single-star astrometric fits (RUWE <= 1.4). I paired stars with "
        "angular separation 2.0\" <= rho <= 20.0\", parallax difference <= 2.5 sigma, proper-motion agreement "
        "(<= 3.0 sigma in both components or < 5% vector difference), and projected separation s <= 4,000 AU, "
        "obtaining 354 CPM pairs."
    )
    sec1_p2 = (
        "To make sure none of these pairs were already catalogued, I checked every candidate against VizieR "
        "B/wds/wds (25\" radius, removing 56 pairs), El-Badry et al. (2021, 15\", removing 264 pairs), and "
        "El-Badry & Rix (2018), Tian et al. (2020), and SIMBAD binary classifications (15\", removing 21 pairs). "
        "That left 13 pairs belonging to 11 physical systems (9 binaries and 2 triples). I then checked all 11 "
        "systems against the live USNO WDS summary file (wdsweb_summ2.txt, 157,994 entries, 25\" radius), "
        "Hartman & Lepine (2020) SUPERWIDE (20\"), the Tokovinin Multiple Star Catalog (20\"), and "
        "Jimenez-Esteban et al. (2019, 20\"). All four extra checks returned zero hits."
    )
    sec1_p3 = (
        "Table 1 lists the Gaia DR4 astrometry (epoch J2017.5), J2000.0 positions (propagated back by 17.5 yr "
        "using Gaia DR4 proper motions), and calculated binding parameters for the 11 systems. Table 2 gives "
        "the exact 19-digit Gaia DR4 source_id and RUWE for every component, along with the inner sub-arcsecond "
        "measurements for the two triples."
    )

    sec2_intro = (
        "For each system, I computed Harshaw's (2016) proper-motion ratio rPM = |mu_A - mu_B| / max(mu_A, mu_B), "
        "the plane-of-sky relative velocity dv_perp = 4.74047 * dmu / plx_mean with propagated Gaia DR4 "
        "proper-motion and parallax errors, and the projected escape velocity v_esc = sqrt(2 G M_tot / s). "
        "Component masses were estimated from an empirical main-sequence Gaia M_G relation, except for the red "
        "giant BD+46 2548 (J18463+4638 A), where I adopted M_A ~ 1.50 M_sun. All 11 systems have rPM between "
        "0.0061 and 0.0374 (well inside Harshaw Class A, rPM < 0.20), and 9 of the 11 systems strictly satisfy "
        "dv_perp / v_esc < 1.0 (0.171 to 0.533), confirming that they are gravitationally bound (Figure 1)."
    )
    sec2_notes_intro = "Five systems show specific features in Gaia DR3 and DR4 diagnostics:"
    note_22434 = (
        f"J22434+2751 (DR3-to-DR4 separation shift): The separation decreased by 179.0 mas between Gaia DR3 "
        f"(2.391\" at J2016.0) and Gaia DR4 (2.212\" at J2017.5). In Gaia DR3, component B (Gaia DR3 {n22434['dr3_sid']}) "
        f"had only a 2-parameter position solution (astrometric_params_solved = {n22434['dr3_params']}, no proper motion, "
        f"RUWE = NaN, ipd_frac_multi_peak = {n22434['dr3_ipd']}%, astrometric_excess_noise = {n22434['dr3_aen']:.3f} mas, "
        f"phot_bp_rp_excess_factor = {n22434['dr3_cstar']:.3f}). In Gaia DR4 (Gaia DR4 1887052675308287872), component B "
        f"has a full 6-parameter solution (astrometric_params = {n22434['dr4_params']}, RUWE = {n22434['dr4_ruwe']:.3f}, "
        f"astrometric_excess_noise = 0.304 mas), removing the DR3 centroid pull."
    )
    note_22422 = (
        f"J22422+2603 B (BP/RP prism blending): Component B (G = 17.453, BP - RP = 0.908 mag) sits to the blue side "
        f"of the main sequence in Figure 1. Its bright primary (G = 11.181, 6.27 mag brighter) lies only 2.46\" away "
        f"and contaminates B's Gaia BP/RP prism window, giving a Gaia DR3 phot_bp_rp_excess_factor = {n22422['dr3_cstar']:.3f} "
        f"(and a 2-parameter DR3 solution, upgraded to a 6-parameter DR4 solution with RUWE = {n22422['dr4_ruwe']:.3f})."
    )
    note_18569 = (
        f"Hierarchical triple J18569+4926 (Aa,Ab+B): Gaia DR4 resolves the primary into an inner pair Aa "
        f"(G = {n18569['g_aa']:.3f}) and Ab (G = {n18569['g_ab']:.3f}) separated by {n18569['inner_rho']:.4f}\" at "
        f"PA = {n18569['inner_pa']:.2f} deg ({n18569['inner_sep_au']:.1f} AU), with RUWE = {n18569['ruwe_aa']:.3f} and "
        f"{n18569['ruwe_ab']:.3f} and ipd_frac_multi_peak = {n18569['ipd_aa']}% and {n18569['ipd_ab']}%. In Gaia DR3, "
        f"Aa had no separate entry, and Ab (astrometric_params_solved = {n18569['dr3_params']}, duplicated_source = "
        f"{n18569['dr3_dup']}, ipd_frac_multi_peak = {n18569['dr3_ipd']}%, astrometric_excess_noise = {n18569['dr3_aen']:.3f} mas) "
        f"served as a single blended centroid 0.293\" farther from B. Splitting Aa and Ab in DR4 accounts for the "
        f"-292.98 mas separation shift from DR3 (3.740\") to DR4 (3.447\")."
    )
    note_00388 = (
        f"Hierarchical triple J00388+3813 (Aa,Ab+B): Gaia DR4 resolves Aa (G = {n00388['g_aa']:.3f}) and Ab "
        f"(G = {n00388['g_ab']:.3f}) at {n00388['inner_rho']:.4f}\" and PA = {n00388['inner_pa']:.2f} deg "
        f"({n00388['inner_sep_au']:.1f} AU), with RUWE = {n00388['ruwe_aa']:.3f} and {n00388['ruwe_ab']:.3f} and "
        f"ipd_frac_multi_peak = {n00388['ipd_aa']}% for both components. In Gaia DR3, Ab was absent while Aa carried "
        f"astrometric_params_solved = {n00388['dr3_params']}, duplicated_source = {n00388['dr3_dup']}, "
        f"ipd_frac_multi_peak = {n00388['dr3_ipd']}%, and astrometric_excess_noise = {n00388['dr3_aen']:.3f} mas."
    )
    note_border = (
        f"Borderline pairs J18463+4638 and J07406+4217: Both pairs sit slightly above dv_perp / v_esc = 1.0. "
        f"In J18463+4638, dv_perp = {n18463['dv']:.3f} +/- {n18463['dv_err']:.3f} km/s versus v_esc = {n18463['vesc']:.3f} km/s "
        f"(ratio {n18463['ratio']:.3f}); because primary BD+46 2548 is an evolved red giant, a primary mass above 1.50 M_sun "
        f"or an unresolved inner companion could raise v_esc above dv_perp. In J07406+4217, dv_perp = {n07406['dv']:.3f} "
        f"+/- {n07406['dv_err']:.3f} km/s versus v_esc = {n07406['vesc']:.3f} km/s (ratio {n07406['ratio']:.3f}); component B "
        f"(G = 16.666) had RUWE = 3.043 and ipd_frac_multi_peak = 12% in DR3, so radial-velocity spectra are needed "
        f"to check whether this wide pair is perturbed or unbound."
    )
    sec2_img = (
        "To check every pair visually, I downloaded 30\" x 30\" Pan-STARRS1 r-band stack cutouts and plotted them "
        "with an asinh stretch (North up, East left). Figure 2 shows four representative fields (J07013+3244, "
        "J07406+4217, J18569+4926, and J18406+5534), and the cutouts confirm the fields in Pan-STARRS1 "
        "(with the closest high-contrast companions and the 0.24''–0.30'' inner triple pairs blended inside the "
        "primary's ground-based seeing halo)."
    )

    fig1_caption = "Figure 1: Gaia DR4 color-magnitude diagram (left) and Harshaw rPM versus projected separation (right) for the 11 systems."
    fig2_caption = (
        "Figure 2: Pan-STARRS1 r-band 30\" x 30\" archival cutouts (North up, East left) for J07013+3244, J07406+4217, "
        "J18569+4926, and J18406+5534. For the triple system J18569+4926, the overlapping blue and green circles mark "
        "the 0.30'' inner pair (Aa, Ab), which is resolved by Gaia DR4 but blended inside the ~1'' ground-based "
        "Pan-STARRS1 seeing."
    )

    data_avail_1 = "All analysis scripts, catalog tables, and Pan-STARRS1 cutout images are available at https://github.com/Jimit21/gaia-dr4-cpm-double-stars."
    data_avail_2 = "Archival data release and machine-readable tables: https://doi.org/10.5281/zenodo.25302382 (v1.0.0: https://doi.org/10.5281/zenodo.25302383) (CC-BY-4.0)."
    ack_text = (
        "This study uses data from ESA Gaia DR3 and DR4, the USNO Washington Double Star Catalog, CDS VizieR, "
        "SIMBAD, and Pan-STARRS1. Generative AI tools assisted with Python script drafting, table formatting, and "
        "English editing under the author's supervision; all archive queries, catalog cross-matches, error "
        "calculations, and cutout inspections were run against public archives and checked by the author."
    )
    bio_text = (
        "Jimit Rajeshkumar Pandya holds an M.Sc. in Physics and works as a high school physics teacher and "
        "independent astronomy researcher in Ahmedabad, India. His work focuses on archival astrometry and "
        "photometry using ESA Gaia and space-telescope data."
    )

    # Build Table 1 and Table 2 row structures
    t1_md, t1_tex = [], []
    t2_md, t2_tex = [], []
    t2_rows_docx = []

    for r in df.itertuples(index=False):
        jid = f"J{r.WDS_J2000_id}"
        t1_md.append(
            f"| {jid} | {r.Config} | {r.ra_J2000:.6f} | {r.dec_J2000:+.6f} | "
            f"{r.G_A:.3f} | {r.G_B:.3f} | {r.rho_arcsec:.4f} | {r.pa_deg:.2f} | "
            f"{r.plx_A:.3f} | {r.plx_B:.3f} | {r.pm_total:.2f} | {r.rPM:.4f} | {r.sep_AU:.1f} | "
            f"{r.dv_perp_kms:.3f} +/- {r.dv_perp_err_kms:.3f} | {r.v_esc_kms:.3f} | {r.bound_ratio:.3f} |"
        )
        t1_tex.append(
            f"{jid} & {r.Config_short} & {r.ra_J2000:.5f} & {r.dec_J2000:+.5f} & "
            f"{r.G_A:.2f} & {r.G_B:.2f} & {r.rho_arcsec:.3f} & {r.pa_deg:.1f} & "
            f"{r.plx_A:.2f} & {r.pm_total:.1f} & {r.rPM:.3f} & {r.sep_AU:.0f} & "
            f"{r.dv_perp_kms:.2f}$\\pm${r.dv_perp_err_kms:.2f} & {r.v_esc_kms:.2f} \\\\"
        )

        if r.is_triple:
            sid_aa = int(r.source_id_Aa)
            sid_ab = int(r.source_id_Ab)
            sid_b = int(r.source_id_B)
            ru_aa, ru_ab, ru_b = ruwe_map[sid_aa], ruwe_map[sid_ab], ruwe_map[sid_b]
            inner_str = f"{r.inner_rho_arcsec:.4f}\" @ {r.inner_pa_deg:.1f} deg"
            t2_md.append(
                f"| {jid} | Triple (Aa,Ab+B) | {sid_aa} | {sid_ab} | {sid_b} | "
                f"{ru_aa:.3f} / {ru_ab:.3f} / {ru_b:.3f} | {inner_str} |"
            )
            t2_tex.append(
                f"{jid} & Triple & {sid_aa} & {sid_ab} & {sid_b} & "
                f"{ru_aa:.3f} / {ru_ab:.3f} / {ru_b:.3f} & {r.inner_rho_arcsec:.4f}$''$ at {r.inner_pa_deg:.1f}$^\\circ$ \\\\"
            )
            t2_rows_docx.append([jid, "Triple (Aa,Ab+B)", str(sid_aa), str(sid_ab), str(sid_b), f"{ru_aa:.3f} / {ru_ab:.3f} / {ru_b:.3f}", inner_str])
        else:
            sid_a = int(r.source_id_A)
            sid_b = int(r.source_id_B)
            ru_a, ru_b = ruwe_map[sid_a], ruwe_map[sid_b]
            t2_md.append(
                f"| {jid} | Binary | {sid_a} | — | {sid_b} | {ru_a:.3f} / {ru_b:.3f} | — |"
            )
            t2_tex.append(
                f"{jid} & Binary & {sid_a} & --- & {sid_b} & {ru_a:.3f} / {ru_b:.3f} & --- \\\\"
            )
            t2_rows_docx.append([jid, "Binary", str(sid_a), "—", str(sid_b), f"{ru_a:.3f} / {ru_b:.3f}", "—"])

    # 1. Markdown
    md_out = f"""# {title_str}

**Author:** Jimit Rajeshkumar Pandya  
**ORCID:** 0009-0009-0458-5142  
**Email:** jimitpandya21@gmail.com  
**GitHub:** https://github.com/Jimit21/gaia-dr4-cpm-double-stars  

## Abstract
{abstract_plain}

## 1. Target Selection and Catalog Checks
{sec1_p1}

{sec1_p2}

{sec1_p3}

### Table 1. Astrometry and Kinematics of the 11 Uncatalogued Gaia DR4 Systems (J2017.5 astrometry; J2000.0 positions)

| J2000 ID | Config | RA (J2000) | Dec (J2000) | G_A | G_B | rho (") | PA (deg) | plx_A | plx_B | pm (mas/yr) | rPM | s (AU) | dv_perp (km/s) | v_esc (km/s) | dv/v_esc |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---:|---:|
{chr(10).join(t1_md)}

### Table 2. Gaia DR4 Component Identifiers and Inner Triple Measurements

| J2000 ID | Config | Gaia DR4 source_id A (or Aa) | Gaia DR4 source_id Ab | Gaia DR4 source_id B | DR4 RUWE (A/B or Aa/Ab/B) | Inner Pair (Aa,Ab) |
|---|---|---|---|---|---|---|
{chr(10).join(t2_md)}

## 2. Kinematics, Individual Systems, and Archival Images
{sec2_intro}

{sec2_notes_intro}
- **{note_22434.split(':', 1)[0]}:** {note_22434.split(':', 1)[1].strip()}
- **{note_22422.split(':', 1)[0]}:** {note_22422.split(':', 1)[1].strip()}
- **{note_18569.split(':', 1)[0]}:** {note_18569.split(':', 1)[1].strip()}
- **{note_00388.split(':', 1)[0]}:** {note_00388.split(':', 1)[1].strip()}
- **{note_border.split(':', 1)[0]}:** {note_border.split(':', 1)[1].strip()}

{sec2_img}

![Gaia DR4 CMD and Harshaw rPM](plots/jdso_cmd_rpm.png)  
*{fig1_caption}*

![Pan-STARRS1 Highlight Cutouts](plots/jdso_highlight_plate.png)  
*{fig2_caption}*

## Data Availability
{data_avail_1}  
{data_avail_2}

## Acknowledgements and AI Disclosure
{ack_text}

## References
1. El-Badry, K., & Rix, H.-W. 2018, MNRAS, 480, 4884
2. El-Badry, K., Rix, H.-W., & Heintz, T. M. 2021, MNRAS, 506, 2269
3. Gaia Collaboration 2026, Gaia Data Release 4
4. Harshaw, R. 2016, JDSO, 12, 388
5. Hartman, Z. D., & Lepine, S. 2020, ApJS, 247, 66
6. Jimenez-Esteban, F. M., et al. 2019, AJ, 157, 78
7. Mason, B. D., et al. 2001, AJ, 122, 3466
8. Tian, H.-J., et al. 2020, ApJS, 246, 4
9. Tokovinin, A. 2018, ApJS, 235, 6

## Author Bio
{bio_text}
"""
    (OUT_DIR / "JDSO_MANUSCRIPT_DRAFT.md").write_text(md_out, encoding="utf-8")

    # 2. LaTeX
    tex_out = r"""\documentclass[11pt]{article}
\usepackage[margin=0.75in]{geometry}
\usepackage{booktabs}
\usepackage{graphicx}
\usepackage{hyperref}

\title{""" + title_str + r"""}
\author{Jimit Rajeshkumar Pandya\\
\small Independent Researcher, ORCID: 0009-0009-0458-5142\\
\small Email: \href{mailto:jimitpandya21@gmail.com}{jimitpandya21@gmail.com} \quad GitHub: \url{https://github.com/Jimit21/gaia-dr4-cpm-double-stars}}
\date{\today}

\begin{document}
\maketitle

\begin{abstract}
This paper reports astrometric and photometric measurements for 11 previously uncatalogued common-proper-motion (CPM) double and triple star systems found in ESA Gaia Data Release 4 (DR4). Starting from 24,318 stars across 14 mid-latitude fields ($10.0 \le G \le 17.5$, parallax $\ge 2.5$\,mas, parallax/error $\ge 15$, total proper motion $\ge 15$\,mas\,yr$^{-1}$, RUWE $\le 1.4$), I paired stars separated by $2.0''$ to $20.0''$ within a projected separation of 4,000\,AU. That search yielded 354 bound CPM pairs. Cross-matching against nine double-star and wide-binary catalogs---the live USNO Washington Double Star (WDS) summary file, VizieR \texttt{B/wds/wds}, El-Badry et al.\ (2021), El-Badry \& Rix (2018), Tian et al.\ (2020), SUPERWIDE, the Tokovinin Multiple Star Catalog, Jim\'enez-Esteban et al.\ (2019), and SIMBAD binary types---removed 341 previously listed pairs, leaving 13 pairs across 11 physical systems. Nine binaries and two resolved hierarchical triples (\texttt{J18569+4926} and \texttt{J00388+3813}) have zero matches in all nine catalogs. All 11 systems show tight proper-motion agreement (Harshaw ratio $r_{\mathrm{PM}} \le 0.0374$) and archival Pan-STARRS1 $r$-band image confirmations. Their J2000.0 coordinates and Gaia DR4 identifiers are provided here for inclusion in the WDS.
\end{abstract}

\section{Target Selection and Catalog Checks}
I queried \texttt{gaiadr4.gaia\_source} across 14 non-overlapping Northern fields of $2.5^{\circ}$ radius ($\delta$ from $+22^{\circ}$ to $+56^{\circ}$, Galactic latitude $|b| = 15.5^{\circ}$ to $29.6^{\circ}$), fetching 24,318 stars with high-precision parallaxes and clean single-star astrometric fits ($\mathrm{RUWE} \le 1.4$). I paired stars with angular separation $2.0'' \le \rho \le 20.0''$, parallax difference $\le 2.5\sigma$, proper-motion agreement ($\le 3.0\sigma$ in both components or $< 5\%$ vector difference), and projected separation $s \le 4{,}000$\,AU, obtaining 354 CPM pairs.

To make sure none of these pairs were already catalogued, I checked every candidate against VizieR \texttt{B/wds/wds} ($25''$ radius, removing 56 pairs), El-Badry et al.\ (2021, $15''$, removing 264 pairs), and El-Badry \& Rix (2018), Tian et al.\ (2020), and SIMBAD binary classifications ($15''$, removing 21 pairs). That left 13 pairs belonging to 11 physical systems (9 binaries and 2 triples). I then checked all 11 systems against the live USNO WDS summary file (\texttt{wdsweb\_summ2.txt}, 157,994 entries, $25''$ radius), Hartman \& L\'epine (2020) SUPERWIDE ($20''$), the Tokovinin Multiple Star Catalog ($20''$), and Jim\'enez-Esteban et al.\ (2019, $20''$). All four extra checks returned zero hits.

Table~\ref{tab:main} lists the Gaia DR4 astrometry (epoch J2017.5), J2000.0 positions (propagated back by 17.5\,yr using Gaia DR4 proper motions), and calculated binding parameters for the 11 systems. Table~\ref{tab:ids} gives the exact 19-digit Gaia DR4 \texttt{source\_id} and RUWE for every component, along with the inner sub-arcsecond measurements for the two triples.

\begin{table}[h]
\centering
\caption{Astrometry and Kinematics of the 11 Uncatalogued Gaia DR4 Systems (J2017.5 astrometry; J2000.0 positions).}
\label{tab:main}
\scriptsize
\begin{tabular}{llrrrrrrrrrrrr}
\toprule
J2000 ID & Config & $\alpha_{2000}$ & $\delta_{2000}$ & $G_A$ & $G_B$ & $\rho$ ($''$) & PA ($^\circ$) & $\varpi_A$ & $\mu$ & $r_{\mathrm{PM}}$ & $s$ (AU) & $\Delta v_\perp$ (km/s) & $v_{\mathrm{esc}}$ \\
\midrule
""" + "\n".join(t1_tex) + r"""
\bottomrule
\end{tabular}
\end{table}

\begin{table}[h]
\centering
\caption{Gaia DR4 Component Identifiers and Inner Triple Measurements.}
\label{tab:ids}
\scriptsize
\begin{tabular}{lllllll}
\toprule
J2000 ID & Config & Gaia DR4 \texttt{source\_id} A (or Aa) & Gaia DR4 \texttt{source\_id} Ab & Gaia DR4 \texttt{source\_id} B & DR4 RUWE & Inner Pair (Aa,Ab) \\
\midrule
""" + "\n".join(t2_tex) + r"""
\bottomrule
\end{tabular}
\end{table}

\section{Kinematics, Individual Systems, and Archival Images}
For each system, I computed Harshaw's (2016) proper-motion ratio $r_{\mathrm{PM}} = |\vec{\mu}_A - \vec{\mu}_B| / \max(\mu_A, \mu_B)$, the plane-of-sky relative velocity $\Delta v_\perp = 4.74047\,\Delta\mu / \varpi_{\mathrm{mean}}$ with propagated Gaia DR4 proper-motion and parallax errors, and the projected escape velocity $v_{\mathrm{esc}} = \sqrt{2 G M_{\mathrm{tot}} / s}$. Component masses were estimated from an empirical main-sequence Gaia $M_G$ relation, except for the red giant BD+46~2548 (\texttt{J18463+4638 A}), where I adopted $M_A \approx 1.50\,M_\odot$. All 11 systems have $r_{\mathrm{PM}}$ between $0.0061$ and $0.0374$ (well inside Harshaw Class A, $r_{\mathrm{PM}} < 0.20$), and 9 of the 11 systems strictly satisfy $\Delta v_\perp / v_{\mathrm{esc}} < 1.0$ ($0.171$ to $0.533$), confirming that they are gravitationally bound (Figure~\ref{fig:cmd}).

Five systems show specific features in Gaia DR3 and DR4 diagnostics:
\begin{itemize}
\item \textbf{J22434+2751 (DR3-to-DR4 separation shift):} The separation decreased by $179.0$\,mas between Gaia DR3 ($2.391''$ at J2016.0) and Gaia DR4 ($2.212''$ at J2017.5). In Gaia DR3, component B (\texttt{Gaia DR3 """ + str(n22434["dr3_sid"]) + r"""}) had only a 2-parameter position solution (\texttt{astrometric\_params\_solved}=""" + str(n22434["dr3_params"]) + r""", no proper motion, RUWE=NaN, \texttt{ipd\_frac\_multi\_peak}=""" + str(n22434["dr3_ipd"]) + r"""\%, \texttt{astrometric\_excess\_noise}=""" + f"{n22434['dr3_aen']:.3f}" + r"""\,mas, \texttt{phot\_bp\_rp\_excess\_factor}=""" + f"{n22434['dr3_cstar']:.3f}" + r"""). In Gaia DR4 (\texttt{Gaia DR4 1887052675308287872}), component B has a full 6-parameter solution (\texttt{astrometric\_params}=""" + str(n22434["dr4_params"]) + r""", RUWE=""" + f"{n22434['dr4_ruwe']:.3f}" + r""", \texttt{astrometric\_excess\_noise}=$0.304$\,mas), removing the DR3 centroid pull.
\item \textbf{J22422+2603 B (BP/RP prism blending):} Component B ($G=17.453$, $G_{\mathrm{BP}}-G_{\mathrm{RP}}=0.908$\,mag) sits to the blue side of the main sequence in Figure~\ref{fig:cmd}. Its bright primary ($G=11.181$, $6.27$\,mag brighter) lies only $2.46''$ away and contaminates B's Gaia BP/RP prism window, giving a Gaia DR3 \texttt{phot\_bp\_rp\_excess\_factor}=""" + f"{n22422['dr3_cstar']:.3f}" + r""" (and a 2-parameter DR3 solution, upgraded to a 6-parameter DR4 solution with RUWE=""" + f"{n22422['dr4_ruwe']:.3f}" + r""").
\item \textbf{Hierarchical triple J18569+4926 (\texttt{Aa,Ab+B}):} Gaia DR4 resolves the primary into an inner pair \texttt{Aa} ($G=""" + f"{n18569['g_aa']:.3f}" + r"""$) and \texttt{Ab} ($G=""" + f"{n18569['g_ab']:.3f}" + r"""$) separated by $""" + f"{n18569['inner_rho']:.4f}" + r"""''$ at $\mathrm{PA}=""" + f"{n18569['inner_pa']:.2f}" + r"""^\circ$ ($""" + f"{n18569['inner_sep_au']:.1f}" + r"""$\,AU), with RUWE=""" + f"{n18569['ruwe_aa']:.3f}" + r""" and """ + f"{n18569['ruwe_ab']:.3f}" + r""" and \texttt{ipd\_frac\_multi\_peak}=""" + str(n18569["ipd_aa"]) + r"""\% and """ + str(n18569["ipd_ab"]) + r"""\%. In Gaia DR3, \texttt{Aa} had no separate entry, and \texttt{Ab} (\texttt{astrometric\_params\_solved}=""" + str(n18569["dr3_params"]) + r""", \texttt{duplicated\_source}=""" + str(n18569["dr3_dup"]) + r""", \texttt{ipd\_frac\_multi\_peak}=""" + str(n18569["dr3_ipd"]) + r"""\%, \texttt{astrometric\_excess\_noise}=""" + f"{n18569['dr3_aen']:.3f}" + r"""\,mas) served as a single blended centroid $0.293''$ farther from B. Splitting \texttt{Aa} and \texttt{Ab} in DR4 accounts for the $-292.98$\,mas separation shift from DR3 ($3.740''$) to DR4 ($3.447''$).
\item \textbf{Hierarchical triple J00388+3813 (\texttt{Aa,Ab+B}):} Gaia DR4 resolves \texttt{Aa} ($G=""" + f"{n00388['g_aa']:.3f}" + r"""$) and \texttt{Ab} ($G=""" + f"{n00388['g_ab']:.3f}" + r"""$) at $""" + f"{n00388['inner_rho']:.4f}" + r"""''$ and $\mathrm{PA}=""" + f"{n00388['inner_pa']:.2f}" + r"""^\circ$ ($""" + f"{n00388['inner_sep_au']:.1f}" + r"""$\,AU), with RUWE=""" + f"{n00388['ruwe_aa']:.3f}" + r""" and """ + f"{n00388['ruwe_ab']:.3f}" + r""" and \texttt{ipd\_frac\_multi\_peak}=""" + str(n00388["ipd_aa"]) + r"""\% for both components. In Gaia DR3, \texttt{Ab} was absent while \texttt{Aa} carried \texttt{astrometric\_params\_solved}=""" + str(n00388["dr3_params"]) + r""", \texttt{duplicated\_source}=""" + str(n00388["dr3_dup"]) + r""", \texttt{ipd\_frac\_multi\_peak}=""" + str(n00388["dr3_ipd"]) + r"""\%, and \texttt{astrometric\_excess\_noise}=""" + f"{n00388['dr3_aen']:.3f}" + r"""\,mas.
\item \textbf{Borderline pairs J18463+4638 and J07406+4217:} Both pairs sit slightly above $\Delta v_\perp / v_{\mathrm{esc}} = 1.0$. In \textbf{J18463+4638}, $\Delta v_\perp = """ + f"{n18463['dv']:.3f}\\pm{n18463['dv_err']:.3f}" + r"""$\,km\,s$^{-1}$ versus $v_{\mathrm{esc}} = """ + f"{n18463['vesc']:.3f}" + r"""$\,km\,s$^{-1}$ (ratio $""" + f"{n18463['ratio']:.3f}" + r"""$); because primary BD+46~2548 is an evolved red giant, a primary mass above $1.50\,M_\odot$ or an unresolved inner companion could raise $v_{\mathrm{esc}}$ above $\Delta v_\perp$. In \textbf{J07406+4217}, $\Delta v_\perp = """ + f"{n07406['dv']:.3f}\\pm{n07406['dv_err']:.3f}" + r"""$\,km\,s$^{-1}$ versus $v_{\mathrm{esc}} = """ + f"{n07406['vesc']:.3f}" + r"""$\,km\,s$^{-1}$ (ratio $""" + f"{n07406['ratio']:.3f}" + r"""$); component B ($G=16.666$) had RUWE=$3.043$ and \texttt{ipd\_frac\_multi\_peak}=$12\%$ in DR3, so radial-velocity spectra are needed to check whether this wide pair is perturbed or unbound.
\end{itemize}

To check every pair visually, I downloaded $30'' \times 30''$ Pan-STARRS1 $r$-band stack cutouts and plotted them with an asinh stretch (North up, East left). Figure~\ref{fig:plate} shows four representative fields (\texttt{J07013+3244}, \texttt{J07406+4217}, \texttt{J18569+4926}, and \texttt{J18406+5534}), and the cutouts confirm the fields in Pan-STARRS1 (with the closest high-contrast companions and the $0.24''$--$0.30''$ inner triple pairs blended inside the primary's ground-based seeing halo).

\begin{figure}[h]
\centering
\includegraphics[width=0.95\linewidth]{plots/jdso_cmd_rpm.png}
\caption{Gaia DR4 color-magnitude diagram (left) and Harshaw $r_{\mathrm{PM}}$ versus projected separation (right) for the 11 systems.}
\label{fig:cmd}
\end{figure}

\begin{figure}[h]
\centering
\includegraphics[width=0.92\linewidth]{plots/jdso_highlight_plate.png}
\caption{Pan-STARRS1 $r$-band $30'' \times 30''$ archival cutouts (North up, East left) for J07013+3244, J07406+4217, J18569+4926, and J18406+5534. For the triple system J18569+4926, the overlapping blue and green circles mark the $0.30''$ inner pair (Aa, Ab), which is resolved by Gaia DR4 but blended inside the $\sim 1''$ ground-based Pan-STARRS1 seeing.}
\label{fig:plate}
\end{figure}

\section*{Data Availability}
All analysis scripts, catalog tables, and Pan-STARRS1 cutout images are available at \url{https://github.com/Jimit21/gaia-dr4-cpm-double-stars}.\\
Archival data release and machine-readable tables: \url{https://doi.org/10.5281/zenodo.25302382} (v1.0.0: \url{https://doi.org/10.5281/zenodo.25302383}) (CC-BY-4.0).

\section*{Acknowledgements and AI Disclosure}
""" + ack_text + r"""

\begin{thebibliography}{9}
\bibitem{elbadry2018} El-Badry, K., \& Rix, H.-W. 2018, MNRAS, 480, 4884
\bibitem{elbadry2021} El-Badry, K., Rix, H.-W., \& Heintz, T. M. 2021, MNRAS, 506, 2269
\bibitem{gaia2026} Gaia Collaboration 2026, Gaia Data Release 4
\bibitem{harshaw2016} Harshaw, R. 2016, JDSO, 12, 388
\bibitem{hartman2020} Hartman, Z. D., \& L\'epine, S. 2020, ApJS, 247, 66
\bibitem{je2019} Jim\'enez-Esteban, F. M., et al. 2019, AJ, 157, 78
\bibitem{mason2001} Mason, B. D., et al. 2001, AJ, 122, 3466
\bibitem{tian2020} Tian, H.-J., et al. 2020, ApJS, 246, 4
\bibitem{tokovinin2018} Tokovinin, A. 2018, ApJS, 235, 6
\end{thebibliography}

\section*{Author Bio}
""" + bio_text + r"""

\end{document}
"""
    (OUT_DIR / "JDSO_MANUSCRIPT_DRAFT.tex").write_text(tex_out, encoding="utf-8")

    # 3. DOCX
    doc = Document()
    for sec in doc.sections:
        sec.left_margin = Inches(0.6)
        sec.right_margin = Inches(0.6)
        sec.top_margin = Inches(0.6)
        sec.bottom_margin = Inches(0.6)
    h0 = doc.add_heading(title_str, level=0)
    h0.alignment = WD_ALIGN_PARAGRAPH.CENTER

    p_auth = doc.add_paragraph()
    p_auth.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_auth.add_run("Jimit Rajeshkumar Pandya\n").bold = True
    p_auth.add_run("Independent Researcher | ORCID: 0009-0009-0458-5142\nEmail: jimitpandya21@gmail.com | GitHub: https://github.com/Jimit21/gaia-dr4-cpm-double-stars")

    doc.add_heading("Abstract", level=1)
    doc.add_paragraph(abstract_plain)

    doc.add_heading("1. Target Selection and Catalog Checks", level=1)
    doc.add_paragraph(sec1_p1)
    doc.add_paragraph(sec1_p2)
    doc.add_paragraph(sec1_p3)

    # Table 1 (14 columns matching .tex layout, 7.5pt font)
    doc.add_paragraph("Table 1. Astrometry and Kinematics of the 11 Uncatalogued Gaia DR4 Systems (J2017.5 astrometry; J2000.0 positions).").runs[0].bold = True
    t1_headers = [
        "J2000 ID", "Config", "RA (J2000)", "Dec (J2000)", "G_A", "G_B",
        "rho (\")", "PA (deg)", "plx_A", "pm", "rPM", "s (AU)", "dv_perp (km/s)", "v_esc"
    ]
    tbl1 = doc.add_table(rows=1, cols=len(t1_headers))
    tbl1.style = "Table Grid"
    tbl1.alignment = WD_TABLE_ALIGNMENT.CENTER
    for i, h in enumerate(t1_headers):
        cell = tbl1.rows[0].cells[i]
        cell.text = h
        for run in cell.paragraphs[0].runs:
            run.bold = True
            run.font.size = Pt(7.5)
    for r in df.itertuples(index=False):
        vals = [
            f"J{r.WDS_J2000_id}", r.Config_short, f"{r.ra_J2000:.5f}", f"{r.dec_J2000:+.5f}",
            f"{r.G_A:.2f}", f"{r.G_B:.2f}", f"{r.rho_arcsec:.3f}", f"{r.pa_deg:.1f}",
            f"{r.plx_A:.2f}", f"{r.pm_total:.1f}", f"{r.rPM:.3f}",
            f"{r.sep_AU:.0f}", f"{r.dv_perp_kms:.2f}+/-{r.dv_perp_err_kms:.2f}",
            f"{r.v_esc_kms:.2f}",
        ]
        rc = tbl1.add_row().cells
        for i, v in enumerate(vals):
            rc[i].text = v
            for run in rc[i].paragraphs[0].runs:
                run.font.size = Pt(7.5)

    doc.add_paragraph()
    doc.add_paragraph("Table 2. Gaia DR4 Component Identifiers and Inner Triple Measurements.").runs[0].bold = True
    t2_headers = [
        "J2000 ID", "Config", "Gaia DR4 source_id A (or Aa)", "Gaia DR4 source_id Ab",
        "Gaia DR4 source_id B", "DR4 RUWE", "Inner Pair (Aa,Ab)"
    ]
    tbl2 = doc.add_table(rows=1, cols=len(t2_headers))
    tbl2.style = "Table Grid"
    tbl2.alignment = WD_TABLE_ALIGNMENT.CENTER
    for i, h in enumerate(t2_headers):
        cell = tbl2.rows[0].cells[i]
        cell.text = h
        for run in cell.paragraphs[0].runs:
            run.bold = True
            run.font.size = Pt(7.2)
    for row_vals in t2_rows_docx:
        rc = tbl2.add_row().cells
        for i, v in enumerate(row_vals):
            rc[i].text = v
            for run in rc[i].paragraphs[0].runs:
                run.font.size = Pt(7.0)

    doc.add_heading("2. Kinematics, Individual Systems, and Archival Images", level=1)
    doc.add_paragraph(sec2_intro)

    p_fig1 = doc.add_paragraph()
    p_fig1.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_fig1.paragraph_format.keep_with_next = True
    p_fig1.paragraph_format.space_after = Pt(4)
    p_fig1.add_run().add_picture(str(PLOTS_DIR / "jdso_cmd_rpm.png"), width=Inches(6.2))
    p_c1 = doc.add_paragraph(fig1_caption)
    p_c1.alignment = WD_ALIGN_PARAGRAPH.CENTER

    doc.add_paragraph(sec2_notes_intro)
    for note_txt in (note_22434, note_22422, note_18569, note_00388, note_border):
        doc.add_paragraph(note_txt, style="List Bullet")
    doc.add_paragraph(sec2_img)

    p_fig2 = doc.add_paragraph()
    p_fig2.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_fig2.paragraph_format.keep_with_next = True
    p_fig2.paragraph_format.space_after = Pt(4)
    p_fig2.add_run().add_picture(str(PLOTS_DIR / "jdso_highlight_plate.png"), width=Inches(5.3))
    p_c2 = doc.add_paragraph(fig2_caption)
    p_c2.alignment = WD_ALIGN_PARAGRAPH.CENTER

    doc.add_heading("Data Availability", level=1)
    doc.add_paragraph(data_avail_1 + "\n" + data_avail_2)

    doc.add_heading("Acknowledgements and AI Disclosure", level=1)
    doc.add_paragraph(ack_text)

    doc.add_heading("References", level=1)
    for ref in [
        "El-Badry, K., & Rix, H.-W. 2018, MNRAS, 480, 4884",
        "El-Badry, K., Rix, H.-W., & Heintz, T. M. 2021, MNRAS, 506, 2269",
        "Gaia Collaboration 2026, Gaia Data Release 4",
        "Harshaw, R. 2016, JDSO, 12, 388",
        "Hartman, Z. D., & Lepine, S. 2020, ApJS, 247, 66",
        "Jimenez-Esteban, F. M., et al. 2019, AJ, 157, 78",
        "Mason, B. D., et al. 2001, AJ, 122, 3466",
        "Tian, H.-J., et al. 2020, ApJS, 246, 4",
        "Tokovinin, A. 2018, ApJS, 235, 6",
    ]:
        doc.add_paragraph(ref, style="List Bullet")

    doc.add_heading("Author Bio", level=1)
    doc.add_paragraph(bio_text)

    doc.save(OUT_DIR / "JDSO_MANUSCRIPT_DRAFT.docx")
    print("[OK] Wrote JDSO_MANUSCRIPT_DRAFT.md, .tex, and .docx (local data only).")


if __name__ == "__main__":
    main()
