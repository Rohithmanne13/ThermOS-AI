"""Publication map helpers (matplotlib): north arrow, scale bar (UTM metres), boundaries, colour bars."""
from __future__ import annotations

import matplotlib as mpl
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.patches import FancyArrow, Rectangle

mpl.rcParams.update({"font.family": "DejaVu Sans", "font.size": 8, "axes.titlesize": 9, "axes.labelsize": 8,
                     "savefig.dpi": 300, "figure.dpi": 110, "axes.spines.top": False, "axes.spines.right": False})


def extent(grid):
    x0, y0, x1, y1 = grid.bounds
    return [x0, x1, y0, y1]


def north_arrow(ax, x=0.94, y=0.90, size=0.07):
    ax.annotate("N", xy=(x, y), xytext=(x, y - size), xycoords="axes fraction", ha="center", va="center", fontsize=9,
                fontweight="bold", arrowprops=dict(facecolor="black", width=3, headwidth=9, headlength=8))


def scale_bar(ax, length_km=5, loc=(0.05, 0.05), segments=2):
    x0, x1 = ax.get_xlim(); y0, y1 = ax.get_ylim()
    L = length_km * 1000
    bx = x0 + loc[0] * (x1 - x0); by = y0 + loc[1] * (y1 - y0)
    h = 0.012 * (y1 - y0)
    for i in range(segments):
        ax.add_patch(Rectangle((bx + i * L / segments, by), L / segments, h, facecolor="black" if i % 2 == 0 else "white",
                               edgecolor="black", lw=0.6, zorder=10))
    ax.text(bx, by + 1.8 * h, "0", ha="center", fontsize=6.5, zorder=10)
    ax.text(bx + L, by + 1.8 * h, f"{length_km} km", ha="center", fontsize=6.5, zorder=10)


def clean(ax, grid=None, crs_note=True):
    ax.set_xticks([]); ax.set_yticks([])
    for s in ax.spines.values():
        s.set_visible(True); s.set_linewidth(0.5)
    if crs_note:
        ax.text(0.99, 0.01, "EPSG:32643", transform=ax.transAxes, ha="right", va="bottom", fontsize=5.5, color="#555")


def show_raster(ax, arr, grid, cmap="inferno", vmin=None, vmax=None, title=None, cbar_label=None, boundary=None, **kw):
    im = ax.imshow(arr, extent=extent(grid), cmap=cmap, vmin=vmin, vmax=vmax, interpolation="nearest", **kw)
    if boundary is not None:
        boundary.boundary.plot(ax=ax, color="black", lw=0.4)
    if title:
        ax.set_title(title)
    if cbar_label is not None:
        cb = plt.colorbar(im, ax=ax, fraction=0.035, pad=0.01)
        cb.set_label(cbar_label)
        cb.ax.tick_params(labelsize=6.5)
    clean(ax)
    return im


def categorical_legend(ax, colors, labels, loc="lower right", ncol=1, fontsize=6):
    from matplotlib.patches import Patch
    ax.legend(handles=[Patch(facecolor=c, edgecolor="#444", lw=0.3, label=l) for c, l in zip(colors, labels)],
              loc=loc, ncol=ncol, fontsize=fontsize, frameon=True, framealpha=0.9)


def cat_image(arr, colors):
    """uint8 class codes (1..K) -> RGBA image; 0 = transparent."""
    from matplotlib.colors import to_rgba
    out = np.zeros((*arr.shape, 4))
    for k, c in enumerate(colors, start=1):
        out[arr == k] = to_rgba(c)
    return out
