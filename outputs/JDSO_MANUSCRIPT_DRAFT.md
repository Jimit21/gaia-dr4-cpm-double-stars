# Eleven Uncatalogued Common-Proper-Motion Double and Triple Star Systems from Gaia DR4

**Author:** Jimit Rajeshkumar Pandya  
**ORCID:** 0009-0009-0458-5142  
**Email:** jimitpandya21@gmail.com  
**GitHub:** https://github.com/Jimit21/gaia-dr4-cpm-double-stars  

## Abstract
This paper reports astrometric and photometric measurements for 11 previously uncatalogued common-proper-motion (CPM) double and triple star systems found in ESA Gaia Data Release 4 (DR4). Starting from 24,318 stars across 14 mid-latitude fields (10.0 <= G <= 17.5, parallax >= 2.5 mas, parallax/error >= 15, total proper motion >= 15 mas/yr, RUWE <= 1.4), I paired stars separated by 2.0" to 20.0" within a projected separation of 4,000 AU. That search yielded 354 bound CPM pairs. Cross-matching against nine double-star and wide-binary catalogs—the live USNO Washington Double Star (WDS) summary file, VizieR B/wds/wds, El-Badry et al. (2021), El-Badry & Rix (2018), Tian et al. (2020), SUPERWIDE, the Tokovinin Multiple Star Catalog, Jimenez-Esteban et al. (2019), and SIMBAD binary types—removed 341 previously listed pairs, leaving 13 pairs across 11 physical systems. Nine binaries and two resolved hierarchical triples (J18569+4926 and J00388+3813) have zero matches in all nine catalogs. All 11 systems show tight proper-motion agreement (Harshaw ratio rPM <= 0.0374) and archival Pan-STARRS1 r-band image confirmations. Their J2000.0 coordinates and Gaia DR4 identifiers are provided here for inclusion in the WDS.

## 1. Target Selection and Catalog Checks
I queried gaiadr4.gaia_source across 14 non-overlapping Northern fields of 2.5° radius (Dec +22° to +56°, Galactic latitude |b| = 15.5° to 29.6°), fetching 24,318 stars with high-precision parallaxes and clean single-star astrometric fits (RUWE <= 1.4). I paired stars with angular separation 2.0" <= rho <= 20.0", parallax difference <= 2.5 sigma, proper-motion agreement (<= 3.0 sigma in both components or < 5% vector difference), and projected separation s <= 4,000 AU, obtaining 354 CPM pairs.

