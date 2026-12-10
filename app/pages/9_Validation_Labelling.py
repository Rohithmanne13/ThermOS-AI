"""Human labelling of the LULC validation sample (stratified random, Olofsson design). Two annotators label
independently; disagreements are resolved; scripts/s16_lulc.py human recomputes accuracy from the final labels."""
from pathlib import Path

import pandas as pd
import streamlit as st

from common import page_setup

page_setup("Validation labelling (LULC)", "🏷️")
REPO = Path(__file__).resolve().parents[2]
CSV = REPO / "reports" / "validation" / "lulc_validation_points.csv"
CLASSES = ["Built-up", "Tree canopy", "Low vegetation", "Bare", "Water"]
if not CSV.exists():
    st.warning("Run scripts/s16_lulc.py eval first"); st.stop()
df = pd.read_csv(CSV, dtype=str).fillna("")
who = st.radio("I am", ["label_annotator1", "label_annotator2", "label_final"],
               format_func={"label_annotator1": "Annotator 1", "label_annotator2": "Annotator 2", "label_final": "Resolver (final label)"}.get, horizontal=True)
todo = df[df[who] == ""]
st.progress(1 - len(todo) / len(df), text=f"{len(df) - len(todo)} / {len(df)} labelled")
if todo.empty:
    st.success("All points labelled for this role."); st.stop()
i = todo.index[0]
r = df.loc[i]
lat, lon = float(r.lat), float(r.lon)
st.markdown(f"**Point {r.point_id}** · lat {lat:.6f}, lon {lon:.6f}. Look at the 10 m cell centred here "
            "(Google Earth Pro historical imagery for Mar–May 2024 is best). Do **not** look at the map class first.")
import leafmap.foliumap as leafmap
m = leafmap.Map(center=[lat, lon], zoom=18)
m.add_basemap("Esri.WorldImagery")
m.add_marker(location=[lat, lon])
import folium
folium.Rectangle(bounds=[[lat - 0.000045, lon - 0.000046], [lat + 0.000045, lon + 0.000046]], color="red", fill=False).add_to(m)
m.to_streamlit(height=480)
st.markdown(f"[Open in Google Maps](https://www.google.com/maps/@{lat},{lon},20z/data=!3m1!1e3)")
cols = st.columns(len(CLASSES) + 1)
for k, c in enumerate(CLASSES):
    if cols[k].button(c, use_container_width=True):
        df.loc[i, who] = c
        df.to_csv(CSV, index=False)
        st.rerun()
if cols[-1].button("Skip / unclear", use_container_width=True):
    df.loc[i, who] = "unclear"
    df.to_csv(CSV, index=False)
    st.rerun()
if who == "label_final":
    st.info(f"Annotator 1: {r.label_annotator1 or '—'} · Annotator 2: {r.label_annotator2 or '—'}")
