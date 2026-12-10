"""ThermOS AI — Bengaluru Heat Console (Streamlit + Leafmap). Run:  streamlit run app/Home.py"""
import streamlit as st

from common import page_setup, table, jsonf, wards, fmt, DATA

page_setup("ThermOS AI — Bengaluru Heat Console")
st.markdown("""
**Explainable GeoAI for high-resolution urban heat mapping, driver attribution and optimal cooling-intervention
planning in Bengaluru.** DAS 703 Geographic Information Systems project.

Use the pages on the left: **Heat Explorer** (10 m day & night heat maps), **Drivers** (why it is hot),
**Hotspots** (statistically significant clusters), **Vulnerability** (who is at risk), **Scenario Planner**
(where to plant trees, coat roofs and restore lakes for a budget), **Ward Report**, **Model Performance** and
**Pipeline & Data**.
""")

s = table("suhi_definitions.csv")
modis = table("suhii_summary_2019_2025.csv") if (DATA / "tables" / "suhii_summary_2019_2025.csv").exists() else table("modis_suhii_summary.csv")
w = wards()
c1, c2, c3, c4 = st.columns(4)
c1.metric("Wards analysed (GBA 2025)", len(w))
if "pop2025" in w:
    c2.metric("Population 2025 (WorldPop, dasymetric)", fmt(w.pop2025.sum() / 1e6, 2) + " M")
if len(s):
    d = s[(s.daynight == "night") & s.definition.str.startswith("urban")]
    n = s[(s.daynight == "day") & s.definition.str.startswith("urban")]
    if len(d):
        c3.metric("Night surface UHI (urban − rural)", f"{d.suhii_k.iloc[0]:+.2f} K")
    if len(n):
        c4.metric("Day surface UHI (pre-monsoon)", f"{n.suhii_k.iloc[0]:+.2f} K")

st.subheader("Headline findings")
f = DATA / "findings.md"
st.markdown(f.read_text() if f.exists() else "_Run scripts/s26_app_data.py to populate findings._")

st.caption("Data: USGS Landsat 8/9 C2 L2 · ESA/Copernicus Sentinel-2 · NASA MODIS & ECOSTRESS (LP DAAC) · Google Open Buildings "
           "2.5D Temporal · Meta/WRI canopy height · ESA WorldCover · Esri 10 m LULC · WorldPop R2025A · Census of India 2011 "
           "(via GBA delimitation) · ERA5-Land (Open-Meteo) · © OpenStreetMap contributors · OpenCity (GBA wards) · NRSC Bhuvan (validation).")
