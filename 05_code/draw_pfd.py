"""
draw_pfd.py - engineering Process Flow Diagram (PFD) of the MethaTwin water-scrubbing unit.

One sheet with: equipment symbols and tags, numbered streams, the main control loops,
utilities and drivers, a full stream table, an equipment list, design basis, performance,
process description, notes, legend and title block.

Every process number comes from the DWSIM flowsheet (via dwsim_to_json.py) and from the
MethaTwin design results (final_design.json). Layout, control loops and the descriptive
text are set here by hand; the control loops are a proposed control philosophy, they are
not part of the simulation (see the notes on the sheet).

Run from the project root:
    python 05_code/dwsim_to_json.py 04_models_and_simulations/step5_upgrading/hpws_final.dwxmz
    python 05_code/draw_pfd.py
Writes 06_figures/fig08_pfd_hpws.png and .pdf
"""
from __future__ import annotations

import datetime as dt
import json
from pathlib import Path

import matplotlib.pyplot as plt
from matplotlib.patches import Circle, FancyBboxPatch, Polygon, Rectangle, Wedge

ROOT = Path(__file__).resolve().parents[1]
STEP5 = ROOT / "04_models_and_simulations" / "step5_upgrading"
OUT = ROOT / "06_figures" / "fig08_pfd_hpws"

INK, GAS, WATER, AIRC, ENERGY, SIG = ("#1f2933", "#1d6fa5", "#0f8a6c", "#8a5a12", "#b03a2e",
                                      "#6b4fa0")

# ----------------------------------------------------------------------------- data
flow = json.loads((STEP5 / "hpws_final.json").read_text(encoding="utf-8"))
design = json.loads((STEP5 / "final_design.json").read_text(encoding="utf-8"))
D, K, BAL = design["design"], design["kpi"], design["balances"]
S = {s["tag"]: s for s in flow["streams"]}
PWR = {s["tag"]: s["power_kW"] for s in flow["streams"] if s["kind"] == "energy"}

# Stream numbers follow the process path. WRET (24) and WIN (10) are the same pipe:
# the water loop is closed in the simulation by a recycle ("tear") stream.
ORDER = ["RAW", "S2", "COND1", "S3", "S4", "S5", "S6", "S7", "S8", "WIN", "BM", "RICH", "S10",
         "REC", "LIQ2", "S11", "CO2G", "LIQ3", "AIR0", "AIR", "OFFGAS", "LEAN", "S12", "WRET"]
NUM = {t: i + 1 for i, t in enumerate(ORDER)}
DESC = {"RAW": "Raw biogas", "S2": "Chilled gas", "COND1": "Condensate", "S3": "Dried gas",
        "S4": "K-101 disch.", "S5": "Intercooled gas", "S6": "Mixed gas", "S7": "K-102 disch.",
        "S8": "Absorber feed", "WIN": "Wash water", "BM": "Biomethane", "RICH": "Rich water",
        "S10": "Rich water MP", "REC": "Flash recycle", "LIQ2": "Flash liquid",
        "S11": "Water LP", "CO2G": "CO2 product", "LIQ3": "To stripper", "AIR0": "Ambient air",
        "AIR": "Stripping air", "OFFGAS": "Off-gas", "LEAN": "Lean water", "S12": "Pumped water",
        "WRET": "Return water"}


# ----------------------------------------------------------------------------- symbols
def txt(ax, x, y, s, size=9, weight="bold", color=INK, ha="center", va="center", **kw):
    ax.text(x, y, s, ha=ha, va=va, fontsize=size, weight=weight, color=color, **kw)


def motor(ax, x, y, top):
    """Electric motor 'M' above a machine, joined by a short shaft line."""
    ax.plot([x, x], [top, y - 0.22], color=INK, lw=1.0)
    ax.add_patch(Circle((x, y), 0.22, fc="white", ec=INK, lw=1.1, zorder=4))
    txt(ax, x, y, "M", size=7, zorder=5)


def cooler(ax, x, y, tag, note, q, util):
    ax.add_patch(Circle((x, y), 0.42, fc="white", ec=INK, lw=1.6, zorder=3))
    ax.plot([x - 0.3, x + 0.3], [y - 0.3, y + 0.3], color=INK, lw=1.2, zorder=4)
    ax.annotate("", (x + 0.18, y + 0.3), (x - 0.18, y - 0.3), zorder=5,
                arrowprops=dict(arrowstyle="-|>", color=ENERGY, lw=1.0))
    txt(ax, x, y + 0.72, tag)
    txt(ax, x, y - 0.68, note, size=8, weight="normal")
    txt(ax, x, y - 0.98, f"Q = {q:.1f} kW  ({util})", size=7.5, weight="normal", color=ENERGY)


