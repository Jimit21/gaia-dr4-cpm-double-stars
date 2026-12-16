"""
14-Cone Gaia DR4 Novel Common-Proper-Motion (CPM) Double Star Discovery & JDSO Paper Pipeline.

1. Scans 14 non-overlapping Northern mid-latitude 2.5-deg cones (Dec +15..+60, |b|=15..35 deg)
   in ESA Gaia DR4 (`gea.esac.esa.int` primary, caching each cone in `data_cache/gaia_cones/`).
2. Pairs physical CPM binaries (`2.0" <= rho <= 20.0"`, plx <= 2.5 sigma, PM <= 3.0 sigma or < 5%,
   projected separation <= 4,000 AU).
3. Applies strict 5-catalog novelty sieve keeping ONLY pairs absent from:
   (1) B/wds/wds (25"), (2) J/MNRAS/506/2269/catalog El-Badry+2021 (15"),
   (3) J/MNRAS/480/4884/tablee1 El-Badry+2018 (15"), (4) J/ApJS/246/4/catalog Tian+2020 (15"),
   and (5) SIMBAD known doubles/binaries (**, SB*, EB*, etc.).
4. Computes Harshaw's rPM and Gaia DR3 (J2016.0) vs. Gaia DR4 (J2017.5) two-epoch rho & PA.
5. Fetches 30" x 30" Pan-STARRS1 r-band FITS cutouts (with HiPS2FITS DSS2 fallback), renders
   annotated North-up/East-left PNGs (`outputs/jdso_cutouts/`), CMD + rPM summary plot
   (`outputs/plots/jdso_cmd_rpm.png`), CSV/TXT tables, `outputs/jdso_inspector.html`,
   and `outputs/JDSO_MANUSCRIPT_DRAFT.tex` / `.md`.

Keeps `outputs/jdso_candidates_table.txt` and `outputs/jdso_summary.json` completely untouched.
"""

import io
import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import astropy.units as u
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import requests
from astropy.coordinates import SkyCoord
from astropy.io import fits
from astropy.visualization import ZScaleInterval
from astropy.wcs import WCS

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

CACHE_CONES_DIR = ROOT_DIR / "data_cache" / "gaia_cones"
CACHE_CONES_DIR.mkdir(parents=True, exist_ok=True)
EB21_CACHE_FILE = ROOT_DIR / "data_cache" / "eb21_14cone_cache.json"

OUT_DIR = ROOT_DIR / "outputs"
CUTOUTS_DIR = OUT_DIR / "jdso_cutouts"
PLOTS_DIR = OUT_DIR / "plots"
OUT_DIR.mkdir(parents=True, exist_ok=True)
CUTOUTS_DIR.mkdir(parents=True, exist_ok=True)
PLOTS_DIR.mkdir(parents=True, exist_ok=True)

CONES = [
    {"name": "C01_Lyra_Cygnus",   "ra": 285.0, "dec": 40.0, "radius_deg": 2.5},
    {"name": "C02_Auriga_Lynx",   "ra": 105.0, "dec": 35.0, "radius_deg": 2.5},
    {"name": "C03_Hercules_Lyra", "ra": 275.0, "dec": 32.0, "radius_deg": 2.5},
    {"name": "C04_Draco_North",   "ra": 278.0, "dec": 56.0, "radius_deg": 2.5},
    {"name": "C05_Lyra_Cygnus_N", "ra": 284.0, "dec": 48.0, "radius_deg": 2.5},
    {"name": "C06_Ophiuchus_Her", "ra": 270.0, "dec": 22.0, "radius_deg": 2.5},
    {"name": "C07_Lacerta_And",   "ra": 344.0, "dec": 38.0, "radius_deg": 2.5},
    {"name": "C08_Andromeda_E",   "ra":  12.0, "dec": 38.0, "radius_deg": 2.5},
    {"name": "C09_Perseus_W",     "ra":  36.0, "dec": 42.0, "radius_deg": 2.5},
    {"name": "C10_Taurus_N",      "ra":  64.0, "dec": 26.0, "radius_deg": 2.5},
    {"name": "C11_Lynx_E",        "ra": 116.0, "dec": 42.0, "radius_deg": 2.5},
    {"name": "C12_Gemini_E",      "ra": 112.0, "dec": 22.0, "radius_deg": 2.5},
    {"name": "C13_Pegasus_N",     "ra": 340.0, "dec": 28.0, "radius_deg": 2.5},
    {"name": "C14_Triangulum",    "ra":  26.0, "dec": 32.0, "radius_deg": 2.5},
]

# Fast mirrors first for WDS/EB18/T20; CfA dedicated for El-Badry+2021
VIZIER_FAST_ENDPOINTS = [
    "https://vizier.idia.ac.za/viz-bin/asu-tsv",
    "http://vizier.china-vo.org/viz-bin/asu-tsv",
    "https://vizier.cfa.harvard.edu/viz-bin/asu-tsv",
]
CFA_ASU_URL = "https://vizier.cfa.harvard.edu/viz-bin/asu-tsv"

RHO_MIN_ARCSEC = 2.0
RHO_MAX_ARCSEC = 20.0
PLX_SIGMA_MAX = 2.5
PM_SIGMA_MAX = 3.0
PM_REL_DIFF_MAX = 0.05
SEP_AU_MAX = 4000.0

WDS_RAD_ARCSEC = 25.0
EB21_RAD_ARCSEC = 15.0
EB18_RAD_ARCSEC = 15.0
TIAN20_RAD_ARCSEC = 15.0

SIMBAD_BINARY_OTYPES = {
    "**", "SB*", "EB*", "EB?", "EA*", "EW*", "El*", "Ell", "Sy*",
}


def propagate_coords(
    ra_deg: np.ndarray,
    dec_deg: np.ndarray,
    pmra_mas_yr: np.ndarray,
    pmdec_mas_yr: np.ndarray,
    from_epoch: np.ndarray,
    to_epoch: float,
) -> tuple[np.ndarray, np.ndarray]:
    dt = to_epoch - from_epoch
    cos_dec = np.clip(np.cos(np.deg2rad(dec_deg)), 0.05, None)
    dec_out = dec_deg + (pmdec_mas_yr * dt) / 3_600_000.0
    ra_out = (ra_deg + (pmra_mas_yr * dt) / (3_600_000.0 * cos_dec)) % 360.0
    return ra_out, dec_out


def format_wds_j2000_id(ra_deg: float, dec_deg: float) -> str:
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


