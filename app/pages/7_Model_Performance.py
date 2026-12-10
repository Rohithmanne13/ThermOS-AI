import plotly.express as px
import streamlit as st

from common import page_setup, table, jsonf

page_setup("Model performance & validation")
t1, t2, t3, t4, t5 = st.tabs(["LST retrieval", "10 m super-resolution (RQ2)", "Land cover (O1)", "LCZ (O1)", "Drivers (O3)"])
with t1:
    s = table("lst_method_comparison.csv")
    st.markdown("Our radiative-transfer single-channel (SC) and mono-window (MW) retrievals vs the USGS Collection-2 ST product, "
                "and Landsat vs same-day MODIS (1 km).")
    st.dataframe(s.round(3), hide_index=True)
    st.dataframe(table("lst_vs_modis_sameday.csv").round(3), hide_index=True)
with t2:
    for dom in ["day", "night"]:
        b = table(f"sr_{dom}_benchmark.csv")
        if len(b):
            st.markdown(f"**{dom.title()} benchmark** (spatial and temporal hold-outs; 95 % bootstrap CI)")
            st.dataframe(b.round(3), hide_index=True)
            st.plotly_chart(px.bar(b, x="method", y="rmse", color="holdout", barmode="group", error_y="rmse_ci95",
                                   title=f"{dom.title()}: RMSE (°C) by method"), use_container_width=True)
    st.dataframe(table("sr_crossscale_ecostress_morning.csv").groupby("method").mean(numeric_only=True).round(3) if len(table("sr_crossscale_ecostress_morning.csv")) else table("x.csv"))
with t3:
    st.dataframe(table("lulc_accuracy_summary.csv").round(4), hide_index=True)
    st.dataframe(table("lulc_accuracy_per_class.csv").round(3), hide_index=True)
    st.dataframe(table("lulc_mcnemar.csv").round(4), hide_index=True)
    st.dataframe(table("lulc_olofsson_area_estimates.csv").round(3), hide_index=True)
    st.json(jsonf("lulc_summary.json"))
with t4:
    st.dataframe(table("lcz_rf_bootstrap.csv").round(3))
    st.dataframe(table("lcz_cnn_ablation.csv").round(3))
    st.dataframe(table("lcz_stewart_oke_plausibility.csv").round(2))
    st.dataframe(table("lcz_kmeans_vs_lcz.csv").round(3), hide_index=True)
with t5:
    st.dataframe(table("drivers_model_comparison_100m.csv").round(3), hide_index=True)
    st.dataframe(table("drivers_ols_gwr_mgwr.csv").round(3), hide_index=True)
    st.json(jsonf("natural_experiment.json"))
