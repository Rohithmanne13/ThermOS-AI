"""P13: QGIS cartography (headless PyQGIS, run with bin/qpy).

Builds qgis/thermos.qgz (all layers, styled, grouped) and exports print layouts (A4 landscape, 300 dpi PNG + PDF) to
outputs/maps/: title, legend with units, scale bar (km), north arrow, locator inset, CRS + source + author text.
Also a QGIS Atlas: one page per GBA ward (outputs/maps/atlas_ward_profiles.pdf).
Usage: bin/qpy scripts/s28_qgis.py
"""
import json
import os
import sys
from pathlib import Path

from qgis.core import QgsMapLayerLegendUtils, QgsWkbTypes
from qgis.core import (QgsApplication, QgsProject, QgsRasterLayer, QgsVectorLayer, QgsCoordinateReferenceSystem,
                       QgsColorRampShader, QgsRasterShader, QgsSingleBandPseudoColorRenderer, QgsPalettedRasterRenderer,
                       QgsGraduatedSymbolRenderer, QgsCategorizedSymbolRenderer, QgsRendererCategory, QgsSymbol,
                       QgsPrintLayout, QgsLayoutItemMap, QgsLayoutItemLegend, QgsLayoutItemScaleBar, QgsLayoutItemLabel,
                       QgsLayoutItemPicture, QgsLayoutPoint, QgsLayoutSize, QgsUnitTypes, QgsLayoutExporter,
                       QgsRectangle, QgsLayerTreeLayer, QgsClassificationQuantile, QgsGradientColorRamp, QgsStyle,
                       QgsFillSymbol, QgsSimpleLineSymbolLayer, QgsLayoutItemPage, QgsLegendStyle, QgsMapLayerLegendUtils,
                       QgsRendererRange, QgsLayoutMeasurement)
from qgis.PyQt.QtGui import QColor, QFont

REPO = Path(__file__).resolve().parents[1]
DATA = Path("/home/rohith/thermos-data/processed")
OUT = REPO / "outputs" / "maps"
OUT.mkdir(parents=True, exist_ok=True)
AUTH = "ThermOS AI — M. Rohith Sai, S. Suhith Reddy, A. Aakash, C. Tharun Sai Pranav (DAS 703)"

qgs = QgsApplication([], False)
qgs.setPrefixPath(os.environ.get("QGIS_PREFIX_PATH", ""), True)
qgs.initQgis()
proj = QgsProject.instance()
proj.setCrs(QgsCoordinateReferenceSystem("EPSG:32643"))
root = proj.layerTreeRoot()


def ramp_raster(path, name, colors, vmin, vmax, group=None, band=1):
    lyr = QgsRasterLayer(str(path), name)
    if not lyr.isValid():
        print("invalid", path); return None
    sh = QgsColorRampShader(vmin, vmax)
    sh.setColorRampType(QgsColorRampShader.Interpolated)
    n = len(colors)
    sh.setColorRampItemList([QgsColorRampShader.ColorRampItem(vmin + (vmax - vmin) * i / (n - 1), QColor(c), f"{vmin + (vmax - vmin) * i / (n - 1):.1f}") for i, c in enumerate(colors)])
    rs = QgsRasterShader(); rs.setRasterShaderFunction(sh)
    lyr.setRenderer(QgsSingleBandPseudoColorRenderer(lyr.dataProvider(), band, rs))
    add(lyr, group)
    return lyr


def palette_raster(path, name, classes: dict, group=None, band=1):
    lyr = QgsRasterLayer(str(path), name)
    if not lyr.isValid():
        print("invalid", path); return None
    cl = [QgsPalettedRasterRenderer.Class(v, QColor(c), lab) for v, (c, lab) in classes.items()]
    lyr.setRenderer(QgsPalettedRasterRenderer(lyr.dataProvider(), band, cl))
    add(lyr, group)
    return lyr


def add(lyr, group):
    proj.addMapLayer(lyr, False)
    g = root.findGroup(group) or root.insertGroup(0, group)
    g.addLayer(lyr)


def vector(path, name, group, layer=None):
    uri = f"{path}|layername={layer}" if layer else str(path)
    v = QgsVectorLayer(uri, name, "ogr")
    if not v.isValid():
        print("invalid vector", path, layer); return None
    add(v, group)
    return v


INF = ["#000004", "#3b0f70", "#8c2981", "#de4968", "#fe9f6d", "#fcfdbf"]
RDBU = ["#2166ac", "#67a9cf", "#d1e5f0", "#f7f7f7", "#fddbc7", "#ef8a62", "#b2182b"]
GRN = ["#f7fcf5", "#c7e9c0", "#74c476", "#238b45", "#00441b"]
from thermos_styles import LULC, LCZ, UTFVI  # noqa: E402  (small module written alongside, see below)

