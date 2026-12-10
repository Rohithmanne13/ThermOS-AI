import json

import streamlit as st

from common import page_setup, geo, table, base_map

page_setup("Hotspots (LISA & Getis-Ord Gi*)")
st.markdown("Local Moran's I (LISA) clusters and Getis-Ord Gi* hot/cold spots, 999 permutations, Benjamini–Hochberg FDR 5 %. "
            "Three zonings illustrate the modifiable areal unit problem (MAUP).")
unit = st.radio("Spatial unit", ["wards", "grid500", "hex9"], format_func={"wards": "GBA wards (369)", "grid500": "500 m grid", "hex9": "H3 hexagons (res 9)"}.get, horizontal=True)
var = st.radio("Variable", ["lst_night", "lst_day"], format_func=lambda s: "Night LST" if s == "lst_night" else "Day LST", horizontal=True)
stat = st.radio("Statistic", ["lisa", "gi_bin"], format_func=lambda s: "LISA clusters" if s == "lisa" else "Gi* hot/cold spots", horizontal=True)
g = geo(f"units_{unit}.geojson")
col = f"{var}_{stat}"
if len(g) == 0 or col not in g:
    st.warning("Run s20_spatial_stats.py and s26_app_data.py")
    st.stop()
pal = {"HH": "#d7191c", "LL": "#2c7bb6", "HL": "#fdae61", "LH": "#abd9e9", "ns": "#eeeeee", "hot": "#d7191c", "cold": "#2c7bb6"}
m = base_map()
m.add_geojson(json.loads(g[[col, "geometry"] + (["ward_name"] if "ward_name" in g else [])].to_json()), layer_name=col,
              style_callback=lambda f: dict(fillColor=pal.get(f["properties"][col], "#eee"), color="#777", weight=0.3, fillOpacity=0.8),
              info_mode="on_hover")
m.to_streamlit(height=620)
st.markdown(" · ".join(f"<span style='color:{c}'>■</span> {k}" for k, c in pal.items() if k in set(g[col])), unsafe_allow_html=True)
s = table("spatial_autocorrelation_summary.csv")
if len(s):
    st.dataframe(s.round(3), hide_index=True)
