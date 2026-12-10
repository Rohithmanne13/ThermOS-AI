import json

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from common import page_setup, wards, base_map

page_setup("Ward report card")
w = wards()
name = st.selectbox("Ward", sorted(w.ward_name.astype(str)))
r = w[w.ward_name.astype(str) == name].iloc[0]
c1, c2, c3, c4, c5 = st.columns(5)
def g(k, d=2, suf=""):
    v = r.get(k)
    try:
        return f"{float(v):.{d}f}{suf}"
    except Exception:
        return "—"
c1.metric("HVI rank (of 369)", g("hvi_rank", 0), help="1 = most vulnerable")
c2.metric("Day LST (10 m mean)", g("day_lst_mean", 1, " °C"))
c3.metric("Night LST (10 m mean)", g("night_lst_mean", 1, " °C"))
c4.metric("Population 2025", g("pop2025", 0))
c5.metric("Canopy cover", g("canopy_cover", 2))
dims = [c for c in w.columns if c.startswith("dim_")]
if dims:
    fig = go.Figure()
    fig.add_trace(go.Scatterpolar(r=[r[d] for d in dims], theta=[d[4:].replace("_", " ") for d in dims], fill="toself", name=name))
    fig.add_trace(go.Scatterpolar(r=[w[d].median() for d in dims], theta=[d[4:].replace("_", " ") for d in dims], name="city median"))
    fig.update_layout(polar=dict(radialaxis=dict(range=[0, 1])), title="Vulnerability profile")
    st.plotly_chart(fig, use_container_width=True)
m = base_map(zoom=13)
gg = w[w.ward_name.astype(str) == name]
m.add_gdf(gg[["ward_name", "geometry"]], layer_name=name, style={"color": "#d7301f", "weight": 3, "fillOpacity": 0.05})
m.zoom_to_gdf(gg)
m.to_streamlit(height=420)
cols = [c for c in w.columns if c not in ("geometry",)]
rep = pd.DataFrame({"indicator": cols, "value": [r[c] for c in cols]})
st.dataframe(rep.astype({c: str for c in rep.columns if rep[c].dtype == object}), hide_index=True, height=400)
st.download_button("Download ward report (CSV)", rep.to_csv(index=False), f"ward_report_{name}.csv")