To make sure none of these pairs were already catalogued, I checked every candidate against VizieR B/wds/wds (25" radius, removing 56 pairs), El-Badry et al. (2021, 15", removing 264 pairs), and El-Badry & Rix (2018), Tian et al. (2020), and SIMBAD binary classifications (15", removing 21 pairs). That left 13 pairs belonging to 11 physical systems (9 binaries and 2 triples). I then checked all 11 systems against the live USNO WDS summary file (wdsweb_summ2.txt, 157,994 entries, 25" radius), Hartman & Lepine (2020) SUPERWIDE (20"), the Tokovinin Multiple Star Catalog (20"), and Jimenez-Esteban et al. (2019, 20"). All four extra checks returned zero hits.

Table 1 lists the Gaia DR4 astrometry (epoch J2017.5), J2000.0 coordinates (propagated back by 17.5 yr using Gaia DR4 proper motions), and G-band photometry. Table 2 summarizes the parallax, proper motion, Harshaw ratio, projected separation, and binding velocities. Table 3 gives the exact 19-digit Gaia DR4 source_id and RUWE for every component, along with the inner sub-arcsecond measurements for the two triples.

### Table 1. Positions, Photometry, and Relative Astrometry (J2017.5; J2000.0 Coordinates)

| J2000 ID | Config | RA (J2000) | Dec (J2000) | G_A | G_B | rho (") | PA (°) |
|---|---|---:|---:|---:|---:|---:|---:|
| J22434+2751 | Binary | 340.85961 | +27.85014 | 13.19 | 17.15 | 2.212 | 165.2 |
| J18569+4926 | Triple | 284.23448 | +49.43812 | 13.45 | 13.78 | 3.447 | 290.7 |
| J00388+3813 | Triple | 9.69927 | +38.22156 | 12.76 | 16.78 | 5.970 | 135.0 |
| J18463+4638 | Binary | 281.58707 | +46.63509 | 10.20 | 16.59 | 3.894 | 47.9 |
| J22422+2603 | Binary | 340.56024 | +26.05312 | 11.18 | 17.45 | 2.464 | 46.0 |
| J07013+3244 | Binary | 105.31720 | +32.73788 | 13.89 | 14.57 | 4.194 | 252.9 |
| J07406+4217 | Binary | 115.16119 | +42.27675 | 14.81 | 16.67 | 5.884 | 195.3 |
| J07211+2233 | Binary | 110.26991 | +22.54227 | 16.07 | 17.08 | 2.714 | 225.5 |
| J18406+5534 | Binary | 280.14549 | +55.55922 | 16.33 | 16.67 | 6.239 | 350.9 |
| J07231+2350 | Binary | 110.78116 | +23.83601 | 11.84 | 16.58 | 2.842 | 32.4 |
| J04069+2613 | Binary | 61.72614 | +26.21974 | 11.41 | 16.71 | 2.065 | 201.8 |

### Table 2. Parallaxes, Proper Motions, and Projected Binding Kinematics

| J2000 ID | plx_A (mas) | pm (mas/yr) | rPM | s (AU) | dv_perp (km/s) | v_esc (km/s) | dv/v_esc |
|---|---:|---:|---:|---:|---|---:|---:|
| J22434+2751 | 5.23 | 74.0 | 0.0145 | 417 | 0.97 ± 0.03 | 1.94 | 0.501 |
| J18569+4926 | 4.22 | 71.7 | 0.0076 | 818 | 0.61 ± 0.01 | 2.11 | 0.290 |
| J00388+3813 | 3.04 | 68.4 | 0.0068 | 1969 | 0.73 ± 0.04 | 1.38 | 0.533 |
| J18463+4638 | 3.28 | 48.9 | 0.0277 | 1180 | 1.98 ± 0.14 | 1.69 | 1.169 |
| J22422+2603 | 3.22 | 45.3 | 0.0061 | 776 | 0.41 ± 0.11 | 1.84 | 0.224 |
| J07013+3244 | 6.55 | 38.3 | 0.0232 | 642 | 0.65 ± 0.02 | 1.70 | 0.383 |
| J07406+4217 | 3.58 | 37.3 | 0.0252 | 1642 | 1.25 ± 0.04 | 1.02 | 1.217 |
| J07211+2233 | 4.47 | 24.8 | 0.0091 | 590 | 0.23 ± 0.07 | 1.36 | 0.171 |
| J18406+5534 | 4.57 | 23.6 | 0.0064 | 1379 | 0.16 ± 0.03 | 0.90 | 0.176 |
| J07231+2350 | 3.67 | 20.7 | 0.0258 | 778 | 0.71 ± 0.04 | 1.76 | 0.403 |
| J04069+2613 | 4.64 | 15.6 | 0.0374 | 449 | 0.60 ± 0.23 | 2.22 | 0.272 |

### Table 3. Gaia DR4 Component Identifiers, RUWE, and Inner Triple Pairs

| J2000 ID | Comp | Gaia DR4 source_id | DR4 RUWE | Inner Pair (Aa,Ab) |
|---|---|---|---:|---|
| J22434+2751 | A | 1887053053264790272 | 0.989 | — |
| J22434+2751 | B | 1887052675308287872 | 1.121 | — |
| J18569+4926 | Aa | 2132203803629789952 | 1.111 | 0.3025" at 126.0° (71.8 AU) |
| J18569+4926 | Ab | 2132203807926553728 | 1.102 | 0.3025" at 126.0° (71.8 AU) |
| J18569+4926 | B | 2132204014084983680 | 0.994 | — |
| J00388+3813 | Aa | 368293449927988096 | 1.221 | 0.2419" at 225.3° (80.2 AU) |
| J00388+3813 | Ab | 368293449927234688 | 1.182 | 0.2419" at 225.3° (80.2 AU) |
| J00388+3813 | B | 368293449927988480 | 0.940 | — |
| J18463+4638 | A | 2119190331898329088 | 0.933 | — |
| J18463+4638 | B | 2119190331898328960 | 1.257 | — |
| J22422+2603 | A | 1877680060234017152 | 1.015 | — |
| J22422+2603 | B | 1877680060234017024 | 1.092 | — |
| J07013+3244 | A | 890914072758335104 | 1.009 | — |
| J07013+3244 | B | 890914072758335232 | 1.157 | — |
| J07406+4217 | A | 924953406565163520 | 1.045 | — |
| J07406+4217 | B | 924953406565580032 | 1.004 | — |
| J07211+2233 | A | 866236839942314368 | 1.036 | — |
| J07211+2233 | B | 866236839940405632 | 1.391 | — |
| J18406+5534 | A | 2147786636470610048 | 0.993 | — |
| J18406+5534 | B | 2147786636471137280 | 1.085 | — |
| J07231+2350 | A | 869831860711461888 | 0.955 | — |
| J07231+2350 | B | 869831865007938560 | 1.128 | — |
| J04069+2613 | A | 162571182243623552 | 1.057 | — |
| J04069+2613 | B | 162571182242253440 | 1.381 | — |

## 2. Kinematics, Individual Systems, and Archival Images
For each system, I computed Harshaw's (2016) proper-motion ratio rPM = |mu_A - mu_B| / max(mu_A, mu_B), the plane-of-sky relative velocity dv_perp = 4.74047 * dmu / plx_mean with propagated Gaia DR4 proper-motion and parallax errors, and the projected escape velocity v_esc = sqrt(2 G M_tot / s). Component masses were estimated from an empirical main-sequence Gaia M_G relation, except for the red giant BD+46 2548 (J18463+4638 A), where I adopted M_A ~ 1.50 M_sun. All 11 systems have rPM between 0.0061 and 0.0374 (well inside Harshaw Class A, rPM < 0.20), and 9 of the 11 systems strictly satisfy dv_perp / v_esc < 1.0 (0.171 to 0.533), confirming that they are gravitationally bound (Figure 1).

![Gaia DR4 CMD and Harshaw rPM](plots/jdso_cmd_rpm.png)  
*Figure 1. Gaia DR4 color-magnitude diagram (left) and Harshaw rPM versus projected separation (right) for the 11 systems.*

Five systems show specific features in Gaia DR3 and DR4 diagnostics:
- **J22434+2751 (DR3-to-DR4 separation shift):** The separation decreased by 179.0 mas between Gaia DR3 (2.391" at J2016.0) and Gaia DR4 (2.212" at J2017.5). In Gaia DR3, component B (Gaia DR3 1887052671014347776) had only a 2-parameter position solution (astrometric_params_solved = 3, no proper motion, RUWE = NaN, ipd_frac_multi_peak = 70%, astrometric_excess_noise = 19.109 mas, phot_bp_rp_excess_factor = 3.180). In Gaia DR4 (Gaia DR4 1887052675308287872), component B has a full 6-parameter solution (astrometric_params = 95, RUWE = 1.121, astrometric_excess_noise = 0.304 mas), removing the DR3 centroid pull.
- **J22422+2603 B (BP/RP prism blending):** Component B (G = 17.453, BP - RP = 0.908 mag) sits to the blue side of the main sequence in Figure 1. Its bright primary (G = 11.181, 6.27 mag brighter) lies only 2.46" away and contaminates B's Gaia BP/RP prism window, giving a Gaia DR3 phot_bp_rp_excess_factor = 7.349 (and a 2-parameter DR3 solution, upgraded to a 6-parameter DR4 solution with RUWE = 1.092).
- **Hierarchical triple J18569+4926 (Aa,Ab+B):** Gaia DR4 resolves the primary into an inner pair Aa (G = 13.453) and Ab (G = 14.072) separated by 0.3025" at PA = 126.02° (71.8 AU), with RUWE = 1.111 and 1.102 and ipd_frac_multi_peak = 49% and 67%. In Gaia DR3, Aa had no separate entry, and Ab (astrometric_params_solved = 3, duplicated_source = False, ipd_frac_multi_peak = 62%, astrometric_excess_noise = 8.530 mas) served as a single blended centroid 0.293" farther from B. Splitting Aa and Ab in DR4 accounts for the -292.98 mas separation shift from DR3 (3.740") to DR4 (3.447").
- **Hierarchical triple J00388+3813 (Aa,Ab+B):** Gaia DR4 resolves Aa (G = 12.758) and Ab (G = 13.411) at 0.2419" and PA = 225.32° (80.2 AU), with RUWE = 1.221 and 1.182 and ipd_frac_multi_peak = 45% for both components. In Gaia DR3, Ab was absent while Aa carried astrometric_params_solved = 3, duplicated_source = True, ipd_frac_multi_peak = 69%, and astrometric_excess_noise = 51.545 mas.
- **Borderline pairs J18463+4638 and J07406+4217:** Both pairs sit slightly above dv_perp / v_esc = 1.0. In J18463+4638, dv_perp = 1.975 ± 0.144 km/s versus v_esc = 1.690 km/s (ratio 1.169); because primary BD+46 2548 is an evolved red giant, a primary mass above 1.50 M_sun or an unresolved inner companion could raise v_esc above dv_perp. In J07406+4217, dv_perp = 1.246 ± 0.035 km/s versus v_esc = 1.024 km/s (ratio 1.217); component B (G = 16.666) had RUWE = 3.043 and ipd_frac_multi_peak = 12% in DR3, so radial-velocity spectra are needed to check whether this wide pair is perturbed or unbound.

To check every pair visually, I downloaded 30" × 30" Pan-STARRS1 r-band stack cutouts and plotted them with an asinh stretch (North up, East left). Figure 2 shows four representative fields (J07013+3244, J07406+4217, J18569+4926, and J18406+5534), and the cutouts confirm the fields in Pan-STARRS1 (with the closest high-contrast companions and the 0.24"–0.30" inner triple pairs blended inside the primary's ground-based seeing halo).

![Pan-STARRS1 Highlight Cutouts](plots/jdso_highlight_plate.png)  
*Figure 2. Pan-STARRS1 r-band 30" × 30" archival cutouts (North up, East left) for J07013+3244, J07406+4217, J18569+4926, and J18406+5534. For the triple system J18569+4926, the overlapping blue and green circles mark the 0.30" inner pair (Aa, Ab), which is resolved by Gaia DR4 but blended inside the ~1" ground-based Pan-STARRS1 seeing.*

## Data Availability
All analysis scripts, catalog tables, and Pan-STARRS1 cutout images are available at https://github.com/Jimit21/gaia-dr4-cpm-double-stars.  
Archival data release and machine-readable tables: https://doi.org/10.5281/zenodo.25302382 (v1.0.0: https://doi.org/10.5281/zenodo.25302383, CC-BY-4.0).

## Acknowledgements and AI Disclosure
This study uses data from ESA Gaia DR3 and DR4, the USNO Washington Double Star Catalog, CDS VizieR, SIMBAD, and Pan-STARRS1. Generative AI tools assisted with Python script drafting, table formatting, and English editing under the author's supervision; all archive queries, catalog cross-matches, error calculations, and cutout inspections were run against public archives and checked by the author.

## References
1. El-Badry, K., & Rix, H.-W. 2018, MNRAS, 480, 4884. https://doi.org/10.1093/mnras/sty2186
2. El-Badry, K., Rix, H.-W., & Heintz, T. M. 2021, MNRAS, 506, 2269. https://doi.org/10.1093/mnras/stab323
3. Gaia Collaboration. 2026, Gaia Data Release 4. https://www.cosmos.esa.int/web/gaia/dr4
4. Harshaw, R. 2016, Journal of Double Star Observations, 12, 388.
5. Hartman, Z. D., & Lepine, S. 2020, ApJS, 247, 66. https://doi.org/10.3847/1538-4365/ab79a6
6. Jimenez-Esteban, F. M., Solano, E., & Rodrigo, C. 2019, AJ, 157, 78. https://doi.org/10.3847/1538-3881/aafacc
7. Mason, B. D., Wycoff, G. L., Hartkopf, W. I., Douglass, G. G., & Worley, C. E. 2001, AJ, 122, 3466. https://doi.org/10.1086/323920
8. Tian, H.-J., El-Badry, K., Rix, H.-W., & Gould, A. 2020, ApJS, 246, 4. https://doi.org/10.3847/1538-4365/ab54c4
9. Tokovinin, A. 2018, ApJS, 235, 6. https://doi.org/10.3847/1538-4365/aaa1a5

## Author Bio
Jimit Rajeshkumar Pandya holds an M.Sc. in Physics and works as a high school physics teacher and independent astronomy researcher in Ahmedabad, India. His work focuses on archival astrometry and photometry using ESA Gaia and space-telescope data.