# ---------------- layers
wards = vector(DATA / "hvi" / "hvi_wards.gpkg", "GBA wards (HVI)", "Boundaries & people")
city_ring = vector(DATA / "aoi.gpkg", "Rural reference ring", "Boundaries & people", "rural_ring")
if city_ring:
    city_ring.renderer().symbol().setColor(QColor("#d9d9d9")); city_ring.renderer().symbol().symbolLayer(0).setStrokeColor(QColor("#969696"))
lst_d = ramp_raster(DATA / "lst10" / "lst10_day_resnet.tif", "Day LST 10 m (°C)", INF, 30, 45, "Heat")
lst_n = ramp_raster(DATA / "lst10" / "lst10_night_premonsoon_resnet.tif", "Night LST 10 m (°C)", INF, 18, 26, "Heat")
lst_o = ramp_raster(DATA / "lst" / "comp_pm_2023_2025_lst_sc_region100.tif", "Day LST Landsat 100 m (°C)", INF, 30, 45, "Heat")
eco = ramp_raster(DATA / "ecostress" / "eco_night_premonsoon_region70.tif", "Night LST ECOSTRESS 70 m (°C)", INF, 18, 26, "Heat")
sn = ramp_raster(DATA / "heat" / "suhi_night_city10.tif", "Night SUHI (K)", RDBU, -4, 4, "Heat")
sd = ramp_raster(DATA / "heat" / "suhi_day_city10.tif", "Day SUHI (K)", RDBU, -8, 8, "Heat")
ud = palette_raster(DATA / "heat" / "utfvi_day_city10.tif", "UTFVI day", UTFVI, "Heat", band=2)
un = palette_raster(DATA / "heat" / "utfvi_night_city10.tif", "UTFVI night", UTFVI, "Heat", band=2)
lu = palette_raster(DATA / "lulc" / "lulc_best_city10.tif", "LULC 10 m", LULC, "Land")
lcz = palette_raster(DATA / "lcz" / "lcz_cnn_city100.tif", "Local Climate Zones 100 m", LCZ, "Land")
st = DATA / "features" / "static_city10.tif"
from osgeo import gdal  # band indices of the static stack come from its band descriptions (order can change between runs)
_ds = gdal.Open(str(st))
SB = {_ds.GetRasterBand(i).GetDescription(): i for i in range(1, _ds.RasterCount + 1)}
_ds = None
bh = ramp_raster(st, "Building height (m)", ["#ffffcc", "#fd8d3c", "#bd0026", "#49006a"], 0, 25, "3-D form", band=SB["bldg_h_mean"])
svf = ramp_raster(st, "Sky view factor", ["#08306b", "#6baed6", "#f7fbff"], 0.4, 1.0, "3-D form", band=SB["svf"])
cc = ramp_raster(st, "Canopy cover", GRN, 0, 1, "3-D form", band=SB["canopy_cover"])
dom_d = palette_raster(DATA / "drivers" / "dominant_driver_lst_day.tif", "Dominant driver (day)", {}, "Drivers") if False else None
hvi_r = ramp_raster(DATA / "hvi" / "hvi_100m.tif", "HVI 100 m", ["#ffffb2", "#fecc5c", "#fd8d3c", "#f03b20", "#bd0026"], 0, 1, "Boundaries & people")
pdn = ramp_raster(DATA / "optim" / "plan_dT_night_100m.tif", "Plan night ΔLST (K)", ["#08306b", "#4292c6", "#deebf7", "#ffffff"], -1, 0, "Plan")
plan = vector(DATA / "optim" / "plan_main.gpkg", "Optimised interventions", "Plan")
if plan and plan.geometryType() == QgsWkbTypes.PointGeometry:
    plan.renderer().symbol().setSize(1.0); plan.renderer().symbol().setColor(QColor("#542788")); plan.setOpacity(0.55)

# wards graduated by HVI
if wards:
    r = QgsGraduatedSymbolRenderer("hvi")
    r.setClassificationMethod(QgsClassificationQuantile())
    r.updateClasses(wards, 5)
    r.updateColorRamp(QgsGradientColorRamp(QColor("#ffffb2"), QColor("#bd0026")))
    wards.setRenderer(r)
proj.write(str(REPO / "qgis" / "thermos.qgz"))
print("project written")


