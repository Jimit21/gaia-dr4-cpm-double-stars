"""
Gaia DR4 Uncatalogued Common-Proper-Motion (CPM) Double Star Discovery Pipeline
for the Journal of Double Star Observations (JDSO) / Washington Double Star (WDS) Catalog.

1. Queries ESA Gaia DR4 (`gea.esac.esa.int` primary, with automatic AIP/ARI failover)
   across 2 clean mid-latitude 2.5-deg cones for nearby, high-precision, high-PM stars.
2. Pairs physically bound CPM binaries locally (`2.5" <= rho <= 45.0"`, parallax <= 2.5 sigma,
   PM <= 3.0 sigma or < 5% relative PM diff, projected separation <= 10,000 AU),
   propagates J2017.5 coordinates to J2000.0, and computes exact rho, PA, delta-G,
   projected separation (AU), and WDS J2000 coordinate ID (`HHMMm+DDMM`).
3. Cross-matches every physical CPM pair against:
   - Washington Double Star Catalog (`B/wds/wds`, 20" radius via VizieR ASU-TSV:
     CfA Harvard primary with IDIA/China-VO failover)
   - El-Badry et al. 2021 (`J/MNRAS/506/2269/catalog`, 10" radius via CfA VizieR ASU-TSV)
   - Plus supplemental checks (`J/MNRAS/480/4884/tablee1` El-Badry+2018,
     `J/ApJS/246/4/catalog` Tian+2020, and SIMBAD).
4. Saves all WDS-uncatalogued physical pairs to `outputs/gaia_dr4_new_double_stars.csv`
   and full run diagnostics to `outputs/gaia_dr4_double_stars_summary.json`.
"""

import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import astropy.units as u
import numpy as np
import pandas as pd
import requests
from astropy.coordinates import SkyCoord

ROOT_DIR = Path(__file__).resolve().parent.parent
SRC_DIR = Path(__file__).resolve().parent
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from tap_utils import (
    DEFAULT_HEADERS,
    GAIA_TAP_ENDPOINTS,
    SIMBAD_TAP_ENDPOINTS,
    run_tap_async_csv,
    run_tap_csv,
)

OUT_DIR = ROOT_DIR / "outputs"
OUT_DIR.mkdir(parents=True, exist_ok=True)

CONES = [
    {"name": "Cone1_Lyra_Cygnus", "ra": 285.0, "dec": 40.0, "radius_deg": 2.5},
    {"name": "Cone2_Auriga_Lynx", "ra": 105.0, "dec": 35.0, "radius_deg": 2.5},
]

VIZIER_ASU_ENDPOINTS = [
    "https://vizier.cfa.harvard.edu/viz-bin/asu-tsv",
    "https://vizier.idia.ac.za/viz-bin/asu-tsv",
    "http://vizier.china-vo.org/viz-bin/asu-tsv",
]

CFA_ASU_ONLY = [
    "https://vizier.cfa.harvard.edu/viz-bin/asu-tsv",
]

RHO_MIN_ARCSEC = 2.5
RHO_MAX_ARCSEC = 45.0
PLX_SIGMA_MAX = 2.5
PM_SIGMA_MAX = 3.0
PM_REL_DIFF_MAX = 0.05
SEP_AU_MAX = 10000.0

WDS_MATCH_RADIUS_ARCSEC = 20.0
ELBADRY21_MATCH_RADIUS_ARCSEC = 10.0


def propagate_to_j2000(
    ra_deg: np.ndarray,
    dec_deg: np.ndarray,
    pmra_mas_yr: np.ndarray,
    pmdec_mas_yr: np.ndarray,
    ref_epoch: np.ndarray,
) -> tuple[np.ndarray, np.ndarray]:
    """Propagate Gaia DR4 positions from `ref_epoch` (e.g. J2017.5) back to J2000.0."""
    dt = 2000.0 - ref_epoch
    cos_dec = np.clip(np.cos(np.deg2rad(dec_deg)), 0.05, None)
    dec_j2000 = dec_deg + (pmdec_mas_yr * dt) / 3_600_000.0
    ra_j2000 = (ra_deg + (pmra_mas_yr * dt) / (3_600_000.0 * cos_dec)) % 360.0
    return ra_j2000, dec_j2000