def compressor(ax, x, y, tag, note, w):
    ax.add_patch(Polygon([(x - 0.45, y - 0.45), (x - 0.45, y + 0.45), (x + 0.45, y + 0.2),
                          (x + 0.45, y - 0.2)], fc="white", ec=INK, lw=1.6, zorder=3))
    motor(ax, x, y + 0.8, y + 0.33)
    txt(ax, x, y + 1.32, tag)
    txt(ax, x, y - 0.68, note, size=8, weight="normal")
    txt(ax, x, y - 0.98, f"W = {w:.1f} kW", size=7.5, weight="normal", color=ENERGY)


def pump(ax, x, y, tag, note, w):
    ax.add_patch(Circle((x, y), 0.4, fc="white", ec=INK, lw=1.6, zorder=3))
    ax.add_patch(Polygon([(x - 0.2, y - 0.25), (x - 0.2, y + 0.25), (x + 0.3, y)],
                         fill=False, lw=1.2, ec=INK, zorder=4))
    motor(ax, x, y + 0.78, y + 0.4)
    txt(ax, x, y + 1.28, tag)
    txt(ax, x, y - 0.66, note, size=8, weight="normal")
    txt(ax, x, y - 0.96, f"W = {w:.1f} kW", size=7.5, weight="normal", color=ENERGY)


def valve(ax, x, y, tag=None, note=None, vertical=False, control=False):
    if vertical:
        pts = [(x - 0.22, y - 0.3), (x + 0.22, y - 0.3), (x - 0.22, y + 0.3), (x + 0.22, y + 0.3)]
    else:
        pts = [(x - 0.3, y - 0.22), (x - 0.3, y + 0.22), (x + 0.3, y - 0.22), (x + 0.3, y + 0.22)]
    ax.add_patch(Polygon(pts, closed=True, fc="white", ec=INK, lw=1.5, zorder=3))
    if control:                                      # diaphragm actuator
        if vertical:
            ax.plot([x, x + 0.42], [y, y], color=INK, lw=1.0, zorder=3)
            ax.add_patch(Wedge((x + 0.42, y), 0.2, -90, 90, fc="white", ec=INK, lw=1.1, zorder=4))
        else:
            ax.plot([x, x], [y, y + 0.42], color=INK, lw=1.0, zorder=3)
            ax.add_patch(Wedge((x, y + 0.42), 0.2, 0, 180, fc="white", ec=INK, lw=1.1, zorder=4))
    if tag:
        if control and not vertical:
            txt(ax, x - 0.75, y + 0.5, tag, size=8.5)
        else:
            txt(ax, x, y + 0.52, tag, size=8.5)
    if note:
        txt(ax, x, y - 0.5, note, size=8, weight="normal")


def drum(ax, x, y, tag, note, h=1.6, w=0.75, label_side="left"):
    ax.add_patch(FancyBboxPatch((x - w / 2, y - h / 2), w, h, fc="white",
                                boxstyle="round,pad=0,rounding_size=0.3", ec=INK, lw=1.6, zorder=3))
    ax.plot([x - w / 2, x + w / 2], [y - 0.15, y - 0.15], color=WATER, lw=1, ls="--", zorder=4)
    if label_side == "top":
        txt(ax, x, y + h / 2 + 0.6, tag)
        txt(ax, x, y + h / 2 + 0.27, note, size=8, weight="normal")
    else:
        txt(ax, x - w / 2 - 0.75, y + 0.3, tag)
        txt(ax, x - w / 2 - 0.75, y - 0.15, note, size=8, weight="normal")


def column(ax, x, y0, y1, tag, inside, w=1.0, tag_at="bottom"):
    ax.add_patch(FancyBboxPatch((x - w / 2, y0), w, y1 - y0, fc="white",
                                boxstyle="round,pad=0,rounding_size=0.35", ec=INK, lw=1.8, zorder=3))
    for k in range(1, 9):
        yy = y0 + k * (y1 - y0) / 9
        ax.plot([x - w / 2, x + w / 2], [yy, yy], color="#9aa5b1", lw=0.8, ls=(0, (3, 2)), zorder=4)
    ax.text(x, (y0 + y1) / 2, inside, ha="center", va="center", fontsize=8, rotation=90, color=INK,
            zorder=5, bbox=dict(fc="white", ec="none", pad=1.5))
    if tag_at == "bottom":
        txt(ax, x, y0 - 0.45, tag, size=10)
    else:
        txt(ax, x - w / 2 - 0.65, y1 - 0.25, tag, size=10)


def mixer(ax, x, y, tag):
    ax.add_patch(Circle((x, y), 0.22, fc=INK, ec=INK, zorder=3))
    txt(ax, x, y + 0.5, tag, size=8.5)


