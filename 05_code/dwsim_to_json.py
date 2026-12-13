"""
dwsim_to_json.py - read a DWSIM flowsheet file (.dwxmz or .dwxml) and write it as JSON.

The JSON holds what a tool like a plant builder needs to redraw and understand the plant:
  * units        - each piece of equipment: tag, type, position on the drawing
  * streams      - material streams (T, P, flows, composition) and energy streams (power)
  * connections  - which object feeds which (from -> to)

It reads the file directly: DWSIM does not need to be installed and nothing is re-simulated.
It uses only the Python standard library.

Usage (from the project root):
    python 05_code/dwsim_to_json.py 04_models_and_simulations/step5_upgrading/hpws_final.dwxmz
    -> writes hpws_final.json next to the input file (or give a second path for the output)
"""
from __future__ import annotations

import json
import sys
import zipfile
import xml.etree.ElementTree as ET
from pathlib import Path


# ---------------------------------------------------------------- step 1: open the file
def load_xml(path: Path) -> ET.Element:
    """A .dwxmz is a zip archive holding one .xml file; a .dwxml is that XML directly."""
    if path.suffix.lower() == ".dwxmz":
        with zipfile.ZipFile(path) as z:
            return ET.fromstring(z.read(z.namelist()[0]))
    return ET.parse(path).getroot()


def num(element: ET.Element | None, tag: str) -> float | None:
    """Read a number stored as text under <tag>; None if missing or empty."""
    text = element.findtext(tag) if element is not None else None
    try:
        return float(text)
    except (TypeError, ValueError):
        return None


# ------------------------------------------------- step 2: read the stream data (physics)
def material_stream_data(sim_obj: ET.Element) -> dict:
    """Overall ('Mixture') phase of a material stream, converted from DWSIM's SI units."""
    mixture = sim_obj.find("Phases")[0]                        # phase 0 = whole stream
    props = next(p for p in mixture.findall("Properties") if len(p))  # the filled one
    T, P = num(props, "temperature"), num(props, "pressure")          # K, Pa
    m, n = num(props, "massflow"), num(props, "molarflow")            # kg/s, mol/s
    rho, vol = num(props, "density"), num(props, "volumetric_flow")  # kg/m3, m3/s
    # Phase 2 is the vapour; its 'molarfraction' is the vapour fraction (absent = no vapour).
    phases = sim_obj.find("Phases")
    vap = next((p for p in phases[2].findall("Properties") if len(p)), None)
    liq = next((p for p in phases[1].findall("Properties") if len(p)), None)
    vf = num(vap, "molarfraction")
    if vf is None:
        lf = num(liq, "molarfraction")
        vf = 1.0 - lf if lf is not None else None
    comp = {}
    for c in mixture.find("Compounds"):
        x = num(c, "MoleFraction")
        if x:                                                  # skip compounds at zero
            comp[c.findtext("ComponentName")] = round(x, 6)
    return {
        "temperature_C": round(T - 273.15, 2) if T is not None else None,
        "pressure_bar": round(P / 1e5, 4) if P is not None else None,
        "mass_flow_kg_h": round(m * 3600, 3) if m is not None else None,
        "molar_flow_kmol_h": round(n * 3.6, 4) if n is not None else None,
        "vapour_fraction": round(vf, 4) if vf is not None else None,
        "density_kg_m3": round(rho, 3) if rho is not None else None,
        "volume_flow_m3_h": round(vol * 3600, 3) if vol is not None else None,
        "mole_fractions": comp,
    }


# ------------------------------------------------------------------ step 3: convert
def convert(path: Path) -> dict:
    root = load_xml(path)

    # Each object appears twice in the file:
    #   SimulationObjects -> the physics (flows, temperatures ...), keyed by an internal ID
    #   GraphicObjects    -> the drawing (the tag you typed, x/y position, connectors)
    sim = {o.findtext("Name"): o for o in root.find("SimulationObjects")}
    graphics = list(root.find("GraphicObjects"))
    tag_of = {g.findtext("Name"): g.findtext("Tag") for g in graphics}   # ID -> "K-101"

    units, streams, links = [], [], set()
    for g in graphics:
        obj_id, tag, kind = g.findtext("Name"), g.findtext("Tag"), g.findtext("ObjectType")
        position = {"x": num(g, "X"), "y": num(g, "Y")}

        if kind == "MaterialStream":
            streams.append({"tag": tag, "kind": "material",
                            **material_stream_data(sim[obj_id]), "position": position})
        elif kind == "EnergyStream":
            streams.append({"tag": tag, "kind": "energy",
                            "power_kW": round(num(sim[obj_id], "EnergyFlow") or 0.0, 3),
                            "position": position})
        else:
            units.append({"tag": tag, "type": kind, "position": position})

        # Connections: every connector says which object it is attached to.
        for c in g.find("OutputConnectors"):
            if c.get("IsAttached") == "true":
                links.add((tag, tag_of[c.get("AttachedToObjID")]))
        for c in g.find("InputConnectors"):
            if c.get("IsAttached") == "true":
                links.add((tag_of[c.get("AttachedFromObjID")], tag))

    pp = root.find("PropertyPackages")[0]
    return {
        "source_file": path.name,
        "property_package": pp.findtext("ComponentName"),
        "compounds": [c.findtext("Name") for c in root.find("Compounds")],
        "units": units,
        "streams": streams,
        "connections": [{"from": a, "to": b} for a, b in sorted(links)],
    }


# --------------------------------------------------------------------- step 4: save
def main() -> None:
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    src = Path(sys.argv[1])
    out = Path(sys.argv[2]) if len(sys.argv) > 2 else src.with_suffix(".json")
    data = convert(src)
    out.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"{src.name}: {len(data['units'])} units, {len(data['streams'])} streams, "
          f"{len(data['connections'])} connections -> {out}")


if __name__ == "__main__":
    main()
