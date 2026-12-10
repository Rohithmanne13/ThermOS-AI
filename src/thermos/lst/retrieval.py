"""Land-surface-temperature retrieval (plan §P5.2, formulas in Appendix A).

single_channel_rte : radiative-transfer-equation inversion of Landsat B10 using the USGS per-pixel atmospheric
                     layers (TRAD = at-sensor radiance, ATRAN = tau, URAD = L_up, DRAD = L_down) with OUR emissivity
split_window       : Jiménez-Muñoz et al. (2014) for Landsat-8 B10/B11 brightness temperatures (needs L1 B11; GEE)
mono_window        : Qin et al. (2001) with ERA5-Land near-surface air temperature (Landsat-8 B10 coefficients a,b of
                     Wang F. et al. 2015, Remote Sensing 7:4268)
emissivity_ndvi_thm: Sobrino NDVI-threshold method with TIRS B10/B11 soil/vegetation emissivities (Yu et al. 2014),
                     water and built-up overrides from LULC.
"""
from __future__ import annotations

import numpy as np

# Landsat 8 / 9 TIRS Band-10 calibration constants (MTL K1/K2)
K = {"landsat-8": {"K1_10": 774.8853, "K2_10": 1321.0789, "K1_11": 480.8883, "K2_11": 1201.1442},
     "landsat-9": {"K1_10": 799.0284, "K2_10": 1329.2405, "K1_11": 475.6581, "K2_11": 1198.3494}}

EMIS = {"b10": {"soil": 0.971, "veg": 0.987}, "b11": {"soil": 0.977, "veg": 0.989}}
EMIS_WATER = 0.991
EMIS_BUILT = 0.962   # concrete/asphalt mix typical in TIR band 10 (ASTER spectral library range ~0.95–0.97)


def fractional_vegetation(ndvi, ndvi_s=0.2, ndvi_v=0.5):
    return np.clip((ndvi - ndvi_s) / (ndvi_v - ndvi_s), 0, 1) ** 2


def emissivity_ndvi_thm(ndvi, band="b10", water=None, built=None, red=None, ndvi_s=0.2, ndvi_v=0.5, F=0.55):
    es, ev = EMIS[band]["soil"], EMIS[band]["veg"]
    pv = fractional_vegetation(ndvi, ndvi_s, ndvi_v)
    C = (1 - es) * ev * F * (1 - pv)
    e = ev * pv + es * (1 - pv) + C
    if red is not None:  # Sobrino: bare-soil emissivity from red reflectance for NDVI < NDVI_s
        e_soil = np.clip(0.979 - 0.035 * red, 0.95, 0.98)
        e = np.where(ndvi < ndvi_s, e_soil, e)
    else:
        e = np.where(ndvi < ndvi_s, es, e)
    e = np.where(ndvi > ndvi_v, ev + 0.003, e)
    if built is not None:
        e = np.where(built & (ndvi < ndvi_v), np.minimum(e, EMIS_BUILT + 0.01 * pv), e)
    if water is not None:
        e = np.where(water, EMIS_WATER, e)
    return e.astype("float32")


def planck_inverse(L, K1, K2):
    with np.errstate(all="ignore"):
        return (K2 / np.log(K1 / L + 1.0)).astype("float32")


def planck(T, K1, K2):
    return (K1 / (np.exp(K2 / T) - 1.0)).astype("float32")


def single_channel_rte(trad, atran, urad, drad, emis, platform="landsat-8"):
    """T_s = K2 / ln(K1 / B(T_s) + 1),  B(T_s) = [L_sensor − L↑ − τ(1−ε)L↓] / (τ ε)."""
    k = K[platform]
    with np.errstate(all="ignore"):
        Ls = (trad - urad - atran * (1 - emis) * drad) / (atran * emis)
    Ls = np.where(Ls > 0, Ls, np.nan)
    return planck_inverse(Ls, k["K1_10"], k["K2_10"])


def split_window(T10, T11, e10, e11, w):
    """Jiménez-Muñoz et al. (2014) split-window, w = column water vapour (g cm-2)."""
    c0, c1, c2, c3, c4, c5, c6 = -0.268, 1.378, 0.183, 54.30, -2.238, -129.20, 16.40
    e, de, dT = (e10 + e11) / 2, e10 - e11, T10 - T11
    return (T10 + c1 * dT + c2 * dT ** 2 + c0 + (c3 + c4 * w) * (1 - e) + (c5 + c6 * w) * de).astype("float32")


def mono_window(Tb, emis, tau, T0_air_K, a=-70.1775, b=0.4581):
    """Qin et al. (2001) mono-window; a,b for Landsat-8 B10 (Wang F. et al. 2015, 20–70 °C range);
    effective mean atmospheric temperature Ta = 17.9769 + 0.91715 T0 (tropical profile)."""
    Ta = 17.9769 + 0.91715 * T0_air_K
    C = emis * tau
    Dd = (1 - tau) * (1 + (1 - emis) * tau)
    return ((a * (1 - C - Dd) + (b * (1 - C - Dd) + C + Dd) * Tb - Dd * Ta) / C).astype("float32")


def brightness_temperature_from_trad(trad, platform="landsat-8"):
    k = K[platform]
    return planck_inverse(np.where(trad > 0, trad, np.nan), k["K1_10"], k["K2_10"])