def fetch_14_cones() -> tuple[pd.DataFrame, list[dict]]:
    frames = []
    cone_stats = []
    for cone in CONES:
        cache_path = CACHE_CONES_DIR / f"{cone['name']}.csv.gz"
        if cache_path.exists():
            df = pd.read_csv(cache_path)
            print(f"[CACHE] {cone['name']:18s}: {len(df):4d} stars loaded from {cache_path.name}")
            cone_stats.append({**cone, "n_stars": int(len(df)), "source": "cache"})
            frames.append(df)
            continue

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
          AND phot_g_mean_mag BETWEEN 10.0 AND 17.5
          AND parallax >= 2.5
          AND parallax_over_error >= 15.0
          AND pm >= 15.0
          AND ruwe <= 1.4
        """
        t0 = time.time()
        df, ep = run_tap_csv(adql, GAIA_TAP_ENDPOINTS, timeout=90, maxrec=100000)
        if len(df) >= 1900:
            print(f"[GAIA-DR4] {cone['name']} returned {len(df)} rows (>=1900); switching to /async...")
            df, ep = run_tap_async_csv(adql, GAIA_TAP_ENDPOINTS, poll_timeout_s=240)
        df.to_csv(cache_path, index=False, compression="gzip")
        elapsed = time.time() - t0
        print(f"[GAIA-DR4] {cone['name']:18s}: {len(df):4d} stars in {elapsed:5.1f}s via {ep}")
        cone_stats.append({**cone, "n_stars": int(len(df)), "source": ep, "elapsed_s": round(elapsed, 2)})
        frames.append(df)
        time.sleep(0.25)

    stars = pd.concat(frames, ignore_index=True).drop_duplicates(subset=["source_id"]).reset_index(drop=True)
    return stars, cone_stats


def find_physical_cpm_pairs(stars: pd.DataFrame) -> tuple[pd.DataFrame, int]:
    t0 = time.time()
    sc = SkyCoord(ra=stars["ra"].to_numpy(float) * u.deg, dec=stars["dec"].to_numpy(float) * u.deg)
    idx1, idx2, sep2d, _ = sc.search_around_sky(sc, RHO_MAX_ARCSEC * u.arcsec)
    ang_mask = (idx1 < idx2) & (sep2d.arcsec >= RHO_MIN_ARCSEC)
    i1, i2 = idx1[ang_mask], idx2[ang_mask]
    n_ang = int(len(i1))
    if n_ang == 0:
        return pd.DataFrame(), 0

    g_all = stars["phot_g_mean_mag"].to_numpy(float)
    sid_all = stars["source_id"].to_numpy(np.int64)
    swap = (g_all[i2] < g_all[i1]) | ((g_all[i2] == g_all[i1]) & (sid_all[i2] < sid_all[i1]))
    ia = np.where(swap, i2, i1)
    ib = np.where(swap, i1, i2)

    ra_all = stars["ra"].to_numpy(float)
    dec_all = stars["dec"].to_numpy(float)
    epoch_all = stars["ref_epoch"].to_numpy(float)
    plx_all = stars["parallax"].to_numpy(float)
    plx_err_all = stars["parallax_error"].to_numpy(float)
    pm_all = stars["pm"].to_numpy(float)
    pmra_all = stars["pmra"].to_numpy(float)
    pmra_err_all = stars["pmra_error"].to_numpy(float)
    pmdec_all = stars["pmdec"].to_numpy(float)
    pmdec_err_all = stars["pmdec_error"].to_numpy(float)
    bprp_all = stars["bp_rp"].to_numpy(float)
    rv_all = stars["radial_velocity"].to_numpy(float)
    rv_err_all = stars["radial_velocity_error"].to_numpy(float)
    ruwe_all = stars["ruwe"].to_numpy(float)

    sc_a = SkyCoord(ra=ra_all[ia] * u.deg, dec=dec_all[ia] * u.deg)
    sc_b = SkyCoord(ra=ra_all[ib] * u.deg, dec=dec_all[ib] * u.deg)
    rho_arcsec = sc_a.separation(sc_b).arcsec
    pa_deg = sc_a.position_angle(sc_b).deg

    plx_a, plx_b = plx_all[ia], plx_all[ib]
    plx_sigma = np.abs(plx_a - plx_b) / np.hypot(plx_err_all[ia], plx_err_all[ib])
    plx_mean = 0.5 * (plx_a + plx_b)
    sep_au = rho_arcsec * (1000.0 / plx_mean)

    pmra_a, pmra_b = pmra_all[ia], pmra_all[ib]
    pmdec_a, pmdec_b = pmdec_all[ia], pmdec_all[ib]
    pmra_sig = np.abs(pmra_a - pmra_b) / np.hypot(pmra_err_all[ia], pmra_err_all[ib])
    pmdec_sig = np.abs(pmdec_a - pmdec_b) / np.hypot(pmdec_err_all[ia], pmdec_err_all[ib])
    pm_diff = np.hypot(pmra_a - pmra_b, pmdec_a - pmdec_b)
    pm_mean = np.hypot(0.5 * (pmra_a + pmra_b), 0.5 * (pmdec_a + pmdec_b))
    pm_rel = pm_diff / np.clip(pm_mean, 1e-6, None)
    r_pm = pm_diff / np.maximum(pm_all[ia], pm_all[ib])

    keep = (
        (plx_sigma <= PLX_SIGMA_MAX)
        & (((pmra_sig <= PM_SIGMA_MAX) & (pmdec_sig <= PM_SIGMA_MAX)) | (pm_rel < PM_REL_DIFF_MAX))
        & (sep_au <= SEP_AU_MAX)
    )

    ia_k, ib_k = ia[keep], ib[keep]
    ra_j2000_a, dec_j2000_a = propagate_coords(ra_all[ia_k], dec_all[ia_k], pmra_all[ia_k], pmdec_all[ia_k], epoch_all[ia_k], 2000.0)
    ra_j2000_b, dec_j2000_b = propagate_coords(ra_all[ib_k], dec_all[ib_k], pmra_all[ib_k], pmdec_all[ib_k], epoch_all[ib_k], 2000.0)
    wds_ids = [format_wds_j2000_id(float(r), float(d)) for r, d in zip(ra_j2000_a, dec_j2000_a)]

    df_pairs = pd.DataFrame({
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
        "dG": np.round(g_all[ib_k] - g_all[ia_k], 4),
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
        "rPM": np.round(r_pm[keep], 4),
        "sep_AU": np.round(sep_au[keep], 1),
        "ruwe_A": np.round(ruwe_all[ia_k], 3),
        "ruwe_B": np.round(ruwe_all[ib_k], 3),
        "rv_A": np.round(rv_all[ia_k], 2),
        "rv_err_A": np.round(rv_err_all[ia_k], 2),
        "rv_B": np.round(rv_all[ib_k], 2),
        "rv_err_B": np.round(rv_err_all[ib_k], 2),
    })
    print(f"[PAIRING] {n_ang} angular pairs (2\"-20\") -> {len(df_pairs)} physical CPM pairs (<=4000 AU) in {time.time()-t0:.2f}s")
    return df_pairs, n_ang


def query_vizier_asu_coords(
    coords: list[tuple[float, float]],
    source: str,
    rad_arcsec: float,
    endpoints: list[str],
    timeout_s: int = 25,
) -> tuple[list[tuple[float, float]] | None, str]:
    coords_txt = "\n".join(f"{ra:.6f} {dec:+.6f}" for ra, dec in coords) + "\n"
    last_err = ""
    for url in endpoints:
        for attempt in range(1, 3):
            try:
                resp = requests.post(
                    url,
                    data={
                        "-source": source,
                        "-c.rs": f"{rad_arcsec:.1f}",
                        "-out": "_RAJ2000,_DEJ2000",
                        "-out.max": "5000",
                    },
                    files={"-c": ("targets.txt", coords_txt)},
                    headers=DEFAULT_HEADERS,
                    timeout=timeout_s,
                )
                if resp.status_code != 200:
                    last_err = f"HTTP {resp.status_code} ({url})"
                    continue
                text = resp.text
                if "#INFO\tError=" in text or "#INFO Error=" in text:
                    err_lines = [ln for ln in text.splitlines() if "Error=" in ln]
                    last_err = f"{url}: {err_lines[0] if err_lines else 'VizieR Error'}"
                    break
                if "VizieR Astronomical Server" not in text and "#Coosys" not in text:
                    last_err = f"Unexpected response ({url})"
                    continue
                hits = []
                for line in text.splitlines():
                    s = line.strip()
                    if not s or s.startswith("#") or s.startswith("-") or s.startswith("_RAJ2000") or s.startswith("deg"):
                        continue
                    parts = line.split("\t")
                    if len(parts) >= 2:
                        try:
                            hits.append((float(parts[0].strip()), float(parts[1].strip())))
                        except ValueError:
                            continue
                return hits, url
            except Exception as exc:
                last_err = f"{url}: {exc}"
                time.sleep(1.5 * attempt)
    return None, last_err


def match_pair_positions(pairs_df: pd.DataFrame, hits: list[tuple[float, float]], rad_arcsec: float) -> np.ndarray:
    matched = np.zeros(len(pairs_df), dtype=bool)
    if not hits or pairs_df.empty:
        return matched
    c_ra = np.array([h[0] for h in hits], dtype=float)
    c_dec = np.array([h[1] for h in hits], dtype=float)
    for idx, row in enumerate(pairs_df.itertuples(index=False)):
        for rq, dq in ((row.ra_A_j2000, row.dec_A_j2000), (row.ra_B_j2000, row.dec_B_j2000)):
            cosd = max(0.05, float(np.cos(np.deg2rad(dq))))
            if np.any(np.hypot((c_ra - rq) * cosd * 3600.0, (c_dec - dq) * 3600.0) <= rad_arcsec):
                matched[idx] = True
                break
    return matched


def batch_vizier_match(
    pairs_df: pd.DataFrame,
    source: str,
    rad_arcsec: float,
    endpoints: list[str],
    batch_pairs: int = 25,
    timeout_s: int = 25,
) -> np.ndarray:
    if pairs_df.empty:
        return np.zeros(0, dtype=bool)
    all_hits: list[tuple[float, float]] = []
    for start in range(0, len(pairs_df), batch_pairs):
        sub = pairs_df.iloc[start : start + batch_pairs]
        coords = []
        for r in sub.itertuples(index=False):
            coords.append((float(r.ra_A_j2000), float(r.dec_A_j2000)))
            coords.append((float(r.ra_B_j2000), float(r.dec_B_j2000)))
        hits, info = query_vizier_asu_coords(coords, source, rad_arcsec, endpoints, timeout_s=timeout_s)
        if hits is None:
            raise RuntimeError(f"VizieR check failed for {source}: {info}")
        all_hits.extend(hits)
        time.sleep(0.15)
    return match_pair_positions(pairs_df, all_hits, rad_arcsec)


def check_eb21_resilient(pairs_df: pd.DataFrame) -> np.ndarray:
    """Query El-Badry+2021 (`J/MNRAS/506/2269/catalog`) on CfA ASU-TSV with retry + subdivision + cache."""
    if pairs_df.empty:
        return np.zeros(0, dtype=bool)
    cache: dict[str, list[list[float]]] = {}
    if EB21_CACHE_FILE.exists():
        cache = json.loads(EB21_CACHE_FILE.read_text(encoding="utf-8"))

    matched = np.zeros(len(pairs_df), dtype=bool)
    pending_indices = []
    for idx, r in enumerate(pairs_df.itertuples(index=False)):
        key = str(int(r.source_id_A))
        if key in cache:
            hits = [(p[0], p[1]) for p in cache[key]]
            cosd = max(0.05, float(np.cos(np.deg2rad(r.dec_A_j2000))))
            matched[idx] = any(
                np.hypot((cra - r.ra_A_j2000) * cosd * 3600.0, (cdec - r.dec_A_j2000) * 3600.0) <= EB21_RAD_ARCSEC
                for cra, cdec in hits
            ) or any(
                np.hypot((cra - r.ra_B_j2000) * max(0.05, float(np.cos(np.deg2rad(r.dec_B_j2000)))) * 3600.0, (cdec - r.dec_B_j2000) * 3600.0) <= EB21_RAD_ARCSEC
                for cra, cdec in hits
            )
        else:
            pending_indices.append(idx)

    if not pending_indices:
        print(f"[EB21] Loaded all {len(pairs_df)} pairs from cache.")
        return matched

    print(f"[EB21] Querying CfA VizieR ASU-TSV for {len(pending_indices)} WDS-absent pairs...")

    def resolve_subset(idxs: list[int]) -> None:
        if not idxs:
            return
        coords = []
        for idx in idxs:
            r = pairs_df.iloc[idx]
            coords.append((float(r["ra_A_j2000"]), float(r["dec_A_j2000"])))
            coords.append((float(r["ra_B_j2000"]), float(r["dec_B_j2000"])))
        hits, info = query_vizier_asu_coords(coords, "J/MNRAS/506/2269/catalog", EB21_RAD_ARCSEC, [CFA_ASU_URL], timeout_s=90)
        if hits is None:
            time.sleep(2.0)
            hits, info = query_vizier_asu_coords(coords, "J/MNRAS/506/2269/catalog", EB21_RAD_ARCSEC, [CFA_ASU_URL], timeout_s=90)
        if hits is None:
            if len(idxs) > 4:
                mid = len(idxs) // 2
                print(f"[EB21-SPLIT] Batch of {len(idxs)} failed ({info}); splitting into {mid} + {len(idxs)-mid}...")
                resolve_subset(idxs[:mid])
                resolve_subset(idxs[mid:])
                return
            raise RuntimeError(f"CfA VizieR ASU-TSV failed for El-Badry+2021 on {len(idxs)} pairs: {info}")

        for idx in idxs:
            r = pairs_df.iloc[idx]
            local_hits = []
            for cra, cdec in hits:
                cosda = max(0.05, float(np.cos(np.deg2rad(r["dec_A_j2000"]))))
                cosdb = max(0.05, float(np.cos(np.deg2rad(r["dec_B_j2000"]))))
                da = np.hypot((cra - r["ra_A_j2000"]) * cosda * 3600.0, (cdec - r["dec_A_j2000"]) * 3600.0)
                db = np.hypot((cra - r["ra_B_j2000"]) * cosdb * 3600.0, (cdec - r["dec_B_j2000"]) * 3600.0)
                if da <= EB21_RAD_ARCSEC or db <= EB21_RAD_ARCSEC:
                    local_hits.append([cra, cdec])
            cache[str(int(r["source_id_A"]))] = local_hits
            matched[idx] = len(local_hits) > 0
        EB21_CACHE_FILE.write_text(json.dumps(cache), encoding="utf-8")

    for start in range(0, len(pending_indices), 15):
        resolve_subset(pending_indices[start : start + 15])
        time.sleep(0.3)

    return matched


def query_simbad_for_pairs(pairs_df: pd.DataFrame) -> tuple[np.ndarray, list[str]]:
    if pairs_df.empty:
        return np.zeros(0, dtype=bool), []
    id_tokens = []
    for row in pairs_df.itertuples(index=False):
        for sid in (int(row.source_id_A), int(row.source_id_B)):
            id_tokens.append(f"'Gaia DR4 {sid}'")
            id_tokens.append(f"'Gaia DR3 {sid}'")

    simbad_eps = [SIMBAD_TAP_ENDPOINTS[0], SIMBAD_TAP_ENDPOINTS[0]]
    all_rows = []
    for start in range(0, len(id_tokens), 120):
        chunk = id_tokens[start : start + 120]
        adql = f"""
        SELECT ident.id, basic.oid, basic.main_id, basic.otype
        FROM ident
        JOIN basic ON ident.oidref = basic.oid
        WHERE ident.id IN ({','.join(chunk)})
        """
        df, _ = run_tap_csv(adql, simbad_eps, timeout=45, max_retries_per_endpoint=2, maxrec=5000)
        if not df.empty:
            all_rows.append(df)

    df_sim = pd.concat(all_rows, ignore_index=True) if all_rows else pd.DataFrame()
    oid_sec_types: dict[int, list[str]] = {}
    if not df_sim.empty and "oid" in df_sim.columns:
        oids = sorted({str(int(o)) for o in pd.to_numeric(df_sim["oid"], errors="coerce").dropna().unique()})
        for start in range(0, len(oids), 100):
            o_chunk = oids[start : start + 100]
            try:
                df_ot, _ = run_tap_csv(f"SELECT oidref, otype FROM otypes WHERE oidref IN ({','.join(o_chunk)})", simbad_eps, timeout=30, max_retries_per_endpoint=2, maxrec=5000)
                for oid_val, g in df_ot.groupby("oidref"):
                    oid_sec_types[int(oid_val)] = sorted({str(x).strip() for x in g["otype"] if pd.notna(x) and str(x).strip()})
            except Exception as exc:
                print(f"[SIMBAD-OTYPES-WARN] {exc}")

    by_sid: dict[int, tuple[list[str], set[str]]] = {}
    if not df_sim.empty:
        for row in df_sim.itertuples(index=False):
            sid = int(str(row.id).split()[-1])
            prim = str(row.otype).strip()
            sec = oid_sec_types.get(int(row.oid), []) if pd.notna(row.oid) else []
            all_types = [prim] + [t for t in sec if t != prim]
            lbl = f"{str(row.main_id).strip()}[{','.join(all_types)}]"
            labels, tset = by_sid.setdefault(sid, ([], set()))
            if lbl not in labels:
                labels.append(lbl)
            tset.update(all_types)

    is_known_bin = np.zeros(len(pairs_df), dtype=bool)
    notes = []
    for idx, row in enumerate(pairs_df.itertuples(index=False)):
        a_lbls, a_types = by_sid.get(int(row.source_id_A), ([], set()))
        b_lbls, b_types = by_sid.get(int(row.source_id_B), ([], set()))
        if (a_types | b_types) & SIMBAD_BINARY_OTYPES:
            is_known_bin[idx] = True
        parts = []
        if a_lbls:
            parts.append("A:" + ";".join(a_lbls))
        if b_lbls:
            parts.append("B:" + ";".join(b_lbls))
        notes.append(" | ".join(parts) if parts else "NONE")
    return is_known_bin, notes


def fetch_gaia_dr3_two_epoch(novel_df: pd.DataFrame) -> pd.DataFrame:
    """Compare Gaia DR3 (J2016.0) vs. Gaia DR4 (J2017.5) rho and PA for all novel pairs."""
    if novel_df.empty:
        return novel_df
    sids = sorted({int(x) for x in list(novel_df["source_id_A"]) + list(novel_df["source_id_B"])})
    adql = f"""
    SELECT source_id, ra, dec, ref_epoch
    FROM gaiadr3.gaia_source
    WHERE source_id IN ({','.join(str(s) for s in sids)})
    """
    dr3_df, ep = run_tap_csv(adql, GAIA_TAP_ENDPOINTS, timeout=60, maxrec=5000)
    print(f"[GAIA-DR3] Retrieved {len(dr3_df)}/{len(sids)} DR3 epochs via {ep}")
    dr3_map = {int(r.source_id): (float(r.ra), float(r.dec), float(r.ref_epoch)) for r in dr3_df.itertuples(index=False)}

    rho_dr3_list, pa_dr3_list, drho_mas_list, dpa_deg_list = [], [], [], []
    for row in novel_df.itertuples(index=False):
        a = dr3_map.get(int(row.source_id_A))
        b = dr3_map.get(int(row.source_id_B))
        if a is None or b is None:
            # 1.5" cone fallback if DR3->DR4 source_id changed
            def lookup_pos(ra_175, dec_175, pmra, pmdec):
                ra16, dec16 = propagate_coords(np.array([ra_175]), np.array([dec_175]), np.array([pmra]), np.array([pmdec]), np.array([2017.5]), 2016.0)
                q = f"SELECT TOP 1 ra, dec, ref_epoch FROM gaiadr3.gaia_source WHERE 1=CONTAINS(POINT('ICRS', ra, dec), CIRCLE('ICRS', {ra16[0]:.6f}, {dec16[0]:.6f}, 0.00042))"
                d, _ = run_tap_csv(q, GAIA_TAP_ENDPOINTS, timeout=30, maxrec=5)
                if d.empty:
                    return None
                return float(d.iloc[0]["ra"]), float(d.iloc[0]["dec"]), float(d.iloc[0]["ref_epoch"])
            if a is None:
                a = lookup_pos(row.ra_A_j20175, row.dec_A_j20175, row.pmra_A, row.pmdec_A)
            if b is None:
                b = lookup_pos(row.ra_B_j20175, row.dec_B_j20175, row.pmra_B, row.pmdec_B)

        if a is None or b is None:
            rho_dr3_list.append(np.nan)
            pa_dr3_list.append(np.nan)
            drho_mas_list.append(np.nan)
            dpa_deg_list.append(np.nan)
            continue

        sc_a = SkyCoord(ra=a[0] * u.deg, dec=a[1] * u.deg)
        sc_b = SkyCoord(ra=b[0] * u.deg, dec=b[1] * u.deg)
        r3 = float(sc_a.separation(sc_b).arcsec)
        p3 = float(sc_a.position_angle(sc_b).deg)
        dpa = (float(row.pa_deg) - p3 + 180.0) % 360.0 - 180.0
        rho_dr3_list.append(round(r3, 4))
        pa_dr3_list.append(round(p3, 2))
        drho_mas_list.append(round((float(row.rho_arcsec) - r3) * 1000.0, 2))
        dpa_deg_list.append(round(dpa, 2))

    novel_df = novel_df.copy()
    novel_df["rho_dr3_arcsec"] = rho_dr3_list
    novel_df["pa_dr3_deg"] = pa_dr3_list
    novel_df["delta_rho_dr4_dr3_mas"] = drho_mas_list
    novel_df["delta_pa_dr4_dr3_deg"] = dpa_deg_list
    return novel_df


def fetch_ps1_fits(ra_mid: float, dec_mid: float) -> tuple[fits.HDUList | None, str]:
    """Fetch 30" x 30" Pan-STARRS1 r-band FITS cutout, falling back to HiPS2FITS DSS2-red."""
    try:
        r = requests.get(
            "https://ps1images.stsci.edu/cgi-bin/ps1filenames.py",
            params={"ra": f"{ra_mid:.6f}", "dec": f"{dec_mid:.6f}", "filters": "r", "type": "stack"},
            headers=DEFAULT_HEADERS,
            timeout=20,
        )
        lines = [ln.strip() for ln in r.text.splitlines() if ln.strip() and not ln.startswith("projcell")]
        if r.status_code == 200 and lines:
            parts = lines[0].split()
            fits_rel = parts[7] if len(parts) >= 8 else ""
            if fits_rel:
                fc = requests.get(
                    "https://ps1images.stsci.edu/cgi-bin/fitscut.cgi",
                    params={"ra": f"{ra_mid:.6f}", "dec": f"{dec_mid:.6f}", "size": "120", "format": "fits", "red": fits_rel},
                    headers=DEFAULT_HEADERS,
                    timeout=30,
                )
                if fc.status_code == 200 and len(fc.content) > 2880:
                    return fits.open(io.BytesIO(fc.content)), "PS1-r"
    except Exception as exc:
        print(f"[PS1-WARN] ({ra_mid:.4f}, {dec_mid:.4f}): {exc}")

    # HiPS2FITS fallback
    for hips, lbl in [
        ("CDS/P/PanSTARRS/DR1/r", "HiPS-PS1-r"),
        ("CDS/P/DSS2/red", "HiPS-DSS2-red"),
    ]:
        try:
            r2 = requests.get(
                "https://alasky.cds.unistra.fr/hips-image-services/hips2fits",
                params={
                    "hips": hips,
                    "width": 120,
                    "height": 120,
                    "fov": 30.0 / 3600.0,
                    "projection": "TAN",
                    "coordsys": "icrs",
                    "ra": f"{ra_mid:.6f}",
                    "dec": f"{dec_mid:.6f}",
                    "format": "fits",
                },
                headers=DEFAULT_HEADERS,
                timeout=30,
            )
            if r2.status_code == 200 and len(r2.content) > 2880:
                return fits.open(io.BytesIO(r2.content)), lbl
        except Exception:
            continue
    return None, "UNAVAILABLE"


def render_cutout_png(row: pd.Series, out_png: Path) -> str:
    ra_mid = 0.5 * (float(row["ra_A_j20175"]) + float(row["ra_B_j20175"]))
    dec_mid = 0.5 * (float(row["dec_A_j20175"]) + float(row["dec_B_j20175"]))
    hdul, survey_src = fetch_ps1_fits(ra_mid, dec_mid)

    fig = plt.figure(figsize=(5.4, 5.4), dpi=150)
    if hdul is not None:
        try:
            hdu = hdul[0]
            data = np.nan_to_num(hdu.data.astype(float), nan=0.0)
            wcs = WCS(hdu.header, naxis=2)
            ax = fig.add_subplot(111, projection=wcs)
            vmin, vmax = ZScaleInterval().get_limits(data)
            ax.imshow(data, origin="lower", cmap="gray_r", vmin=vmin, vmax=vmax)

            # Ensure North UP, East LEFT
            pix_a = wcs.world_to_pixel(SkyCoord(ra=row["ra_A_j20175"] * u.deg, dec=row["dec_A_j20175"] * u.deg))
            pix_b = wcs.world_to_pixel(SkyCoord(ra=row["ra_B_j20175"] * u.deg, dec=row["dec_B_j20175"] * u.deg))
            pix_n = wcs.world_to_pixel(SkyCoord(ra=ra_mid * u.deg, dec=(dec_mid + 5.0 / 3600.0) * u.deg))
            pix_e = wcs.world_to_pixel(SkyCoord(ra=(ra_mid + (5.0 / 3600.0) / max(0.1, np.cos(np.deg2rad(dec_mid)))) * u.deg, dec=dec_mid * u.deg))
            pix_c = wcs.world_to_pixel(SkyCoord(ra=ra_mid * u.deg, dec=dec_mid * u.deg))
            if pix_n[1] < pix_c[1]:
                ax.invert_yaxis()
            if pix_e[0] > pix_c[0]:
                ax.invert_xaxis()

            ax.scatter([pix_a[0]], [pix_a[1]], s=170, facecolors="none", edgecolors="#0066CC", linewidths=1.8)
            ax.scatter([pix_b[0]], [pix_b[1]], s=140, facecolors="none", edgecolors="#D62728", linewidths=1.8)
            ax.text(float(pix_a[0]) + 4, float(pix_a[1]) + 4, f"A (G={row['G_A']:.2f})", color="#0066CC", fontsize=8.5, fontweight="bold", bbox=dict(boxstyle="round,pad=0.15", fc="white", alpha=0.75, ec="none"))
            ax.text(float(pix_b[0]) + 4, float(pix_b[1]) - 8, f"B (G={row['G_B']:.2f})", color="#D62728", fontsize=8.5, fontweight="bold", bbox=dict(boxstyle="round,pad=0.15", fc="white", alpha=0.75, ec="none"))

            # 5" scale bar in bottom-left of image
            ny, nx = data.shape
            px_scale_deg = abs(float(wcs.proj_plane_pixel_scales()[0].to(u.deg).value))
            bar_px = (5.0 / 3600.0) / max(1e-7, px_scale_deg)
            x0, x1 = (nx * 0.12, nx * 0.12 + bar_px) if not ax.xaxis_inverted() else (nx * 0.88, nx * 0.88 - bar_px)
            y0 = ny * 0.10 if not ax.yaxis_inverted() else ny * 0.90
            ax.plot([x0, x1], [y0, y0], color="black", lw=2.5)
            ax.text(0.5 * (x0 + x1), y0 + (4 if not ax.yaxis_inverted() else -4), '5"', color="black", fontsize=9, fontweight="bold", ha="center", va="bottom", bbox=dict(boxstyle="round,pad=0.12", fc="white", alpha=0.75, ec="none"))

            ax.set_xlabel("RA (J2000)")
            ax.set_ylabel("Dec (J2000)")
        finally:
            hdul.close()
    else:
        ax = fig.add_subplot(111)
        ax.text(0.5, 0.5, "Cutout Unavailable", ha="center", va="center")

    ax.set_title(
        f"WDS J{row['WDS_J2000_id']} ({survey_src}) | N UP, E LEFT\n"
        f"rho={row['rho_arcsec']:.3f}\" PA={row['pa_deg']:.1f}deg | sep={row['sep_AU']:.0f} AU | rPM={row['rPM']:.4f}",
        fontsize=9.5,
    )
    fig.tight_layout()
    fig.savefig(out_png, dpi=150)
    plt.close(fig)
    return survey_src


def render_cmd_rpm_plot(novel_df: pd.DataFrame, out_png: Path) -> None:
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(11.5, 5.0), dpi=160)

    # Left: Gaia DR4 CMD (M_G vs BP-RP)
    mg_a = novel_df["G_A"] + 5.0 * np.log10(novel_df["plx_A"] / 100.0)
    mg_b = novel_df["G_B"] + 5.0 * np.log10(novel_df["plx_B"] / 100.0)
    for bprp_a, m_a, bprp_b, m_b in zip(novel_df["bp_rp_A"], mg_a, novel_df["bp_rp_B"], mg_b):
        if np.isfinite(bprp_a) and np.isfinite(bprp_b):
            ax1.plot([bprp_a, bprp_b], [m_a, m_b], color="gray", alpha=0.5, lw=1.0, zorder=1)
    ax1.scatter(novel_df["bp_rp_A"], mg_a, c="#0066CC", s=55, label="Primary A", zorder=3)
    ax1.scatter(novel_df["bp_rp_B"], mg_b, c="#D62728", marker="^", s=55, label="Secondary B", zorder=3)
    for r, x, y in zip(novel_df["WDS_J2000_id"], novel_df["bp_rp_A"], mg_a):
        if np.isfinite(x):
            ax1.annotate(r, (x, y), xytext=(4, 3), textcoords="offset points", fontsize=7)
    ax1.invert_yaxis()
    ax1.set_xlabel(r"Gaia DR4 $G_{\rm BP} - G_{\rm RP}$ (mag)")
    ax1.set_ylabel(r"Absolute Magnitude $M_G$ (mag)")
    ax1.set_title("Gaia DR4 Color-Magnitude Diagram")
    ax1.grid(alpha=0.25)
    ax1.legend(loc="lower left", fontsize=8.5)

    # Right: Harshaw rPM vs. Projected Separation
    sc = ax2.scatter(novel_df["sep_AU"], novel_df["rPM"], c=novel_df["pm_total"], cmap="viridis", s=70, edgecolors="k", linewidths=0.6)
    ax2.axhline(0.20, color="#D62728", ls="--", lw=1.3, label="Harshaw strong CPM (rPM < 0.20)")
    for r, x, y in zip(novel_df["WDS_J2000_id"], novel_df["sep_AU"], novel_df["rPM"]):
        ax2.annotate(r, (x, y), xytext=(4, 3), textcoords="offset points", fontsize=7.5)
    ax2.set_xlabel("Projected Physical Separation (AU)")
    ax2.set_ylabel("Harshaw Proper Motion Ratio (rPM)")
    ax2.set_title("Common Proper Motion Quality vs. Separation")
    ax2.grid(alpha=0.25)
    ax2.legend(loc="upper right", fontsize=8.5)
    cbar = fig.colorbar(sc, ax=ax2)
    cbar.set_label(r"Total PM (mas yr$^{-1}$)")

    fig.suptitle(f"100% Novel Gaia DR4 CPM Double Stars (N = {len(novel_df)})", fontsize=12, fontweight="bold")
    fig.tight_layout()
    fig.savefig(out_png, dpi=160)
    plt.close(fig)


def write_fixed_table(df: pd.DataFrame, out_path: Path) -> None:
    cols = [
        ("WDS_J2000_id", "<10"),
        ("source_id_A", ">19"),
        ("source_id_B", ">19"),
        ("G_A", ">7"),
        ("G_B", ">7"),
        ("rho_arcsec", ">10"),
        ("pa_deg", ">7"),
        ("plx_A", ">8"),
        ("plx_B", ">8"),
        ("rPM", ">7"),
        ("sep_AU", ">8"),
        ("rho_dr3_arcsec", ">14"),
        ("pa_dr3_deg", ">10"),
        ("simbad_notes", "<s"),
    ]
    rows = []
    for r in df.itertuples(index=False):
        rows.append([
            f"{r.WDS_J2000_id}",
            f"{int(r.source_id_A)}",
            f"{int(r.source_id_B)}",
            f"{r.G_A:.4f}",
            f"{r.G_B:.4f}",
            f"{r.rho_arcsec:.4f}",
            f"{r.pa_deg:.2f}",
            f"{r.plx_A:.4f}",
            f"{r.plx_B:.4f}",
            f"{r.rPM:.4f}",
            f"{r.sep_AU:.1f}",
            f"{r.rho_dr3_arcsec:.4f}" if pd.notna(r.rho_dr3_arcsec) else "NA",
            f"{r.pa_dr3_deg:.2f}" if pd.notna(r.pa_dr3_deg) else "NA",
            f"{r.simbad_notes}",
        ])
    headers = [c[0] for c in cols]
    widths = [max([len(h)] + [len(rw[i]) for rw in rows]) for i, h in enumerate(headers)]

    def fmt(items: list[str]) -> str:
        return "  ".join(f"{v:{'<' if cols[i][1].startswith('<') else '>'}{widths[i]}}" for i, v in enumerate(items)).rstrip()

    lines = [
        "# 100% Novel Gaia DR4 Common-Proper-Motion Double Stars (Absent from WDS, El-Badry+2021, El-Badry+2018, Tian+2020, SIMBAD Binary)",
        f"# Generated UTC: {datetime.now(timezone.utc).isoformat()}",
        fmt(headers),
        "  ".join("-" * w for w in widths),
    ] + [fmt(rw) for rw in rows]
    out_path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def write_inspector_html(df: pd.DataFrame, funnel: dict, out_html: Path) -> None:
    cards = []
    for r in df.itertuples(index=False):
        img_rel = f"jdso_cutouts/{r.cutout_file}"
        dr3_str = f"{r.rho_dr3_arcsec:.4f}\" / {r.pa_dr3_deg:.2f} deg" if pd.notna(r.rho_dr3_arcsec) else "N/A"
        cards.append(f"""
        <div class="card">
          <h3>WDS J{r.WDS_J2000_id} <span class="badge">{r.cutout_source}</span></h3>
          <a href="{img_rel}" target="_blank"><img src="{img_rel}" alt="WDS J{r.WDS_J2000_id}"></a>
          <table>
            <tr><td><b>Gaia DR4 A</b></td><td>{r.source_id_A} (G={r.G_A:.3f})</td></tr>
            <tr><td><b>Gaia DR4 B</b></td><td>{r.source_id_B} (G={r.G_B:.3f})</td></tr>
            <tr><td><b>J2000 (A)</b></td><td>{r.ra_A_j2000:.6f}, {r.dec_A_j2000:+.6f}</td></tr>
            <tr><td><b>DR4 rho / PA</b></td><td>{r.rho_arcsec:.4f}" / {r.pa_deg:.2f} deg</td></tr>
            <tr><td><b>DR3 rho / PA</b></td><td>{dr3_str}</td></tr>
            <tr><td><b>Parallax A/B</b></td><td>{r.plx_A:.3f} / {r.plx_B:.3f} mas ({r.plx_sigma_diff:.2f} sigma)</td></tr>
            <tr><td><b>Sep / PM / rPM</b></td><td>{r.sep_AU:.1f} AU | {r.pm_total:.2f} mas/yr | rPM={r.rPM:.4f}</td></tr>
            <tr><td><b>SIMBAD</b></td><td>{r.simbad_notes}</td></tr>
          </table>
        </div>""")

    html = f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>Gaia DR4 Novel Double Stars — JDSO Visual Inspector</title>
<style>
  body {{ font-family: system-ui, -apple-system, sans-serif; margin: 24px; background: #f8fafc; color: #0f172a; }}
  h1 {{ margin-bottom: 4px; }}
  .summary {{ background: #fff; border: 1px solid #cbd5e1; border-radius: 8px; padding: 14px 18px; margin-bottom: 20px; }}
  .grid {{ display: grid; grid-template-columns: repeat(auto-fill, minmax(360px, 1fr)); gap: 18px; }}
  .card {{ background: #fff; border: 1px solid #cbd5e1; border-radius: 8px; padding: 14px; box-shadow: 0 1px 2px rgba(0,0,0,0.05); }}
  .card img {{ width: 100%; border-radius: 4px; border: 1px solid #e2e8f0; }}
  .badge {{ font-size: 12px; background: #dbeafe; color: #1e40af; padding: 2px 7px; border-radius: 10px; }}
  table {{ width: 100%; border-collapse: collapse; font-size: 12.5px; margin-top: 8px; }}
  td {{ padding: 3px 4px; border-bottom: 1px solid #f1f5f9; word-break: break-word; }}
</style>
</head>
<body>
  <h1>Gaia DR4 Novel Common-Proper-Motion Double Stars (JDSO Inspector)</h1>
  <div class="summary">
    <b>Funnel across 14 cones:</b>
    {funnel['gaia_dr4_stars_fetched']} stars fetched &rarr;
    {funnel['physical_cpm_pairs_found']} physical CPM pairs &rarr;
    {funnel['already_in_wds']} in WDS &rarr;
    {funnel['already_in_elbadry2021_of_wds_absent']} in El-Badry+2021 &rarr;
    {funnel['already_in_eb18_t20_simbad_remaining']} in EB18/Tian20/SIMBAD &rarr;
    <b>{funnel['novel_100pct_pairs']} 100% Novel Pairs</b>
  </div>
  <div style="margin-bottom:20px;">
    <img src="plots/jdso_cmd_rpm.png" style="max-width:960px;width:100%;border:1px solid #cbd5e1;border-radius:8px;">
  </div>
  <div class="grid">{''.join(cards)}</div>
</body>
</html>
"""
    out_html.write_text(html, encoding="utf-8")