# ---------------- layouts
def layout(name, title, layers, legend_title, extent_layer=None, note=""):
    lay = QgsPrintLayout(proj); lay.initializeDefaults(); lay.setName(name)
    page = lay.pageCollection().page(0)
    page.setPageSize("A4", QgsLayoutItemPage.Landscape)
    m = QgsLayoutItemMap(lay)
    m.attemptMove(QgsLayoutPoint(8, 20, QgsUnitTypes.LayoutMillimeters))
    m.attemptResize(QgsLayoutSize(190, 172, QgsUnitTypes.LayoutMillimeters))   # map frame ends at 192 mm
    ls = [l for l in layers if l is not None]
    ls = [l for l in ls if isinstance(l, QgsVectorLayer)] + [l for l in ls if not isinstance(l, QgsVectorLayer)]   # first = drawn on top
    m.setLayers(([wards] if wards and wards not in layers else [])[:0] + ls + ([wards] if wards and wards not in layers else []))
    ext = (extent_layer or wards).extent(); ext.scale(1.04)
    m.zoomToExtent(ext); m.setFrameEnabled(True)   # zoomToExtent keeps the frame size (setExtent resizes it)
    lay.addLayoutItem(m)
    t = QgsLayoutItemLabel(lay); t.setText(title); t.setFont(QFont("Arial", 16, QFont.Bold)); t.adjustSizeToText()
    t.attemptMove(QgsLayoutPoint(8, 6, QgsUnitTypes.LayoutMillimeters)); lay.addLayoutItem(t)
    lg = QgsLayoutItemLegend(lay); lg.setTitle(legend_title); lg.setLinkedMap(m)
    lg.setAutoUpdateModel(False)
    model = lg.model(); rg = model.rootGroup(); rg.clear()
    for l in layers:
        if l is not None:
            nl = rg.addLayer(l)
            if isinstance(l, QgsRasterLayer) and isinstance(l.renderer(), QgsSingleBandPseudoColorRenderer):
                # drop the technical "Band 1 (Gray)" legend node, keep the colour ramp
                n_nodes = len(model.layerLegendNodes(nl))
                if n_nodes > 1:
                    QgsMapLayerLegendUtils.setLegendNodeOrder(nl, list(range(1, n_nodes)))
                    model.refreshLayerLegend(nl)
    lg.attemptMove(QgsLayoutPoint(203, 20, QgsUnitTypes.LayoutMillimeters)); lay.addLayoutItem(lg)
    sb = QgsLayoutItemScaleBar(lay); sb.setStyle("Single Box"); sb.setLinkedMap(m); sb.setUnits(QgsUnitTypes.DistanceKilometers)
    sb.setNumberOfSegments(4); sb.setNumberOfSegmentsLeft(0); sb.setUnitsPerSegment(2.5); sb.setUnitLabel("km")
    sb.attemptMove(QgsLayoutPoint(12, 180, QgsUnitTypes.LayoutMillimeters)); lay.addLayoutItem(sb)
    na = QgsLayoutItemPicture(lay); na.setPicturePath(":/images/north_arrows/layout_default_north_arrow.svg")
    na.attemptMove(QgsLayoutPoint(182, 22, QgsUnitTypes.LayoutMillimeters)); na.attemptResize(QgsLayoutSize(12, 16, QgsUnitTypes.LayoutMillimeters))
    lay.addLayoutItem(na)
    inset = QgsLayoutItemMap(lay)
    inset.attemptMove(QgsLayoutPoint(232, 150, QgsUnitTypes.LayoutMillimeters)); inset.attemptResize(QgsLayoutSize(55, 45, QgsUnitTypes.LayoutMillimeters))
    inset.setLayers([l for l in [wards, city_ring] if l]); e = city_ring.extent() if city_ring else ext; e.scale(1.1)
    inset.setExtent(e); inset.setFrameEnabled(True); lay.addLayoutItem(inset)
    foot = QgsLayoutItemLabel(lay)
    foot.setText(f"CRS: WGS 84 / UTM zone 43N (EPSG:32643) · {note}\n{AUTH} · Data: USGS Landsat, ESA/Copernicus Sentinel-2, NASA MODIS & ECOSTRESS, "
                 "Google Open Buildings 2.5D, Meta/WRI canopy height, ESA WorldCover, WorldPop R2025A, © OpenStreetMap contributors, OpenCity (GBA wards)")
    foot.setFont(QFont("Arial", 6)); foot.attemptMove(QgsLayoutPoint(8, 194, QgsUnitTypes.LayoutMillimeters))   # below the frame
    foot.attemptResize(QgsLayoutSize(220, 13, QgsUnitTypes.LayoutMillimeters)); lay.addLayoutItem(foot)   # wraps left of the inset
    proj.layoutManager().addLayout(lay)
    ex = QgsLayoutExporter(lay)
    s = QgsLayoutExporter.ImageExportSettings(); s.dpi = 300
    ex.exportToImage(str(OUT / f"{name}.png"), s)
    ex.exportToPdf(str(OUT / f"{name}.pdf"), QgsLayoutExporter.PdfExportSettings())
    print("exported", name)