def snum(ax, x, y, n, color):
    """Stream number in a diamond, sitting on the line."""
    d = 0.3
    ax.add_patch(Polygon([(x - d, y), (x, y + d), (x + d, y), (x, y - d)], fc="white", ec=color,
                         lw=1.1, zorder=6))
    txt(ax, x, y, str(n), size=7.5, color=color, zorder=7)


def line(ax, pts, tag=None, at=0, color=GAS, lw=1.8, frac=0.5, arrow=True):
    xs, ys = zip(*pts)
    ax.plot(xs, ys, color=color, lw=lw, solid_capstyle="round", zorder=1)
    if arrow:
        ax.annotate("", pts[-1], pts[-2], zorder=2,
                    arrowprops=dict(arrowstyle="-|>", color=color, lw=lw, mutation_scale=14))
    if tag:
        (x0, y0), (x1, y1) = pts[at], pts[at + 1]
        snum(ax, x0 + frac * (x1 - x0), y0 + frac * (y1 - y0), NUM[tag], color)


def inst(ax, x, y, code, num):
    """Instrument bubble (field-mounted controller), e.g. LC / 201."""
    ax.add_patch(Circle((x, y), 0.34, fc="white", ec=SIG, lw=1.2, zorder=6))
    ax.plot([x - 0.34, x + 0.34], [y, y], color=SIG, lw=0.8, zorder=7)
    txt(ax, x, y + 0.14, code, size=7, color=SIG, zorder=8)
    txt(ax, x, y - 0.15, num, size=6.5, weight="normal", color=SIG, zorder=8)


def sig(ax, pts):
    """Instrument signal line (dashed)."""
    xs, ys = zip(*pts)
    ax.plot(xs, ys, color=SIG, lw=1.0, ls=(0, (4, 2.5)), zorder=5)


def terminal(ax, x, y, s, color, ha="center"):
    ax.text(x, y, s, ha=ha, va="center", fontsize=8.5, color=color, weight="bold", zorder=6,
            bbox=dict(boxstyle="round,pad=0.35", fc="#f7f9fb", ec=color, lw=1.0))


def section(ax, x0, y0, w, h, name):
    ax.add_patch(FancyBboxPatch((x0, y0), w, h, boxstyle="round,pad=0,rounding_size=0.25",
                                fc="#f6f8fb", ec="#d9e2ec", lw=1, zorder=0))
    ax.text(x0 + 0.15, y0 + h - 0.22, name, fontsize=8.5, color="#7b8794", weight="bold", va="top")


# ----------------------------------------------------------------------------- sheet
fig = plt.figure(figsize=(30, 21.5))
outer = fig.add_gridspec(1, 2, width_ratios=[22.2, 7.8], wspace=0.015,
                         left=0.012, right=0.992, top=0.985, bottom=0.012)
left = outer[0].subgridspec(2, 1, height_ratios=[13.2, 7.0], hspace=0.02)
right = outer[1].subgridspec(4, 1, height_ratios=[8.4, 3.3, 5.6, 2.6], hspace=0.03)

ax = fig.add_subplot(left[0])
ax.set_xlim(-2.9, 27.0); ax.set_ylim(-3.0, 16.6); ax.set_aspect("equal")
ax.set_anchor("N"); ax.axis("off")
ax.add_patch(Rectangle((-2.9, -3.0), 29.9, 19.6, fill=False, ec=INK, lw=1.4))

ax.text(-2.5, 16.15, "PROCESS FLOW DIAGRAM", fontsize=20, weight="bold", va="top", color=INK)
ax.text(-2.5, 15.25, "Biogas upgrading by high-pressure water scrubbing (HPWS)  ·  MethaTwin reference plant, "
        f"{D['raw_dry_Nm3_h']:.0f} Nm³/h raw biogas (dry)", fontsize=11.5, va="top", color=GAS, weight="bold")
ax.text(-2.5, 14.6, "All flows, compositions and duties from the DWSIM 10 simulation. Stream numbers in diamonds refer to the stream table below.",
        fontsize=9, va="top", color="#52606d")
section(ax, -2.6, 8.55, 20.95, 5.25, "1   GAS CONDITIONING AND TWO-STAGE COMPRESSION")
section(ax, 18.65, 3.3, 4.45, 13.0, "2   ABSORPTION  (9 bar)")
section(ax, 6.0, 0.05, 12.35, 7.35, "3   FLASH RECOVERY OF CH4 AND CO2")
section(ax, -2.6, -0.05, 8.35, 8.4, "4   WATER REGENERATION")