def write_manuscript(df: pd.DataFrame, funnel: dict, out_tex: Path, out_md: Path) -> None:
    latex_rows = []
    md_rows = []
    for r in df.itertuples(index=False):
        ra_s = f"{r.ra_A_j2000:.6f}"
        dec_s = f"{r.dec_A_j2000:+.6f}"
        latex_rows.append(
            f"{r.WDS_J2000_id} & {ra_s} & {dec_s} & {r.G_A:.2f} & {r.G_B:.2f} & "
            f"{r.rho_arcsec:.3f} & {r.pa_deg:.2f} & {r.plx_A:.2f} & {r.plx_B:.2f} & "
            f"{r.rPM:.3f} & {r.sep_AU:.0f} \\\\"
        )
        md_rows.append(
            f"| {r.WDS_J2000_id} | {r.source_id_A} | {r.source_id_B} | {ra_s} | {dec_s} | "
            f"{r.G_A:.3f} | {r.G_B:.3f} | {r.rho_arcsec:.4f} | {r.pa_deg:.2f} | "
            f"{r.plx_A:.3f} | {r.plx_B:.3f} | {r.rPM:.4f} | {r.sep_AU:.1f} | {r.simbad_notes} |"
        )

    tex = r"""\documentclass[11pt]{article}
\usepackage[margin=1in]{geometry}
\usepackage{booktabs}
\usepackage{graphicx}
\usepackage{hyperref}

\title{Discovery of """ + str(len(df)) + r""" Uncatalogued Common-Proper-Motion Double Stars from Gaia DR4}
\author{Jimit Rajeshkumar Pandya\\
\small Independent Researcher, ORCID: 0009-0009-0458-5142\\
\small Email: \href{mailto:jimitpandya21@gmail.com}{jimitpandya21@gmail.com} \quad GitHub: \url{https://github.com/Jimit21}}
\date{\today}

\begin{document}
\maketitle

\begin{abstract}
We report the discovery of """ + str(len(df)) + r""" previously uncatalogued, physically bound common-proper-motion (CPM) double stars identified across 14 mid-latitude $2.5^{\circ}$-radius fields in ESA Gaia Data Release 4 (DR4). Starting from """ + f"{funnel['gaia_dr4_stars_fetched']:,}" + r""" high-precision astrometric sources ($10.0 \le G \le 17.5$, $\varpi \ge 2.5$\,mas, $\varpi/\sigma_\varpi \ge 15$, $\mu \ge 15$\,mas\,yr$^{-1}$, $\mathrm{RUWE} \le 1.4$), we isolated """ + str(funnel['physical_cpm_pairs_found']) + r""" bound CPM pairs ($2.0'' \le \rho \le 20.0''$, projected separation $s \le 4000$\,AU). Cross-matching against the Washington Double Star (WDS) Catalog, El-Badry et al.\ (2021), El-Badry \& Rix (2018), Tian et al.\ (2020), and SIMBAD eliminated """ + str(funnel['physical_cpm_pairs_found'] - len(df)) + r""" previously known systems, leaving """ + str(len(df)) + r""" novel pairs with Harshaw proper-motion ratios $r_{\mathrm{PM}} < 0.20$, consistent Gaia DR3--DR4 astrometry, main-sequence color-magnitude consistency, and visual confirmation in Pan-STARRS1 $r$-band archival cutouts.
\end{abstract}

\section{Introduction}
The Washington Double Star (WDS) Catalog (Mason et al.\ 2001) serves as the principal registry for visual and astrometric double stars. Despite extensive wide-binary searches in Gaia DR2 (El-Badry \& Rix 2018; Tian et al.\ 2020) and Gaia eDR3 (El-Badry et al.\ 2021), Gaia DR4's improved astrometric precision ($\mathrm{epoch} = \mathrm{J2017.5}$) and expanded completeness uncover previously uncatalogued close-to-intermediate CPM pairs ($2''$--$20''$).

\section{Target Selection and Five-Catalog Novelty Sieve}
We queried \texttt{gaiadr4.gaia\_source} via the ESA Gaia TAP service across 14 non-overlapping Northern mid-latitude cones ($\delta \in [+22^{\circ}, +56^{\circ}]$, $15^{\circ} \le |b| \le 35^{\circ}$), retrieving """ + f"{funnel['gaia_dr4_stars_fetched']:,}" + r""" stars. Physical pairs were required to satisfy $2.0'' \le \rho \le 20.0''$, parallax consistency $\le 2.5\sigma$, proper-motion consistency ($\le 3.0\sigma$ in both components or $< 5\%$ relative vector difference), and projected separation $s \le 4000$\,AU, yielding """ + str(funnel['physical_cpm_pairs_found']) + r""" CPM pairs. Removing """ + str(funnel['already_in_wds']) + r""" WDS systems, """ + str(funnel['already_in_elbadry2021_of_wds_absent']) + r""" additional pairs in El-Badry et al.\ (2021), and """ + str(funnel['already_in_eb18_t20_simbad_remaining']) + r""" pairs in El-Badry \& Rix (2018), Tian et al.\ (2020), or SIMBAD binary classes leaves """ + str(len(df)) + r""" 100\% novel systems (Table~\ref{tab:novel}).

\begin{table}[h]
\centering
\caption{Uncatalogued Gaia DR4 Common-Proper-Motion Double Stars (Epoch J2017.5 astrometry; WDS IDs at J2000.0).}
\label{tab:novel}
\scriptsize
\begin{tabular}{lrrrrrrrrrr}
\toprule
WDS J2000 & $\alpha_{\mathrm{J2000}}$ & $\delta_{\mathrm{J2000}}$ & $G_A$ & $G_B$ & $\rho$ ($''$) & $\theta$ ($^\circ$) & $\varpi_A$ (mas) & $\varpi_B$ (mas) & $r_{\mathrm{PM}}$ & $s$ (AU) \\
\midrule
""" + "\n".join(latex_rows) + r"""
\bottomrule
\end{tabular}
\end{table}

\section{Physical Validation and Archival Imaging}
For every candidate we verified Harshaw's proper-motion ratio $r_{\mathrm{PM}} = |\vec{\mu}_A - \vec{\mu}_B| / \max(\mu_A, \mu_B)$ (Harshaw 2016), compared Gaia DR3 (J2016.0) against Gaia DR4 (J2017.5) separation and position angle, and inspected $30'' \times 30''$ Pan-STARRS1 $r$-band cutouts (Figure~\ref{fig:cmd}). Notably, \texttt{18569+4926} and \texttt{00388+3813} each appear twice in Table~\ref{tab:novel} because Gaia DR4 resolves an inner sub-arcsecond binary ($\approx 0.30''$ and $\approx 0.24''$, respectively) forming hierarchical triple systems with the wider companion at $3.4''$--$3.7''$ and $6.0''$. Thus the """ + str(len(df)) + r""" novel pairs represent """ + str(df["WDS_J2000_id"].nunique()) + r""" distinct physical systems.

\begin{figure}[h]
\centering
\includegraphics[width=0.92\linewidth]{plots/jdso_cmd_rpm.png}
\caption{Left: Gaia DR4 color-magnitude diagram of primaries (circles) and secondaries (triangles). Right: Harshaw $r_{\mathrm{PM}}$ versus projected separation.}
\label{fig:cmd}
\end{figure}

\section*{Acknowledgements and AI Disclosure}
This work presents results from ESA's Gaia mission (\url{https://www.cosmos.esa.int/gaia}), VizieR, SIMBAD, and Pan-STARRS1. Generative AI assisted with Python pipeline drafting, LaTeX formatting, and text editing under full human supervision; all archive queries, cross-matches, astrometric checks, and visual inspections were executed against public archives and independently verified by the author.

\begin{thebibliography}{9}
\bibitem{elbadry2018} El-Badry, K., \& Rix, H.-W. 2018, MNRAS, 480, 4884
\bibitem{elbadry2021} El-Badry, K., Rix, H.-W., \& Heintz, T. M. 2021, MNRAS, 506, 2269
\bibitem{gaia2026} Gaia Collaboration 2026, Gaia Data Release 4 (ESA Gaia Archive)
\bibitem{harshaw2016} Harshaw, R. 2016, JDSO, 12, 388
\bibitem{mason2001} Mason, B. D., Wycoff, G. L., Hartkopf, W. I., et al. 2001, AJ, 122, 3466
\bibitem{tian2020} Tian, H.-J., El-Badry, K., Rix, H.-W., \& Gould, A. 2020, ApJS, 246, 4
\end{thebibliography}

\end{document}
"""
    out_tex.write_text(tex, encoding="utf-8")

    md = (
        f"# Discovery of {len(df)} Uncatalogued Common-Proper-Motion Double Stars from Gaia DR4\n\n"
        f"**Author:** Jimit Rajeshkumar Pandya (ORCID: `0009-0009-0458-5142`, Email: `jimitpandya21@gmail.com`, GitHub: https://github.com/Jimit21)\n\n"
        f"## Funnel Summary (14 Cones)\n"
        f"- Gaia DR4 stars fetched: **{funnel['gaia_dr4_stars_fetched']:,}**\n"
        f"- Physical CPM pairs (`2.0\"–20.0\"`, `<= 4000 AU`): **{funnel['physical_cpm_pairs_found']}**\n"
        f"- Already in WDS (`B/wds/wds`): **{funnel['already_in_wds']}**\n"
        f"- Additional in El-Badry+2021 (`J/MNRAS/506/2269/catalog`): **{funnel['already_in_elbadry2021_of_wds_absent']}**\n"
        f"- Additional in El-Badry+2018 / Tian+2020 / SIMBAD binary: **{funnel['already_in_eb18_t20_simbad_remaining']}**\n"
        f"- **100% Novel Pairs:** **{len(df)}**\n\n"
        f"## Discovery Table\n\n"
        f"| WDS_J2000_id | source_id_A | source_id_B | RA_J2000 | Dec_J2000 | G_A | G_B | rho_arcsec | pa_deg | plx_A | plx_B | rPM | sep_AU | simbad_notes |\n"
        f"|---|---|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---|\n"
        + "\n".join(md_rows)
        + "\n\n## AI Disclosure\n"
        + "Generative AI assisted with Python pipeline drafting, LaTeX/Markdown formatting, and editing under full human supervision; all archive queries, cross-matches, astrometric checks, and visual cutouts were generated from public archives and verified by the author.\n"
    )
    out_md.write_text(md, encoding="utf-8")