def format_wds_j2000_id(ra_deg: float, dec_deg: float) -> str:
    """Format J2000 coordinates into standard 10-char WDS `HHMMm+DDMM` ID."""
    ra_hours = (ra_deg % 360.0) / 15.0
    hh = int(ra_hours)
    ra_min_tenths = int(round((ra_hours - hh) * 600.0))
    if ra_min_tenths >= 600:
        ra_min_tenths -= 600
        hh = (hh + 1) % 24
    mm = ra_min_tenths // 10
    m_tenths = ra_min_tenths % 10

    sign = "+" if dec_deg >= 0.0 else "-"
    abs_dec = abs(dec_deg)
    dd = int(abs_dec)
    dm = int(round((abs_dec - dd) * 60.0))
    if dm >= 60:
        dm -= 60
        dd += 1
    return f"{hh:02d}{mm:02d}{m_tenths:d}{sign}{dd:02d}{dm:02d}"


def fetch_gaia_dr4_cones() -> tuple[pd.DataFrame, list[dict]]:
    """Query Gaia DR4 (`gea.esac.esa.int` primary) for nearby, high-precision CPM stars."""
    frames = []
    cone_stats = []
    for cone in CONES:
        adql = f"""
        SELECT
            source_id, ra, dec, ref_epoch,
            parallax, parallax_error, parallax_over_error,
            pm, pmra, pmra_error, pmdec, pmdec_error,
            ruwe, phot_g_mean_mag, bp_rp,
            radial_velocity, radial_velocity_error
        FROM gaiadr4.gaia_source
        WHERE 1 = CONTAINS(
            POINT('ICRS', ra, dec),
            CIRCLE('ICRS', {cone['ra']}, {cone['dec']}, {cone['radius_deg']})
        )
          AND phot_g_mean_mag BETWEEN 10.0 AND 16.5
          AND parallax >= 3.0
          AND parallax_over_error >= 15.0
          AND pm >= 15.0
          AND ruwe <= 1.4
        """
        t0 = time.time()
        df, endpoint = run_tap_csv(adql, GAIA_TAP_ENDPOINTS, timeout=60, maxrec=100000)
        if len(df) >= 1900:
            print(f"[GAIA-DR4] {cone['name']} returned {len(df)} rows (>=1900); re-running via /async...")
            df, endpoint = run_tap_async_csv(adql, GAIA_TAP_ENDPOINTS, poll_timeout_s=180)
        elapsed = time.time() - t0
        print(f"[GAIA-DR4] {cone['name']} ({cone['ra']}, {cone['dec']:+}, r={cone['radius_deg']} deg): {len(df)} stars in {elapsed:.1f}s via {endpoint}")
        cone_stats.append({
            "name": cone["name"],
            "ra": cone["ra"],
            "dec": cone["dec"],
            "radius_deg": cone["radius_deg"],
            "n_stars": int(len(df)),
            "endpoint": endpoint,
            "elapsed_s": round(elapsed, 2),
        })
        frames.append(df)

    stars = pd.concat(frames, ignore_index=True).drop_duplicates(subset=["source_id"]).reset_index(drop=True)
    return stars, cone_stats


