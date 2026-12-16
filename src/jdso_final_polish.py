"""
Final Polish for the JDSO Discovery Paper, Figures, Cutouts, and Submission Package.
Works strictly on the 11 verified systems in `outputs/jdso_novel_catalog.csv` (no cone re-scans).

1. Queries Gaia DR4 and DR3 TAP strictly for the 24 component IDs to extract:
   - Error propagation for `dv_perp_err_kms` across all 11 systems
   - DR3 `source_id`, `astrometric_params_solved`, `duplicated_source`, `ruwe`,
     `ipd_frac_multi_peak`, `astrometric_excess_noise`, and `phot_bp_rp_excess_factor`
     (explaining `22434+2751` -179 mas jump, `18569+4926` -293 mas centroid split,
     `00388+3813` inner pair, and `22422+2603 B` BP/RP contamination).
2. Re-renders 11 clean `30" x 30"` Pan-STARRS1 r-band PNGs (`outputs/jdso_cutouts/J*.png`
   without `WDS J` prefix) using `AsinhStretch` + `PercentileInterval(99.95)`, smart
   empty-corner `5"` scale bars, and `Aa`/`Ab`/`B` markers on triples.
3. Re-renders `outputs/plots/jdso_cmd_rpm.png` (formal title, zoomed `rPM` 0.000-0.055,
   non-overlapping labels, open marker for `22422+2603 B`) and creates 2x2 highlight
   plate `outputs/plots/jdso_highlight_plate.png`.
4. Updates `outputs/jdso_novel_catalog.csv`, `outputs/jdso_novel_table.txt`,
   `outputs/jdso_inspector.html`, `outputs/JDSO_MANUSCRIPT_DRAFT.md`,
   `outputs/JDSO_MANUSCRIPT_DRAFT.tex`, `outputs/JDSO_MANUSCRIPT_DRAFT.docx`,
   and `outputs/final_jdso_audit.json`.
"""

import io
import json
import os
import re
import sys
import time
import warnings
from datetime import datetime, timezone
from pathlib import Path

from astropy.wcs import FITSFixedWarning
warnings.filterwarnings("ignore", category=FITSFixedWarning)

import astropy.units as u
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
plt.rcParams["font.family"] = "serif"
plt.rcParams["font.serif"] = ["Times New Roman", "DejaVu Serif"]
import numpy as np
import pandas as pd
import requests
from astropy.coordinates import SkyCoord
from astropy.io import fits
from astropy.visualization import AsinhStretch, ImageNormalize, PercentileInterval
from astropy.wcs import WCS
from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.shared import Inches, Pt

ROOT_DIR = Path(__file__).resolve().parent.parent
SRC_DIR = Path(__file__).resolve().parent
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from tap_utils import DEFAULT_HEADERS, GAIA_TAP_ENDPOINTS, run_tap_csv

DATA_CACHE = ROOT_DIR / "data_cache"
PS1_FITS_CACHE = DATA_CACHE / "ps1_fits"
PS1_FITS_CACHE.mkdir(parents=True, exist_ok=True)

OUT_DIR = ROOT_DIR / "outputs"
CUTOUTS_DIR = OUT_DIR / "jdso_cutouts"
PLOTS_DIR = OUT_DIR / "plots"
CAT_CSV = OUT_DIR / "jdso_novel_catalog.csv"


def fetch_dr4_and_dr3_diagnostics(cat_df: pd.DataFrame) -> tuple[dict[int, dict], dict[int, dict]]:
    sids = sorted({
        int(x)
        for col in ("source_id_A", "source_id_B", "source_id_Aa", "source_id_Ab")
        for x in cat_df[col].dropna().tolist()
    })

    q4 = f"""
    SELECT source_id, ra, dec, ref_epoch, parallax, parallax_error,
           pm, pmra, pmra_error, pmdec, pmdec_error,
           phot_g_mean_mag, bp_rp, astrometric_params,
           ruwe, ipd_frac_multi_peak, astrometric_excess_noise,
           radial_velocity, radial_velocity_error
    FROM gaiadr4.gaia_source
    WHERE source_id IN ({','.join(str(s) for s in sids)})
    """
    dr4_df, ep4 = run_tap_csv(q4, GAIA_TAP_ENDPOINTS, timeout=60, maxrec=100)
    dr4_map = {int(r["source_id"]): r for r in dr4_df.to_dict(orient="records")}
    print(f"[DR4] Retrieved {len(dr4_map)}/{len(sids)} stars via {ep4}")

    q3 = f"""
    SELECT source_id, ra, dec, ref_epoch, phot_g_mean_mag, bp_rp,
           astrometric_params_solved, duplicated_source,
           ruwe, ipd_frac_multi_peak, astrometric_excess_noise,
           phot_bp_rp_excess_factor
    FROM gaiadr3.gaia_source
    WHERE source_id IN ({','.join(str(s) for s in sids)})
    """
    dr3_df, ep3 = run_tap_csv(q3, GAIA_TAP_ENDPOINTS, timeout=60, maxrec=100)
    dr3_by_dr4: dict[int, dict] = {}
    raw_dr3 = {int(r["source_id"]): r for r in dr3_df.to_dict(orient="records")}
    for sid in sids:
        if sid in raw_dr3:
            rec = dict(raw_dr3[sid])
            rec["dr3_match_mode"] = "exact_source_id"
            dr3_by_dr4[sid] = rec
        else:
            d4 = dr4_map[sid]
            dt = 2016.0 - float(d4["ref_epoch"])
            dec16 = float(d4["dec"]) + (float(d4["pmdec"]) * dt) / 3_600_000.0
            ra16 = (float(d4["ra"]) + (float(d4["pmra"]) * dt) / (3_600_000.0 * max(0.05, np.cos(np.deg2rad(float(d4["dec"])))))) % 360.0
            qc = f"""
            SELECT TOP 1 source_id, ra, dec, ref_epoch, phot_g_mean_mag, bp_rp,
                   astrometric_params_solved, duplicated_source,
                   ruwe, ipd_frac_multi_peak, astrometric_excess_noise,
                   phot_bp_rp_excess_factor
            FROM gaiadr3.gaia_source
            WHERE 1=CONTAINS(POINT('ICRS', ra, dec), CIRCLE('ICRS', {ra16:.6f}, {dec16:.6f}, 0.00055))
            """
            dc, _ = run_tap_csv(qc, GAIA_TAP_ENDPOINTS, timeout=30, maxrec=5)
            if not dc.empty:
                rec = dict(dc.to_dict(orient="records")[0])
                rec["dr3_match_mode"] = "cone_2arcsec"
                dr3_by_dr4[sid] = rec
    print(f"[DR3] Matched {len(dr3_by_dr4)}/{len(sids)} stars via {ep3}")
    return dr4_map, dr3_by_dr4


def compute_dv_perp_with_err(da: dict, db: dict) -> tuple[float, float]:
    d_pmra = float(da["pmra"]) - float(db["pmra"])
    d_pmdec = float(da["pmdec"]) - float(db["pmdec"])
    d_pm = float(np.hypot(d_pmra, d_pmdec))
    sig_dpmra = float(np.hypot(da["pmra_error"], db["pmra_error"]))
    sig_dpmdec = float(np.hypot(da["pmdec_error"], db["pmdec_error"]))
    sig_dpm = float(np.hypot(d_pmra * sig_dpmra, d_pmdec * sig_dpmdec) / max(d_pm, 1e-9))

    plx_mean = 0.5 * (float(da["parallax"]) + float(db["parallax"]))
    sig_plx_mean = 0.5 * float(np.hypot(da["parallax_error"], db["parallax_error"]))

    dv = 4.74047 * d_pm / plx_mean
    dv_err = dv * float(np.hypot(sig_dpm / max(d_pm, 1e-9), sig_plx_mean / plx_mean))
    return round(dv, 3), round(dv_err, 3)


def get_ps1_fits_path(wid: str, ra_mid: float, dec_mid: float) -> Path | None:
    cache_path = PS1_FITS_CACHE / f"{wid}.fits"
    if cache_path.exists() and cache_path.stat().st_size > 2880:
        return cache_path
    try:
        r = requests.get(
            "https://ps1images.stsci.edu/cgi-bin/ps1filenames.py",
            params={"ra": f"{ra_mid:.6f}", "dec": f"{dec_mid:.6f}", "filters": "r", "type": "stack"},
            headers=DEFAULT_HEADERS,
            timeout=25,
        )
        lines = [ln.strip() for ln in r.text.splitlines() if ln.strip() and not ln.startswith("projcell")]
        if r.status_code == 200 and lines:
            fits_rel = lines[0].split()[7]
            fc = requests.get(
                "https://ps1images.stsci.edu/cgi-bin/fitscut.cgi",
                params={"ra": f"{ra_mid:.6f}", "dec": f"{dec_mid:.6f}", "size": "120", "format": "fits", "red": fits_rel},
                headers=DEFAULT_HEADERS,
                timeout=35,
            )
            if fc.status_code == 200 and len(fc.content) > 2880:
                cache_path.write_bytes(fc.content)
                return cache_path
    except Exception as exc:
        print(f"[PS1-WARN] {wid}: {exc}")
    return None


