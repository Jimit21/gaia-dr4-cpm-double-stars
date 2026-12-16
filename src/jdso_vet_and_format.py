"""
Vet the 18 WDS-uncatalogued Gaia DR4 CPM double stars against El-Badry+2021
(`J/MNRAS/506/2269/catalog`) and SIMBAD (`ident` + `basic` + `otypes`),
rank into `PRIMARY_JDSO` vs `SECONDARY_CHECK`, and generate:
  - `outputs/jdso_candidates_table.txt`
  - `outputs/jdso_summary.json`

Leaves `src/gaia_dr4_double_stars.py`, `outputs/gaia_dr4_new_double_stars.csv`,
and `outputs/gaia_dr4_double_stars_summary.json` completely untouched.
"""

import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd
import requests

ROOT_DIR = Path(__file__).resolve().parent.parent
SRC_DIR = Path(__file__).resolve().parent
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from tap_utils import DEFAULT_HEADERS, SIMBAD_TAP_ENDPOINTS, VIZIER_TAP_ENDPOINTS, run_tap_csv

OUT_DIR = ROOT_DIR / "outputs"
IN_CSV = OUT_DIR / "gaia_dr4_new_double_stars.csv"
OUT_TXT = OUT_DIR / "jdso_candidates_table.txt"
OUT_JSON = OUT_DIR / "jdso_summary.json"

CFA_ASU_URL = "https://vizier.cfa.harvard.edu/viz-bin/asu-tsv"
EB21_TABLE = "J/MNRAS/506/2269/catalog"
EB21_RAD_ARCSEC = 15.0  # ~0.0042 deg


def check_tapvizier_eb21(pairs_df: pd.DataFrame) -> tuple[dict[int, str], str] | None:
    """Quick health-checked query against TAPVizieR; returns None if unreachable."""
    rad_deg = 0.0042
    test_row = pairs_df.iloc[0]
    probe_adql = (
        f'SELECT TOP 1 RAJ2000, DEJ2000 FROM "{EB21_TABLE}" '
        f"WHERE 1=CONTAINS(POINT('ICRS', RAJ2000, DEJ2000), "
        f"CIRCLE('ICRS', {test_row['ra_A_j2000']:.6f}, {test_row['dec_A_j2000']:.6f}, {rad_deg}))"
    )
    try:
        _, _ = run_tap_csv(probe_adql, VIZIER_TAP_ENDPOINTS, timeout=6, max_retries_per_endpoint=1, maxrec=5)
    except Exception as exc:
        print(f"[TAPVIZIER] Unreachable ({exc}); skipping TAPVizieR.")
        return None

    statuses: dict[int, str] = {}
    for row in pairs_df.itertuples(index=False):
        adql = (
            f'SELECT RAJ2000, DEJ2000 FROM "{EB21_TABLE}" '
            f"WHERE 1=CONTAINS(POINT('ICRS', RAJ2000, DEJ2000), "
            f"CIRCLE('ICRS', {row.ra_A_j2000:.6f}, {row.dec_A_j2000:.6f}, {rad_deg}))"
        )
        try:
            df, _ = run_tap_csv(adql, VIZIER_TAP_ENDPOINTS, timeout=30, max_retries_per_endpoint=1, maxrec=50)
            statuses[int(row.source_id_A)] = "YES" if not df.empty else "NO"
        except Exception as exc:
            print(f"[TAPVIZIER-WARN] {row.source_id_A} failed: {exc}")
            statuses[int(row.source_id_A)] = "UNAVAILABLE"
    return statuses, VIZIER_TAP_ENDPOINTS[0]


def parse_asu_tsv_coords(text: str) -> list[tuple[float, float]]:
    coords = []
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
        if len(parts) >= 2:
            try:
                coords.append((float(parts[0].strip()), float(parts[1].strip())))
            except ValueError:
                continue
    return coords