def find_physical_cpm_pairs(stars: pd.DataFrame) -> tuple[pd.DataFrame, int]:
    """Find physically bound CPM pairs locally using vectorized SkyCoord cross-matching."""
    t0 = time.time()
    sc = SkyCoord(ra=stars["ra"].to_numpy(float) * u.deg, dec=stars["dec"].to_numpy(float) * u.deg)
    idx1, idx2, sep2d, _ = sc.search_around_sky(sc, RHO_MAX_ARCSEC * u.arcsec)
    ang_mask = (idx1 < idx2) & (sep2d.arcsec >= RHO_MIN_ARCSEC)
    i1 = idx1[ang_mask]
    i2 = idx2[ang_mask]
    n_angular_pairs = int(len(i1))

    if n_angular_pairs == 0:
        return pd.DataFrame(), 0

    g1 = stars["phot_g_mean_mag"].to_numpy(float)[i1]
    g2 = stars["phot_g_mean_mag"].to_numpy(float)[i2]
    sid1 = stars["source_id"].to_numpy(np.int64)[i1]
    sid2 = stars["source_id"].to_numpy(np.int64)[i2]

    swap = (g2 < g1) | ((g2 == g1) & (sid2 < sid1))
    ia = np.where(swap, i2, i1)
    ib = np.where(swap, i1, i2)

    ra_all = stars["ra"].to_numpy(float)
    dec_all = stars["dec"].to_numpy(float)
    epoch_all = stars["ref_epoch"].to_numpy(float)
    plx_all = stars["parallax"].to_numpy(float)
    plx_err_all = stars["parallax_error"].to_numpy(float)
    pmra_all = stars["pmra"].to_numpy(float)
    pmra_err_all = stars["pmra_error"].to_numpy(float)
    pmdec_all = stars["pmdec"].to_numpy(float)
    pmdec_err_all = stars["pmdec_error"].to_numpy(float)
    g_all = stars["phot_g_mean_mag"].to_numpy(float)
    bprp_all = stars["bp_rp"].to_numpy(float)
    rv_all = stars["radial_velocity"].to_numpy(float)
    rv_err_all = stars["radial_velocity_error"].to_numpy(float)
    ruwe_all = stars["ruwe"].to_numpy(float)
    sid_all = stars["source_id"].to_numpy(np.int64)

    sc_a = SkyCoord(ra=ra_all[ia] * u.deg, dec=dec_all[ia] * u.deg)
    sc_b = SkyCoord(ra=ra_all[ib] * u.deg, dec=dec_all[ib] * u.deg)
    rho_arcsec = sc_a.separation(sc_b).arcsec
    pa_deg = sc_a.position_angle(sc_b).deg

    plx_a, plx_b = plx_all[ia], plx_all[ib]
    plx_ea, plx_eb = plx_err_all[ia], plx_err_all[ib]
    plx_sigma = np.abs(plx_a - plx_b) / np.hypot(plx_ea, plx_eb)
    plx_mean = 0.5 * (plx_a + plx_b)
    sep_au = rho_arcsec * (1000.0 / plx_mean)

    pmra_a, pmra_b = pmra_all[ia], pmra_all[ib]
    pmdec_a, pmdec_b = pmdec_all[ia], pmdec_all[ib]
    pmra_sigma = np.abs(pmra_a - pmra_b) / np.hypot(pmra_err_all[ia], pmra_err_all[ib])
    pmdec_sigma = np.abs(pmdec_a - pmdec_b) / np.hypot(pmdec_err_all[ia], pmdec_err_all[ib])

    pm_diff = np.hypot(pmra_a - pmra_b, pmdec_a - pmdec_b)
    pm_mean = np.hypot(0.5 * (pmra_a + pmra_b), 0.5 * (pmdec_a + pmdec_b))
    pm_rel_diff = pm_diff / np.clip(pm_mean, 1e-6, None)

    keep = (
        (plx_sigma <= PLX_SIGMA_MAX)
        & (((pmra_sigma <= PM_SIGMA_MAX) & (pmdec_sigma <= PM_SIGMA_MAX)) | (pm_rel_diff < PM_REL_DIFF_MAX))
        & (sep_au <= SEP_AU_MAX)
    )

    ia_k, ib_k = ia[keep], ib[keep]
    ra_j2000_a, dec_j2000_a = propagate_to_j2000(
        ra_all[ia_k], dec_all[ia_k], pmra_all[ia_k], pmdec_all[ia_k], epoch_all[ia_k]
    )
    ra_j2000_b, dec_j2000_b = propagate_to_j2000(
        ra_all[ib_k], dec_all[ib_k], pmra_all[ib_k], pmdec_all[ib_k], epoch_all[ib_k]
    )
    wds_ids = [format_wds_j2000_id(float(r), float(d)) for r, d in zip(ra_j2000_a, dec_j2000_a)]

    pairs_df = pd.DataFrame({
        "WDS_J2000_id": wds_ids,
        "source_id_A": sid_all[ia_k],
        "source_id_B": sid_all[ib_k],
        "ra_A_j20175": np.round(ra_all[ia_k], 7),
        "dec_A_j20175": np.round(dec_all[ia_k], 7),
        "ra_B_j20175": np.round(ra_all[ib_k], 7),
        "dec_B_j20175": np.round(dec_all[ib_k], 7),
        "ra_A_j2000": np.round(ra_j2000_a, 7),
        "dec_A_j2000": np.round(dec_j2000_a, 7),
        "ra_B_j2000": np.round(ra_j2000_b, 7),
        "dec_B_j2000": np.round(dec_j2000_b, 7),
        "G_A": np.round(g_all[ia_k], 4),
        "G_B": np.round(g_all[ib_k], 4),
        "delta_G": np.round(g_all[ib_k] - g_all[ia_k], 4),
        "bp_rp_A": np.round(bprp_all[ia_k], 4),
        "bp_rp_B": np.round(bprp_all[ib_k], 4),
        "rho_arcsec": np.round(rho_arcsec[keep], 4),
        "pa_deg": np.round(pa_deg[keep], 2),
        "plx_A": np.round(plx_all[ia_k], 4),
        "plx_err_A": np.round(plx_err_all[ia_k], 4),
        "plx_B": np.round(plx_all[ib_k], 4),
        "plx_err_B": np.round(plx_err_all[ib_k], 4),
        "plx_sigma_diff": np.round(plx_sigma[keep], 3),
        "pmra_A": np.round(pmra_all[ia_k], 3),
        "pmdec_A": np.round(pmdec_all[ia_k], 3),
        "pmra_B": np.round(pmra_all[ib_k], 3),
        "pmdec_B": np.round(pmdec_all[ib_k], 3),
        "pm_total": np.round(pm_mean[keep], 3),
        "pmra_sigma_diff": np.round(pmra_sigma[keep], 3),
        "pmdec_sigma_diff": np.round(pmdec_sigma[keep], 3),
        "pm_rel_diff_pct": np.round(100.0 * pm_rel_diff[keep], 3),
        "sep_AU": np.round(sep_au[keep], 1),
        "ruwe_A": np.round(ruwe_all[ia_k], 3),
        "ruwe_B": np.round(ruwe_all[ib_k], 3),
        "rv_A": np.round(rv_all[ia_k], 2),
        "rv_err_A": np.round(rv_err_all[ia_k], 2),
        "rv_B": np.round(rv_all[ib_k], 2),
        "rv_err_B": np.round(rv_err_all[ib_k], 2),
    })

    print(
        f"[PAIRING] {n_angular_pairs} angular pairs (2.5\"-45\") -> "
        f"{len(pairs_df)} physical CPM pairs in {time.time() - t0:.2f}s"
    )
    return pairs_df, n_angular_pairs


