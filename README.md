# Gaia DR4 Uncatalogued Common-Proper-Motion Double and Triple Star Systems

[![DOI](https://zenodo.org/badge/github/1499589211.svg)](https://doi.org/10.5281/zenodo.25302382)

Astrometric, photometric, and archival imaging release accompanying the *Journal of Double Star Observations (JDSO)* manuscript:
> **Eleven Uncatalogued Common-Proper-Motion Double and Triple Star Systems from Gaia DR4**  
> Jimit Rajeshkumar Pandya (ORCID: [0009-0009-0458-5142](https://orcid.org/0009-0009-0458-5142))

## Summary
- **Survey:** 14 non-overlapping Northern mid-latitude `2.5 deg` cones (`24,318` high-precision stars in `gaiadr4.gaia_source`, `10.0 <= G <= 17.5`, `parallax >= 2.5 mas`, `parallax_over_error >= 15`, `pm >= 15 mas/yr`, `RUWE <= 1.4`).
- **Pairing & Vetting:** `354` physical CPM pairs (`2.0" <= rho <= 20.0"`, `sep <= 4,000 AU`) vetted against 9 registries: live USNO WDS (`wdsweb_summ2.txt`), VizieR `B/wds/wds`, El-Badry et al. (2021), El-Badry & Rix (2018), Tian et al. (2020), SUPERWIDE (Hartman & Lepine 2020), Tokovinin MSC, Jimenez-Esteban et al. (2019), and SIMBAD binary classifications.
- **Result:** **11 uncatalogued physical systems** (`9` binaries and `2` resolved hierarchical triples `J18569+4926` and `J00388+3813`), all with Harshaw `rPM <= 0.0374` (`Class A`) and `30" x 30"` Pan-STARRS1 *r*-band archival cutouts.

## Repository Contents
- `src/` — Reproducible Python scripts for Gaia DR4 queries, catalog cross-matching, Keplerian binding checks, Pan-STARRS1 cutout rendering, and manuscript generation.
- `outputs/jdso_novel_catalog.csv` & `outputs/jdso_novel_table.txt` — Final machine-readable and formatted tables for the 11 systems.
- `outputs/jdso_cutouts/` — 11 Pan-STARRS1 *r*-band `30" x 30"` PNG cutouts (North up, East left, asinh stretch).
- `outputs/plots/` — Gaia DR4 CMD + Harshaw `rPM` figure (`jdso_cmd_rpm`) and 2x2 highlight plate (`jdso_highlight_plate`).
- `outputs/jdso_inspector.html` — Interactive visual gallery for inspecting all 11 systems.
- `outputs/JDSO_MANUSCRIPT_DRAFT.*` — Manuscript in `.docx`, `.tex`, and `.md`.

## License
- Data, tables, figures, and manuscript files: **CC-BY-4.0**
- Source code (`src/*.py`): **MIT**
