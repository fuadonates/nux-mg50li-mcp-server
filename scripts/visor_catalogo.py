"""Exporta el catálogo local de controles para compilar el visor sin acceder a MIDI."""

import json

from nux_mg50_mcp.device_catalog import BLOCKS, CATALOG

models = {
    k: {m: dict(c) for m, c in CATALOG[k].get("models", {}).items()} for k in BLOCKS if k in CATALOG
}
models["IR"] = {
    name: dict.fromkeys(("level", "low cut", "high cut", "pan")) for name in CATALOG["IR"]["slots"]
}
# La etapa de potencia que el visor lee de los bytes del preset (visor_respaldo.py).
POWER = ["EL84", "EL34", "6V6", "6L6", "Solid State"]
for controls in models["AMP"].values():
    number = {"type": "number", "min": 0, "max": 100}
    controls.update({"power amp": POWER, "bias": dict(number), "level": dict(number)})
print(json.dumps(models))