# ---------------- section 1: gas train  (y = 11)
Y = 11.0
terminal(ax, -1.6, Y, "Raw biogas\nfrom digester\n(saturated)", GAS)
cooler(ax, 1.5, Y, "E-100", f"Gas chiller, to {D['T_chill_C']:.0f} °C", PWR["Q-E100"], "chilled water")
drum(ax, 4.0, Y, "V-100", "Knock-out drum", label_side="top")
compressor(ax, 6.8, Y, "K-101", f"1st stage, to {D['P_flash_bar']} bar", PWR["W-K101"])
cooler(ax, 9.3, Y, "E-101", f"Intercooler, to {D['T_inter_C']:.0f} °C", PWR["Q-E101"], "cooling water")
mixer(ax, 11.6, Y, "MIX-101")
compressor(ax, 13.9, Y, "K-102", f"2nd stage, to {D['P_abs_bar']:.0f} bar", PWR["W-K102"])
cooler(ax, 16.4, Y, "E-102", f"Aftercooler, to {D['T_gas_abs_C']:.0f} °C", PWR["Q-E102"], "cooling water")

line(ax, [(-0.55, Y), (1.08, Y)], "RAW")
line(ax, [(1.92, Y), (3.62, Y)], "S2", frac=0.62)
line(ax, [(4.38, Y + 0.45), (6.35, Y + 0.45)], "S3", frac=0.45)
line(ax, [(7.25, Y), (8.88, Y)], "S4", frac=0.42)
line(ax, [(9.72, Y), (11.38, Y)], "S5", frac=0.62)
line(ax, [(11.82, Y), (13.45, Y)], "S6", frac=0.45)
line(ax, [(14.35, Y), (15.98, Y)], "S7", frac=0.42)
line(ax, [(16.82, Y), (18.95, Y), (18.95, 7.3), (20.0, 7.3)], "S8", at=1, frac=0.5)

# condensate with level control
line(ax, [(4.0, Y - 0.8), (4.0, 9.08)], "COND1", color=WATER, frac=0.2)
valve(ax, 4.0, 9.38, vertical=True, control=True)
terminal(ax, 4.0, 8.8, "to drain", WATER)
inst(ax, 5.15, 9.38, "LC", "100")
sig(ax, [(4.81, 9.38), (4.62, 9.38)])
sig(ax, [(5.15, 9.72), (5.15, 10.45), (4.38, 10.45)])

# temperature control on each cooler (manipulates the utility flow)
for xc, xs, n in [(1.5, 2.35, "100"), (9.3, 10.1, "101"), (16.4, 17.6, "102")]:
    inst(ax, xs, Y + 1.55, "TC", n)
    sig(ax, [(xs, Y + 1.21), (xs, Y)])
    sig(ax, [(xs - 0.34, Y + 1.55), (xc + 0.3, Y + 1.55), (xc + 0.3, Y + 0.31)])

# ---------------- section 2: absorber
XA = 20.5
column(ax, XA, 6.5, 14.0, "T-201",
       f"ABSORBER   ·   {D['n_abs_stages']} equilibrium stages   ·   {D['P_abs_bar']:.0f} bar(a)")
line(ax, [(XA, 14.0), (XA, 14.9), (25.0, 14.9)], "BM", at=1, frac=0.14)
valve(ax, 22.4, 14.9, "PV-201", control=True)
inst(ax, 22.4, 16.05, "PC", "201")
sig(ax, [(22.4, 15.71), (22.4, 15.52)])
sig(ax, [(22.06, 16.05), (21.75, 16.05), (21.75, 14.9)])
inst(ax, 23.9, 16.05, "AT", "201")
sig(ax, [(23.9, 15.71), (23.9, 14.9)])
txt(ax, 24.35, 16.05, "CH4, CO2,\nO2, H2O", size=6.5, weight="normal", color=SIG, ha="left")
terminal(ax, 25.6, 13.75, "Biomethane\nto drying,\nmetering and\ngrid injection", GAS)
line(ax, [(25.0, 14.9), (25.6, 14.9), (25.6, 14.55)], None)

# ---------------- section 3: flash recovery
XF1 = 11.6
valve(ax, 16.0, 4.5, "LV-201", f"to {D['P_flash_bar']} bar", control=True)
drum(ax, XF1, 4.5, "F-201", "CH4 recovery\nflash drum")
valve(ax, 9.6, 2.0, "LV-202", f"to {D['P_co2_flash_bar']} bar", control=True)
drum(ax, 7.4, 2.3, "F-202", "CO2 flash\ndrum", h=1.3)

line(ax, [(XA, 6.5), (XA, 4.5), (16.3, 4.5)], "RICH", at=0, color=WATER, frac=0.82)
line(ax, [(15.7, 4.5), (XF1 + 0.38, 4.5)], "S10", color=WATER, frac=0.4)
line(ax, [(XF1, 5.3), (XF1, Y - 0.22)], "REC", color=GAS, frac=0.4)
txt(ax, XF1 + 0.25, 7.9, "CH4-rich recycle\nto 2nd stage", size=7.5, weight="normal", color=GAS,
    ha="left")
