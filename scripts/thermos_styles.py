"""Shared categorical styles for QGIS layouts (kept free of numpy so PyQGIS's python can import it)."""
LULC = {1: ("#d7301f", "Built-up"), 2: ("#1a9850", "Tree canopy"), 3: ("#a6d96a", "Low vegetation"),
        4: ("#d9b365", "Bare / soil / construction"), 5: ("#2b83ba", "Water")}
_LCZ_C = ["#8c0000", "#d10000", "#ff0000", "#bf4d00", "#ff6600", "#ff9955", "#faee05", "#bcbcbc", "#ffccaa",
          "#555555", "#006a00", "#00aa00", "#648525", "#b9db79", "#000000", "#fbf7ae", "#6a6aff"]
_LCZ_L = ["1 Compact high-rise", "2 Compact mid-rise", "3 Compact low-rise", "4 Open high-rise", "5 Open mid-rise",
          "6 Open low-rise", "7 Lightweight low-rise", "8 Large low-rise", "9 Sparsely built", "10 Heavy industry",
          "A Dense trees", "B Scattered trees", "C Bush, scrub", "D Low plants", "E Bare rock or paved",
          "F Bare soil or sand", "G Water"]
LCZ = {i + 1: (c, l) for i, (c, l) in enumerate(zip(_LCZ_C, _LCZ_L))}
UTFVI = {1: ("#1a9850", "None (excellent)"), 2: ("#91cf60", "Weak (good)"), 3: ("#d9ef8b", "Middle (normal)"),
         4: ("#fee08b", "Strong (bad)"), 5: ("#fc8d59", "Stronger (worse)"), 6: ("#d73027", "Strongest (worst)")}