def query_vizier_asu_coords(
    coords: list[tuple[float, float]],
    source: str,
    rad_arcsec: float,
    out_cols: str,
    endpoints: list[str],
    timeout_s: int = 25,
) -> tuple[pd.DataFrame, str, str]:
    """
    Query VizieR ASU-TSV with explicit error handling.
    Returns (df, endpoint_used, status) where status is 'OK' or an error reason.
    """
    coords_txt = "\n".join(f"{ra:.6f} {dec:+.6f}" for ra, dec in coords) + "\n"
    col_names = [c.strip() for c in out_cols.split(",")]
    last_err = ""

    for url in endpoints:
        for attempt in range(1, 3):
            try:
                resp = requests.post(
                    url,
                    data={
                        "-source": source,
                        "-c.rs": f"{rad_arcsec:.1f}",
                        "-out": out_cols,
                        "-out.max": "5000",
                    },
                    files={"-c": ("targets.txt", coords_txt)},
                    headers=DEFAULT_HEADERS,
                    timeout=timeout_s,
                )
                if resp.status_code != 200:
                    last_err = f"HTTP {resp.status_code} from {url}"
                    continue

                text = resp.text
                if "#INFO\tError=" in text or "#INFO Error=" in text:
                    err_lines = [ln for ln in text.splitlines() if "Error=" in ln]
                    last_err = f"{url}: {err_lines[0] if err_lines else 'VizieR Error'}"
                    break

                if "VizieR Astronomical Server" not in text and "#Coosys" not in text:
                    last_err = f"Unexpected response from {url}: {text[:160]}"
                    continue

                rows = []
                for line in text.splitlines():
                    s = line.strip()
                    if (
                        not s
                        or s.startswith("#")
                        or s.startswith("-")
                        or s.startswith("_RAJ2000")
                        or s.startswith("deg")
                    ):
                        continue
                    parts = line.split("\t")
                    if len(parts) < 2:
                        continue
                    try:
                        row_dict = {
                            "cat_ra": float(parts[0].strip()),
                            "cat_dec": float(parts[1].strip()),
                        }
                    except ValueError:
                        continue
                    for idx, cname in enumerate(col_names):
                        if idx >= 2:
                            row_dict[cname] = parts[idx].strip() if idx < len(parts) else ""
                    rows.append(row_dict)

                return pd.DataFrame(rows), url, "OK"
            except Exception as exc:
                last_err = f"{url}: {exc}"
                time.sleep(1.0 * attempt)

    return pd.DataFrame(), "", last_err