def check_cfa_asu_eb21(pairs_df: pd.DataFrame) -> tuple[dict[int, str], str]:
    """
    Query CfA VizieR ASU-TSV (`timeout=90`) for `J/MNRAS/506/2269/catalog`
    using 15" cones around each primary `source_id_A`.
    Retries the batch POST up to 3 times, then falls back to 3 sub-batches of 6.
    """
    statuses: dict[int, str] = {int(r.source_id_A): "UNAVAILABLE" for r in pairs_df.itertuples(index=False)}
    last_diag = ""

    def run_batch(sub_df: pd.DataFrame) -> list[tuple[float, float]] | None:
        nonlocal last_diag
        coords_txt = "\n".join(f"{r.ra_A_j2000:.6f} {r.dec_A_j2000:+.6f}" for r in sub_df.itertuples(index=False)) + "\n"
        try:
            resp = requests.post(
                CFA_ASU_URL,
                data={
                    "-source": EB21_TABLE,
                    "-c.rs": f"{EB21_RAD_ARCSEC:.1f}",
                    "-out": "_RAJ2000,_DEJ2000",
                    "-out.max": "500",
                },
                files={"-c": ("targets.txt", coords_txt)},
                headers=DEFAULT_HEADERS,
                timeout=90,
            )
            if resp.status_code == 200 and "#INFO\tError=" not in resp.text and "#INFO Error=" not in resp.text:
                if "VizieR Astronomical Server" in resp.text or "#Coosys" in resp.text:
                    return parse_asu_tsv_coords(resp.text)
            err_lines = [ln for ln in resp.text.splitlines() if "Error=" in ln]
            last_diag = f"HTTP {resp.status_code}" + (f" ({err_lines[0].strip()})" if err_lines else "")
        except Exception as exc:
            last_diag = str(exc)
        return None

    for attempt in range(1, 4):
        hits = run_batch(pairs_df)
        if hits is not None:
            for row in pairs_df.itertuples(index=False):
                cosd = max(0.05, float(np.cos(np.deg2rad(row.dec_A_j2000))))
                found = any(
                    np.hypot((cra - row.ra_A_j2000) * cosd * 3600.0, (cdec - row.dec_A_j2000) * 3600.0)
                    <= EB21_RAD_ARCSEC
                    for cra, cdec in hits
                )
                statuses[int(row.source_id_A)] = "YES" if found else "NO"
            return statuses, f"CfA ASU-TSV batch POST (attempt {attempt}, HTTP 200, {len(hits)} raw hits)"
        print(f"[EB21-RETRY] CfA batch attempt {attempt} failed ({last_diag}); sleeping 3s...")
        time.sleep(3)

    # Fallback: 3 sub-batches of 6 pairs
    resolved_any = False
    for start in range(0, len(pairs_df), 6):
        sub_df = pairs_df.iloc[start : start + 6]
        hits = run_batch(sub_df)
        if hits is None:
            time.sleep(2)
            hits = run_batch(sub_df)
        if hits is not None:
            resolved_any = True
            for row in sub_df.itertuples(index=False):
                cosd = max(0.05, float(np.cos(np.deg2rad(row.dec_A_j2000))))
                found = any(
                    np.hypot((cra - row.ra_A_j2000) * cosd * 3600.0, (cdec - row.dec_A_j2000) * 3600.0)
                    <= EB21_RAD_ARCSEC
                    for cra, cdec in hits
                )
                statuses[int(row.source_id_A)] = "YES" if found else "NO"

    if resolved_any:
        return statuses, f"CfA ASU-TSV sub-batches (last_diag={last_diag})"
    return statuses, f"CfA ASU-TSV unavailable ({last_diag})"