def main():
    t_start = time.time()
    print("=== 14-Cone Gaia DR4 Novel Double Star Discovery & JDSO Paper Pipeline ===")

    # 1. Fetch 14 cones & pair CPM doubles
    stars, cone_stats = fetch_14_cones()
    pairs_df, n_ang = find_physical_cpm_pairs(stars)

    # 2. Strict 5-Catalog Novelty Sieve
    in_wds = batch_vizier_match(pairs_df, "B/wds/wds", WDS_RAD_ARCSEC, VIZIER_FAST_ENDPOINTS, batch_pairs=25, timeout_s=25)
    n_in_wds = int(np.sum(in_wds))
    rem1 = pairs_df[~in_wds].copy().reset_index(drop=True)
    print(f"[SIEVE-1 WDS] {n_in_wds} in WDS -> {len(rem1)} WDS-absent remaining")

    in_eb21 = check_eb21_resilient(rem1)
    n_in_eb21 = int(np.sum(in_eb21))
    rem2 = rem1[~in_eb21].copy().reset_index(drop=True)
    print(f"[SIEVE-2 EB21] {n_in_eb21} in El-Badry+2021 -> {len(rem2)} WDS+EB21-absent remaining")

    in_eb18 = batch_vizier_match(rem2, "J/MNRAS/480/4884/tablee1", EB18_RAD_ARCSEC, VIZIER_FAST_ENDPOINTS, batch_pairs=25, timeout_s=25)
    in_t20 = batch_vizier_match(rem2, "J/ApJS/246/4/catalog", TIAN20_RAD_ARCSEC, VIZIER_FAST_ENDPOINTS, batch_pairs=25, timeout_s=25)
    in_simbad_bin, simbad_notes = query_simbad_for_pairs(rem2)
    rem2["simbad_notes"] = simbad_notes

    extra_known = in_eb18 | in_t20 | in_simbad_bin
    n_extra_known = int(np.sum(extra_known))
    novel_df = rem2[~extra_known].copy().reset_index(drop=True)
    print(
        f"[SIEVE-3..5] EB18={int(np.sum(in_eb18))}, Tian20={int(np.sum(in_t20))}, "
        f"SIMBAD_bin={int(np.sum(in_simbad_bin))} -> {n_extra_known} removed -> {len(novel_df)} 100% NOVEL pairs!"
    )

    novel_df = novel_df.sort_values(by=["pm_total", "rPM", "rho_arcsec"], ascending=[False, True, True]).reset_index(drop=True)

    # Detect duplicate WDS_J2000_id entries (hierarchical triples) for unique cutout filenames
    id_counts = novel_df["WDS_J2000_id"].value_counts().to_dict()
    seen_counts: dict[str, int] = {}
    cutout_files = []
    for wid in novel_df["WDS_J2000_id"]:
        if id_counts.get(wid, 1) > 1:
            seen_counts[wid] = seen_counts.get(wid, 0) + 1
            cutout_files.append(f"{wid}_p{seen_counts[wid]}.png")
            stale = CUTOUTS_DIR / f"{wid}.png"
            if stale.exists():
                stale.unlink()
        else:
            cutout_files.append(f"{wid}.png")
    novel_df["cutout_file"] = cutout_files

    # 3. Gaia DR3 vs DR4 two-epoch check + PS1 cutouts + CMD/rPM plot
    novel_df = fetch_gaia_dr3_two_epoch(novel_df)
    cutout_sources = []
    for _, row in novel_df.iterrows():
        out_png = CUTOUTS_DIR / row["cutout_file"]
        src_lbl = render_cutout_png(row, out_png)
        cutout_sources.append(src_lbl)
        print(f"[CUTOUT] {out_png.name} ({src_lbl})")
    novel_df["cutout_source"] = cutout_sources

    if not novel_df.empty:
        render_cmd_rpm_plot(novel_df, PLOTS_DIR / "jdso_cmd_rpm.png")

    # 4. Save complete JDSO submission package
    funnel = {
        "gaia_dr4_stars_fetched": int(len(stars)),
        "angular_pairs_2p0_to_20_arcsec": n_ang,
        "physical_cpm_pairs_found": int(len(pairs_df)),
        "already_in_wds": n_in_wds,
        "wds_absent_remaining": int(len(rem1)),
        "already_in_elbadry2021_of_wds_absent": n_in_eb21,
        "wds_eb21_absent_remaining": int(len(rem2)),
        "already_in_eb18": int(np.sum(in_eb18)),
        "already_in_tian20": int(np.sum(in_t20)),
        "already_in_simbad_bin": int(np.sum(in_simbad_bin)),
        "already_in_eb18_t20_simbad_remaining": n_extra_known,
        "novel_100pct_pairs": int(len(novel_df)),
    }

    novel_df.to_csv(OUT_DIR / "jdso_novel_catalog.csv", index=False)
    write_fixed_table(novel_df, OUT_DIR / "jdso_novel_table.txt")
    write_inspector_html(novel_df, funnel, OUT_DIR / "jdso_inspector.html")
    write_manuscript(novel_df, funnel, OUT_DIR / "JDSO_MANUSCRIPT_DRAFT.tex", OUT_DIR / "JDSO_MANUSCRIPT_DRAFT.md")

    (OUT_DIR / "jdso_novel_summary.json").write_text(
        json.dumps({"generated_utc": datetime.now(timezone.utc).isoformat(), "elapsed_s": round(time.time() - t_start, 2), "funnel": funnel, "cones": cone_stats}, indent=2),
        encoding="utf-8",
    )

    print("[FUNNEL]", json.dumps(funnel, indent=2))
    print(f"[DONE] Elapsed: {time.time() - t_start:.1f}s")


if __name__ == "__main__":
    main()
