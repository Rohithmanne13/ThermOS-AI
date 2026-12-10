"""ThermOS AI scenario API (FastAPI). Run: make api  ->  http://localhost:8000/docs

GET  /wards                      ward list with HVI, day/night LST
GET  /wards/{wid}                one ward's full indicator profile
POST /simulate                   budget-constrained cooling plan (ILP on precomputed vulnerability-weighted benefits)
"""
from __future__ import annotations

import json
from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd
import scipy.sparse as sp
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field
from scipy.optimize import milp, LinearConstraint, Bounds

DATA = Path(__file__).resolve().parents[1] / "app" / "static" / "data"
app = FastAPI(title="ThermOS AI", version="1.0", description="Explainable GeoAI for urban heat in Bengaluru")
_W = gpd.read_file(DATA / "wards.geojson") if (DATA / "wards.geojson").exists() else None
_B = pd.read_parquet(DATA / "benefits_top.parquet") if (DATA / "benefits_top.parquet").exists() else None


class Scenario(BaseModel):
    budget_crore: float = Field(50, gt=0, le=1000)
    interventions: list[str] = Field(default=["trees", "cool_roofs", "lakes"])
    equity_share: float = Field(0.4, ge=0, le=0.9, description="min. share of spend in 'Very high' HVI wards")
    cool_roof_cost_multiplier: float = Field(1.0, gt=0.1, le=3)


@app.get("/wards")
def wards():
    if _W is None:
        raise HTTPException(503, "data not built")
    cols = [c for c in ["wid", "ward_name", "Corporation", "hvi", "hvi_rank", "hvi_class", "day_lst_mean", "night_lst_mean", "pop2025"] if c in _W]
    return json.loads(_W[cols].to_json(orient="records"))


@app.get("/wards/{wid}")
def ward(wid: int):
    r = _W[_W.wid == wid]
    if r.empty:
        raise HTTPException(404, "unknown ward")
    return json.loads(r.drop(columns="geometry").to_json(orient="records"))[0]


@app.post("/simulate")
def simulate(s: Scenario):
    if _B is None:
        raise HTTPException(503, "benefits not built")
    B = _B[_B.type.isin(s.interventions) & (_B.benefit > 0)].copy()
    B.loc[B.type == "cool_roofs", "cost"] *= s.cool_roof_cost_multiplier
    B["bcr"] = B.benefit / B.cost
    B = B.sort_values("bcr", ascending=False).groupby("type").head(6000).reset_index(drop=True)   # bound problem size
    top = _W[_W.hvi_class == "Very high"].wid.values
    n = len(B)
    units, idx = np.unique(B.unit.values, return_inverse=True)
    budget = s.budget_crore * 1e7
    cons = [LinearConstraint(sp.csr_matrix(B.cost.values[None, :]), 0, budget),
            LinearConstraint(sp.csr_matrix((np.ones(n), (idx, np.arange(n))), shape=(len(units), n)), 0, 1)]
    if s.equity_share > 0:
        cons.append(LinearConstraint(sp.csr_matrix((B.cost.values * B.wid.isin(top).values)[None, :]), s.equity_share * budget * 0.98, np.inf))
    res = milp(-B.benefit.values, constraints=cons, integrality=np.ones(n), bounds=Bounds(0, 1),
               options=dict(time_limit=15, mip_rel_gap=1e-2))
    method = "ILP (HiGHS)"
    if res.x is None:
        # no integer incumbent within the time limit: LP relaxation rounded down (the LP optimum of this knapsack-type
        # problem has very few fractional variables, so this stays feasible and near-optimal)
        res = milp(-B.benefit.values, constraints=cons, integrality=np.zeros(n), bounds=Bounds(0, 1))
        if res.x is None:
            raise HTTPException(422, "infeasible — relax the equity share or raise the budget")
        res.x = np.floor(res.x + 1e-9); method = "LP relaxation, rounded down"
    plan = B[res.x > 0.5]
    return dict(method=method, n_units=int(len(plan)), spend_crore=float(plan.cost.sum() / 1e7),
                spend_share_very_high_hvi=float(plan[plan.wid.isin(top)].cost.sum() / max(plan.cost.sum(), 1)),
                vulnerability_weighted_benefit=float(plan.benefit.sum()),
                mix=plan.groupby("type").cost.sum().div(1e7).round(2).to_dict(),
                units=json.loads(plan[["unit", "type", "level", "lon", "lat", "cost", "benefit"]].to_json(orient="records")))


# ---- website (single-page app, tiles, data, downloads)
from api.web import attach  # noqa: E402

attach(app)