def query_simbad_for_pairs(pairs_df: pd.DataFrame) -> tuple[dict[int, dict], str]:
    """Query SIMBAD (`ident` + `basic`, then `otypes` for matched oids) for both A and B."""
    id_tokens = []
    for row in pairs_df.itertuples(index=False):
        for sid in (int(row.source_id_A), int(row.source_id_B)):
            id_tokens.append(f"'Gaia DR4 {sid}'")
            id_tokens.append(f"'Gaia DR3 {sid}'")

    simbad_cfa_first = [SIMBAD_TAP_ENDPOINTS[0], SIMBAD_TAP_ENDPOINTS[0], SIMBAD_TAP_ENDPOINTS[1]]
    adql = f"""
    SELECT ident.id, basic.oid, basic.main_id, basic.otype
    FROM ident
    JOIN basic ON ident.oidref = basic.oid
    WHERE ident.id IN ({','.join(id_tokens)})
    """
    df, endpoint = run_tap_csv(adql, simbad_cfa_first, timeout=45, max_retries_per_endpoint=2, maxrec=5000)

    oid_sec_types: dict[int, list[str]] = {}
    if not df.empty and "oid" in df.columns:
        oids = sorted({str(int(o)) for o in pd.to_numeric(df["oid"], errors="coerce").dropna().unique()})
        if oids:
            q_ot = f"SELECT oidref, otype FROM otypes WHERE oidref IN ({','.join(oids)})"
            try:
                df_ot, _ = run_tap_csv(q_ot, simbad_cfa_first, timeout=30, max_retries_per_endpoint=2, maxrec=5000)
                for oid_val, g in df_ot.groupby("oidref"):
                    oid_sec_types[int(oid_val)] = sorted({str(x).strip() for x in g["otype"] if pd.notna(x) and str(x).strip()})
            except Exception as exc:
                print(f"[SIMBAD-OTYPES-WARN] otypes lookup failed ({exc}); using primary basic.otype only.")

    by_sid: dict[int, list[str]] = {}
    if not df.empty:
        for row in df.itertuples(index=False):
            sid = int(str(row.id).split()[-1])
            prim = str(row.otype).strip()
            sec = oid_sec_types.get(int(row.oid), []) if pd.notna(row.oid) else []
            all_types = [prim] + [t for t in sec if t != prim]
            label = f"{str(row.main_id).strip()}[{','.join(all_types)}]"
            by_sid.setdefault(sid, []).append(label)

    # Also run a tight 5" cone query on basic for stars missing from Gaia DR3/DR4 ident
    missing_coords = []
    for row in pairs_df.itertuples(index=False):
        if int(row.source_id_A) not in by_sid:
            missing_coords.append((int(row.source_id_A), float(row.ra_A_j2000), float(row.dec_A_j2000)))
        if int(row.source_id_B) not in by_sid:
            missing_coords.append((int(row.source_id_B), float(row.ra_B_j2000), float(row.dec_B_j2000)))

    if missing_coords:
        rad_deg = 5.0 / 3600.0
        for start in range(0, len(missing_coords), 8):
            chunk = missing_coords[start : start + 8]
            clauses = [
                f"1=CONTAINS(POINT('ICRS', ra, dec), CIRCLE('ICRS', {ra:.6f}, {dec:.6f}, {rad_deg:.6f}))"
                for _, ra, dec in chunk
            ]
            q2 = "SELECT main_id, otype, ra, dec FROM basic WHERE " + " OR ".join(clauses)
            try:
                df2, _ = run_tap_csv(q2, [SIMBAD_TAP_ENDPOINTS[0]], timeout=12, max_retries_per_endpoint=1, maxrec=500)
                if not df2.empty:
                    s_ra = pd.to_numeric(df2["ra"], errors="coerce").to_numpy(float)
                    s_dec = pd.to_numeric(df2["dec"], errors="coerce").to_numpy(float)
                    for sid, ra, dec in chunk:
                        cosd = max(0.05, float(np.cos(np.deg2rad(dec))))
                        dist = np.hypot((s_ra - ra) * cosd * 3600.0, (s_dec - dec) * 3600.0)
                        hits = df2.iloc[np.where(dist <= 5.0)[0]]
                        for hr in hits.itertuples(index=False):
                            by_sid.setdefault(sid, []).append(f"{str(hr.main_id).strip()}[{str(hr.otype).strip()}]")
            except Exception as exc:
                print(f"[SIMBAD-POS-WARN] Batch {start} failed: {exc}")

    pair_notes: dict[int, dict] = {}
    binary_var_codes = {"**", "SB*", "EB*", "EB?", "EA*", "EW*", "El*", "BY*", "Er*", "V*", "V*?", "Ro*", "RotV*", "Fl*", "UV*"}
    for row in pairs_df.itertuples(index=False):
        a_hits = sorted(set(by_sid.get(int(row.source_id_A), [])))
        b_hits = sorted(set(by_sid.get(int(row.source_id_B), [])))
        parts = []
        if a_hits:
            parts.append("A:" + ";".join(a_hits))
        if b_hits:
            parts.append("B:" + ";".join(b_hits))
        note = " | ".join(parts) if parts else "NONE"

        flagged = False
        for h_str in a_hits + b_hits:
            inside = h_str[h_str.find("[") + 1 : h_str.find("]")] if "[" in h_str else ""
            tokens = {t.strip() for t in inside.split(",") if t.strip()}
            if tokens & binary_var_codes:
                flagged = True
        pair_notes[int(row.source_id_A)] = {
            "note": note,
            "has_binary_or_var_flag": flagged,
            "in_simbad": bool(a_hits or b_hits),
        }
    return pair_notes, endpoint