line(ax, [(XF1, 3.7), (XF1, 2.0), (9.9, 2.0)], "LIQ2", at=0, color=WATER, frac=0.5)
line(ax, [(9.3, 2.0), (7.78, 2.0)], "S11", color=WATER, frac=0.45)
line(ax, [(7.4, 2.95), (7.4, 5.55)], "CO2G", color=GAS, frac=0.4)
terminal(ax, 7.4, 6.0, "CO2 product to use / vent", GAS)

inst(ax, 21.55, 5.6, "LC", "201")
sig(ax, [(21.55, 5.94), (21.55, 6.9), (21.0, 6.9)])
sig(ax, [(21.21, 5.6), (19.2, 5.6), (19.2, 5.4), (16.0, 5.4), (16.0, 5.12)])
inst(ax, 10.4, 3.35, "LC", "202")
sig(ax, [(10.65, 3.58), (11.22, 3.95)])
sig(ax, [(10.4, 3.01), (10.4, 2.75), (9.6, 2.75), (9.6, 2.62)])

# ---------------- section 4: regeneration
XS = 3.0
column(ax, XS, 1.4, 6.8, "T-301", f"STRIPPER   ·   {D['n_str_stages']} stages   ·   air", w=0.9,
       tag_at="top")
compressor(ax, 0.2, 2.6, "K-301", "Air blower", PWR["W-K301"])
terminal(ax, -1.95, 2.6, "Air", AIRC)
line(ax, [(-1.6, 2.6), (-0.25, 2.6)], "AIR0", color=AIRC, frac=0.5)
line(ax, [(0.65, 2.6), (XS - 0.45, 2.6)], "AIR", color=AIRC, frac=0.68)
line(ax, [(7.4, 1.65), (7.4, 0.75), (5.1, 0.75), (5.1, 6.35), (XS + 0.45, 6.35)], "LIQ3",
     at=2, color=WATER, frac=0.5)
line(ax, [(XS, 6.8), (XS, 7.55)], "OFFGAS", color=AIRC, frac=0.4)
terminal(ax, XS, 7.95, "Off-gas to atmosphere", AIRC)
inst(ax, 1.55, 4.3, "FC", "302")
sig(ax, [(1.55, 3.96), (1.55, 2.6)])
sig(ax, [(1.21, 4.3), (0.8, 4.3), (0.8, 3.4), (0.42, 3.4)])
# make-up water under level control (not part of the simulation)
terminal(ax, -1.75, 0.8, "Make-up\nwater", WATER)
line(ax, [(-1.05, 0.8), (2.0, 0.8), (2.0, 1.75), (XS - 0.45, 1.75)], None, color=WATER, lw=1.4)
valve(ax, 0.45, 0.8, "LV-301", control=True)
inst(ax, 1.3, 1.75, "LC", "301")
sig(ax, [(1.64, 1.75), (1.95, 1.75)])
sig(ax, [(2.05, 1.9), (2.55, 1.9)])
sig(ax, [(0.96, 1.75), (0.45, 1.75), (0.45, 1.42)])

# ---------------- water loop (bottom row)
YB = -1.6
pump(ax, 12.5, YB, "P-301", f"Water pump, to {D['P_abs_bar']:.0f} bar", PWR["W-P301"])
cooler(ax, 16.6, YB, "E-301", f"Water cooler, to {D['T_water_C']:.0f} °C", PWR["Q-E301"], "chilled water")
line(ax, [(XS, 1.4), (XS, YB), (12.1, YB)], "LEAN", at=1, color=WATER, frac=0.5)
line(ax, [(12.9, YB), (16.18, YB)], "S12", color=WATER, frac=0.62)
line(ax, [(17.02, YB), (23.6, YB), (23.6, 13.2), (XA + 0.5, 13.2)], "WRET", at=1, color=WATER,
     frac=0.1)
snum(ax, 22.2, 13.2, NUM["WIN"], WATER)
txt(ax, 23.85, 7.5, "Closed wash-water loop  (stream 24 = stream 10)", size=7.5, weight="normal",
    color=WATER, rotation=90)
inst(ax, 14.4, -0.5, "FC", "301")
sig(ax, [(14.4, -0.84), (14.4, YB)])
sig(ax, [(14.06, -0.5), (12.75, -0.5), (12.72, -0.67)])
inst(ax, 18.6, -0.5, "TC", "301")
sig(ax, [(18.6, -0.84), (18.6, YB)])
sig(ax, [(18.26, -0.5), (16.9, -0.5), (16.9, -1.29)])

