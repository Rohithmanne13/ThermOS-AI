"""Pipeline overview diagram (report Fig. 'pipeline', slides)."""
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch

from thermos.config import REPO

COLS = {"data": "#deebf7", "o1": "#e5f5e0", "o2": "#fee6ce", "o3": "#efedf5", "o4": "#fde0dd", "o5": "#fff7bc", "sys": "#f0f0f0"}
BOX = [  # (x, y, w, h, text, colour)
    (0.2, 6.2, 2.6, 1.3, "Open EO data\nLandsat 8/9 · ECOSTRESS · MODIS\nSentinel-1/2 · Open Buildings 2.5D\nCanopy height · WorldPop · OSM · ERA5", "data"),
    (3.2, 6.2, 2.6, 1.3, "Pre-processing\ncloud masks · master grids (UTM 43N)\nS2 composites · indices · albedo", "data"),
    (6.2, 6.2, 2.6, 1.3, "3-D form (GRASS GIS)\nDSM · SVF (r.horizon) · shadows\n(r.sunmask) · irradiance (r.sun)", "data"),
    (0.2, 4.2, 2.6, 1.5, "O1  LULC & LCZ\nRF · SVM · MLC · HBC · U-Net\nLCZ rules · RF · CNN (SSL4EO)\nVHR & reference-map validation", "o1"),
    (3.2, 4.2, 2.6, 1.5, "O2  LST & SUHI\nsingle-channel RTE · mono/split-window\nECOSTRESS night · MODIS 2003–25\nSUHI · UTFVI · validation", "o2"),
    (6.2, 4.2, 2.6, 1.5, "O2  10 m super-resolution\nguided ResNet / SwinIR\nWald protocol · physics loss · IBP\n6 baselines · ablations", "o2"),
    (0.2, 2.2, 2.6, 1.5, "Spatial statistics\nMoran's I · LISA · Gi* (FDR)\nbivariate LISA · MAUP · variogram", "o3"),
    (3.2, 2.2, 2.6, 1.5, "O3  Drivers\nOLS · GWR · MGWR · XGBoost\nSHAP · ALE · thresholds\nGeoShapley · AOA", "o3"),
    (6.2, 2.2, 2.6, 1.5, "O4  Heat vulnerability\ndasymetric population\nAHP / equal / PCA weights\nMonte-Carlo · Sobol", "o4"),
    (1.7, 0.2, 2.6, 1.5, "O5  Cooling plans\ntrees · cool roofs · lakes (counterfactual)\nILP (HiGHS) · greedy · NSGA-II\nnatural experiment", "o5"),
    (4.7, 0.2, 2.6, 1.5, "Delivery\nweb GIS (FastAPI + MapLibre)\nward simulator · QGIS atlas\ndataset release · paper", "sys"),
]
ARROWS = [((2.8, 6.85), (3.2, 6.85)), ((5.8, 6.85), (6.2, 6.85)), ((1.5, 6.2), (1.5, 5.7)), ((4.5, 6.2), (4.5, 5.7)),
          ((7.5, 6.2), (7.5, 5.7)), ((5.8, 4.95), (6.2, 4.95)), ((4.5, 4.2), (4.5, 3.7)), ((7.5, 4.2), (7.5, 3.7)),
          ((1.5, 4.2), (1.5, 3.7)), ((2.8, 2.95), (3.2, 2.95)), ((5.8, 2.95), (6.2, 2.95)), ((4.0, 2.2), (3.3, 1.7)),
          ((7.0, 2.2), (6.0, 1.7)), ((4.3, 0.95), (4.7, 0.95))]

fig, ax = plt.subplots(figsize=(9, 7.8))
for x, y, w, h, t, c in BOX:
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.02,rounding_size=0.12", fc=COLS[c], ec="#525252", lw=1))
    head, *rest = t.split("\n")
    ax.text(x + w / 2, y + h - 0.22, head, ha="center", va="top", fontsize=9, weight="bold")
    ax.text(x + w / 2, y + h - 0.52, "\n".join(rest), ha="center", va="top", fontsize=6.9, linespacing=1.35)
for (x0, y0), (x1, y1) in ARROWS:
    ax.annotate("", (x1, y1), (x0, y0), arrowprops=dict(arrowstyle="-|>", color="#525252", lw=1.1))
ax.set_xlim(0, 9); ax.set_ylim(0, 7.7); ax.axis("off")
out = REPO / "reports" / "figures" / "fig00_pipeline.png"
fig.savefig(out, dpi=220, bbox_inches="tight"); print(out)