MAPS = [
    ("01_study_area", "Study area: Greater Bengaluru Authority (369 wards) and rural reference ring", [wards, city_ring], "Legend", city_ring, "Ward boundaries: GBA delimitation notified 19 Nov 2025"),
    ("02_lulc", "Land use / land cover (10 m, 2024 pre-monsoon)", [lu], "LULC", None, "Best of RF / SVM / U-Net / MLC / HBC"),
    ("03_lcz", "Local Climate Zones (100 m, ResNet-18 CNN)", [lcz], "LCZ (Stewart & Oke 2012)", None, ""),
    ("04_lst_observed", "Observed LST: Landsat day (100 m)", [lst_o], "°C", None, "Pre-monsoon 2023–2025 median, single-channel retrieval"),
    ("04b_lst_ecostress", "Observed LST: ECOSTRESS night (70 m)", [eco], "°C", None, "21:00–03:00 IST, pre-monsoon composite"),
    ("05_lst10_day", "Day LST at 10 m (guided deep super-resolution)", [lst_d], "°C", None, "Estimate consistent with Landsat 100 m"),
    ("05b_lst10_night", "Night LST at 10 m (guided deep super-resolution)", [lst_n], "°C", None, "Estimate consistent with ECOSTRESS 70 m"),
    ("07_suhi_night", "Night surface UHI (LST minus rural reference)", [sn], "K", None, ""),
    ("07b_suhi_day", "Day surface UHI (LST minus rural reference)", [sd], "K", None, "Negative = cooler than the rural ring"),
    ("07c_utfvi_night", "Urban Thermal Field Variance Index — night", [un], "UTFVI class", None, "Liu & Zhang (2011) thresholds, kelvin"),
    ("09_building_height", "Mean building height (Open Buildings 2.5D, 2023)", [bh], "m", None, ""),
    ("09b_canopy", "Tree canopy cover (Meta/WRI 1 m canopy height ≥ 3 m)", [cc], "fraction", None, ""),
    ("12_hvi", "Ward heat-vulnerability index (AHP weights)", [wards], "HVI quintiles", None, "Exposure · population & sensitivity · adaptive capacity"),
    ("13_plan", "Optimised cooling plan (₹50 crore) and predicted night ΔLST", [pdn, plan], "Plan", None, "ILP with ≥40 % spend in very-high-HVI wards"),
]
for args in MAPS:
    try:
        layout(*args)
    except Exception as e:
        print("layout failed", args[0], repr(e)[:200])

# ---------------- atlas: one page per ward
try:
    lay = QgsPrintLayout(proj); lay.initializeDefaults(); lay.setName("atlas")
    lay.pageCollection().page(0).setPageSize("A4", QgsLayoutItemPage.Portrait)
    atlas = lay.atlas(); atlas.setCoverageLayer(wards); atlas.setEnabled(True); atlas.setPageNameExpression('"ward_name"')
    m = QgsLayoutItemMap(lay); m.attemptMove(QgsLayoutPoint(10, 30, QgsUnitTypes.LayoutMillimeters))
    m.attemptResize(QgsLayoutSize(190, 150, QgsUnitTypes.LayoutMillimeters)); m.setLayers([l for l in [wards, lst_n] if l])
    m.setAtlasDriven(True); m.setAtlasScalingMode(QgsLayoutItemMap.Auto); m.setFrameEnabled(True); lay.addLayoutItem(m)
    t = QgsLayoutItemLabel(lay)
    t.setText('[% "ward_name" %] ([% "Corporation" %]) — HVI rank [% "hvi_rank" %] of 369\n'
              'Night LST [% round("night_lst_mean",1) %] °C · Day LST [% round("day_lst_mean",1) %] °C · '
              'Population 2025 [% round("pop2025",0) %] · Canopy [% round("canopy_cover"*100,0) %] % · 65+ [% round("age65plus"*100,1) %] %')
    t.setFont(QFont("Arial", 11)); t.attemptMove(QgsLayoutPoint(10, 8, QgsUnitTypes.LayoutMillimeters))
    t.attemptResize(QgsLayoutSize(190, 20, QgsUnitTypes.LayoutMillimeters)); lay.addLayoutItem(t)
    proj.layoutManager().addLayout(lay)
    s = QgsLayoutExporter.PdfExportSettings(); s.dpi = 150
    QgsLayoutExporter.exportToPdf(atlas, str(OUT / "atlas_ward_profiles.pdf"), s)
    print("atlas exported")
except Exception as e:
    print("atlas failed", repr(e)[:300])
proj.write(str(REPO / "qgis" / "thermos.qgz"))
qgs.exitQgis()