# ----------------------------------------------------------------------------- stream table
tax = fig.add_subplot(left[1]); tax.axis("off")
tax.set_title("STREAM TABLE  (steady state, DWSIM)", fontsize=11, weight="bold", loc="left", pad=4)
SHORT = {"Methane": "CH4", "Carbon dioxide": "CO2", "Water": "H2O", "Nitrogen": "N2", "Oxygen": "O2"}


def col(tag):
    s = S[tag]
    x = {SHORT[k]: v for k, v in s["mole_fractions"].items()}
    vf = s.get("vapour_fraction")

    def pct(c):
        return f"{100 * x.get(c, 0):.2f}" if x.get(c, 0) >= 5e-5 else "-"
    return [str(NUM[tag]), tag, DESC[tag],
            f"{vf:.3f}" if vf is not None else "-",
            f"{s['temperature_C']:.1f}", f"{s['pressure_bar']:.2f}",
            f"{s['mass_flow_kg_h']:,.1f}", f"{s['molar_flow_kmol_h']:.3f}",
            f"{s['volume_flow_m3_h']:,.1f}", f"{s['density_kg_m3']:.2f}",
            pct("CH4"), pct("CO2"), pct("H2O"), pct("N2"), pct("O2")]


ROWS = ["Stream no.", "DWSIM tag", "Description", "Vapour fraction (molar)", "Temperature  (°C)",
        "Pressure  (bar a)", "Mass flow  (kg/h)", "Molar flow  (kmol/h)",
        "Volume flow, actual  (m³/h)", "Density  (kg/m³)", "CH4  (mol %)", "CO2  (mol %)",
        "H2O  (mol %)", "N2  (mol %)", "O2  (mol %)"]
for b, tags in enumerate([ORDER[:12], ORDER[12:]]):
    cols = [col(t) for t in tags]
    cells = [[ROWS[r]] + [c[r] for c in cols] for r in range(1, len(ROWS))]
    t = tax.table(cellText=cells, colLabels=[ROWS[0]] + [c[0] for c in cols],
                  bbox=[0.0, 0.505 - b * 0.5, 1.0, 0.475], cellLoc="center",
                  colWidths=[0.16] + [0.84 / 12] * 12)
    t.auto_set_font_size(False); t.set_fontsize(7.6)
    for (r, c), cell in t.get_celld().items():
        cell.set_edgecolor("#c3ccd6"); cell.set_linewidth(0.6)
        if r == 0:
            cell.set_facecolor("#1f2933"); cell.get_text().set_color("white")
            cell.get_text().set_weight("bold")
        elif c == 0:
            cell.set_facecolor("#eef2f6"); cell.get_text().set_ha("left"); cell.PAD = 0.03
            cell.get_text().set_weight("bold")
        elif r == 2:
            cell.get_text().set_weight("bold")
        if c > 0 and r > 0 and tags[c - 1] in ("BM", "CO2G", "RAW"):
            cell.set_facecolor("#e3f0fa")


# ----------------------------------------------------------------------------- right panel
def panel(spec, title):
    a = fig.add_subplot(spec); a.set_xlim(0, 1); a.set_ylim(0, 1); a.axis("off")
    a.add_patch(Rectangle((0, 0), 1, 1, fill=False, ec=INK, lw=1.2))
    if title:
        a.add_patch(Rectangle((0, 0.94), 1, 0.06, fc="#1f2933", ec=INK))
        a.text(0.02, 0.97, title, color="white", fontsize=10, weight="bold", va="center")
    return a