def format_eb18_tian20(in_eb18: bool, in_tian20: bool) -> str:
    if in_eb18 and in_tian20:
        return "EB18+T20"
    if in_eb18:
        return "EB18"
    if in_tian20:
        return "T20"
    return "NONE"


def write_fixed_width_table(df: pd.DataFrame, out_path: Path) -> None:
    cols = [
        ("WDS_J2000_id", "<10"),
        ("RA_J2000", ">11"),
        ("Dec_J2000", ">11"),
        ("rho_arcsec", ">10"),
        ("pa_deg", ">7"),
        ("G_A", ">7"),
        ("G_B", ">7"),
        ("dG", ">6"),
        ("plx_A", ">8"),
        ("plx_B", ">8"),
        ("pmra_A", ">8"),
        ("pmdec_A", ">8"),
        ("pmra_B", ">8"),
        ("pmdec_B", ">8"),
        ("sep_AU", ">8"),
        ("in_elbadry2021", "<13"),
        ("in_eb18_tian20", "<14"),
        ("priority_tier", "<15"),
        ("simbad_notes", "<s"),
    ]

    headers = [c[0] for c in cols]
    formatted_rows = []
    for row in df.itertuples(index=False):
        vals = [
            f"{row.WDS_J2000_id}",
            f"{row.RA_J2000:.7f}",
            f"{row.Dec_J2000:+.7f}",
            f"{row.rho_arcsec:.4f}",
            f"{row.pa_deg:.2f}",
            f"{row.G_A:.4f}",
            f"{row.G_B:.4f}",
            f"{row.dG:.4f}",
            f"{row.plx_A:.4f}",
            f"{row.plx_B:.4f}",
            f"{row.pmra_A:.3f}",
            f"{row.pmdec_A:.3f}",
            f"{row.pmra_B:.3f}",
            f"{row.pmdec_B:.3f}",
            f"{row.sep_AU:.1f}",
            f"{row.in_elbadry2021}",
            f"{row.in_eb18_tian20}",
            f"{row.priority_tier}",
            f"{row.simbad_notes}",
        ]
        formatted_rows.append(vals)

    widths = []
    for idx, (h, _) in enumerate(cols):
        max_w = max([len(h)] + [len(r[idx]) for r in formatted_rows])
        widths.append(max_w)

    def fmt_line(items: list[str]) -> str:
        out = []
        for idx, val in enumerate(items):
            align = "<" if cols[idx][1].startswith("<") else ">"
            out.append(f"{val:{align}{widths[idx]}}")
        return "  ".join(out).rstrip()

    lines = [
        "# JDSO / WDS Candidate Table: Gaia DR4 Uncatalogued Common-Proper-Motion Double Stars",
        f"# Generated UTC: {datetime.now(timezone.utc).isoformat()}",
        "# PRIMARY_JDSO: rho_arcsec <= 15.0 and sep_AU <= 3000.0 | SECONDARY_CHECK: rho_arcsec > 15.0 or sep_AU > 3000.0",
        "#",
        fmt_line(headers),
        "  ".join("-" * w for w in widths),
    ]
    for r in formatted_rows:
        lines.append(fmt_line(r))

    out_path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main():
    t0 = time.time()
    df = pd.read_csv(IN_CSV)
    print(f"[LOAD] Loaded {len(df)} WDS-uncatalogued pairs from {IN_CSV}")

    # 1a. El-Badry+2021 check (try CfA ASU-TSV first with timeout=90; fallback to TAPVizieR if needed)
    eb21_map, eb21_source = check_cfa_asu_eb21(df)
    if all(v == "UNAVAILABLE" for v in eb21_map.values()):
        tap_res = check_tapvizier_eb21(df)
        if tap_res is not None:
            eb21_map, eb21_source = tap_res
    print(f"[EB21] Source: {eb21_source}")

    # 1b. SIMBAD check (ident + basic + otypes for A and B)
    simbad_map, simbad_ep = query_simbad_for_pairs(df)
    print(f"[SIMBAD] Queried {len(df)} pairs via {simbad_ep}")

    # 2. Build JDSO ranked table
    records = []
    for row in df.itertuples(index=False):
        sid_a = int(row.source_id_A)
        is_primary = (float(row.rho_arcsec) <= 15.0) and (float(row.sep_AU) <= 3000.0)
        tier = "PRIMARY_JDSO" if is_primary else "SECONDARY_CHECK"
        eb18_t20 = format_eb18_tian20(bool(row.in_elbadry2018), bool(row.in_tian2020))
        sim_info = simbad_map[sid_a]
        records.append({
            "WDS_J2000_id": row.WDS_J2000_id,
            "source_id_A": sid_a,
            "source_id_B": int(row.source_id_B),
            "RA_J2000": float(row.ra_A_j2000),
            "Dec_J2000": float(row.dec_A_j2000),
            "rho_arcsec": float(row.rho_arcsec),
            "pa_deg": float(row.pa_deg),
            "G_A": float(row.G_A),
            "G_B": float(row.G_B),
            "dG": float(row.delta_G),
            "plx_A": float(row.plx_A),
            "plx_B": float(row.plx_B),
            "pmra_A": float(row.pmra_A),
            "pmdec_A": float(row.pmdec_A),
            "pmra_B": float(row.pmra_B),
            "pmdec_B": float(row.pmdec_B),
            "pm_total": float(row.pm_total),
            "sep_AU": float(row.sep_AU),
            "in_elbadry2021": eb21_map[sid_a],
            "in_eb18_tian20": eb18_t20,
            "simbad_notes": sim_info["note"],
            "simbad_binary_or_var_flag": sim_info["has_binary_or_var_flag"],
            "priority_tier": tier,
        })

    out_df = pd.DataFrame(records)
    out_df["tier_order"] = np.where(out_df["priority_tier"] == "PRIMARY_JDSO", 0, 1)
    out_df = out_df.sort_values(by=["tier_order", "pm_total"], ascending=[True, False]).drop(columns=["tier_order"]).reset_index(drop=True)

    write_fixed_width_table(out_df, OUT_TXT)

    n_primary = int((out_df["priority_tier"] == "PRIMARY_JDSO").sum())
    n_secondary = int((out_df["priority_tier"] == "SECONDARY_CHECK").sum())
    n_absent_eb18_t20 = int((out_df["in_eb18_tian20"] == "NONE").sum())
    n_absent_all_checked = int(((out_df["in_eb18_tian20"] == "NONE") & (~out_df["simbad_binary_or_var_flag"])).sum())
    n_eb21_yes = int((out_df["in_elbadry2021"] == "YES").sum())
    n_eb21_no = int((out_df["in_elbadry2021"] == "NO").sum())
    n_eb21_unavail = int((out_df["in_elbadry2021"] == "UNAVAILABLE").sum())

    summary = {
        "generated_utc": datetime.now(timezone.utc).isoformat(),
        "elapsed_s": round(time.time() - t0, 2),
        "input_csv": str(IN_CSV.relative_to(ROOT_DIR)),
        "output_table": str(OUT_TXT.relative_to(ROOT_DIR)),
        "elbadry2021_source": eb21_source,
        "simbad_endpoint": simbad_ep,
        "counts": {
            "total_wds_uncatalogued": int(len(out_df)),
            "PRIMARY_JDSO": n_primary,
            "SECONDARY_CHECK": n_secondary,
            "absent_from_wds": int(len(out_df)),
            "absent_from_wds_eb18_tian20": n_absent_eb18_t20,
            "absent_from_wds_eb18_tian20_and_simbad_binvar": n_absent_all_checked,
            "elbadry2021_YES": n_eb21_yes,
            "elbadry2021_NO": n_eb21_no,
            "elbadry2021_UNAVAILABLE": n_eb21_unavail,
            "simbad_binary_or_var_flagged": int(out_df["simbad_binary_or_var_flag"].sum()),
        },
        "primary_jdso_pairs": out_df[out_df["priority_tier"] == "PRIMARY_JDSO"].to_dict(orient="records"),
        "secondary_check_pairs": out_df[out_df["priority_tier"] == "SECONDARY_CHECK"].to_dict(orient="records"),
    }
    OUT_JSON.write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(f"[SAVED] {OUT_TXT} and {OUT_JSON} in {time.time() - t0:.1f}s")
    print(json.dumps(summary["counts"], indent=2))


if __name__ == "__main__":
    main()
