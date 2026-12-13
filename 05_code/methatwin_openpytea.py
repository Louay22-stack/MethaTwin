"""
methatwin_openpytea.py - link MethaTwin's process model to OpenPyTEA (level 3 prototype).

    plant design -> MethaTwin surrogates -> flows -> OpenPyTEA -> CAPEX, OPEX, NPV, LCOE

1. Take one plant design: the MethaTwin optimum for 200 Nm3/h (step 7b).
2. MethaTwin's surrogate models (trained on ADM1 + DWSIM runs) predict the flows:
   raw biogas, biomethane, its quality, upgrading electricity, digester stability.
3. Those flows become OpenPyTEA inputs; nothing is typed by hand.
4. OpenPyTEA prices the plant with a "farm biogas" profile; the result is compared with
   MethaTwin's own CRE-based TEA on exactly the same flows.
5. Biological risk -> financial risk: the digester kinetics are uncertain, so the same design
   is run 300 times with random kinetics; each run gives a production and an NPV.

Run from the project root:  py 05_code/methatwin_openpytea.py
Needs: pip install openpytea
"""
from __future__ import annotations

import json
import sys
import warnings
from pathlib import Path

import numpy as np
import pandas as pd
from openpytea.equipment import Equipment
from openpytea.plant import Plant

sys.path.insert(0, str(Path(__file__).resolve().parent))
from methatwin.surrogate import Surrogate  # noqa: E402
from methatwin.tea import Econ, capex, evaluate  # noqa: E402

warnings.filterwarnings("ignore")
ROOT = Path(__file__).resolve().parents[1]
ECON = Econ()                 # MethaTwin's economic assumptions (CRE 2023 based)
USD_PER_EUR = 1.082           # OpenPyTEA's cost database is in USD; 2024 average rate
HHV_CH4 = 11.06               # kWh/Nm3


# ----------------------------------------------------------------------- step 1: the design
def load_design() -> dict:
    opt = json.loads((ROOT / "04_models_and_simulations" / "step7_tea" / "optimisation.json")
                     .read_text())["200"]["final"]["design"]
    return dict(opt, k_dis=0.1, K_I_nh3=0.0018)      # nominal (calibrated) kinetics


# ----------------------------------------------------------------------- step 2: MethaTwin flows
SUR = Surrogate()


def methatwin_flows(designs: pd.DataFrame) -> pd.DataFrame:
    """Design variables (one row per design) -> predicted flows, quality, stability."""
    p = SUR.predict(designs)
    out = pd.concat([designs.reset_index(drop=True), p], axis=1)
    out["HHV"] = HHV_CH4 * (1 - p.BM_CO2_pct / 100 - 2.7 * p.BM_O2_ppm / 1e6)  # as in step 7b
    out["V_liq_m3"] = out.feed_t_d * out.hrt_d
    return out


# ----------------------------------------------------------------------- step 3+4: OpenPyTEA
# Fixed-OPEX factors for a farm plant (OpenPyTEA defaults in brackets). Chosen so the total is
# close to the CRE 2023 figure for French farm plants; they are assumptions, not sourced one by one.
FARM_OPEX = {"maintenance": 0.03,            # x ISBL        (0.05)
             "taxes_insurance": 0.01,        # x ISBL        (0.015)
             "rent_of_land": 0.0,            # farm land     (0.015)
             "environmental_charges": 0.005}  # x ISBL+OSBL (0.01)
