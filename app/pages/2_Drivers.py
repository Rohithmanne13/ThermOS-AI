import plotly.express as px
import streamlit as st

from common import page_setup, table, LAYERS, base_map, add_raster_tiles, legend_html, DATA

page_setup("What drives the heat?")
st.markdown("XGBoost models of **observed** day (Landsat) and night (ECOSTRESS) LST explained with SHAP, compared with "
            "OLS / GWR / MGWR. Spatial block cross-validation prevents optimistic scores.")
tgt = st.radio("Time of day", ["lst_day", "lst_night"], format_func=lambda s: "Day (~10:40 IST)" if s == "lst_day" else "Night (21:00–03:00 IST)", horizontal=True)
imp = table("shap_global_importance.csv")
if len(imp):
    d = imp[imp.target == tgt].sort_values("mean_abs_shap")
    st.plotly_chart(px.bar(d, x="mean_abs_shap", y="label", orientation="h", labels={"mean_abs_shap": "mean |SHAP| (K)", "label": ""},
                           title="Global importance"), use_container_width=True)
g = table("shap_grouped_importance.csv")
th = table("shap_thresholds.csv")
c1, c2 = st.columns(2)
if len(g):
    c1.plotly_chart(px.bar(g[g.target == tgt].sort_values("mean_abs_grouped_shap"), x="mean_abs_grouped_shap", y="group",
                           orientation="h", title="Grouped SHAP (2-D vs 3-D vs others)"), use_container_width=True)
if len(th):
    c2.markdown("**Threshold effects (segmented regression on SHAP dependence)**")
    c2.dataframe(th[th.target == tgt][["feature", "breakpoint", "ci_low", "ci_high", "slope_before", "slope_after"]].round(3), hide_index=True)
st.subheader("Where does each driver matter?")
opts = {v["title"]: k for k, v in LAYERS.items() if v.get("group") == "drivers" and tgt in k}
if opts:
    sel = st.selectbox("Map", list(opts))
    m = base_map(); add_raster_tiles(m, opts[sel], sel); m.to_streamlit(height=560)
    st.markdown(legend_html(opts[sel]), unsafe_allow_html=True)
st.subheader("Model comparison")
st.dataframe(table("drivers_model_comparison_100m.csv").round(3), hide_index=True)
st.dataframe(table("drivers_ols_gwr_mgwr.csv").round(3), hide_index=True)
mg = table(f"mgwr_bandwidths_{tgt}_grid1km.csv")
if len(mg):
    st.markdown("**MGWR covariate-specific bandwidths (500 m grid; number of nearest neighbours)** — small = local process, large = city-wide.")
    st.dataframe(mg.round(1), hide_index=True)
tri = table("shap_vs_mgwr_triangulation.csv")
if len(tri):
    st.markdown("**Triangulation:** Spearman correlation between local SHAP effects and MGWR local partial effects.")
    st.dataframe(tri[tri.target == tgt].round(3), hide_index=True)