a = panel(right[0], "DESIGN BASIS, PERFORMANCE AND PROCESS DESCRIPTION")
blocks = [
    ("DESIGN BASIS", [
        f"Raw biogas: {D['raw_dry_Nm3_h']:.0f} Nm³/h dry, {100 * D['y_ch4_dry']:.1f} % CH4 dry, "
        f"{D['T_raw_C']:.0f} °C, {D['P_raw_bar']} bar a, water-saturated",
        f"Wash water: {D['water_m3_h']:.0f} m³/h at {D['T_water_C']:.0f} °C; absorber at "
        f"{D['P_abs_bar']:.0f} bar a",
        f"Stripping air: {D['air_Nm3_per_m3_water']:.0f} Nm³ per m³ of water; blower ΔP "
        f"{D['blower_dp_bar']} bar",
        f"Machines: isentropic efficiency {D['eta_comp_pct']:.0f} %, pump {D['eta_pump_pct']:.0f} %; "
        f"chiller COP {D['cop_chiller']}",
        "Thermodynamics: Peng-Robinson, gas-water k_ij fitted to Henry's law"]),
    ("PERFORMANCE", [
        f"Biomethane: {K['biomethane_Nm3_h_dry']:.0f} Nm³/h dry, {K['CH4_pct_dry']:.2f} % CH4, "
        f"{K['CO2_pct_dry']:.2f} % CO2, {K['O2_ppm_dry']:,.0f} ppm O2 (dry)",
        f"CH4 recovery {K['CH4_recovery_pct']:.2f} %, CH4 slip {K['CH4_slip_pct']:.2f} %; "
        f"HHV {K['HHV_kWh_Nm3']:.2f} kWh/Nm³, Wobbe {K['Wobbe_kWh_Nm3']:.2f} kWh/Nm³",
        f"CO2 product: {K['CO2_stream_Nm3_h']:.0f} Nm³/h, {K['CO2_stream_purity_pct_dry']:.1f} % dry, "
        f"{K['CO2_stream_t_per_yr_at_8400h']:,.0f} t/yr at 8,400 h",
        f"Electricity: {K['P_el_total_kW']:.1f} kW incl. chillers "
        f"({K['specific_el_kWh_per_Nm3_biomethane']:.2f} kWh per Nm³ biomethane)",
        f"Flash recycle {K['recycle_Nm3_h']:.0f} Nm³/h; water make-up about "
        f"{K['makeup_water_kg_h']:.1f} kg/h",
        f"Mass balance closure {BAL['mass_closure_pct']:.3f} %; "
        f"converged in {design['iterations']} recycle iterations"]),
    ("PROCESS DESCRIPTION", [
        "1  Raw biogas (1) is chilled in E-100; condensed water leaves knock-out drum V-100 (3).",
        "    The dried gas (4) is compressed in two stages, K-101 to 3.5 bar and K-102 to 9 bar,",
        "    with intercooling (E-101) and aftercooling (E-102). The flash recycle (14) joins at MIX-101.",
        "2  In absorber T-201 the gas (9) rises against cold water (10). CO2 dissolves far more",
        "    than CH4, so biomethane (11) leaves the top. PV-201 holds 9 bar; AT-201 checks quality.",
        "3  Rich water (12) is let down to 3.5 bar (LV-201). Flash drum F-201 releases mostly CH4,",
        "    recycled to the 2nd stage (14). At 1.05 bar (LV-202), F-202 releases the CO2 product (17).",
        "4  Air (20) strips the remaining CO2 from the water in T-301; the off-gas (21) is vented.",
        "    Lean water (22) is pumped to 9 bar (P-301), cooled (E-301) and returned (24 = 10)."]),
    ("NOTES", [
        "1  All stream values and duties: DWSIM 10 steady-state simulation (hpws_final.dwxmz).",
        "2  Control loops (purple) are a proposed control philosophy, not part of the simulation.",
        "    The make-up water line, LV-301 and PV-201 are added for operation; not simulated.",
        "3  Pressures in bar absolute. Columns are equilibrium-stage models; equipment not sized.",
        "4  Streams 14 and 24 close recycle loops (tear streams) in the simulation.",
        "5  Not shown: biomethane drying, odorisation, metering; compressor capacity and",
        "    anti-surge control; relief and safety systems."]),
]
y = 0.905
for head, lines_ in blocks:
    a.text(0.025, y, head, fontsize=9, weight="bold", color=GAS, va="top"); y -= 0.034
    for s_ in lines_:
        a.text(0.035, y, s_, fontsize=7.9, va="top", color=INK); y -= 0.0255
    y -= 0.012

# legend
a = panel(right[1], "LEGEND")
for i, (c, solid, s_) in enumerate([(GAS, True, "Process gas"), (WATER, True, "Process water"),
                                     (AIRC, True, "Air / off-gas"), (SIG, False, "Instrument signal")]):
    yy = 0.82 - i * 0.12
    a.plot([0.03, 0.12], [yy, yy], color=c, lw=2 if solid else 1.2, ls="-" if solid else (0, (4, 2.5)))
    a.text(0.14, yy, s_, fontsize=8, va="center")
sym = a.inset_axes([0.0, 0.0, 1, 1]); sym.set_xlim(0, 10); sym.set_ylim(0, 3.3); sym.axis("off")
sym.set_aspect("equal")
snum(sym, 0.55, 0.62, 7, INK)
sym.text(1.0, 0.62, "Stream number (see stream table)", fontsize=8, va="center")
codes = [("TC", "Temperature controller"), ("PC", "Pressure controller"), ("LC", "Level controller"),
         ("FC", "Flow controller"), ("AT", "Analyser (gas quality)"), ("M", "Electric motor drive")]
