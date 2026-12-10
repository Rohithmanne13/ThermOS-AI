"""Live budget-constrained cooling plan: integer linear programme (HiGHS) on precomputed per-unit benefits."""
import json

import numpy as np
import pandas as pd
import plotly.express as px
import scipy.sparse as sp
import streamlit as st
from scipy.optimize import milp, LinearConstraint, Bounds

from common import page_setup, DATA, wards, table, base_map

page_setup("Scenario planner — trees · lake restoration · cool roofs")
st.markdown("Choose a budget, which interventions are allowed and an equity requirement. The plan maximises "
            "**vulnerability-weighted cooling** (Σ population × HVI × predicted LST reduction, night weighted 60 %) using "
            "benefits precomputed through the trained day/night XGBoost models (including 300–500 m spill-over).")


@st.cache_data
def benefits():
    p = DATA / "benefits_top.parquet"
    return pd.read_parquet(p) if p.exists() else pd.DataFrame()


B = benefits()
if B.empty:
    st.warning("Run s23_scenarios.py and s26_app_data.py"); st.stop()
w = wards()
c1, c2, c3, c4 = st.columns(4)
budget = c1.select_slider("Budget (₹ crore)", [5, 10, 25, 50, 100, 150, 250], value=50) * 1e7
types = c2.multiselect("Interventions", ["trees", "cool_roofs", "lakes"], default=["trees", "cool_roofs", "lakes"])
eq = c3.slider("Min. share of spend in 'Very high' HVI wards", 0.0, 0.8, 0.4, 0.05)
roofc = c4.slider("Cool-roof cost multiplier", 0.5, 1.5, 1.0, 0.1)
Bx = B[B.type.isin(types) & (B.benefit > 0)].copy()
Bx.loc[Bx.type == "cool_roofs", "cost"] *= roofc
Bx["bcr"] = Bx.benefit / Bx.cost
Bx = Bx.sort_values("bcr", ascending=False).groupby("type").head(6000).reset_index(drop=True)   # bound problem size
top_wids = w[w.hvi_class == "Very high"].wid.values
n = len(Bx)
units, idx = np.unique(Bx.unit.values, return_inverse=True)
cons = [LinearConstraint(sp.csr_matrix(Bx.cost.values[None, :]), 0, budget),
        LinearConstraint(sp.csr_matrix((np.ones(n), (idx, np.arange(n))), shape=(len(units), n)), 0, 1)]
if eq > 0:
    cons.append(LinearConstraint(sp.csr_matrix((Bx.cost.values * Bx.wid.isin(top_wids).values)[None, :]), eq * budget * 0.98, np.inf))
with st.spinner("Solving the integer programme (HiGHS)…"):
    res = milp(-Bx.benefit.values, constraints=cons, integrality=np.ones(n), bounds=Bounds(0, 1),
               options=dict(time_limit=15, mip_rel_gap=1e-2))
    if res.x is None:   # no integer incumbent in time: LP relaxation rounded down (near-optimal, feasible)
        res = milp(-Bx.benefit.values, constraints=cons, integrality=np.zeros(n), bounds=Bounds(0, 1))
        if res.x is not None:
            res.x = np.floor(res.x + 1e-9)
if res.x is None:
    st.error("No feasible plan — relax the equity requirement or raise the budget."); st.stop()
plan = Bx[res.x > 0.5]
k1, k2, k3, k4 = st.columns(4)
k1.metric("Units selected", f"{len(plan):,}")
k2.metric("Spend", f"₹{plan.cost.sum()/1e7:,.1f} cr")
k3.metric("Spend in Very-high HVI wards", f"{plan[plan.wid.isin(top_wids)].cost.sum()/max(plan.cost.sum(),1):.0%}")
k4.metric("Vulnerability-weighted cooling (additive)", f"{plan.benefit.sum():,.0f}")
mix = plan.groupby("type").agg(units=("unit", "size"), spend_cr=("cost", lambda x: x.sum() / 1e7)).reset_index()
cA, cB = st.columns([3, 2])
import geopandas as gpd
g = gpd.GeoDataFrame(plan, geometry=gpd.points_from_xy(plan.lon, plan.lat), crs=4326)
m = base_map(zoom=11)
colors = {"trees": "#1a9850", "cool_roofs": "#4575b4", "lakes": "#00bcd4"}
for t, d in g.groupby("type"):
    m.add_circle_markers_from_xy(d.assign(lon=d.geometry.x, lat=d.geometry.y)[["lon", "lat", "type", "cost"]], x="lon", y="lat",
                                 radius=3, color=colors.get(t, "#000"), fill_color=colors.get(t, "#000"), layer_name=t)
with cA:
    m.to_streamlit(height=560)
cB.plotly_chart(px.pie(mix, values="spend_cr", names="type", title="Budget mix", color="type", color_discrete_map=colors), use_container_width=True)
cB.dataframe(mix.round(2), hide_index=True)
st.download_button("Download plan (CSV)", plan.drop(columns=[c for c in plan.columns if c == "geometry"]).to_csv(index=False), "thermos_plan.csv")
st.subheader("Strategy comparison & budget curve (offline, joint evaluation through the models)")
sc = table("plan_strategy_comparison.csv")
if len(sc):
    st.dataframe(sc[["plan", "cost_cr", "benefit", "mean_dT_day", "mean_dT_night", "dT_night_top_quintile", "spend_share_top_quintile", "additivity_gap"]].round(4), hide_index=True)
bc = table("plan_budget_curve.csv")
if len(bc) and "budget_crore" in bc:
    b = bc[bc.get("scenario", pd.Series([np.nan] * len(bc))).isna()] if "scenario" in bc else bc
    st.plotly_chart(px.line(b, x="budget_crore", y="benefit", markers=True, title="Diminishing returns: benefit vs budget"), use_container_width=True)
pf = table("plan_nsga2_pareto.csv")
if len(pf):
    st.plotly_chart(px.scatter(pf, x="vw_cooling_day", y="vw_cooling_night", color="cost_cr", title="NSGA-II Pareto front (day vs night cooling)"), use_container_width=True)