def openpytea_plant(f: pd.Series, e: Econ = ECON, calibrated: bool = True) -> Plant:
    """Build and solve an OpenPyTEA plant from one row of MethaTwin flows.

    calibrated=False: OpenPyTEA's default fixed-OPEX factors (made for chemical plants).
    calibrated=True:  factors lowered so fixed OPEX lands close to the CRE 2023 average for
                      French farm plants (32.6 EUR/MWh); my assumptions, see the dict below.
    """
    drivers = {"V_liq_m3": f.V_liq_m3, "raw_Nm3_h": f.biogas_dry_Nm3_h,
               "feed_t_d": f.feed_t_d, "bm_Nm3_h": f.biomethane_Nm3_h}
    cx = capex(drivers, e)                    # MethaTwin CRE-based CAPEX by component (EUR)
    no_install = dict(erection_factor=0, piping_factor=0, instrumentation_factor=0,
                      electrical_factor=0, civil_factor=0, structural_factor=0, lagging_factor=0)

    def given(name, eur):                     # a cost OpenPyTEA has no formula for (level 2 gap)
        return Equipment(name, None, "Fluids", "Other", purchased_cost=eur * USD_PER_EUR,
                         cost_year=2024, **no_install)

    equipment = [
        given("Digester and annexes", cx["digester"]),      # no digester formula in OpenPyTEA
        given("Feed handling", cx["feed_handling"]),
        given("Capacity-linked (grid, buildings)", cx["capacity_linked"]),
        # the upgrading unit comes from OpenPyTEA's own database, sized by MethaTwin's biogas flow
        Equipment("Water scrubber", float(f.biogas_dry_Nm3_h), "Fluids",
                  "Absorption, adsorption, & membrane separation",
                  "Biogas upgrading, water scrubber", **no_install),
    ]

    bm_net = f.biomethane_Nm3_h * (1 - e.heat_selfuse_frac)       # 3.5 % burnt for digester heat
    gas_MWh_d = f.biomethane_Nm3_h * f.HHV * 24 / 1000            # gross energy per day
    el_MWh_d = f.P_el_upg_kW * 24 / 1000 + e.el_other_frac * gas_MWh_d
    feed = f.feed_t_d * 8760 / e.hours       # the digester is fed 365 days a year
    plant = Plant({
        "plant_name": "MethaTwin 200 Nm3/h farm plant",
        "process_type": "Fluids",
        "country": "France",
        "loc_factor": 1.0,                    # CRE costs are already French costs
        "currency": "EUR",
        "exchange_rate": 1 / USD_PER_EUR,     # equipment costs in USD -> report in EUR
        "equipment": equipment,
        "interest_rate": e.discount,
        "project_lifetime": e.years + 1,      # 1 year of construction + 15 years of operation
        "capex_ramp": [1.0],
        "production_ramp": [0.0],
        "plant_utilization": e.hours / 8760,
        # farm biogas profile (level 1): CRE totals already include site and engineering
        "fixed_capital_factors": {"osbl": 0.0, "de": 0.0, "contingency": 0.0},
        "operators_hired": 1.0,
        "fixed_opex_factors": {"general_plant_overhead": 0, "rnd": 0,
                               "patents_royalties": 0, "distribution_selling": 0,
                               **(FARM_OPEX if calibrated else {})},
        "working_capital": 0.0 if calibrated else None,   # None = OpenPyTEA computes it
        # per DAY x price per unit, all straight from the MethaTwin flows
        "variable_opex_inputs": {
            "slurry": {"consumption": feed * (1 - f.maize_share - f.cive_share), "price": e.cost_slurry},
            "cive": {"consumption": feed * f.cive_share, "price": e.cost_cive},
            "maize": {"consumption": feed * f.maize_share, "price": e.cost_maize},
            "electricity": {"consumption": el_MWh_d, "price": e.el_price},
        },
        "plant_products": {
            "biomethane": {"production": bm_net * f.HHV * 24 / 1000, "price": e.tariff},  # MWh/day
        },
    })
    plant.calculate_all()
    return plant


def summary_openpytea(p: Plant) -> dict:
    return {"CAPEX (M EUR)": p.fixed_capital / 1e6,
            "OPEX (k EUR/yr)": (p.fixed_production_costs + p.variable_production_costs) / 1e3,
            "Revenue (k EUR/yr)": p.revenue / 1e3,
            "LCOE (EUR/MWh)": p.levelized_cost,
            "NPV (M EUR)": p.npv / 1e6}


def summary_methatwin(f: pd.Series, e: Econ = ECON) -> dict:
    t = evaluate({"feed_t_d": f.feed_t_d, "maize_share": f.maize_share, "cive_share": f.cive_share,
                  "V_liq_m3": f.V_liq_m3, "raw_Nm3_h": f.biogas_dry_Nm3_h,
                  "bm_Nm3_h": f.biomethane_Nm3_h, "hhv_kWh_Nm3": f.HHV, "P_el_upg_kW": f.P_el_upg_kW}, e)
    return {"CAPEX (M EUR)": float(t["capex_total"]) / 1e6,
            "OPEX (k EUR/yr)": float(t["opex_total"]) / 1e3,
            "Revenue (k EUR/yr)": float(e.tariff * t["energy_MWh_yr"]) / 1e3,
            "LCOE (EUR/MWh)": float(t["LCOE_EUR_MWh"]),
            "NPV (M EUR)": float(t["NPV_EUR"]) / 1e6}