def pick_empty_corner(data: np.ndarray, ax) -> tuple[float, float, float, float]:
    """Choose the quietest corner of the 120x120 image for the 5\" scale bar."""
    ny, nx = data.shape
    pad_x, pad_y = int(nx * 0.25), int(ny * 0.22)
    # Corners in array index coordinates (row y, col x)
    corners = [
        ("BL", slice(2, pad_y), slice(2, pad_x), nx * 0.08, ny * 0.09, +1),
        ("BR", slice(2, pad_y), slice(nx - pad_x, nx - 2), nx * 0.92, ny * 0.09, -1),
        ("TL", slice(ny - pad_y, ny - 2), slice(2, pad_x), nx * 0.08, ny * 0.91, +1),
        ("TR", slice(ny - pad_y, ny - 2), slice(nx - pad_x, nx - 2), nx * 0.92, ny * 0.91, -1),
    ]
    best = None
    best_score = 1e18
    for name, ys, xs, x_anchor, y_anchor, x_dir in corners:
        patch = data[ys, xs]
        score = float(np.percentile(patch, 98))
        if score < best_score:
            best_score = score
            best = (name, x_anchor, y_anchor, x_dir)
    _, x_anchor, y_anchor, x_dir = best
    return x_anchor, y_anchor, x_dir


def plot_single_cutout(ax, row: pd.Series, dr4_map: dict[int, dict], fits_path: Path, show_axes_labels: bool = True, compact: bool = False):
    with fits.open(fits_path) as hdul:
        hdu = hdul[0]
        data = np.nan_to_num(hdu.data.astype(float), nan=0.0)
        wcs = WCS(hdu.header, naxis=2)

    norm = ImageNormalize(data, interval=PercentileInterval(99.95), stretch=AsinhStretch(a=0.06))
    ax.imshow(data, origin="lower", cmap="gray_r", norm=norm)

    ra_mid = float(dr4_map[int(row["source_id_A"])]["ra"]) * 0.5 + float(dr4_map[int(row["source_id_B"])]["ra"]) * 0.5
    dec_mid = float(dr4_map[int(row["source_id_A"])]["dec"]) * 0.5 + float(dr4_map[int(row["source_id_B"])]["dec"]) * 0.5
    pix_c = wcs.world_to_pixel(SkyCoord(ra=ra_mid * u.deg, dec=dec_mid * u.deg))
    pix_n = wcs.world_to_pixel(SkyCoord(ra=ra_mid * u.deg, dec=(dec_mid + 5.0 / 3600.0) * u.deg))
    pix_e = wcs.world_to_pixel(SkyCoord(ra=(ra_mid + (5.0 / 3600.0) / max(0.1, np.cos(np.deg2rad(dec_mid)))) * u.deg, dec=dec_mid * u.deg))
    if pix_n[1] < pix_c[1]:
        ax.invert_yaxis()
    if pix_e[0] > pix_c[0]:
        ax.invert_xaxis()

    def pix_of(sid: int):
        d = dr4_map[sid]
        p = wcs.world_to_pixel(SkyCoord(ra=float(d["ra"]) * u.deg, dec=float(d["dec"]) * u.deg))
        return float(p[0]), float(p[1]), float(d["phot_g_mean_mag"])

    if bool(row["is_triple"]):
        x_aa, y_aa, g_aa = pix_of(int(row["source_id_Aa"]))
        x_ab, y_ab, g_ab = pix_of(int(row["source_id_Ab"]))
        x_b, y_b, g_b = pix_of(int(row["source_id_B"]))
        ax.scatter([x_aa], [y_aa], s=140, facecolors="none", edgecolors="#0066CC", linewidths=1.6)
        ax.scatter([x_ab], [y_ab], s=110, facecolors="none", edgecolors="#059669", linewidths=1.5)
        ax.scatter([x_b], [y_b], s=140, facecolors="none", edgecolors="#D62728", linewidths=1.6)
        # Geometrically push B label away from Aa, and Aa/Ab labels away from B (accounting for E-left inverted x-axis)
        ux = (x_b - x_aa) / max(1e-3, np.hypot(x_b - x_aa, y_b - y_aa))
        uy = (y_b - y_aa) / max(1e-3, np.hypot(x_b - x_aa, y_b - y_aa))
        fs_t = 7.4 if compact else 8.1
        b_ha = "right" if (ux < 0 if not ax.xaxis_inverted() else ux > 0) else "left"
        aa_ha = "left" if b_ha == "right" else "right"
        ax.text(x_b + 5 * ux, y_b + 6 * uy, f"B ({g_b:.2f})", color="#D62728", fontsize=fs_t, fontweight="bold", ha=b_ha, va="center", bbox=dict(boxstyle="round,pad=0.12", fc="white", alpha=0.82, ec="none"))
        ax.text(x_aa - 6 * ux, y_aa - 4 * uy + 5, f"Aa ({g_aa:.2f})", color="#0066CC", fontsize=fs_t, fontweight="bold", ha=aa_ha, va="bottom", bbox=dict(boxstyle="round,pad=0.12", fc="white", alpha=0.82, ec="none"))
        ax.text(x_ab - 6 * ux, y_ab - 4 * uy - 6, f"Ab ({g_ab:.2f})", color="#059669", fontsize=fs_t, fontweight="bold", ha=aa_ha, va="top", bbox=dict(boxstyle="round,pad=0.12", fc="white", alpha=0.82, ec="none"))
    else:
        x_a, y_a, g_a = pix_of(int(row["source_id_A"]))
        x_b, y_b, g_b = pix_of(int(row["source_id_B"]))
        ax.scatter([x_a], [y_a], s=150, facecolors="none", edgecolors="#0066CC", linewidths=1.7)
        ax.scatter([x_b], [y_b], s=130, facecolors="none", edgecolors="#D62728", linewidths=1.7)
        ax.text(x_a + 4, y_a + 4, f"A ({g_a:.2f})", color="#0066CC", fontsize=7.8 if compact else 8.5, fontweight="bold", bbox=dict(boxstyle="round,pad=0.12", fc="white", alpha=0.8, ec="none"))
        ax.text(x_b + 4, y_b - 8, f"B ({g_b:.2f})", color="#D62728", fontsize=7.8 if compact else 8.5, fontweight="bold", bbox=dict(boxstyle="round,pad=0.12", fc="white", alpha=0.8, ec="none"))

    # Empty-corner 5" scale bar
    px_scale_deg = abs(float(wcs.proj_plane_pixel_scales()[0].to(u.deg).value))
    bar_px = (5.0 / 3600.0) / max(1e-7, px_scale_deg)
    x_anchor, y_anchor, x_dir = pick_empty_corner(data, ax)
    # Adjust x_dir visually if xaxis inverted
    step = -bar_px if ((x_dir > 0 and ax.xaxis_inverted()) or (x_dir < 0 and not ax.xaxis_inverted())) else bar_px
    x0, x1 = x_anchor, x_anchor + step
    ax.plot([x0, x1], [y_anchor, y_anchor], color="black", lw=2.4)
    va_dir = "top" if y_anchor > data.shape[0] * 0.5 else "bottom"
    y_txt = y_anchor + (-4 if va_dir == "top" else 4)
    ax.text(0.5 * (x0 + x1), y_txt, '5"', color="black", fontsize=8.5, fontweight="bold", ha="center", va=va_dir, bbox=dict(boxstyle="round,pad=0.12", fc="white", alpha=0.8, ec="none"))

    if show_axes_labels:
        ax.set_xlabel("RA (J2000)")
        ax.set_ylabel("Dec (J2000)")
    else:
        ax.tick_params(labelbottom=False, labelleft=False)

    tag = "Triple" if bool(row["is_triple"]) else "Binary"
    ax.set_title(
        f"J{row['WDS_J2000_id']} ({tag}, PS1-r) | N UP, E LEFT\n"
        f"rho={row['rho_arcsec']:.3f}\" PA={row['pa_deg']:.1f}deg | s={row['sep_AU']:.0f} AU | rPM={row['rPM']:.4f}",
        fontsize=8.5 if compact else 9.2,
    )
    return wcs


