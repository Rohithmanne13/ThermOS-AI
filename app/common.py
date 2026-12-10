"""Shared helpers for the ThermOS AI Streamlit dashboard."""
from __future__ import annotations

import json
from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd
import streamlit as st

APP = Path(__file__).resolve().parent
DATA = APP / "static" / "data"
TILES_URL = "app/static/tiles/{layer}/{{z}}/{{x}}/{{y}}.png"
CENTER = [12.97, 77.62]

LAYERS = json.loads((DATA / "layers.json").read_text()) if (DATA / "layers.json").exists() else {}


def page_setup(title: str, icon: str = "🌡️"):
    st.set_page_config(page_title=f"ThermOS AI — {title}", page_icon=icon, layout="wide")
    st.markdown("""<style>.block-container{padding-top:1.2rem;} .small{font-size:0.85rem;color:#666}</style>""",
                unsafe_allow_html=True)
    st.title(f"{icon} {title}")


@st.cache_data
def wards() -> gpd.GeoDataFrame:
    return gpd.read_file(DATA / "wards.geojson")


@st.cache_data
def table(name: str) -> pd.DataFrame:
    p = DATA / "tables" / name
    return pd.read_csv(p) if p.exists() else pd.DataFrame()


@st.cache_data
def jsonf(name: str) -> dict:
    p = DATA / "tables" / name
    return json.loads(p.read_text()) if p.exists() else {}


@st.cache_data
def geo(name: str) -> gpd.GeoDataFrame:
    p = DATA / name
    return gpd.read_file(p) if p.exists() else gpd.GeoDataFrame()


def base_map(zoom=11, height=640):
    import leafmap.foliumap as leafmap
    m = leafmap.Map(center=CENTER, zoom=zoom, draw_control=False, measure_control=False, fullscreen_control=True,
                    locate_control=False, attribution_control=True)
    m.add_basemap("Esri.WorldGrayCanvas")   # light, neutral basemap available in leafmap
    return m


def add_raster_tiles(m, layer: str, name: str | None = None, opacity: float = 0.8):
    m.add_tile_layer(url=TILES_URL.format(layer=layer), name=name or LAYERS.get(layer, {}).get("title", layer),
                     attribution="ThermOS AI", opacity=opacity, max_native_zoom=14, max_zoom=18)


def legend_html(layer: str) -> str:
    L = LAYERS.get(layer)
    if not L:
        return ""
    if L.get("type") == "categorical":
        items = "".join(f"<div><span style='display:inline-block;width:14px;height:14px;background:{c};margin-right:6px;border:1px solid #999'></span>{n}</div>"
                        for n, c in zip(L["names"], L["colors"]))
        return f"<div class='small'><b>{L['title']}</b>{items}</div>"
    stops = ",".join(L["colors"])
    return (f"<div class='small'><b>{L['title']}</b> ({L.get('units','')})<div style='height:12px;background:linear-gradient(to right,{stops});"
            f"border:1px solid #999'></div><div style='display:flex;justify-content:space-between'><span>{L['vmin']:.4g}</span><span>{L['vmax']:.4g}</span></div></div>")


def choropleth(m, gdf, column, name, cmap="YlOrRd", tooltip=None, k=5, scheme="Quantiles", reverse=False):
    import branca.colormap as cm
    vals = gdf[column].astype(float)
    q = np.nanquantile(vals, np.linspace(0, 1, k + 1))
    colors = cm.linear.__getattribute__(cmap).scale(vals.min(), vals.max()) if hasattr(cm.linear, cmap) else cm.linear.YlOrRd_09.scale(vals.min(), vals.max())
    def style(f):
        v = f["properties"].get(column)
        return dict(fillColor=colors(v) if v is not None else "#cccccc", color="#555", weight=0.4, fillOpacity=0.75)
    m.add_geojson(json.loads(gdf.to_json()), layer_name=name, style_callback=style,
                  info_mode="on_hover", fields=tooltip or ["ward_name", column])
    colors.caption = name
    m.add_child(colors)
    return m


def fmt(x, d=2):
    try:
        return f"{x:,.{d}f}"
    except Exception:
        return str(x)