for i, (c, s_) in enumerate(codes):
    cx, cy = 5.0 + (i // 3) * 2.6, 2.55 - (i % 3) * 0.62
    sym.add_patch(Circle((cx, cy), 0.22, fc="white", ec=SIG if c != "M" else INK, lw=1))
    sym.text(cx, cy, c, fontsize=6.5, ha="center", va="center", weight="bold",
             color=SIG if c != "M" else INK)
    sym.text(cx + 0.32, cy, s_, fontsize=7.3, va="center")

# equipment list
a = panel(right[2], "EQUIPMENT LIST")
eq = [("E-100", "Gas chiller", f"{D['T_chill_C']:.0f} °C out", "Q-E100", "chilled water"),
      ("V-100", "Knock-out drum", f"{D['P_raw_bar']} bar", None, ""),
      ("K-101", "Compressor, 1st stage", f"{D['P_flash_bar']} bar, η {D['eta_comp_pct']:.0f} %", "W-K101", "electric"),
      ("E-101", "Intercooler", f"{D['T_inter_C']:.0f} °C out", "Q-E101", "cooling water"),
      ("MIX-101", "Recycle mixer", f"{D['P_flash_bar']} bar", None, ""),
      ("K-102", "Compressor, 2nd stage", f"{D['P_abs_bar']:.0f} bar, η {D['eta_comp_pct']:.0f} %", "W-K102", "electric"),
      ("E-102", "Aftercooler", f"{D['T_gas_abs_C']:.0f} °C out", "Q-E102", "cooling water"),
      ("T-201", "Absorber", f"{D['n_abs_stages']} stages, {D['P_abs_bar']:.0f} bar", None, ""),
      ("LV-201", "Let-down valve", f"{D['P_flash_bar']} bar", None, ""),
      ("F-201", "CH4 recovery flash", f"{D['P_flash_bar']} bar", None, ""),
      ("LV-202", "Let-down valve", f"{D['P_co2_flash_bar']} bar", None, ""),
      ("F-202", "CO2 flash drum", f"{D['P_co2_flash_bar']} bar", None, ""),
      ("K-301", "Air blower", f"ΔP {D['blower_dp_bar']} bar", "W-K301", "electric"),
      ("T-301", "Air stripper", f"{D['n_str_stages']} stages, ~1 bar", None, ""),
      ("P-301", "Wash-water pump", f"{D['P_abs_bar']:.0f} bar, η {D['eta_pump_pct']:.0f} %", "W-P301", "electric"),
      ("E-301", "Water cooler", f"{D['T_water_C']:.0f} °C out", "Q-E301", "chilled water")]
rows_ = [[t, n, s_, f"{PWR[k]:.1f}" if k else "", u] for t, n, s_, k, u in eq]
et = a.table(cellText=rows_, colLabels=["Tag", "Equipment", "Operating spec", "kW", "Utility / driver"],
             bbox=[0.015, 0.015, 0.97, 0.91], cellLoc="center", colWidths=[0.13, 0.31, 0.25, 0.1, 0.21])
et.auto_set_font_size(False); et.set_fontsize(7.6)
for (r, c), cell in et.get_celld().items():
    cell.set_edgecolor("#c3ccd6"); cell.set_linewidth(0.6)
    if r == 0:
        cell.set_facecolor("#e6ebf1"); cell.get_text().set_weight("bold")
    elif c == 0:
        cell.get_text().set_weight("bold")

# title block
a = panel(right[3], None)
for yy in (0.62, 0.30):
    a.plot([0, 1], [yy, yy], color=INK, lw=0.8)
a.plot([0.5, 0.5], [0, 0.30], color=INK, lw=0.8)
a.text(0.03, 0.88, "MethaTwin  -  digital twin of a farm biomethane plant", fontsize=9, weight="bold",
       va="center")
a.text(0.03, 0.72, "PROCESS FLOW DIAGRAM  -  Biogas upgrading by high-pressure water scrubbing",
       fontsize=10.5, weight="bold", va="center", color=GAS)
a.text(0.03, 0.52, "Source: DWSIM flowsheet hpws_final.dwxmz  ·  MethaTwin step 5 design",
       fontsize=8, va="center")
a.text(0.03, 0.38, "Status: for discussion  ·  not for construction", fontsize=8, va="center")
a.text(0.03, 0.2, "Drawing no.  MT-PFD-001", fontsize=8.5, weight="bold", va="center")
a.text(0.03, 0.07, "Drawn  L. Ouhibi", fontsize=8, va="center")
a.text(0.53, 0.2, "Rev  A   ·   Sheet 1 of 1", fontsize=8.5, weight="bold", va="center")
a.text(0.53, 0.07, f"Date  {dt.date.today():%Y-%m-%d}", fontsize=8, va="center")

OUT.parent.mkdir(parents=True, exist_ok=True)
fig.savefig(OUT.with_suffix(".png"), dpi=150)
fig.savefig(OUT.with_suffix(".pdf"))
print(f"wrote {OUT.with_suffix('.png')} and .pdf")
