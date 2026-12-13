"""
json_to_dwsim.py - build a DWSIM flowsheet from a plant described in JSON, run it, and
send the results back as JSON.  (Workflow 2: Plant Builder -> DWSIM -> Plant Builder.)

  design JSON  ->  DWSIM builds the plant  ->  DWSIM simulates  ->  .dwxmz  ->  results JSON
                   (through its automation API)                     (read by dwsim_to_json.py)

The design JSON is a stand-in for Plant Builder's real format, which we do not have yet.
Only TYPE_MAP and read_design() would change once we have it.

Supported unit types: compressor, cooler, pump, valve, mixer, separator.
Needs DWSIM 10 installed (see dwsim_bridge.py).

Usage (from the project root):
    python 05_code/json_to_dwsim.py 04_models_and_simulations/plantbuilder_demo/biogas_drying_design.json
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from dwsim_bridge import load_dwsim  # noqa: E402
from dwsim_to_json import convert    # noqa: E402  (reused to read the results back)

# ------------------------------------------------- the dictionary: design type -> DWSIM type
TYPE_MAP = {
    "compressor": "Compressor",
    "cooler": "Cooler",
    "pump": "Pump",
    "valve": "Valve",
    "mixer": "NodeIn",        # DWSIM's internal name for a mixer
    "separator": "Vessel",    # gas/liquid separator (flash drum)
}
# Units that need an energy stream, and which way the energy flows.
ENERGY_IN = {"compressor", "pump"}   # power goes INTO the unit
ENERGY_OUT = {"cooler"}              # heat comes OUT of the unit
SEPARATOR_PORTS = {"vapour": 0, "liquid": 1}


def build(design: dict):
    """Steps 1-4: create the flowsheet, the units, the streams, the links and the specs."""
    dw = load_dwsim()
    from DWSIM.UnitOperations.UnitOperations import Compressor, Cooler, Pump, Valve  # type: ignore

    interf = dw.Automation3()
    sim = interf.CreateFlowsheet()

    # Step 1 - chemistry: compounds and thermodynamic model
    for c in design["compounds"]:
        sim.AddCompound(c)
    sim.CreateAndAddPropertyPackage(design["property_package"])

    objs = {}
    def add(kind: str, tag: str, x=0, y=0):
        objs[tag] = sim.AddObject(getattr(dw.ObjectType, kind), x, y, tag).GetAsObject()
        return objs[tag]

    # Step 2 - units, using the dictionary
    units = {u["tag"]: u for u in design["units"]}
    for tag, u in units.items():
        if u["type"] not in TYPE_MAP:
            raise ValueError(f"{tag}: unit type '{u['type']}' is not in TYPE_MAP")
        add(TYPE_MAP[u["type"]], tag, u.get("x", 0), u.get("y", 0))

    # Material streams = every name in the connections that is not a unit
    for link in design["connections"]:
        for tag in (link["from"], link["to"]):
            if tag not in objs:
                add("MaterialStream", tag)

    # Step 3 - connections
    for link in design["connections"]:
        a, b = link["from"], link["to"]
        port = SEPARATOR_PORTS.get(link.get("port"), -1)   # -1 = next free port
        sim.ConnectObjects(objs[a].GraphicObject, objs[b].GraphicObject, port, -1)

    # Energy streams, created automatically for the units that need one
    for tag, u in units.items():
        if u["type"] in ENERGY_IN:
            e = add("EnergyStream", f"W-{tag}")
            sim.ConnectObjects(e.GraphicObject, objs[tag].GraphicObject, -1, -1)
        elif u["type"] in ENERGY_OUT:
            e = add("EnergyStream", f"Q-{tag}")
            sim.ConnectObjects(objs[tag].GraphicObject, e.GraphicObject, -1, -1)

    # Step 4 - specifications: what each unit must do, and what enters the plant
    for tag, u in units.items():
        o, t = objs[tag], u["type"]
        if t == "compressor":
            o.CalcMode = Compressor.CalculationMode.OutletPressure
            o.POut = u["outlet_pressure_bar"] * 1e5
            o.AdiabaticEfficiency = u.get("efficiency_pct", 75.0)   # DWSIM wants percent
        elif t == "pump":
            o.CalcMode = Pump.CalculationMode.OutletPressure
            o.Pout = u["outlet_pressure_bar"] * 1e5
            o.Eficiencia = u.get("efficiency_pct", 75.0)
        elif t == "cooler":
            o.CalcMode = Cooler.CalculationMode.OutletTemperature
            o.OutletTemperature = u["outlet_temperature_C"] + 273.15
            o.DeltaP = 0.0
        elif t == "valve":
            o.CalcMode = Valve.CalculationMode.OutletPressure
            o.OutletPressure = u["outlet_pressure_bar"] * 1e5

    for tag, f in design["feeds"].items():
        s = objs[tag]
        z = [f["mole_fractions"].get(c, 0.0) for c in design["compounds"]]
        s.SetOverallComposition(dw.System.Array[float]([x / sum(z) for x in z]))
        s.SetTemperature(f["temperature_C"] + 273.15)
        s.SetPressure(f["pressure_bar"] * 1e5)
        s.SetMolarFlow(f["molar_flow_kmol_h"] / 3.6)          # kmol/h -> mol/s

    return interf, sim


def main() -> None:
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    src = Path(sys.argv[1])
    design = json.loads(src.read_text(encoding="utf-8"))
    name = design.get("plant_name", src.stem)

    interf, sim = build(design)

    # Step 5 - simulate
    errors = interf.CalculateFlowsheet2(sim)
    errors = [str(e) for e in errors] if errors is not None else []
    if errors:
        print("DWSIM reported errors:\n  " + "\n  ".join(errors))

    # Step 6 - save the DWSIM file, then read it back as JSON (workflow 1, reused)
    flowsheet = src.with_name(f"{name}.dwxmz")
    interf.SaveFlowsheet(sim, str(flowsheet), True)
    results = convert(flowsheet)
    results["dwsim_errors"] = errors
    out = src.with_name(f"{name}_results.json")
    out.write_text(json.dumps(results, indent=2, ensure_ascii=False), encoding="utf-8")

    print(f"Built and solved '{name}': {len(results['units'])} units, "
          f"{len(results['streams'])} streams")
    print(f"  DWSIM file : {flowsheet}")
    print(f"  results    : {out}")


if __name__ == "__main__":
    main()
