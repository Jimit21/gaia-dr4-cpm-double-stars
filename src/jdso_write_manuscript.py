"""
Generate strict JDSO-compliant manuscript files:
  - outputs/JDSO_MANUSCRIPT_DRAFT.docx (100% Times New Roman, 11 pt single-spaced,
    portrait 9 pt tables, inline figures, zero awkward page gaps)
  - outputs/JDSO_MANUSCRIPT_DRAFT.tex
  - outputs/JDSO_MANUSCRIPT_DRAFT.md
Uses strictly local cached data (zero network queries).
"""

import glob
import json
from pathlib import Path

import pandas as pd
from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT, WD_ALIGN_VERTICAL
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Pt, RGBColor

ROOT_DIR = Path(__file__).resolve().parent.parent
OUT_DIR = ROOT_DIR / "outputs"
PLOTS_DIR = OUT_DIR / "plots"

ZENODO_CONCEPT = "https://doi.org/10.5281/zenodo.25302382"
ZENODO_V1 = "https://doi.org/10.5281/zenodo.25302383"
REPO_URL = "https://github.com/Jimit21/gaia-dr4-cpm-double-stars"


def load_local_ruwe_map() -> dict[int, float]:
    frames = [
        pd.read_csv(p, usecols=["source_id", "ruwe"])
        for p in sorted(glob.glob(str(ROOT_DIR / "data_cache" / "gaia_cones" / "*.csv.gz")))
    ]
    cones = pd.concat(frames, ignore_index=True)
    return {int(r.source_id): round(float(r.ruwe), 3) for r in cones.itertuples(index=False)}


def force_tnr_rpr(rpr):
    rfonts = rpr.find(qn("w:rFonts"))
    if rfonts is None:
        rfonts = OxmlElement("w:rFonts")
        rpr.insert(0, rfonts)
    for attr in ("ascii", "hAnsi", "cs", "eastAsia"):
        rfonts.set(qn(f"w:{attr}"), "Times New Roman")


def set_run_tnr(run, size_pt=11, bold=False, italic=False):
    run.font.name = "Times New Roman"
    run.font.size = Pt(size_pt)
    run.bold = bold
    run.italic = italic
    run.font.color.rgb = RGBColor(0, 0, 0)
    force_tnr_rpr(run._element.get_or_add_rPr())


def set_style_tnr(style, size_pt=11, bold=False):
    style.font.name = "Times New Roman"
    style.font.size = Pt(size_pt)
    style.font.bold = bold
    style.font.color.rgb = RGBColor(0, 0, 0)
    force_tnr_rpr(style._element.get_or_add_rPr())


def add_p(
    doc,
    text="",
    size_pt=11,
    bold=False,
    italic=False,
    align=WD_ALIGN_PARAGRAPH.LEFT,
    space_before=0,
    space_after=5,
    keep_with_next=False,
    left_indent=0.0,
    first_line_indent=0.0,
):
    p = doc.add_paragraph()
    p.alignment = align
    pf = p.paragraph_format
    pf.line_spacing = 1.0
    pf.space_before = Pt(space_before)
    pf.space_after = Pt(space_after)
    pf.keep_with_next = keep_with_next
    if left_indent:
        pf.left_indent = Inches(left_indent)
    if first_line_indent:
        pf.first_line_indent = Inches(first_line_indent)
    if text:
        r = p.add_run(text)
        set_run_tnr(r, size_pt=size_pt, bold=bold, italic=italic)
    return p


def set_cell_margins(cell, top=30, bottom=30, left=55, right=55):
    tcPr = cell._tc.get_or_add_tcPr()
    tcMar = tcPr.find(qn("w:tcMar"))
    if tcMar is None:
        tcMar = OxmlElement("w:tcMar")
        tcPr.append(tcMar)
    for m, val in (("top", top), ("bottom", bottom), ("left", left), ("right", right)):
        node = tcMar.find(qn(f"w:{m}"))
        if node is None:
            node = OxmlElement(f"w:{m}")
            tcMar.append(node)
        node.set(qn("w:w"), str(val))
        node.set(qn("w:type"), "dxa")


def set_cell_shading(cell, fill_hex="EFEFEF"):
    tcPr = cell._tc.get_or_add_tcPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"), fill_hex)
    tcPr.append(shd)


def set_row_props(row, is_header=False):
    trPr = row._tr.get_or_add_trPr()
    trPr.append(OxmlElement("w:cantSplit"))
    if is_header:
        trPr.append(OxmlElement("w:tblHeader"))