def match_pairs_to_catalog(
    pairs_df: pd.DataFrame,
    cat_df: pd.DataFrame,
    radius_arcsec: float,
    extra_col: str | None = None,
) -> tuple[np.ndarray, list[str]]:
    """Match either component A or component B (at J2000) within `radius_arcsec`."""
    n = len(pairs_df)
    matched = np.zeros(n, dtype=bool)
    labels = [""] * n
    if cat_df.empty or n == 0:
        return matched, labels

    c_ra = cat_df["cat_ra"].to_numpy(float)
    c_dec = cat_df["cat_dec"].to_numpy(float)
    extra_vals = cat_df[extra_col].astype(str).tolist() if (extra_col and extra_col in cat_df.columns) else None

    for idx, row in enumerate(pairs_df.itertuples(index=False)):
        hit_labels = []
        for ra_q, dec_q in ((row.ra_A_j2000, row.dec_A_j2000), (row.ra_B_j2000, row.dec_B_j2000)):
            cosd = max(0.05, float(np.cos(np.deg2rad(dec_q))))
            dra = (c_ra - ra_q) * cosd * 3600.0
            ddec = (c_dec - dec_q) * 3600.0
            dist = np.hypot(dra, ddec)
            within = np.where(dist <= radius_arcsec)[0]
            if len(within) > 0:
                matched[idx] = True
                if extra_vals is not None:
                    for wi in within:
                        v = extra_vals[wi].strip()
                        if v and v not in hit_labels:
                            hit_labels.append(v)
        if hit_labels:
            labels[idx] = ";".join(hit_labels[:3])
    return matched, labels


def check_simbad_binaries(pairs_df: pd.DataFrame) -> list[str]:
    """Check SIMBAD TAP for binary/multiple star object types around primary A."""
    if pairs_df.empty:
        return [""] * len(pairs_df)
    out = [""] * len(pairs_df)
    rad_deg = 10.0 / 3600.0
    rows = list(pairs_df[["source_id_A", "ra_A_j2000", "dec_A_j2000"]].itertuples(index=False))
    for start in range(0, len(rows), 20):
        chunk = rows[start : start + 20]
        clauses = [
            f"1=CONTAINS(POINT('ICRS', ra, dec), CIRCLE('ICRS', {r.ra_A_j2000:.6f}, {r.dec_A_j2000:.6f}, {rad_deg:.6f}))"
            for r in chunk
        ]
        adql = "SELECT main_id, otype, ra, dec FROM basic WHERE " + " OR ".join(clauses)
        try:
            df, _ = run_tap_csv(adql, SIMBAD_TAP_ENDPOINTS, timeout=20, max_retries_per_endpoint=1, maxrec=1000)
        except Exception as exc:
            print(f"[SIMBAD-WARN] Batch {start} failed: {exc}")
            continue
        if df.empty:
            continue
        s_ra = pd.to_numeric(df["ra"], errors="coerce").to_numpy(float)
        s_dec = pd.to_numeric(df["dec"], errors="coerce").to_numpy(float)
        for offset, r in enumerate(chunk):
            cosd = max(0.05, float(np.cos(np.deg2rad(r.dec_A_j2000))))
            dist = np.hypot((s_ra - r.ra_A_j2000) * cosd * 3600.0, (s_dec - r.dec_A_j2000) * 3600.0)
            hits = df.iloc[np.where(dist <= 10.0)[0]]
            if not hits.empty:
                out[start + offset] = ";".join(
                    f"{str(m).strip()}({str(o).strip()})" for m, o in zip(hits["main_id"], hits["otype"])
                )[:80]
    return out