def render_all_cutouts_and_plate(df: pd.DataFrame, dr4_map: dict[int, dict]) -> None:
    # Remove any old _p1 / _p2 cutout PNGs so exactly 11 files remain
    for old_png in CUTOUTS_DIR.glob("*_p*.png"):
        old_png.unlink()

    fits_map: dict[str, Path] = {}
    for _, row in df.iterrows():
        wid = str(row["WDS_J2000_id"])
        da = dr4_map[int(row["source_id_A"])]
        db = dr4_map[int(row["source_id_B"])]
        ra_mid = 0.5 * (float(da["ra"]) + float(db["ra"]))
        dec_mid = 0.5 * (float(da["dec"]) + float(db["dec"]))
        fp = get_ps1_fits_path(wid, ra_mid, dec_mid)
        if fp is None:
            raise RuntimeError(f"Could not fetch PS1 FITS for {wid}")
        fits_map[wid] = fp

        with fits.open(fp) as hdul:
            wcs = WCS(hdul[0].header, naxis=2)
        fig = plt.figure(figsize=(5.3, 5.3), dpi=155)
        ax = fig.add_subplot(111, projection=wcs)
        plot_single_cutout(ax, row, dr4_map, fp, show_axes_labels=True, compact=False)
        fig.tight_layout()
        fig.savefig(CUTOUTS_DIR / f"{wid}.png", dpi=155)
        plt.close(fig)
        print(f"[CUTOUT] Rendered {wid}.png (AsinhStretch, no WDS prefix)")

    # Build 2x2 highlight plate: J07013+3244, J07406+4217, J18569+4926, J18406+5534
    highlight_ids = ["07013+3244", "07406+4217", "18569+4926", "18406+5534"]
    fig = plt.figure(figsize=(10.2, 9.8), dpi=160)
    for idx, wid in enumerate(highlight_ids, start=1):
        row = df[df["WDS_J2000_id"] == wid].iloc[0]
        fp = fits_map[wid]
        with fits.open(fp) as hdul:
            wcs = WCS(hdul[0].header, naxis=2)
        ax = fig.add_subplot(2, 2, idx, projection=wcs)
        plot_single_cutout(ax, row, dr4_map, fp, show_axes_labels=True, compact=True)
        ax.coords[0].set_ticks(number=4)
    fig.suptitle("Selected Gaia DR4 Common-Proper-Motion Discoveries (Pan-STARRS1 r-band, 30\" x 30\")", fontsize=12.5, fontweight="bold", y=0.985)
    fig.tight_layout(rect=[0, 0, 1, 0.965])
    fig.subplots_adjust(hspace=0.22, wspace=0.18)
    fig.savefig(PLOTS_DIR / "jdso_highlight_plate.png", dpi=300, bbox_inches="tight", pad_inches=0.06)
    plt.close(fig)
    print("[PLATE] Saved outputs/plots/jdso_highlight_plate.png")


def render_polished_cmd_rpm(df: pd.DataFrame, dr4_map: dict[int, dict]) -> None:
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12.2, 5.2), dpi=300)

    # Left: Gaia DR4 CMD (M_G vs BP-RP) with no duplicate labels
    cmd_offsets = {
        "22434+2751": (5, -8),
        "18569+4926": (5, 4),
        "00388+3813": (5, 4),
        "18463+4638": (6, -3),
        "22422+2603": (5, -2),
        "07013+3244": (5, 3),
        "07406+4217": (5, 3),
        "07211+2233": (-48, -10),
        "18406+5534": (-46, -12),
        "07231+2350": (-24, -14),
        "04069+2613": (5, 4),
    }

    labeled_a = False
    labeled_b = False
    labeled_ab = False
    labeled_blend = False
    for r in df.itertuples(index=False):
        wid = r.WDS_J2000_id
        da = dr4_map[int(r.source_id_A)]
        db = dr4_map[int(r.source_id_B)]
        bprp_a, bprp_b = da["bp_rp"], db["bp_rp"]
        mg_a = float(da["phot_g_mean_mag"]) + 5.0 * np.log10(float(da["parallax"]) / 100.0)
        mg_b = float(db["phot_g_mean_mag"]) + 5.0 * np.log10(float(db["parallax"]) / 100.0)

        if np.isfinite(bprp_a) and np.isfinite(bprp_b):
            ax1.plot([bprp_a, bprp_b], [mg_a, mg_b], color="#94a3b8", lw=1.0, alpha=0.65, zorder=1)
        if np.isfinite(bprp_a):
            ax1.scatter([bprp_a], [mg_a], c="#0066CC", s=58, zorder=3, label=None if labeled_a else "Primary A (or Aa)")
            labeled_a = True
            dx, dy = cmd_offsets.get(wid, (4, 3))
            ax1.annotate(f"J{wid}", (bprp_a, mg_a), xytext=(dx, dy), textcoords="offset points", fontsize=7.5)

        if np.isfinite(bprp_b):
            if wid == "22422+2603":
                ax1.scatter([bprp_b], [mg_b], facecolors="none", edgecolors="#D62728", linewidths=1.8, marker="^", s=68, zorder=4, label=None if labeled_blend else "B (BP/RP blended)")
                labeled_blend = True
                ax1.annotate("J22422+2603 B\n(BP/RP blend, E(BP/RP)=7.35)", (bprp_b, mg_b), xytext=(6, -6), textcoords="offset points", fontsize=7.2, color="#b91c1c")
            else:
                ax1.scatter([bprp_b], [mg_b], c="#D62728", marker="^", s=58, zorder=3, label=None if labeled_b else "Secondary B")
                labeled_b = True

        if bool(r.is_triple) and pd.notna(r.source_id_Ab):
            dab = dr4_map[int(r.source_id_Ab)]
            bprp_ab = dab["bp_rp"]
            mg_ab = float(dab["phot_g_mean_mag"]) + 5.0 * np.log10(float(dab["parallax"]) / 100.0)
            if np.isfinite(bprp_ab):
                ax1.plot([bprp_a, bprp_ab], [mg_a, mg_ab], color="#059669", lw=1.1, ls=":", zorder=2)
                ax1.scatter([bprp_ab], [mg_ab], c="#059669", marker="s", s=42, zorder=4, label=None if labeled_ab else "Triple Ab")
                labeled_ab = True

    ax1.invert_yaxis()
    ax1.set_xlim(0.55, 3.05)
    ax1.set_xlabel(r"Gaia DR4 $G_{\rm BP} - G_{\rm RP}$ (mag)")
    ax1.set_ylabel(r"Absolute Magnitude $M_G$ (mag)")
    ax1.set_title("Gaia DR4 Color-Magnitude Diagram")
    ax1.grid(alpha=0.25)
    ax1.legend(loc="upper right", fontsize=8.0)

    # Right: Zoomed Harshaw rPM (0.000 - 0.055) vs. Projected Separation
    sc = ax2.scatter(df["sep_AU"], df["rPM"], c=df["pm_total"], cmap="viridis", s=76, edgecolors="k", linewidths=0.7, zorder=3)
    rpm_offsets = {
        "22434+2751": (6, 4),
        "18569+4926": (6, -9),
        "00388+3813": (-58, 7),
        "18463+4638": (6, 4),
        "22422+2603": (6, -10),
        "07013+3244": (-58, -11),
        "07406+4217": (-58, 6),
        "07211+2233": (6, 4),
        "18406+5534": (-45, 7),
        "07231+2350": (6, 4),
        "04069+2613": (6, 4),
    }
    for r in df.itertuples(index=False):
        dx, dy = rpm_offsets.get(r.WDS_J2000_id, (5, 4))
        ax2.annotate(f"J{r.WDS_J2000_id}", (r.sep_AU, r.rPM), xytext=(dx, dy), textcoords="offset points", fontsize=7.6)

    ax2.set_xlim(250, 2220)
    ax2.set_ylim(0.000, 0.055)
    ax2.text(
        0.97, 0.94,
        "All 11 systems << 0.20\n(Harshaw Class A strong CPM)",
        transform=ax2.transAxes, ha="right", va="top", fontsize=8.2,
        bbox=dict(boxstyle="round,pad=0.3", fc="#f8fafc", ec="#94a3b8"),
    )
    ax2.set_xlabel("Projected Physical Separation (AU)")
    ax2.set_ylabel("Harshaw Proper Motion Ratio (rPM)")
    ax2.set_title("Common Proper Motion Quality (Zoomed 0.000–0.055)")
    ax2.grid(alpha=0.25)
    cbar = fig.colorbar(sc, ax=ax2, pad=0.02)
    cbar.set_label(r"Total Proper Motion (mas yr$^{-1}$)")

    fig.suptitle("Uncatalogued Gaia DR4 Common-Proper-Motion Systems (N = 11)", fontsize=12.5, fontweight="bold")
    fig.tight_layout()
    fig.savefig(PLOTS_DIR / "jdso_cmd_rpm.png", dpi=300, bbox_inches="tight", pad_inches=0.06)
    plt.close(fig)
    print("[PLOT] Saved polished outputs/plots/jdso_cmd_rpm.png")


