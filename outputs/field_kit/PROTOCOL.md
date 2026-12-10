# ThermOS AI — field validation protocol (Extension E1)

**Goal:** compare hand-held surface-temperature readings with the satellite LST (Landsat 100 m and the 10 m map)
on the same morning, at homogeneous sites.

**Equipment:** an infrared thermometer (₹1.5–3k, set emissivity 0.95; 0.98 for water/grass), optional phone thermal
camera, a phone with GPS (Google Maps "drop pin"), this sheet (`data_sheet_template.csv`).

**When:** on a Landsat overpass date from `landsat_overpass_dates.csv` (next one: 2026-11-27 Landsat 8),
only if the sky is clear. Measure between **10:25 and 10:55 IST** (overpass ≈10:40). Check the forecast the evening before.

**Where:** sites in `candidate_sites.csv` (open the Google Maps link). Each is a ≥ 300 × 300 m homogeneous patch of one surface
type (paved, trees, grass, bare, water). Pick 3–4 sites close together so two teams can cover 8–10 sites.

**How (per site):**
1. Stand in the middle of the patch; note GPS, time, sky, shade.
2. Take **9 readings** on a 3 × 3 grid ~10 m apart, holding the thermometer ~1 m above and perpendicular to the surface.
3. Photograph the surface; record air temperature in the shade if you have a thermometer.
4. Enter each reading as a row in the sheet (reading_no 1–9).

**Afterwards:** save the sheet as `outputs/field_kit/field_readings.csv` and run
`bin/tpy scripts/s24_extensions.py fieldcheck` — it downloads that day's Landsat scene, computes LST and compares.

**Caveat (write in the report):** a point reading samples a few cm² while a Landsat pixel is 100 m; differences of
2–4 K are normal. That is why we use homogeneous sites and average 9 readings.
