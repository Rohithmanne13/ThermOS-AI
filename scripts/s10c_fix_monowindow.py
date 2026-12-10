"""One-off correction (2026-11-27): s10 interpolated ERA5 air temperature with mismatched time units (us vs ns), so every
scene used the same T0 (291.85 K) in the mono-window algorithm. Mono-window LST is linear in T0:
  LST = [a(1-C-D) + (b(1-C-D)+C+D)Tb - D*Ta]/C,  Ta = 17.9769 + 0.91715*T0  ->  dLST = -(D/C)*0.91715*dT0
so the stored lst_mw band (region30) and the scene statistics are corrected exactly, using per-pixel emissivity and the
scene's city-mean atmospheric transmittance. The single-channel LST used downstream is unaffected."""
import numpy as np, pandas as pd, rasterio
from thermos.config import D
import importlib.util as u
spec = u.spec_from_file_location("s10", "scripts/s10_landsat_lst.py")
src = open("scripts/s10_landsat_lst.py").read()
ns = {}
exec(src[:src.index("def t_air_at")] + src[src.index("def t_air_at"):src.index("\n\n", src.index("def t_air_at"))], ns)
t_air_at = ns["t_air_at"]
P = D("processed", "lst", "scenes_lst.csv"); sc = pd.read_csv(P)
for i, r in sc.iterrows():
    utc = pd.Timestamp(r.datetime_ist) - pd.Timedelta(hours=5, minutes=30)
    t_new = t_air_at(utc); dT = t_new - r.t_air_k
    f = D("processed", "lst", f"{r.id}_region30.tif")
    with rasterio.open(f, "r+") as ds:
        n = list(ds.descriptions); mw = ds.read(n.index("lst_mw") + 1); e = ds.read(n.index("emis_own") + 1)
        us = ds.read(n.index("lst_usgs") + 1)
        tau = r.atran_city; C = e * tau; Dd = (1 - tau) * (1 + (1 - e) * tau)
        mw2 = (mw - (Dd / C) * 0.91715 * dT).astype("float32")
        ds.write(mw2, n.index("lst_mw") + 1)
    v = np.isfinite(mw2) & np.isfinite(us); d = (mw2 - us)[v]
    sc.loc[i, ["t_air_k", "lst_mw_city", "bias_mw_usgs", "rmse_mw_usgs"]] = [round(t_new, 2), float(np.nanmean(mw2[v])), float(d.mean()), float(np.sqrt((d ** 2).mean()))]
sc.to_csv(P, index=False)
print(sc[["t_air_k", "bias_mw_usgs", "rmse_mw_usgs", "bias_sc_usgs", "rmse_sc_usgs"]].describe().round(2))
