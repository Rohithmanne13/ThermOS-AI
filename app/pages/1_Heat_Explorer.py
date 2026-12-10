import streamlit as st
import streamlit.components.v1 as components

from common import page_setup, LAYERS, base_map, add_raster_tiles, legend_html, TILES_URL, CENTER

page_setup("Heat Explorer")
st.markdown("10 m land-surface temperature (guided deep super-resolution), surface-UHI, UTFVI, land cover and LCZ. "
            "Use **compare** to put day and night (or any two layers) side by side.")
groups = {k: v for k, v in LAYERS.items() if v.get("group") in ("heat", "land", "form")}
names = {v["title"]: k for k, v in groups.items()}
mode = st.radio("Mode", ["Single layer", "Compare (split map)"], horizontal=True)
if not names:
    st.warning("No raster tiles found — run scripts/s26_app_data.py")
    st.stop()
if mode == "Single layer":
    sel = st.selectbox("Layer", list(names), index=0)
    op = st.slider("Opacity", 0.2, 1.0, 0.8)
    m = base_map()
    add_raster_tiles(m, names[sel], sel, op)
    m.to_streamlit(height=650)
    st.markdown(legend_html(names[sel]), unsafe_allow_html=True)
    st.caption(LAYERS[names[sel]].get("note", ""))
else:
    a, b = st.columns(2)
    la = a.selectbox("Left", list(names), index=0)
    lb = b.selectbox("Right", list(names), index=min(1, len(names) - 1))
    import leafmap.foliumap as leafmap
    m = leafmap.Map(center=CENTER, zoom=12)
    m.split_map(left_layer=TILES_URL.format(layer=names[la]), right_layer=TILES_URL.format(layer=names[lb]),
                left_label=la, right_label=lb)
    m.to_streamlit(height=650)
    c1, c2 = st.columns(2)
    c1.markdown(legend_html(names[la]), unsafe_allow_html=True)
    c2.markdown(legend_html(names[lb]), unsafe_allow_html=True)