def add_jdso_table(doc, caption, headers, rows, col_widths, alignments, font_pt=9, pad_tb=28):
    add_p(doc, caption, size_pt=10, bold=True, space_before=6, space_after=3, keep_with_next=True)
    tbl = doc.add_table(rows=1 + len(rows), cols=len(headers))
    tbl.style = "Table Grid"
    tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    tbl.autofit = False

    tblPr = tbl._tbl.tblPr
    tblLayout = OxmlElement("w:tblLayout")
    tblLayout.set(qn("w:type"), "fixed")
    tblPr.append(tblLayout)

    # Header row
    hdr_row = tbl.rows[0]
    set_row_props(hdr_row, is_header=True)
    for i, h in enumerate(headers):
        cell = hdr_row.cells[i]
        cell.width = Inches(col_widths[i])
        cell.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
        set_cell_margins(cell, top=pad_tb + 8, bottom=pad_tb + 8, left=45, right=45)
        set_cell_shading(cell, "EFEFEF")
        p = cell.paragraphs[0]
        p.alignment = alignments[i]
        p.paragraph_format.line_spacing = 1.0
        p.paragraph_format.space_before = Pt(0)
        p.paragraph_format.space_after = Pt(0)
        set_run_tnr(p.add_run(h), size_pt=font_pt, bold=True)

    # Data rows
    for r_idx, row_vals in enumerate(rows):
        row = tbl.rows[r_idx + 1]
        set_row_props(row, is_header=False)
        for i, val in enumerate(row_vals):
            cell = row.cells[i]
            cell.width = Inches(col_widths[i])
            cell.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
            set_cell_margins(cell, top=pad_tb, bottom=pad_tb, left=45, right=45)
            p = cell.paragraphs[0]
            p.alignment = alignments[i]
            p.paragraph_format.line_spacing = 1.0
            p.paragraph_format.space_before = Pt(0)
            p.paragraph_format.space_after = Pt(0)
            set_run_tnr(p.add_run(str(val)), size_pt=font_pt, bold=False)

    add_p(doc, "", size_pt=4, space_before=0, space_after=2)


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
        "r-band image confirmations. Their J2000.0 coordinates and Gaia DR4 identifiers are provided here for "
        "inclusion in the WDS."
    )

    sec1_p1 = (
        "I queried gaiadr4.gaia_source across 14 non-overlapping Northern fields of 2.5° radius "
        "(Dec +22° to +56°, Galactic latitude |b| = 15.5° to 29.6°), fetching 24,318 stars with "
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
        "Table 1 lists the Gaia DR4 astrometry (epoch J2017.5), J2000.0 coordinates (propagated back by 17.5 yr "
        "using Gaia DR4 proper motions), and G-band photometry. Table 2 summarizes the parallax, proper motion, "
        "Harshaw ratio, projected separation, and binding velocities. Table 3 gives the exact 19-digit Gaia DR4 "
        "source_id and RUWE for every component, along with the inner sub-arcsecond measurements for the two triples."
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
    notes_list = [
        (
            "J22434+2751 (DR3-to-DR4 separation shift): ",
            f"The separation decreased by 179.0 mas between Gaia DR3 (2.391\" at J2016.0) and Gaia DR4 (2.212\" at J2017.5). "
            f"In Gaia DR3, component B (Gaia DR3 {n22434['dr3_sid']}) had only a 2-parameter position solution "
            f"(astrometric_params_solved = {n22434['dr3_params']}, no proper motion, RUWE = NaN, ipd_frac_multi_peak = "
            f"{n22434['dr3_ipd']}%, astrometric_excess_noise = {n22434['dr3_aen']:.3f} mas, phot_bp_rp_excess_factor = "
            f"{n22434['dr3_cstar']:.3f}). In Gaia DR4 (Gaia DR4 1887052675308287872), component B has a full 6-parameter "
            f"solution (astrometric_params = {n22434['dr4_params']}, RUWE = {n22434['dr4_ruwe']:.3f}, "
            f"astrometric_excess_noise = 0.304 mas), removing the DR3 centroid pull.",
        ),
        (
            "J22422+2603 B (BP/RP prism blending): ",
            f"Component B (G = 17.453, BP - RP = 0.908 mag) sits to the blue side of the main sequence in Figure 1. "
            f"Its bright primary (G = 11.181, 6.27 mag brighter) lies only 2.46\" away and contaminates B's Gaia BP/RP "
            f"prism window, giving a Gaia DR3 phot_bp_rp_excess_factor = {n22422['dr3_cstar']:.3f} (and a 2-parameter "
            f"DR3 solution, upgraded to a 6-parameter DR4 solution with RUWE = {n22422['dr4_ruwe']:.3f}).",
        ),
        (
            "Hierarchical triple J18569+4926 (Aa,Ab+B): ",
            f"Gaia DR4 resolves the primary into an inner pair Aa (G = {n18569['g_aa']:.3f}) and Ab (G = {n18569['g_ab']:.3f}) "
            f"separated by {n18569['inner_rho']:.4f}\" at PA = {n18569['inner_pa']:.2f}° ({n18569['inner_sep_au']:.1f} AU), "
            f"with RUWE = {n18569['ruwe_aa']:.3f} and {n18569['ruwe_ab']:.3f} and ipd_frac_multi_peak = {n18569['ipd_aa']}% "
            f"and {n18569['ipd_ab']}%. In Gaia DR3, Aa had no separate entry, and Ab (astrometric_params_solved = "
            f"{n18569['dr3_params']}, duplicated_source = {n18569['dr3_dup']}, ipd_frac_multi_peak = {n18569['dr3_ipd']}%, "
            f"astrometric_excess_noise = {n18569['dr3_aen']:.3f} mas) served as a single blended centroid 0.293\" farther "
            f"from B. Splitting Aa and Ab in DR4 accounts for the -292.98 mas separation shift from DR3 (3.740\") to DR4 (3.447\").",
        ),
        (
            "Hierarchical triple J00388+3813 (Aa,Ab+B): ",
            f"Gaia DR4 resolves Aa (G = {n00388['g_aa']:.3f}) and Ab (G = {n00388['g_ab']:.3f}) at {n00388['inner_rho']:.4f}\" "
            f"and PA = {n00388['inner_pa']:.2f}° ({n00388['inner_sep_au']:.1f} AU), with RUWE = {n00388['ruwe_aa']:.3f} "
            f"and {n00388['ruwe_ab']:.3f} and ipd_frac_multi_peak = {n00388['ipd_aa']}% for both components. In Gaia DR3, "
            f"Ab was absent while Aa carried astrometric_params_solved = {n00388['dr3_params']}, duplicated_source = "
            f"{n00388['dr3_dup']}, ipd_frac_multi_peak = {n00388['dr3_ipd']}%, and astrometric_excess_noise = "
            f"{n00388['dr3_aen']:.3f} mas.",
        ),
        (
            "Borderline pairs J18463+4638 and J07406+4217: ",
            f"Both pairs sit slightly above dv_perp / v_esc = 1.0. In J18463+4638, dv_perp = {n18463['dv']:.3f} ± "
            f"{n18463['dv_err']:.3f} km/s versus v_esc = {n18463['vesc']:.3f} km/s (ratio {n18463['ratio']:.3f}); "
            f"because primary BD+46 2548 is an evolved red giant, a primary mass above 1.50 M_sun or an unresolved inner "
            f"companion could raise v_esc above dv_perp. In J07406+4217, dv_perp = {n07406['dv']:.3f} ± "
            f"{n07406['dv_err']:.3f} km/s versus v_esc = {n07406['vesc']:.3f} km/s (ratio {n07406['ratio']:.3f}); "
            f"component B (G = 16.666) had RUWE = 3.043 and ipd_frac_multi_peak = 12% in DR3, so radial-velocity spectra "
            f"are needed to check whether this wide pair is perturbed or unbound.",
        ),
    ]

    sec2_img = (
        "To check every pair visually, I downloaded 30\" × 30\" Pan-STARRS1 r-band stack cutouts and plotted them "
        "with an asinh stretch (North up, East left). Figure 2 shows four representative fields (J07013+3244, "
        "J07406+4217, J18569+4926, and J18406+5534), and the cutouts confirm the fields in Pan-STARRS1 (with the "
        "closest high-contrast companions and the 0.24\"–0.30\" inner triple pairs blended inside the primary's "
        "ground-based seeing halo)."
    )

    fig1_caption = "Figure 1. Gaia DR4 color-magnitude diagram (left) and Harshaw rPM versus projected separation (right) for the 11 systems."
    fig2_caption = (
        "Figure 2. Pan-STARRS1 r-band 30\" × 30\" archival cutouts (North up, East left) for J07013+3244, J07406+4217, "
        "J18569+4926, and J18406+5534. For the triple system J18569+4926, the overlapping blue and green circles mark "
        "the 0.30\" inner pair (Aa, Ab), which is resolved by Gaia DR4 but blended inside the ~1\" ground-based "
        "Pan-STARRS1 seeing."
    )

    data_avail_1 = f"All analysis scripts, catalog tables, and Pan-STARRS1 cutout images are available at {REPO_URL}."
    data_avail_2 = f"Archival data release and machine-readable tables: {ZENODO_CONCEPT} (v1.0.0: {ZENODO_V1}, CC-BY-4.0)."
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

    refs = [
        "El-Badry, K., & Rix, H.-W. 2018, MNRAS, 480, 4884. https://doi.org/10.1093/mnras/sty2186",
        "El-Badry, K., Rix, H.-W., & Heintz, T. M. 2021, MNRAS, 506, 2269. https://doi.org/10.1093/mnras/stab323",
        "Gaia Collaboration. 2026, Gaia Data Release 4. https://www.cosmos.esa.int/web/gaia/dr4",
        "Harshaw, R. 2016, Journal of Double Star Observations, 12, 388.",
        "Hartman, Z. D., & Lepine, S. 2020, ApJS, 247, 66. https://doi.org/10.3847/1538-4365/ab79a6",
        "Jimenez-Esteban, F. M., Solano, E., & Rodrigo, C. 2019, AJ, 157, 78. https://doi.org/10.3847/1538-3881/aafacc",
        "Mason, B. D., Wycoff, G. L., Hartkopf, W. I., Douglass, G. G., & Worley, C. E. 2001, AJ, 122, 3466. https://doi.org/10.1086/323920",
        "Tian, H.-J., El-Badry, K., Rix, H.-W., & Gould, A. 2020, ApJS, 246, 4. https://doi.org/10.3847/1538-4365/ab54c4",
        "Tokovinin, A. 2018, ApJS, 235, 6. https://doi.org/10.3847/1538-4365/aaa1a5",
    ]

    # Build 3 portrait tables (all >= 9 pt TNR)
    t1_docx, t1_md, t1_tex = [], [], []
    t2_docx, t2_md, t2_tex = [], [], []
    t3_docx, t3_md, t3_tex = [], [], []

    inner_au_map = {
        "18569+4926": n18569["inner_sep_au"],
        "00388+3813": n00388["inner_sep_au"],
    }

    for r in df.itertuples(index=False):
        jid = f"J{r.WDS_J2000_id}"
        t1_docx.append([
            jid, r.Config_short, f"{r.ra_J2000:.5f}", f"{r.dec_J2000:+.5f}",
            f"{r.G_A:.2f}", f"{r.G_B:.2f}", f"{r.rho_arcsec:.3f}", f"{r.pa_deg:.1f}",
        ])
        t1_md.append(
            f"| {jid} | {r.Config_short} | {r.ra_J2000:.5f} | {r.dec_J2000:+.5f} | "
            f"{r.G_A:.2f} | {r.G_B:.2f} | {r.rho_arcsec:.3f} | {r.pa_deg:.1f} |"
        )
        t1_tex.append(
            f"{jid} & {r.Config_short} & {r.ra_J2000:.5f} & {r.dec_J2000:+.5f} & "
            f"{r.G_A:.2f} & {r.G_B:.2f} & {r.rho_arcsec:.3f} & {r.pa_deg:.1f} \\\\"
        )

        t2_docx.append([
            jid, f"{r.plx_A:.2f}", f"{r.pm_total:.1f}", f"{r.rPM:.4f}",
            f"{r.sep_AU:.0f}", f"{r.dv_perp_kms:.2f} ± {r.dv_perp_err_kms:.2f}",
            f"{r.v_esc_kms:.2f}", f"{r.bound_ratio:.3f}",
        ])
        t2_md.append(
            f"| {jid} | {r.plx_A:.2f} | {r.pm_total:.1f} | {r.rPM:.4f} | "
            f"{r.sep_AU:.0f} | {r.dv_perp_kms:.2f} ± {r.dv_perp_err_kms:.2f} | "
            f"{r.v_esc_kms:.2f} | {r.bound_ratio:.3f} |"
        )
        t2_tex.append(
            f"{jid} & {r.plx_A:.2f} & {r.pm_total:.1f} & {r.rPM:.4f} & "
            f"{r.sep_AU:.0f} & {r.dv_perp_kms:.2f}$\\pm${r.dv_perp_err_kms:.2f} & "
            f"{r.v_esc_kms:.2f} & {r.bound_ratio:.3f} \\\\"
        )

        if r.is_triple:
            inner_au = inner_au_map[r.WDS_J2000_id]
            inner_txt = f"{r.inner_rho_arcsec:.4f}\" at {r.inner_pa_deg:.1f}° ({inner_au:.1f} AU)"
            inner_tex = f"{r.inner_rho_arcsec:.4f}$''$ at {r.inner_pa_deg:.1f}$^\\circ$ ({inner_au:.1f}\\,AU)"
            comps = [
                ("Aa", int(r.source_id_Aa), inner_txt, inner_tex),
                ("Ab", int(r.source_id_Ab), inner_txt, inner_tex),
                ("B", int(r.source_id_B), "—", "---"),
            ]
        else:
            comps = [
                ("A", int(r.source_id_A), "—", "---"),
                ("B", int(r.source_id_B), "—", "---"),
            ]
        for c_lbl, sid, note_txt, note_tex in comps:
            ru = ruwe_map[sid]
            t3_docx.append([jid, c_lbl, str(sid), f"{ru:.3f}", note_txt])
            t3_md.append(f"| {jid} | {c_lbl} | {sid} | {ru:.3f} | {note_txt} |")
            t3_tex.append(f"{jid} & {c_lbl} & {sid} & {ru:.3f} & {note_tex} \\\\")

    # 1. Markdown
    md_notes = "\n".join(f"- **{h.strip()}** {b}" for h, b in notes_list)
    md_refs = "\n".join(f"{i + 1}. {rf}" for i, rf in enumerate(refs))
    md_out = f"""# {title_str}

**Author:** Jimit Rajeshkumar Pandya  
**ORCID:** 0009-0009-0458-5142  
**Email:** jimitpandya21@gmail.com  
**GitHub:** {REPO_URL}  

## Abstract
{abstract_plain}

## 1. Target Selection and Catalog Checks
{sec1_p1}

{sec1_p2}

{sec1_p3}

### Table 1. Positions, Photometry, and Relative Astrometry (J2017.5; J2000.0 Coordinates)

| J2000 ID | Config | RA (J2000) | Dec (J2000) | G_A | G_B | rho (") | PA (°) |
|---|---|---:|---:|---:|---:|---:|---:|
{chr(10).join(t1_md)}

### Table 2. Parallaxes, Proper Motions, and Projected Binding Kinematics

| J2000 ID | plx_A (mas) | pm (mas/yr) | rPM | s (AU) | dv_perp (km/s) | v_esc (km/s) | dv/v_esc |
|---|---:|---:|---:|---:|---|---:|---:|
{chr(10).join(t2_md)}

### Table 3. Gaia DR4 Component Identifiers, RUWE, and Inner Triple Pairs

| J2000 ID | Comp | Gaia DR4 source_id | DR4 RUWE | Inner Pair (Aa,Ab) |
|---|---|---|---:|---|
{chr(10).join(t3_md)}

## 2. Kinematics, Individual Systems, and Archival Images
{sec2_intro}

![Gaia DR4 CMD and Harshaw rPM](plots/jdso_cmd_rpm.png)  
*{fig1_caption}*

{sec2_notes_intro}
{md_notes}

{sec2_img}

![Pan-STARRS1 Highlight Cutouts](plots/jdso_highlight_plate.png)  
*{fig2_caption}*

## Data Availability
{data_avail_1}  
{data_avail_2}

## Acknowledgements and AI Disclosure
{ack_text}

## References
{md_refs}

## Author Bio
{bio_text}
"""
    (OUT_DIR / "JDSO_MANUSCRIPT_DRAFT.md").write_text(md_out, encoding="utf-8")

    # 2. LaTeX
    tex_out = r"""\documentclass[11pt]{article}
\usepackage[margin=0.75in]{geometry}
\usepackage{mathptmx}
\usepackage{booktabs}
\usepackage{graphicx}
\usepackage{hyperref}

\title{""" + title_str + r"""}
\author{Jimit Rajeshkumar Pandya\\
\small Independent Researcher, ORCID: 0009-0009-0458-5142\\
\small Email: \href{mailto:jimitpandya21@gmail.com}{jimitpandya21@gmail.com} \quad GitHub: \url{""" + REPO_URL + r"""}}
\date{\today}

\begin{document}
\maketitle

\begin{abstract}
This paper reports astrometric and photometric measurements for 11 previously uncatalogued common-proper-motion (CPM) double and triple star systems found in ESA Gaia Data Release 4 (DR4). Starting from 24,318 stars across 14 mid-latitude fields ($10.0 \le G \le 17.5$, parallax $\ge 2.5$\,mas, parallax/error $\ge 15$, total proper motion $\ge 15$\,mas\,yr$^{-1}$, RUWE $\le 1.4$), I paired stars separated by $2.0''$ to $20.0''$ within a projected separation of 4,000\,AU. That search yielded 354 bound CPM pairs. Cross-matching against nine double-star and wide-binary catalogs---the live USNO Washington Double Star (WDS) summary file, VizieR \texttt{B/wds/wds}, El-Badry et al.\ (2021), El-Badry \& Rix (2018), Tian et al.\ (2020), SUPERWIDE, the Tokovinin Multiple Star Catalog, Jim\'enez-Esteban et al.\ (2019), and SIMBAD binary types---removed 341 previously listed pairs, leaving 13 pairs across 11 physical systems. Nine binaries and two resolved hierarchical triples (\texttt{J18569+4926} and \texttt{J00388+3813}) have zero matches in all nine catalogs. All 11 systems show tight proper-motion agreement (Harshaw ratio $r_{\mathrm{PM}} \le 0.0374$) and archival Pan-STARRS1 $r$-band image confirmations. Their J2000.0 coordinates and Gaia DR4 identifiers are provided here for inclusion in the WDS.
\end{abstract}

\section{Target Selection and Catalog Checks}
I queried \texttt{gaiadr4.gaia\_source} across 14 non-overlapping Northern fields of $2.5^{\circ}$ radius ($\delta$ from $+22^{\circ}$ to $+56^{\circ}$, Galactic latitude $|b| = 15.5^{\circ}$ to $29.6^{\circ}$), fetching 24,318 stars with high-precision parallaxes and clean single-star astrometric fits ($\mathrm{RUWE} \le 1.4$). I paired stars with angular separation $2.0'' \le \rho \le 20.0''$, parallax difference $\le 2.5\sigma$, proper-motion agreement ($\le 3.0\sigma$ in both components or $< 5\%$ vector difference), and projected separation $s \le 4{,}000$\,AU, obtaining 354 CPM pairs.

To make sure none of these pairs were already catalogued, I checked every candidate against VizieR \texttt{B/wds/wds} ($25''$ radius, removing 56 pairs), El-Badry et al.\ (2021, $15''$, removing 264 pairs), and El-Badry \& Rix (2018), Tian et al.\ (2020), and SIMBAD binary classifications ($15''$, removing 21 pairs). That left 13 pairs belonging to 11 physical systems (9 binaries and 2 triples). I then checked all 11 systems against the live USNO WDS summary file (\texttt{wdsweb\_summ2.txt}, 157,994 entries, $25''$ radius), Hartman \& L\'epine (2020) SUPERWIDE ($20''$), the Tokovinin Multiple Star Catalog ($20''$), and Jim\'enez-Esteban et al.\ (2019, $20''$). All four extra checks returned zero hits.

Table~\ref{tab:pos} lists the Gaia DR4 astrometry (epoch J2017.5), J2000.0 positions, and $G$-band photometry. Table~\ref{tab:kin} summarizes the parallaxes, proper motions, and binding kinematics. Table~\ref{tab:ids} lists the exact 19-digit Gaia DR4 \texttt{source\_id} and RUWE for all 24 components and the inner sub-arcsecond triple pairs.

\begin{table}[h]
\centering
\caption{Positions, Photometry, and Relative Astrometry (J2017.5; J2000.0 Coordinates).}
\label{tab:pos}
\small
\begin{tabular}{llrrrrrr}
\toprule
J2000 ID & Config & $\alpha_{2000}$ & $\delta_{2000}$ & $G_A$ & $G_B$ & $\rho$ ($''$) & PA ($^\circ$) \\
\midrule
""" + "\n".join(t1_tex) + r"""
\bottomrule
\end{tabular}
\end{table}

\begin{table}[h]
\centering
\caption{Parallaxes, Proper Motions, and Projected Binding Kinematics.}
\label{tab:kin}
\small
\begin{tabular}{lrrrrrrr}
\toprule
J2000 ID & $\varpi_A$ (mas) & $\mu$ (mas/yr) & $r_{\mathrm{PM}}$ & $s$ (AU) & $\Delta v_\perp$ (km/s) & $v_{\mathrm{esc}}$ (km/s) & $\Delta v_\perp/v_{\mathrm{esc}}$ \\
\midrule
""" + "\n".join(t2_tex) + r"""
\bottomrule
\end{tabular}
\end{table}

\begin{table}[h]
\centering
\caption{Gaia DR4 Component Identifiers, RUWE, and Inner Triple Pairs.}
\label{tab:ids}
\small
\begin{tabular}{lllrl}
\toprule
J2000 ID & Comp & Gaia DR4 \texttt{source\_id} & DR4 RUWE & Inner Pair (Aa,Ab) \\
\midrule
""" + "\n".join(t3_tex) + r"""
\bottomrule
\end{tabular}
\end{table}

\section{Kinematics, Individual Systems, and Archival Images}
For each system, I computed Harshaw's (2016) proper-motion ratio $r_{\mathrm{PM}} = |\vec{\mu}_A - \vec{\mu}_B| / \max(\mu_A, \mu_B)$, the plane-of-sky relative velocity $\Delta v_\perp = 4.74047\,\Delta\mu / \varpi_{\mathrm{mean}}$ with propagated Gaia DR4 proper-motion and parallax errors, and the projected escape velocity $v_{\mathrm{esc}} = \sqrt{2 G M_{\mathrm{tot}} / s}$. Component masses were estimated from an empirical main-sequence Gaia $M_G$ relation, except for the red giant BD+46~2548 (\texttt{J18463+4638 A}), where I adopted $M_A \approx 1.50\,M_\odot$. All 11 systems have $r_{\mathrm{PM}}$ between $0.0061$ and $0.0374$ (well inside Harshaw Class A, $r_{\mathrm{PM}} < 0.20$), and 9 of the 11 systems strictly satisfy $\Delta v_\perp / v_{\mathrm{esc}} < 1.0$ ($0.171$ to $0.533$), confirming that they are gravitationally bound (Figure~\ref{fig:cmd}).

\begin{figure}[h]
\centering
\includegraphics[width=0.95\linewidth]{plots/jdso_cmd_rpm.png}
\caption{Gaia DR4 color-magnitude diagram (left) and Harshaw $r_{\mathrm{PM}}$ versus projected separation (right) for the 11 systems.}
\label{fig:cmd}
\end{figure}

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
\includegraphics[width=0.72\linewidth]{plots/jdso_highlight_plate.png}
\caption{Pan-STARRS1 $r$-band $30'' \times 30''$ archival cutouts (North up, East left) for J07013+3244, J07406+4217, J18569+4926, and J18406+5534. For the triple system J18569+4926, the overlapping blue and green circles mark the $0.30''$ inner pair (Aa, Ab), which is resolved by Gaia DR4 but blended inside the $\sim 1''$ ground-based Pan-STARRS1 seeing.}
\label{fig:plate}
\end{figure}

\section*{Data Availability}
All analysis scripts, catalog tables, and Pan-STARRS1 cutout images are available at \url{""" + REPO_URL + r"""}.\\
Archival data release and machine-readable tables: \url{""" + ZENODO_CONCEPT + r"""} (v1.0.0: \url{""" + ZENODO_V1 + r"""}, CC-BY-4.0).

\section*{Acknowledgements and AI Disclosure}
""" + ack_text + r"""

\begin{thebibliography}{9}
\bibitem{elbadry2018} El-Badry, K., \& Rix, H.-W. 2018, MNRAS, 480, 4884
\bibitem{elbadry2021} El-Badry, K., Rix, H.-W., \& Heintz, T. M. 2021, MNRAS, 506, 2269
\bibitem{gaia2026} Gaia Collaboration 2026, Gaia Data Release 4
\bibitem{harshaw2016} Harshaw, R. 2016, JDSO, 12, 388
\bibitem{hartman2020} Hartman, Z. D., \& L\'epine, S. 2020, ApJS, 247, 66
\bibitem{je2019} Jim\'enez-Esteban, F. M., Solano, E., \& Rodrigo, C. 2019, AJ, 157, 78
\bibitem{mason2001} Mason, B. D., et al. 2001, AJ, 122, 3466
\bibitem{tian2020} Tian, H.-J., et al. 2020, ApJS, 246, 4
\bibitem{tokovinin2018} Tokovinin, A. 2018, ApJS, 235, 6
\end{thebibliography}

\section*{Author Bio}
""" + bio_text + r"""

\end{document}
"""
    (OUT_DIR / "JDSO_MANUSCRIPT_DRAFT.tex").write_text(tex_out, encoding="utf-8")

    # 3. DOCX — Strict JDSO Compliance (100% Times New Roman, 11 pt body, >= 9 pt portrait tables)
    doc = Document()
    for sec in doc.sections:
        sec.page_width = Inches(8.5)
        sec.page_height = Inches(11.0)
        sec.top_margin = Inches(0.75)
        sec.bottom_margin = Inches(0.75)
        sec.left_margin = Inches(0.75)
        sec.right_margin = Inches(0.75)

    for sname in ("Normal", "List Bullet"):
        if sname in doc.styles:
            set_style_tnr(doc.styles[sname], size_pt=11, bold=False)

    # Title & Author Block
    add_p(doc, title_str, size_pt=14, bold=True, align=WD_ALIGN_PARAGRAPH.CENTER, space_before=0, space_after=6)
    p_auth = add_p(doc, "", size_pt=11, align=WD_ALIGN_PARAGRAPH.CENTER, space_before=0, space_after=8)
    set_run_tnr(p_auth.add_run("Jimit Rajeshkumar Pandya\n"), size_pt=11, bold=True)
    set_run_tnr(p_auth.add_run("Independent Researcher | ORCID: 0009-0009-0458-5142\n"), size_pt=10)
    set_run_tnr(p_auth.add_run(f"Email: jimitpandya21@gmail.com | GitHub: {REPO_URL}"), size_pt=10)

    # Abstract
    add_p(doc, "Abstract", size_pt=12, bold=True, space_before=4, space_after=3, keep_with_next=True)
    add_p(doc, abstract_plain, size_pt=11, align=WD_ALIGN_PARAGRAPH.JUSTIFY, space_after=6)

    # Section 1
    add_p(doc, "1. Target Selection and Catalog Checks", size_pt=12, bold=True, space_before=6, space_after=3, keep_with_next=True)
    add_p(doc, sec1_p1, size_pt=11, align=WD_ALIGN_PARAGRAPH.JUSTIFY, space_after=5)
    add_p(doc, sec1_p2, size_pt=11, align=WD_ALIGN_PARAGRAPH.JUSTIFY, space_after=5)
    add_p(doc, sec1_p3, size_pt=11, align=WD_ALIGN_PARAGRAPH.JUSTIFY, space_after=5)

    L = WD_ALIGN_PARAGRAPH.LEFT
    C = WD_ALIGN_PARAGRAPH.CENTER
    R = WD_ALIGN_PARAGRAPH.RIGHT

    add_jdso_table(
        doc,
        "Table 1. Positions, Photometry, and Relative Astrometry (J2017.5; J2000.0 Coordinates).",
        ["J2000 ID", "Config", "RA (J2000)", "Dec (J2000)", "G_A", "G_B", "rho (\")", "PA (°)"],
        t1_docx,
        col_widths=[1.05, 0.70, 1.00, 1.05, 0.75, 0.75, 0.85, 0.85],
        alignments=[L, C, R, R, R, R, R, R],
        font_pt=9,
        pad_tb=26,
    )

    add_jdso_table(
        doc,
        "Table 2. Parallaxes, Proper Motions, and Projected Binding Kinematics.",
        ["J2000 ID", "plx_A (mas)", "pm (mas/yr)", "rPM", "s (AU)", "dv_perp (km/s)", "v_esc (km/s)", "dv/v_esc"],
        t2_docx,
        col_widths=[1.00, 0.80, 0.85, 0.65, 0.70, 1.25, 0.90, 0.85],
        alignments=[L, R, R, R, R, C, R, R],
        font_pt=9,
        pad_tb=26,
    )

    add_jdso_table(
        doc,
        "Table 3. Gaia DR4 Component Identifiers, RUWE, and Inner Triple Pairs.",
        ["J2000 ID", "Comp", "Gaia DR4 source_id", "DR4 RUWE", "Inner Pair (Aa,Ab)"],
        t3_docx,
        col_widths=[1.05, 0.55, 1.90, 0.85, 2.65],
        alignments=[L, C, L, R, L],
        font_pt=9,
        pad_tb=18,
    )

    # Section 2 with inline Figure 1 & Figure 2
    add_p(doc, "2. Kinematics, Individual Systems, and Archival Images", size_pt=12, bold=True, space_before=6, space_after=3, keep_with_next=True)
    add_p(doc, sec2_intro, size_pt=11, align=WD_ALIGN_PARAGRAPH.JUSTIFY, space_after=5)

    # Figure 1 right where cited
    p_fig1 = add_p(doc, "", align=WD_ALIGN_PARAGRAPH.CENTER, space_before=4, space_after=2, keep_with_next=True)
    p_fig1.add_run().add_picture(str(PLOTS_DIR / "jdso_cmd_rpm.png"), width=Inches(6.6))
    add_p(doc, fig1_caption, size_pt=10, italic=True, align=WD_ALIGN_PARAGRAPH.CENTER, space_before=0, space_after=8)

    add_p(doc, sec2_notes_intro, size_pt=11, space_after=4, keep_with_next=True)
    for head_txt, body_txt in notes_list:
        p_b = add_p(doc, "", size_pt=11, align=WD_ALIGN_PARAGRAPH.JUSTIFY, space_after=4, left_indent=0.25, first_line_indent=-0.15)
        set_run_tnr(p_b.add_run("• "), size_pt=11, bold=True)
        set_run_tnr(p_b.add_run(head_txt), size_pt=11, bold=True)
        set_run_tnr(p_b.add_run(body_txt), size_pt=11, bold=False)

    add_p(doc, sec2_img, size_pt=11, align=WD_ALIGN_PARAGRAPH.JUSTIFY, space_before=4, space_after=5)

    # Figure 2 sized cleanly so zero half-page gaps occur
    p_fig2 = add_p(doc, "", align=WD_ALIGN_PARAGRAPH.CENTER, space_before=3, space_after=2, keep_with_next=True)
    p_fig2.add_run().add_picture(str(PLOTS_DIR / "jdso_highlight_plate.png"), width=Inches(4.6))
    add_p(doc, fig2_caption, size_pt=10, italic=True, align=WD_ALIGN_PARAGRAPH.CENTER, space_before=0, space_after=8)

    # Data Availability
    add_p(doc, "Data Availability", size_pt=12, bold=True, space_before=4, space_after=3, keep_with_next=True)
    add_p(doc, data_avail_1 + "\n" + data_avail_2, size_pt=11, space_after=6)

    # Acknowledgements
    add_p(doc, "Acknowledgements and AI Disclosure", size_pt=12, bold=True, space_before=4, space_after=3, keep_with_next=True)
    add_p(doc, ack_text, size_pt=11, align=WD_ALIGN_PARAGRAPH.JUSTIFY, space_after=6)

    # References (hanging indent, JDSO style)
    add_p(doc, "References", size_pt=12, bold=True, space_before=4, space_after=3, keep_with_next=True)
    for rf in refs:
        add_p(doc, rf, size_pt=10, space_after=3, left_indent=0.30, first_line_indent=-0.30)

    # Author Bio (third person — standard JDSO format)
    add_p(doc, "Author Bio", size_pt=12, bold=True, space_before=6, space_after=3, keep_with_next=True)
    add_p(doc, bio_text, size_pt=11, align=WD_ALIGN_PARAGRAPH.JUSTIFY, space_after=0)

    out_docx = OUT_DIR / "JDSO_MANUSCRIPT_DRAFT.docx"
    doc.save(out_docx)
    print(f"[OK] Wrote strict JDSO .docx, .tex, and .md -> {out_docx}")


if __name__ == "__main__":
    main()