# ----------------------------------------------------------------------- step 5: biological risk
def biological_risk(design: dict, n: int = 300, seed: int = 42) -> pd.DataFrame:
    """Same design, uncertain digester kinetics (ranges as in step 7c) -> production and NPV."""
    rng = np.random.default_rng(seed)
    d = pd.DataFrame([design] * n)
    d["k_dis"] = 10 ** rng.uniform(np.log10(0.05), np.log10(0.5), n)       # hydrolysis rate, 1/d
    d["K_I_nh3"] = 10 ** rng.uniform(np.log10(0.0012), np.log10(0.0084), n)  # ammonia inhibition
    flows = methatwin_flows(d)
    flows["NPV_MEUR"] = [openpytea_plant(r).npv / 1e6 for _, r in flows.iterrows()]
    return flows


def main() -> None:
    design = load_design()
    f = methatwin_flows(pd.DataFrame([design])).iloc[0]

    print("STEP 1-2  Design -> MethaTwin flows")
    print(f"  design: {design['feed_t_d']:.1f} t/d feed ({100 * design['maize_share']:.0f} % maize, "
          f"{100 * design['cive_share']:.0f} % CIVE, rest slurry), HRT {design['hrt_d']:.0f} d, "
          f"flash {design['p_flash_bar']:.2f} bar")
    print(f"  raw biogas {f.biogas_dry_Nm3_h:.1f} Nm3/h at {100 * f.y_CH4_dry:.1f} % CH4  ->  "
          f"biomethane {f.biomethane_Nm3_h:.1f} Nm3/h, {f.BM_CO2_pct:.2f} % CO2")
    print(f"  upgrading electricity {f.P_el_upg_kW:.1f} kW, digester P(stable) {f.p_stable:.3f}")

    plant = openpytea_plant(f)
    a = summary_methatwin(f)
    b0 = summary_openpytea(openpytea_plant(f, calibrated=False))
    b = summary_openpytea(plant)
    print("\nSTEP 3-4  Same flows, two TEA engines")
    print(f"  {'':22s}{'MethaTwin (CRE)':>18s}{'OpenPyTEA default':>20s}{'OpenPyTEA farm':>17s}")
    for k in a:
        print(f"  {k:22s}{a[k]:>18,.2f}{b0[k]:>20,.2f}{b[k]:>17,.2f}")
    scrub = next(eq for eq in plant.equipment_list if eq.name == "Water scrubber")
    print(f"  upgrading CAPEX: MethaTwin {capex({'V_liq_m3': f.V_liq_m3, 'raw_Nm3_h': f.biogas_dry_Nm3_h, 'feed_t_d': f.feed_t_d, 'bm_Nm3_h': f.biomethane_Nm3_h}, ECON)['upgrading'] / 1e6:.2f} M EUR"
          f"  vs  OpenPyTEA water-scrubber formula {scrub.direct_cost / USD_PER_EUR / 1e6:.2f} M EUR")

    print("\nSTEP 5  Biological risk -> financial risk (300 random digester kinetics)")
    r = biological_risk(design)
    q = r.NPV_MEUR.quantile([0.1, 0.5, 0.9])
    bad = r.p_stable < 0.5
    print(f"  biomethane: {r.biomethane_Nm3_h.min():.0f} to {r.biomethane_Nm3_h.max():.0f} Nm3/h")
    print(f"  NPV  P10 {q[0.1]:.2f}   P50 {q[0.5]:.2f}   P90 {q[0.9]:.2f}  M EUR")
    print(f"  digester predicted unstable in {bad.mean() * 100:.0f} % of runs; "
          f"P(NPV > 0) = {(r.NPV_MEUR > 0).mean() * 100:.0f} %")
    out = ROOT / "04_models_and_simulations" / "step7_tea" / "openpytea_link.json"
    out.write_text(json.dumps({"design": design, "methatwin_tea": a, "openpytea_default_opex": b0, "openpytea_farm": b,
                               "risk": {"NPV_P10": q[0.1], "NPV_P50": q[0.5], "NPV_P90": q[0.9],
                                        "share_unstable": float(bad.mean()),
                                        "p_npv_positive": float((r.NPV_MEUR > 0).mean())}},
                              indent=2))
    print(f"\nwrote {out.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