def write_inspector_html(df: pd.DataFrame) -> None:
    cards = []
    for r in df.itertuples(index=False):
        img_rel = f"jdso_cutouts/{r.WDS_J2000_id}.png"
        triple_line = ""
        if bool(r.is_triple):
            triple_line = f"<tr><td><b>Inner Aa,Ab</b></td><td>{r.source_id_Aa} / {r.source_id_Ab} ({r.inner_rho_arcsec:.4f}\" @ {r.inner_pa_deg:.2f} deg, {r.inner_sep_AU:.1f} AU)</td></tr>"
        cards.append(f"""
        <div class="card">
          <h3>J{r.WDS_J2000_id} <span class="badge">{r.Config}</span></h3>
          <a href="{img_rel}" target="_blank"><img src="{img_rel}" alt="J{r.WDS_J2000_id}"></a>
          <table>
            <tr><td><b>Gaia DR4 A / B</b></td><td>{r.source_id_A} (G={r.G_A:.3f}) / {r.source_id_B} (G={r.G_B:.3f})</td></tr>
            {triple_line}
            <tr><td><b>J2000 (A)</b></td><td>{r.ra_J2000:.6f}, {r.dec_J2000:+.6f}</td></tr>
            <tr><td><b>DR4 rho / PA</b></td><td>{r.rho_arcsec:.4f}" / {r.pa_deg:.2f} deg ({r.sep_AU:.1f} AU)</td></tr>
            <tr><td><b>DR3-DR4 dRho</b></td><td>{r.DR3_vs_DR4_dRho_mas:.2f} mas | rPM={r.rPM:.4f}</td></tr>
            <tr><td><b>Keplerian Bind</b></td><td>dv_perp={r.dv_perp_kms:.3f} +/- {r.dv_perp_err_kms:.3f} km/s | v_esc={r.v_esc_kms:.3f} km/s (ratio={r.bound_ratio:.3f})</td></tr>
            <tr><td><b>SIMBAD</b></td><td>{r.simbad_notes}</td></tr>
          </table>
        </div>""")

    html = f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>Gaia DR4 Common-Proper-Motion Systems — JDSO Visual Inspector</title>