def main():
    t_start = time.time()
    print("=== Gaia DR4 Common-Proper-Motion Double Star Discovery ===")

    # 1. Fetch Gaia DR4 cones
    stars, cone_stats = fetch_gaia_dr4_cones()

    # 2. Local physical CPM pairing
    pairs_df, n_angular_pairs = find_physical_cpm_pairs(stars)
    if pairs_df.empty:
        raise RuntimeError("No physical CPM pairs found!")

    # Prepare deduplicated target list (both A and B J2000 positions) for VizieR cross-matching
    query_coords = []
    for row in pairs_df.itertuples(index=False):
        query_coords.append((float(row.ra_A_j2000), float(row.dec_A_j2000)))
        query_coords.append((float(row.ra_B_j2000), float(row.dec_B_j2000)))

    # 3a. Cross-match against B/wds/wds (20" radius)
    wds_frames = []
    wds_endpoints_used = []
    for start in range(0, len(query_coords), 25):
        chunk = query_coords[start : start + 25]
        res, ep, status = query_vizier_asu_coords(
            chunk,
            source="B/wds/wds",
            rad_arcsec=WDS_MATCH_RADIUS_ARCSEC,
            out_cols="_RAJ2000,_DEJ2000,WDS,Comp",
            endpoints=VIZIER_ASU_ENDPOINTS,
            timeout_s=20,
        )
        if status != "OK":
            raise RuntimeError(f"WDS VizieR cross-match failed: {status}")
        wds_endpoints_used.append(ep)
        if not res.empty:
            wds_frames.append(res)

    wds_cat = pd.concat(wds_frames, ignore_index=True) if wds_frames else pd.DataFrame()
    in_wds, wds_matched_ids = match_pairs_to_catalog(
        pairs_df, wds_cat, WDS_MATCH_RADIUS_ARCSEC, extra_col="WDS"
    )
    pairs_df["in_wds"] = in_wds
    pairs_df["wds_matched_id"] = wds_matched_ids
    print(
        f"[WDS B/wds/wds] Checked {len(pairs_df)} pairs (20\" radius via {sorted(set(wds_endpoints_used))}): "
        f"{int(np.sum(in_wds))} in WDS (positive control), {int(np.sum(~in_wds))} UNCATALOGUED in WDS"
    )

    # 3b. Cross-match against El-Badry+2021 (J/MNRAS/506/2269/catalog, 10" radius via CfA VizieR ASU-TSV)
    eb21_frames = []
    eb21_status = "OK"
    eb21_ep_used = ""
    for start in range(0, len(query_coords), 40):
        chunk = query_coords[start : start + 40]
        res, ep, status = query_vizier_asu_coords(
            chunk,
            source="J/MNRAS/506/2269/catalog",
            rad_arcsec=ELBADRY21_MATCH_RADIUS_ARCSEC,
            out_cols="_RAJ2000,_DEJ2000",
            endpoints=VIZIER_ASU_ENDPOINTS,
            timeout_s=25,
        )
        if status != "OK":
            eb21_status = status
            break
        eb21_ep_used = ep
        if not res.empty:
            eb21_frames.append(res)

    if eb21_status == "OK":
        eb21_cat = pd.concat(eb21_frames, ignore_index=True) if eb21_frames else pd.DataFrame()
        in_eb21, _ = match_pairs_to_catalog(pairs_df, eb21_cat, ELBADRY21_MATCH_RADIUS_ARCSEC)
        pairs_df["in_elbadry2021"] = in_eb21
        print(
            f"[EL-BADRY+2021] Checked via {eb21_ep_used}: "
            f"{int(np.sum(in_eb21))} total in El-Badry+2021, "
            f"{int(np.sum((~in_wds) & (~in_eb21)))} WDS-uncatalogued AND absent from El-Badry+2021"
        )
    else:
        pairs_df["in_elbadry2021"] = "UNAVAILABLE"
        print(f"[EL-BADRY+2021 WARN] J/MNRAS/506/2269/catalog unavailable ({eb21_status}); marking in_elbadry2021='UNAVAILABLE'")

    # 3c. Supplemental VizieR wide-binary catalogs + SIMBAD (El-Badry+2018 & Tian+2020)
    for tbl, col_flag, lbl in [
        ("J/MNRAS/480/4884/tablee1", "in_elbadry2018", "El-Badry+2018"),
        ("J/ApJS/246/4/catalog", "in_tian2020", "Tian+2020"),
    ]:
        sup_frames = []
        sup_ok = True
        for start in range(0, len(query_coords), 40):
            chunk = query_coords[start : start + 40]
            res, _, status = query_vizier_asu_coords(
                chunk,
                source=tbl,
                rad_arcsec=10.0,
                out_cols="_RAJ2000,_DEJ2000",
                endpoints=VIZIER_ASU_ENDPOINTS[1:] + CFA_ASU_ONLY,
                timeout_s=20,
            )
            if status != "OK":
                sup_ok = False
                break
            if not res.empty:
                sup_frames.append(res)
        if sup_ok:
            sup_cat = pd.concat(sup_frames, ignore_index=True) if sup_frames else pd.DataFrame()
            matched_sup, _ = match_pairs_to_catalog(pairs_df, sup_cat, 10.0)
            pairs_df[col_flag] = matched_sup
            print(f"[{lbl:14s}] {int(np.sum(matched_sup))} total matches across {len(pairs_df)} pairs")
        else:
            pairs_df[col_flag] = "UNAVAILABLE"

    pairs_df["simbad_matches"] = check_simbad_binaries(pairs_df)

    # Sort cleanly by highest total proper motion & lowest parallax uncertainty / tightest physical quality
    pairs_df = pairs_df.sort_values(
        by=["pm_total", "plx_sigma_diff", "rho_arcsec"],
        ascending=[False, True, True],
    ).reset_index(drop=True)

    new_wds_df = pairs_df[~pairs_df["in_wds"]].copy().reset_index(drop=True)
    out_csv = OUT_DIR / "gaia_dr4_new_double_stars.csv"
    new_wds_df.to_csv(out_csv, index=False)

    n_eb21_absent_wds_new = (
        int(np.sum(new_wds_df["in_elbadry2021"] == False))  # noqa: E712
        if eb21_status == "OK"
        else None
    )

    summary = {
        "generated_utc": datetime.now(timezone.utc).isoformat(),
        "elapsed_s": round(time.time() - t_start, 2),
        "cones": cone_stats,
        "funnel": {
            "gaia_dr4_stars_fetched": int(len(stars)),
            "angular_pairs_2p5_to_45_arcsec": n_angular_pairs,
            "physical_cpm_pairs_found": int(len(pairs_df)),
            "already_in_wds_positive_control": int(np.sum(in_wds)),
            "uncatalogued_in_wds": int(len(new_wds_df)),
            "elbadry2021_status": eb21_status,
            "uncatalogued_in_wds_and_absent_elbadry2021": n_eb21_absent_wds_new,
            "uncatalogued_in_wds_and_in_elbadry2018": int(np.sum(new_wds_df["in_elbadry2018"] == True)),  # noqa: E712
            "uncatalogued_in_wds_and_in_tian2020": int(np.sum(new_wds_df["in_tian2020"] == True)),  # noqa: E712
        },
        "wds_positive_controls": pairs_df[pairs_df["in_wds"]][
            ["WDS_J2000_id", "wds_matched_id", "source_id_A", "source_id_B", "G_A", "G_B", "rho_arcsec", "pa_deg", "pm_total", "sep_AU"]
        ].to_dict(orient="records"),
        "output_csv": str(out_csv.relative_to(ROOT_DIR)),
    }

    out_json = OUT_DIR / "gaia_dr4_double_stars_summary.json"
    out_json.write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(f"[SAVED] {out_csv} ({len(new_wds_df)} WDS-uncatalogued pairs) and {out_json}")
    print(f"[DONE] Total elapsed: {time.time() - t_start:.1f}s")


if __name__ == "__main__":
    main()