<style>
  body {{ font-family: system-ui, -apple-system, sans-serif; margin: 24px; background: #f8fafc; color: #0f172a; }}
  .summary {{ background: #fff; border: 1px solid #cbd5e1; border-radius: 8px; padding: 14px 18px; margin-bottom: 20px; }}
  .grid {{ display: grid; grid-template-columns: repeat(auto-fill, minmax(365px, 1fr)); gap: 18px; }}
  .card {{ background: #fff; border: 1px solid #cbd5e1; border-radius: 8px; padding: 14px; }}
  .card img {{ width: 100%; border-radius: 4px; border: 1px solid #e2e8f0; }}
  .badge {{ font-size: 12px; background: #dbeafe; color: #1e40af; padding: 2px 7px; border-radius: 10px; }}
  table {{ width: 100%; border-collapse: collapse; font-size: 12.2px; margin-top: 8px; }}
  td {{ padding: 3px 4px; border-bottom: 1px solid #f1f5f9; word-break: break-word; }}
</style>
</head>
<body>
  <h1>Uncatalogued Gaia DR4 Common-Proper-Motion Systems (N = {len(df)})</h1>
  <div class="summary">
    9-catalog vetted sample (absent from live USNO WDS, VizieR B/wds/wds, El-Badry+2021, El-Badry+2018, Tian+2020, SUPERWIDE, Tokovinin MSC, Jimenez-Esteban+2019, and SIMBAD binaries).
    All cutouts show 30" x 30" Pan-STARRS1 r-band images stretched with AsinhStretch (North UP, East LEFT).
  </div>
  <div style="margin-bottom:20px; display:grid; grid-template-columns: 1fr 1fr; gap: 14px;">
    <img src="plots/jdso_cmd_rpm.png" style="width:100%;border:1px solid #cbd5e1;border-radius:8px;">
    <img src="plots/jdso_highlight_plate.png" style="width:100%;border:1px solid #cbd5e1;border-radius:8px;">
  </div>
  <div class="grid">{''.join(cards)}</div>
</body>
</html>
"""
    (OUT_DIR / "jdso_inspector.html").write_text(html, encoding="utf-8")


def write_polished_manuscripts(df: pd.DataFrame, physics_notes: dict) -> None:
    n_sys = len(df)
    n_bin = int((~df["is_triple"]).sum())
    n_trip = int(df["is_triple"].sum())

    # 1. Markdown
    md_rows = []
    tex_rows = []
    for r in df.itertuples(index=False):
        md_rows.append(
            f"| {r.WDS_J2000_id} | {r.Config} | {r.ra_J2000:.6f} | {r.dec_J2000:+.6f} | "
            f"{r.source_id_A} | {r.source_id_B} | {r.G_A:.3f} | {r.G_B:.3f} | "
            f"{r.rho_arcsec:.4f} | {r.pa_deg:.2f} | {r.plx_A:.3f} | {r.plx_B:.3f} | {r.pm_total:.2f} | "
            f"{r.rPM:.4f} | {r.sep_AU:.1f} | {r.dv_perp_kms:.3f} ± {r.dv_perp_err_kms:.3f} | {r.v_esc_kms:.3f} | {r.bound_ratio:.3f} |"
        )
        tex_rows.append(
            f"{r.WDS_J2000_id} & {r.Config_short} & {r.ra_J2000:.5f} & {r.dec_J2000:+.5f} & "
            f"{r.G_A:.2f} & {r.G_B:.2f} & {r.rho_arcsec:.3f} & {r.pa_deg:.1f} & "
            f"{r.plx_A:.2f} & {r.pm_total:.1f} & {r.rPM:.3f} & {r.sep_AU:.0f} & "
            f"{r.dv_perp_kms:.2f}$\\pm${r.dv_perp_err_kms:.2f} & {r.v_esc_kms:.2f} \\\\"
        )

    n22434 = physics_notes["22434+2751"]
    n22422 = physics_notes["22422+2603"]
    n18569 = physics_notes["18569+4926"]
    n00388 = physics_notes["00388+3813"]
    n18463 = physics_notes["18463+4638"]
    n07406 = physics_notes["07406+4217"]

    md_text = f"""# Discovery of Eleven Uncatalogued Common-Proper-Motion Binary and Triple Star Systems in Gaia DR4

**Author:** Jimit Rajeshkumar Pandya  
**ORCID:** 0009-0009-0458-5142  
**Email:** jimitpandya21@gmail.com  
**GitHub:** https://github.com/Jimit21  

## Abstract
We present astrometric and photometric measurements for {n_sys} previously uncatalogued common-proper-motion (CPM) stellar systems ({n_bin} binaries and {n_trip} hierarchical triples) discovered across 14 mid-latitude fields in ESA Gaia Data Release 4 (DR4). Starting from 24,318 high-precision stars, we identified 354 bound CPM pairs (`2.0"` to `20.0"` separation, projected separation `<= 4,000 AU`) and vetted them against nine major double-star and wide-binary catalogs, including the live USNO Washington Double Star (WDS) summary catalog, VizieR `B/wds/wds`, El-Badry et al. (2021), El-Badry & Rix (2018), Tian et al. (2020), SUPERWIDE, the Tokovinin Multiple Star Catalog, Jimenez-Esteban et al. (2019), and SIMBAD binary classifications. All {n_sys} surviving systems have Harshaw proper-motion ratios `rPM <= 0.0374` (Harshaw Class A) and are visually verified in archival Pan-STARRS1 `r`-band images. These systems are reported with J2000.0 coordinates and Gaia DR4 identifiers for WDS inclusion.

## 1. Survey and Catalog Vetting
Fourteen non-overlapping Northern cones of radius `2.5 deg` (`Dec +22 deg` to `+56 deg`, `|b| = 15.5–29.6 deg`) were queried in `gaiadr4.gaia_source` (`10.0 <= G <= 17.5`, `parallax >= 2.5 mas`, `parallax_over_error >= 15`, `pm >= 15 mas/yr`, `RUWE <= 1.4`). Pairing stars within `2.0" <= rho <= 20.0"`, `<= 2.5 sigma` parallax difference, consistent proper motions (`<= 3.0 sigma` or `< 5%` vector difference), and `sep_AU <= 4,000 AU` produced 354 physical CPM pairs. Successive cross-matching removed 56 pairs in VizieR WDS, 264 in El-Badry et al. (2021), and 21 in El-Badry & Rix (2018), Tian et al. (2020), or SIMBAD binary classes, leaving 13 pairs representing {n_sys} distinct physical systems. None of the {n_sys} systems appeared within `25"` in the live USNO WDS file (`wdsweb_summ2.txt`, 157,994 entries) or within `20"` in SUPERWIDE, MSC, or Jimenez-Esteban et al. (2019).

## 2. Astrometric Measurements and Keplerian Binding

| J2000 ID | Config | RA (J2000) | Dec (J2000) | Gaia DR4 A | Gaia DR4 B | G_A | G_B | rho (") | PA (deg) | plx_A | plx_B | pm (mas/yr) | rPM | sep (AU) | dv_perp (km/s) | v_esc (km/s) | dv/v_esc |
|---|---|---:|---:|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---:|---:|
{chr(10).join(md_rows)}

## 3. Notes on Individual Systems and Gaia DR3–DR4 Diagnostics
- **J22434+2751:** Exhibits an apparent `-179.0 mas` decrease in separation between Gaia DR3 (`2.391"`) and Gaia DR4 (`2.212"`). In DR3, component B (`Gaia DR3 {n22434['dr3_sid']}`) only had a 2-parameter position solution (`astrometric_params_solved = {n22434['dr3_params']}`, `ruwe = NaN`, `astrometric_excess_noise = {n22434['dr3_aen']:.3f} mas`, `ipd_frac_multi_peak = {n22434['dr3_ipd']}%`, `phot_bp_rp_excess_factor = {n22434['dr3_cstar']:.3f}`). In DR4 (`Gaia DR4 1887052675308287872`), B achieves a 6-parameter solution (`astrometric_params = 95`, `ruwe = 1.121`, `astrometric_excess_noise = 0.304 mas`), resolving the DR3 centroid pull.
- **J22422+2603 B:** Sits blueward of the main sequence in the Gaia CMD (`BP - RP = 0.908 mag` at `G = 17.453`), which is an artifact of Gaia BP/RP prism contamination from its `6.27 mag` brighter primary only `2.46"` away (`phot_bp_rp_excess_factor = {n22422['dr3_cstar']:.3f}` and `astrometric_params_solved = {n22422['dr3_params']}` in DR3, recovering `astrometric_params = 95` and `ruwe = 1.092` in DR4).
- **Hierarchical Triple J18569+4926 (`Aa,Ab+B`):** Gaia DR4 resolves the primary into an inner pair `Aa` (`Gaia DR4 {n18569['sid_aa']}`, `G = {n18569['g_aa']:.3f}`) and `Ab` (`Gaia DR4 {n18569['sid_ab']}`, `G = {n18569['g_ab']:.3f}`) at `rho = {n18569['inner_rho']:.4f}"`, `PA = {n18569['inner_pa']:.2f} deg` (`{n18569['inner_sep_au']:.1f} AU`), with `ruwe = {n18569['ruwe_aa']:.3f}/{n18569['ruwe_ab']:.3f}` and `ipd_frac_multi_peak = {n18569['ipd_aa']}%/{n18569['ipd_ab']}%`. In DR3, `Aa` was absent and `Ab` (`astrometric_params_solved = {n18569['dr3_params']}`, `duplicated_source = {n18569['dr3_dup']}`, `ipd_frac_multi_peak = {n18569['dr3_ipd']}%`, `astrometric_excess_noise = {n18569['dr3_aen']:.3f} mas`) acted as a blended single centroid `0.293"` farther from B, explaining the `-292.98 mas` DR3-to-DR4 separation shift once DR4 separated `Aa` and `Ab`.
- **Hierarchical Triple J00388+3813 (`Aa,Ab+B`):** Gaia DR4 resolves `Aa` (`Gaia DR4 {n00388['sid_aa']}`, `G = {n00388['g_aa']:.3f}`) and `Ab` (`Gaia DR4 {n00388['sid_ab']}`, `G = {n00388['g_ab']:.3f}`) at `rho = {n00388['inner_rho']:.4f}"`, `PA = {n00388['inner_pa']:.2f} deg` (`{n00388['inner_sep_au']:.1f} AU`), with `ruwe = {n00388['ruwe_aa']:.3f}/{n00388['ruwe_ab']:.3f}` and `ipd_frac_multi_peak = {n00388['ipd_aa']}%/{n00388['ipd_ab']}%`. In DR3, `Ab` was unresolved and `Aa` carried `astrometric_params_solved = {n00388['dr3_params']}`, `duplicated_source = {n00388['dr3_dup']}`, `ipd_frac_multi_peak = {n00388['dr3_ipd']}%`, and `astrometric_excess_noise = {n00388['dr3_aen']:.3f} mas`.
- **Borderline Keplerian Pairs (J18463+4638 and J07406+4217):** Nine systems fall cleanly below `dv_perp / v_esc < 1.0` (`0.171–0.533`). Two binaries sit slightly above unity: **J18463+4638** (`dv_perp = {n18463['dv']:.3f} +/- {n18463['dv_err']:.3f} km/s` vs. `v_esc = {n18463['vesc']:.3f} km/s`, ratio `{n18463['ratio']:.3f}`), whose primary `BD+46 2548` is an evolved red giant whose true mass or unresolved inner orbit could raise `v_esc`; and **J07406+4217** (`dv_perp = {n07406['dv']:.3f} +/- {n07406['dv_err']:.3f} km/s` vs. `v_esc = {n07406['vesc']:.3f} km/s`, ratio `{n07406['ratio']:.3f}`), a fainter wide pair (`G_B = 16.666`, emission-line candidate in SIMBAD) whose DR3 `ruwe = 3.043` (`ipd_frac_multi_peak = 12%`) and proper-motion scatter warrant radial-velocity follow-up.

## Acknowledgements and AI Disclosure
This study uses ESA Gaia DR3/DR4, the USNO WDS, VizieR, SIMBAD, and Pan-STARRS1. Generative AI tools assisted with Python workflow scripting, LaTeX/DOCX formatting, and prose editing under the author's supervision; all archive queries, catalog cross-matches, astrometric reductions, and image inspections were run against public archives and verified by the author.
"""
    (OUT_DIR / "JDSO_MANUSCRIPT_DRAFT.md").write_text(md_text, encoding="utf-8")

    # 2. LaTeX
    tex_text = r"""\documentclass[11pt]{article}
\usepackage[margin=0.8in]{geometry}
\usepackage{booktabs}
\usepackage{graphicx}
\usepackage{hyperref}

\title{Discovery of Eleven Uncatalogued Common-Proper-Motion Binary and Triple Star Systems in Gaia DR4}
\author{Jimit Rajeshkumar Pandya\\
\small Independent Researcher, ORCID: 0009-0009-0458-5142\\
\small Email: \href{mailto:jimitpandya21@gmail.com}{jimitpandya21@gmail.com} \quad GitHub: \url{https://github.com/Jimit21}}
\date{\today}

\begin{document}
\maketitle

\begin{abstract}
We present astrometric and photometric measurements for 11 previously uncatalogued common-proper-motion (CPM) stellar systems (9 binaries and 2 resolved hierarchical triples) identified across 14 mid-latitude fields in ESA Gaia Data Release 4 (DR4). Starting from 24,318 high-precision sources ($10.0 \le G \le 17.5$, $\varpi \ge 2.5$\,mas, $\varpi/\sigma_\varpi \ge 15$, $\mu \ge 15$\,mas\,yr$^{-1}$, $\mathrm{RUWE} \le 1.4$), we extracted 354 CPM pairs ($2.0'' \le \rho \le 20.0''$, $s \le 4000$\,AU) and vetted them against nine major registries: the live USNO Washington Double Star (WDS) catalog, VizieR \texttt{B/wds/wds}, El-Badry et al.\ (2021), El-Badry \& Rix (2018), Tian et al.\ (2020), SUPERWIDE, the Tokovinin Multiple Star Catalog, Jim\'enez-Esteban et al.\ (2019), and SIMBAD binary classifications. All 11 surviving systems have Harshaw ratios $r_{\mathrm{PM}} \le 0.0374$ and are confirmed in archival Pan-STARRS1 $r$-band cutouts.
\end{abstract}

\section{Observations and Nine-Catalog Vetting}
Fourteen non-overlapping Northern cones of $2.5^{\circ}$ radius ($\delta \in [+22^{\circ}, +56^{\circ}]$, $15.5^{\circ} \le |b| \le 29.6^{\circ}$) were searched in \texttt{gaiadr4.gaia\_source}. Cross-matching the 354 CPM pairs removed 56 systems in VizieR WDS, 264 in El-Badry et al.\ (2021), and 21 in El-Badry \& Rix (2018), Tian et al.\ (2020), or SIMBAD binary classes, leaving 11 distinct systems (13 pairs before merging the two hierarchical triples). Subsequent checks against the live USNO WDS summary file (\texttt{wdsweb\_summ2.txt}, 157,994 rows), SUPERWIDE, MSC, and Jim\'enez-Esteban et al.\ (2019) yielded zero matches (Table~\ref{tab:main}).

\begin{table}[h]
\centering
\caption{Uncatalogued Gaia DR4 Common-Proper-Motion Systems (J2017.5 astrometry; J2000.0 coordinates).}
\label{tab:main}
\scriptsize
\begin{tabular}{llrrrrrrrrrrrr}
\toprule
J2000 ID & Config & $\alpha_{2000}$ & $\delta_{2000}$ & $G_A$ & $G_B$ & $\rho$ ($''$) & $\theta$ ($^\circ$) & $\varpi_A$ & $\mu$ & $r_{\mathrm{PM}}$ & $s$ (AU) & $\Delta v_\perp$ (km/s) & $v_{\mathrm{esc}}$ \\
\midrule
""" + "\n".join(tex_rows) + r"""
\bottomrule
\end{tabular}
\end{table}

\section{Kinematics, Triples, and Archival Cutouts}
Nine of the 11 systems satisfy $\Delta v_\perp / v_{\mathrm{esc}} < 1.0$ ($0.171$--$0.533$), confirming gravitational binding (Figure~\ref{fig:cmd}). Four systems merit specific notes:
(1) \textbf{J22434+2751} shows a $-179.0$\,mas DR3-to-DR4 separation offset because component B had only a 2-parameter DR3 solution (\texttt{astrometric\_params\_solved}=""" + str(n22434["dr3_params"]) + r""", excess noise """ + f"{n22434['dr3_aen']:.1f}" + r"""\,mas, \texttt{ipd\_frac\_multi\_peak}=""" + str(n22434["dr3_ipd"]) + r"""\%) before reaching a 6-parameter solution in DR4 (\texttt{RUWE}=1.121).
(2) \textbf{J22422+2603 B} exhibits a blue color offset from BP/RP prism contamination by its $6.27$\,mag brighter primary $2.46''$ away (DR3 \texttt{phot\_bp\_rp\_excess\_factor}=""" + f"{n22422['dr3_cstar']:.2f}" + r""").
(3) \textbf{J18569+4926} and \textbf{J00388+3813} are resolved hierarchical triples (\texttt{Aa,Ab+B}) whose inner sub-arcsecond pairs ($0.3025''$ at $126.0^\circ$ and $0.2419''$ at $225.3^\circ$, respectively) were unresolved 2-parameter centroids in DR3 (\texttt{astrometric\_params\_solved}=3, \texttt{ipd\_frac\_multi\_peak}=62\% and 69\%, with \texttt{duplicated\_source}=True on J00388+3813), explaining J18569+4926's $-293.0$\,mas DR3-to-DR4 centroid split.
(4) \textbf{J18463+4638} ($\Delta v_\perp = """ + f"{n18463['dv']:.3f}\\pm{n18463['dv_err']:.3f}" + r"""$\,km\,s$^{-1}$, $v_{\mathrm{esc}}=""" + f"{n18463['vesc']:.3f}" + r"""$\,km\,s$^{-1}$, giant primary BD+46~2548) and \textbf{J07406+4217} ($\Delta v_\perp = """ + f"{n07406['dv']:.3f}\\pm{n07406['dv_err']:.3f}" + r"""$\,km\,s$^{-1}$, $v_{\mathrm{esc}}=""" + f"{n07406['vesc']:.3f}" + r"""$\,km\,s$^{-1}$, DR3 \texttt{RUWE}=3.043 on B) are borderline wide systems near $\Delta v_\perp / v_{\mathrm{esc}} \approx 1.2$ warranting spectroscopic radial velocities. Representative Pan-STARRS1 $r$-band cutouts are shown in Figure~\ref{fig:plate}.

\begin{figure}[h]
\centering
\includegraphics[width=0.95\linewidth]{plots/jdso_cmd_rpm.png}
\caption{Gaia DR4 color-magnitude diagram (left) and Harshaw $r_{\mathrm{PM}}$ versus projected separation (right) for the 11 systems.}
\label{fig:cmd}
\end{figure}

\begin{figure}[h]
\centering
\includegraphics[width=0.92\linewidth]{plots/jdso_highlight_plate.png}
\caption{Pan-STARRS1 $r$-band $30'' \times 30''$ archival cutouts (North up, East left) for J07013+3244, J07406+4217, J18569+4926, and J18406+5534.}
\label{fig:plate}
\end{figure}

\section*{Acknowledgements and AI Disclosure}
This work uses ESA Gaia DR3/DR4, the USNO WDS, VizieR, SIMBAD, and Pan-STARRS1. Generative AI assisted with Python scripting, formatting, and prose editing under human supervision; all archive queries, cross-matches, binding calculations, and visual cutouts were generated from public archives and independently verified by the author.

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

\end{document}
"""
    (OUT_DIR / "JDSO_MANUSCRIPT_DRAFT.tex").write_text(tex_text, encoding="utf-8")

    # 3. DOCX export for JDSO submission
    doc = Document()
    title = doc.add_heading("Discovery of Eleven Uncatalogued Common-Proper-Motion Binary and Triple Star Systems in Gaia DR4", level=0)
    title.alignment = WD_ALIGN_PARAGRAPH.CENTER

    p_auth = doc.add_paragraph()
    p_auth.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_auth.add_run("Jimit Rajeshkumar Pandya\n").bold = True
    p_auth.add_run("Independent Researcher | ORCID: 0009-0009-0458-5142\nEmail: jimitpandya21@gmail.com | GitHub: https://github.com/Jimit21")

    doc.add_heading("Abstract", level=1)
    doc.add_paragraph(
        f"We report astrometric and photometric measurements for {n_sys} previously uncatalogued common-proper-motion (CPM) "
        f"stellar systems ({n_bin} binaries and {n_trip} resolved hierarchical triples) identified across 14 mid-latitude fields "
        f"in ESA Gaia Data Release 4 (DR4). Starting from 24,318 high-precision sources (10.0 <= G <= 17.5, parallax >= 2.5 mas, "
        f"parallax/error >= 15, pm >= 15 mas/yr, RUWE <= 1.4), we isolated 354 bound CPM pairs (2.0\" <= rho <= 20.0\", s <= 4,000 AU) "
        f"and vetted them against nine major double-star registries: the live USNO Washington Double Star (WDS) summary catalog, "
        f"VizieR B/wds/wds, El-Badry et al. (2021), El-Badry & Rix (2018), Tian et al. (2020), SUPERWIDE, the Tokovinin Multiple "
        f"Star Catalog, Jimenez-Esteban et al. (2019), and SIMBAD binary classes. All {n_sys} surviving systems show zero catalog "
        f"hits, Harshaw proper-motion ratios rPM <= 0.0374, and resolved counterparts in Pan-STARRS1 r-band images. "
        f"J2000.0 coordinates and Gaia DR4 identifiers are provided for USNO WDS inclusion."
    )

    doc.add_heading("1. Observations and Nine-Catalog Novelty Vetting", level=1)
    doc.add_paragraph(
        "Fourteen non-overlapping Northern mid-latitude cones of 2.5 deg radius (Dec +22 to +56 deg, |b| = 15.5 to 29.6 deg) "
        "were queried in gaiadr4.gaia_source. Cross-matching the 354 candidate CPM pairs removed 56 pairs in VizieR WDS, "
        "264 in El-Badry et al. (2021), and 21 in El-Badry & Rix (2018), Tian et al. (2020), or SIMBAD binary classifications, "
        "leaving 13 pairs corresponding to 11 distinct physical systems. Follow-up checks against the live USNO WDS summary file "
        "(wdsweb_summ2.txt, 157,994 entries, 25\" radius), SUPERWIDE, Tokovinin MSC, and Jimenez-Esteban et al. (2019) returned "
        "zero matches across all 11 systems."
    )

    doc.add_heading("2. Astrometric Measurements and Keplerian Binding", level=1)
    headers = [
        "J2000 ID", "Config", "RA_J2000", "Dec_J2000", "Gaia DR4 A / B",
        "G_A / G_B", "rho (\")", "PA (deg)", "plx A / B", "pm", "rPM", "s (AU)", "dv_perp (km/s)", "v_esc"
    ]
    tbl = doc.add_table(rows=1, cols=len(headers))
    tbl.style = "Table Grid"
    tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    for i, h in enumerate(headers):
        cell = tbl.rows[0].cells[i]
        cell.text = h
        for run in cell.paragraphs[0].runs:
            run.bold = True
            run.font.size = Pt(7.5)

    for r in df.itertuples(index=False):
        row_cells = tbl.add_row().cells
        vals = [
            r.WDS_J2000_id, r.Config_short, f"{r.ra_J2000:.5f}", f"{r.dec_J2000:+.5f}",
            f"{r.source_id_A}\n{r.source_id_B}", f"{r.G_A:.2f} / {r.G_B:.2f}",
            f"{r.rho_arcsec:.3f}", f"{r.pa_deg:.1f}", f"{r.plx_A:.2f} / {r.plx_B:.2f}",
            f"{r.pm_total:.1f}", f"{r.rPM:.3f}", f"{r.sep_AU:.0f}",
            f"{r.dv_perp_kms:.2f}+/-{r.dv_perp_err_kms:.2f}", f"{r.v_esc_kms:.2f}",
        ]
        for i, v in enumerate(vals):
            row_cells[i].text = v
            for run in row_cells[i].paragraphs[0].runs:
                run.font.size = Pt(7.2)

    doc.add_heading("3. Discussion of Kinematics, Triples, and Archival Imaging", level=1)
    doc.add_paragraph(
        "Nine of the 11 systems satisfy dv_perp / v_esc < 1.0 (0.171 to 0.533), confirming gravitational binding, and all 11 "
        "systems earn Harshaw Class A ratings (rPM < 0.15). Notable diagnostic cases resolved between Gaia DR3 and DR4 include:"
    )
    doc.add_paragraph(
        f"J22434+2751 (-179.0 mas DR3-to-DR4 separation shift): Component B (Gaia DR3 {n22434['dr3_sid']}) had only a "
        f"2-parameter position solution in DR3 (astrometric_params_solved={n22434['dr3_params']}, RUWE=NaN, "
        f"astrometric_excess_noise={n22434['dr3_aen']:.3f} mas, ipd_frac_multi_peak={n22434['dr3_ipd']}%), whereas Gaia DR4 "
        f"(Gaia DR4 1887052675308287872) recovered a 6-parameter solution (astrometric_params=95, RUWE=1.121).",
        style="List Bullet",
    )
    doc.add_paragraph(
        f"J22422+2603 B (blue CMD offset): Component B (G=17.453, BP-RP=0.908) lies 2.46\" from a 6.27-mag brighter primary "
        f"and suffers BP/RP prism contamination (DR3 phot_bp_rp_excess_factor={n22422['dr3_cstar']:.3f}; DR3 2-parameter solution "
        f"upgraded to a 6-parameter DR4 solution with RUWE=1.092).",
        style="List Bullet",
    )
    doc.add_paragraph(
        f"Hierarchical triples J18569+4926 and J00388+3813 (Aa,Ab+B): Gaia DR4 resolves inner pairs Aa,Ab at "
        f"{n18569['inner_rho']:.4f}\" (PA={n18569['inner_pa']:.2f} deg, {n18569['inner_sep_au']:.1f} AU; RUWE="
        f"{n18569['ruwe_aa']:.3f}/{n18569['ruwe_ab']:.3f}, ipd_frac_multi_peak={n18569['ipd_aa']}%/{n18569['ipd_ab']}%) for "
        f"J18569+4926, and {n00388['inner_rho']:.4f}\" (PA={n00388['inner_pa']:.2f} deg, {n00388['inner_sep_au']:.1f} AU; "
        f"RUWE={n00388['ruwe_aa']:.3f}/{n00388['ruwe_ab']:.3f}, ipd_frac_multi_peak={n00388['ipd_aa']}%/{n00388['ipd_ab']}%) for "
        f"J00388+3813. In DR3 both inner pairs were unresolved 2-parameter centroids (astrometric_params_solved=3, "
        f"duplicated_source={n18569['dr3_dup']} and {n00388['dr3_dup']}, ipd_frac_multi_peak={n18569['dr3_ipd']}% and {n00388['dr3_ipd']}%), "
        f"explaining J18569+4926's -292.98 mas DR3-to-DR4 separation change.",
        style="List Bullet",
    )
    doc.add_paragraph(
        f"Borderline kinematics in J18463+4638 and J07406+4217: J18463+4638 (dv_perp = {n18463['dv']:.3f} +/- {n18463['dv_err']:.3f} km/s "
        f"vs. v_esc = {n18463['vesc']:.3f} km/s, ratio {n18463['ratio']:.3f}) features giant primary BD+46 2548 whose higher mass or "
        f"unresolved orbital motion could explain the slight excess. J07406+4217 (dv_perp = {n07406['dv']:.3f} +/- {n07406['dv_err']:.3f} km/s "
        f"vs. v_esc = {n07406['vesc']:.3f} km/s, ratio {n07406['ratio']:.3f}) has elevated DR3 RUWE=3.043 on B and warrants RV follow-up.",
        style="List Bullet",
    )

    doc.add_picture(str(PLOTS_DIR / "jdso_cmd_rpm.png"), width=Inches(6.4))
    doc.add_paragraph("Figure 1: Gaia DR4 color-magnitude diagram and Harshaw rPM versus projected separation.").alignment = WD_ALIGN_PARAGRAPH.CENTER
    doc.add_picture(str(PLOTS_DIR / "jdso_highlight_plate.png"), width=Inches(6.0))
    doc.add_paragraph("Figure 2: Pan-STARRS1 r-band 30\" x 30\" archival cutouts (North up, East left) for four highlighted systems.").alignment = WD_ALIGN_PARAGRAPH.CENTER

    doc.add_heading("Acknowledgements and AI Disclosure", level=1)
    doc.add_paragraph(
        "This work uses data from ESA Gaia DR3/DR4, the USNO WDS, CDS VizieR, SIMBAD, and Pan-STARRS1. "
        "Generative AI assisted with Python workflow scripting, formatting, and prose editing under human supervision; "
        "all archive queries, catalog cross-matches, error propagation, and visual cutouts were verified directly by the author."
    )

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

    doc.save(OUT_DIR / "JDSO_MANUSCRIPT_DRAFT.docx")
    print("[DOCX] Saved outputs/JDSO_MANUSCRIPT_DRAFT.docx")


def run_hygiene_audit() -> dict:
    ignored_roots = {".venv", "data_cache", ".agents", "__pycache__", ".git"}
    secret_patterns = [
        re.compile(r"(AIza[0-9A-Za-z\-_]{35})"),
        re.compile(r"(ghp_[0-9A-Za-z]{36})"),
        re.compile(r"(sk-[0-9A-Za-z]{20,})"),
    ]
    oversized, secret_hits = [], []
    for dirpath, dirnames, filenames in os.walk(ROOT_DIR):
        dirnames[:] = [d for d in dirnames if d not in ignored_roots]
        for fn in filenames:
            p = Path(dirpath) / fn
            rel = p.relative_to(ROOT_DIR)
            sz = p.stat().st_size
            if sz > 5 * 1024 * 1024:
                oversized.append({"file": str(rel), "bytes": sz})
            if p.suffix.lower() in {".py", ".md", ".txt", ".json", ".csv", ".tex", ".html"} and sz < 2_000_000:
                txt = p.read_text(encoding="utf-8", errors="ignore")
                if any(pat.search(txt) for pat in secret_patterns):
                    secret_hits.append(str(rel))
    audit = {
        "audited_utc": datetime.now(timezone.utc).isoformat(),
        "oversized_files_gt_5mb": oversized,
        "secret_hits": secret_hits,
        "ready_for_public_github": (len(oversized) == 0 and len(secret_hits) == 0),
    }
    (OUT_DIR / "final_jdso_audit.json").write_text(json.dumps(audit, indent=2), encoding="utf-8")
    return audit


def main():
    t0 = time.time()
    print("=== JDSO Final Polish Pipeline (11 Verified Systems) ===")
    df = pd.read_csv(CAT_CSV, dtype={"source_id_A": "Int64", "source_id_B": "Int64", "source_id_Aa": "Int64", "source_id_Ab": "Int64"})
    dr4_map, dr3_map = fetch_dr4_and_dr3_diagnostics(df)

    # Propagate proper-motion + parallax errors into dv_perp_err_kms
    dv_vals, dv_errs, ratios = [], [], []
    for r in df.itertuples(index=False):
        da, db = dr4_map[int(r.source_id_A)], dr4_map[int(r.source_id_B)]
        dv, dv_err = compute_dv_perp_with_err(da, db)
        dv_vals.append(dv)
        dv_errs.append(dv_err)
        ratios.append(round(dv / float(r.v_esc_kms), 3))

    df["dv_perp_kms"] = dv_vals
    df["dv_perp_err_kms"] = dv_errs
    df["bound_ratio"] = ratios
    df["dr3_cstar_B"] = [round(float(dr3_map[int(r.source_id_B)]["phot_bp_rp_excess_factor"]), 3) if pd.notna(dr3_map[int(r.source_id_B)]["phot_bp_rp_excess_factor"]) else np.nan for r in df.itertuples(index=False)]
    df.to_csv(CAT_CSV, index=False)

    # Save updated fixed-width table
    cols = [
        ("WDS_J2000_id", "<10"), ("Config", "<18"), ("rho_arcsec", ">10"), ("pa_deg", ">7"),
        ("G_A", ">7"), ("G_B", ">7"), ("rPM", ">7"), ("dv_perp_kms", ">11"), ("dv_perp_err_kms", ">15"),
        ("v_esc_kms", ">9"), ("bound_ratio", ">11"), ("sep_AU", ">8"), ("DR3_vs_DR4_dRho_mas", ">19"),
    ]
    rows_txt = [[
        r.WDS_J2000_id, r.Config, f"{r.rho_arcsec:.4f}", f"{r.pa_deg:.2f}",
        f"{r.G_A:.4f}", f"{r.G_B:.4f}", f"{r.rPM:.4f}", f"{r.dv_perp_kms:.3f}",
        f"{r.dv_perp_err_kms:.3f}", f"{r.v_esc_kms:.3f}", f"{r.bound_ratio:.3f}", f"{r.sep_AU:.1f}",
        f"{r.DR3_vs_DR4_dRho_mas:.2f}",
    ] for r in df.itertuples(index=False)]
    headers = [c[0] for c in cols]
    widths = [max([len(h)] + [len(rw[i]) for rw in rows_txt]) for i, h in enumerate(headers)]
    def fmt(items): return "  ".join(f"{v:{'<' if cols[i][1].startswith('<') else '>'}{widths[i]}}" for i, v in enumerate(items)).rstrip()
    (OUT_DIR / "jdso_novel_table.txt").write_text(
        "\n".join(["# Verified Gaia DR4 Uncatalogued Double & Triple Systems", fmt(headers), "  ".join("-"*w for w in widths)] + [fmt(rw) for rw in rows_txt]) + "\n",
        encoding="utf-8",
    )

    # Extract exact referee physics notes
    r22434 = dr3_map[1887052675308287872]
    r22422 = dr3_map[1877680060234017024]
    row_18569 = df[df["WDS_J2000_id"] == "18569+4926"].iloc[0]
    row_00388 = df[df["WDS_J2000_id"] == "00388+3813"].iloc[0]
    row_18463 = df[df["WDS_J2000_id"] == "18463+4638"].iloc[0]
    row_07406 = df[df["WDS_J2000_id"] == "07406+4217"].iloc[0]

    d3_18569_ab = dr3_map[int(row_18569["source_id_Ab"])]
    d3_00388_aa = dr3_map[int(row_00388["source_id_Aa"])]

    physics_notes = {
        "22434+2751": {
            "dr3_sid": int(r22434["source_id"]),
            "dr3_params": int(r22434["astrometric_params_solved"]),
            "dr3_ruwe": None if pd.isna(r22434["ruwe"]) else round(float(r22434["ruwe"]), 3),
            "dr3_ipd": int(r22434["ipd_frac_multi_peak"]),
            "dr3_aen": round(float(r22434["astrometric_excess_noise"]), 3),
            "dr3_cstar": round(float(r22434["phot_bp_rp_excess_factor"]), 3),
            "dr4_params": int(dr4_map[1887052675308287872]["astrometric_params"]),
            "dr4_ruwe": round(float(dr4_map[1887052675308287872]["ruwe"]), 3),
        },
        "22422+2603": {
            "dr3_cstar": round(float(r22422["phot_bp_rp_excess_factor"]), 3),
            "dr3_params": int(r22422["astrometric_params_solved"]),
            "dr4_params": int(dr4_map[1877680060234017024]["astrometric_params"]),
            "dr4_ruwe": round(float(dr4_map[1877680060234017024]["ruwe"]), 3),
        },
        "18569+4926": {
            "sid_aa": int(row_18569["source_id_Aa"]),
            "sid_ab": int(row_18569["source_id_Ab"]),
            "g_aa": float(row_18569["G_Aa"]),
            "g_ab": float(row_18569["G_Ab"]),
            "inner_rho": float(row_18569["inner_rho_arcsec"]),
            "inner_pa": float(row_18569["inner_pa_deg"]),
            "inner_sep_au": float(row_18569["inner_sep_AU"]),
            "ruwe_aa": float(row_18569["inner_ruwe_A"]),
            "ruwe_ab": float(row_18569["inner_ruwe_B"]),
            "ipd_aa": int(row_18569["inner_ipd_A"]),
            "ipd_ab": int(row_18569["inner_ipd_B"]),
            "dr3_params": int(d3_18569_ab["astrometric_params_solved"]),
            "dr3_dup": bool(d3_18569_ab["duplicated_source"]),
            "dr3_ipd": int(d3_18569_ab["ipd_frac_multi_peak"]),
            "dr3_aen": round(float(d3_18569_ab["astrometric_excess_noise"]), 3),
        },
        "00388+3813": {
            "sid_aa": int(row_00388["source_id_Aa"]),
            "sid_ab": int(row_00388["source_id_Ab"]),
            "g_aa": float(row_00388["G_Aa"]),
            "g_ab": float(row_00388["G_Ab"]),
            "inner_rho": float(row_00388["inner_rho_arcsec"]),
            "inner_pa": float(row_00388["inner_pa_deg"]),
            "inner_sep_au": float(row_00388["inner_sep_AU"]),
            "ruwe_aa": float(row_00388["inner_ruwe_A"]),
            "ruwe_ab": float(row_00388["inner_ruwe_B"]),
            "ipd_aa": int(row_00388["inner_ipd_A"]),
            "ipd_ab": int(row_00388["inner_ipd_B"]),
            "dr3_params": int(d3_00388_aa["astrometric_params_solved"]),
            "dr3_dup": bool(d3_00388_aa["duplicated_source"]),
            "dr3_ipd": int(d3_00388_aa["ipd_frac_multi_peak"]),
            "dr3_aen": round(float(d3_00388_aa["astrometric_excess_noise"]), 3),
        },
        "18463+4638": {"dv": float(row_18463["dv_perp_kms"]), "dv_err": float(row_18463["dv_perp_err_kms"]), "vesc": float(row_18463["v_esc_kms"]), "ratio": float(row_18463["bound_ratio"])},
        "07406+4217": {"dv": float(row_07406["dv_perp_kms"]), "dv_err": float(row_07406["dv_perp_err_kms"]), "vesc": float(row_07406["v_esc_kms"]), "ratio": float(row_07406["bound_ratio"])},
    }

    render_all_cutouts_and_plate(df, dr4_map)
    render_polished_cmd_rpm(df, dr4_map)
    write_inspector_html(df)
    write_polished_manuscripts(df, physics_notes)
    hygiene = run_hygiene_audit()

    (OUT_DIR / "jdso_polish_notes.json").write_text(json.dumps({"physics_notes": physics_notes, "hygiene": hygiene}, indent=2), encoding="utf-8")
    print("[PHYSICS-NOTES]", json.dumps(physics_notes, indent=2))
    print("[HYGIENE]", json.dumps(hygiene, indent=2))
    print(f"[DONE] Elapsed: {time.time() - t0:.1f}s")


if __name__ == "__main__":
    main()
