"""
Mine Roof Support Design — calculation engine.

Faithful port of the logic in optimised_Support_design.ipynb (Indian RMR method).
All formulas are preserved exactly; the only behavioural change is that bolt
counts are auto-optimised so the Factor of Safety lands in [1.45, 2.0] instead
of asking the user to iterate manually.
"""
import os
import pandas as pd

DATA_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "RMR_Data")

# ---- Rating lookup tables -------------------------------------------------

_layer = pd.read_csv(os.path.join(DATA_DIR, "layer_thickness.csv"))
_struct = pd.read_csv(os.path.join(DATA_DIR, "Structual_indices.csv"))
_slake = pd.read_csv(os.path.join(DATA_DIR, "slake_durablity.csv"))
_rock = pd.read_csv(os.path.join(DATA_DIR, "Rock_strength_rating.csv"))
_ground = pd.read_csv(os.path.join(DATA_DIR, "ground_water.csv"))


def _range_lookup(df, value, rating_col):
    """Find the rating whose [col0, col1] range contains `value`."""
    lo, hi = df.iloc[:, 0], df.iloc[:, 1]
    mask = (lo <= value) & (value <= hi)
    if not mask.any():
        return None
    idx = mask.idxmax()
    return float(df.iloc[idx][rating_col])


def layer_thickness_rating(lt):
    return _range_lookup(_layer, lt, "Layer_thickness_rating")


def structural_rating(sti):
    sti = int(sti)
    row = _struct[_struct["Structural_Indices"] == sti]
    if row.empty:
        return None
    return float(row["Structural_Indices_rating"].iloc[0])


def slake_rating(sld):
    return _range_lookup(_slake, sld, "slake_durablity_rating")


def rock_strength_rating(rst):
    return _range_lookup(_rock, rst, "rock_strength_rating")


def ground_water_rating(grs):
    return _range_lookup(_ground, grs, "ground_seepage_rating")


# ---- Adjustment factor tables (1-indexed options in the original UI) ------

LATERAL_STRESS_OPTIONS = [
    ("Small Stress", 0.9),
    ("Medium Stress", 0.8),
    ("High Stress", 0.7),
    ("Unknown Data", 0.9),
]
INDUCED_STRESS_OPTIONS = [
    ("No adjacent working in the seam", 1.0),
    ("Extraction area within 20-40 m in the same seam", 0.9),
    ("Extraction area within 10-20 m in the same seam", 0.75),
    ("Working with 10-20 m parting", 0.9),
    ("Working within 3-10 m parting", 0.75),
    ("Unknown Data", 0.85),
]
MINING_METHOD_OPTIONS = [
    ("Mechanised working / Continuous miner", 1.1),
    ("Undercut and blasting", 1.0),
    ("Blasting off the solid", 0.9),
    ("Unknown Data", 0.9),
]
SUPPORT_TYPES = {
    "cement": ("Cement Capsule", 6.0),
    "resin": ("Resin Bolt", 10.0),
}


def classify_rmr(armr):
    if 90 < armr <= 100:
        return "EXCELLENT"
    if 80 <= armr <= 90:
        return "VERY GOOD"
    if 60 < armr < 80:
        return "GOOD"
    if 40 < armr <= 60:
        return "FAIR"
    if 20 < armr <= 40:
        return "POOR"
    if 0 < armr <= 20:
        return "VERY POOR"
    return "INVALID (RMR out of range)"


def _optimise_gallery_bolts(span, rock_load, capacity):
    """Pick bolt count giving FOS in [1.45, 2.0]; mirrors original formulas."""
    n = round((span * rock_load) / capacity)
    n = max(n, 1)
    best = None
    for candidate in range(1, 200):
        spacing = span / candidate
        load_provided = (candidate * capacity) / (span * spacing)
        fos = load_provided / rock_load
        if best is None or abs(fos - 1.7) < abs(best[2] - 1.7):
            best = (candidate, spacing, fos, load_provided)
        if 1.45 <= fos <= 2.0:
            return candidate, spacing, fos, load_provided
    return best


def _optimise_junction_bolts(span, rock_load, capacity):
    """Junction uses an NxN grid; n is the per-row count."""
    raw = (span * span * rock_load) / capacity
    base = round(raw ** 0.5)
    base = max(base, 1)
    best = None
    for row in range(1, 60):
        spacing = span / row
        load_provided = (row * capacity) / (span * spacing)
        fos = load_provided / rock_load
        if best is None or abs(fos - 1.7) < abs(best[2] - 1.7):
            best = (row, spacing, fos, load_provided)
        if 1.45 <= fos <= 2.0:
            return row, spacing, fos, load_provided
    return best


def calculate_bolt_length(span, mine_type, crmr):
    """mine_type: 1 = coal, 2 = metal."""
    if 20 <= crmr <= 80:
        binawiski = span / 3
        if mine_type == 1:
            bishop = span ** (2 / 3)
            final = (binawiski + bishop) / 2
        else:
            unal = (span * ((100 - crmr) / 100)) / 2
            final = (binawiski + unal) / 2
    else:
        final = span ** (2 / 3) if mine_type == 1 else (span * ((100 - crmr) / 100)) / 2
    return round(final, 3)


def run_design(p):
    """
    p: dict of validated inputs (see app.py). Returns a results dict.
    Layer order: index 0 = ORE, index 1 = OVERBURDEN/ROOF.
    """
    mine_type = p["mine_type"]  # 1 coal, 2 metal

    ratings = []
    rmr = []
    for layer in (p["ore"], p["roof"]):
        ltr = layer_thickness_rating(layer["layer_thickness"])
        sr = structural_rating(layer["structural_index"])
        sdr = slake_rating(layer["slake"])
        rsr = rock_strength_rating(layer["rock_strength"])
        gsr = ground_water_rating(layer["ground_water"])
        ratings.append(dict(ltr=ltr, sr=sr, sdr=sdr, rsr=rsr, gsr=gsr))
        rmr.append(ltr + sr + sdr + rsr + gsr)

    t1 = p["overlying_strata"]   # ore strata thickness (m)
    t2 = p["intermediate_roof"]  # intermediate roof (m)
    span = p["gallery_span"]     # gallery width (m)

    # Combined RMR (weighted by strata within the gallery span)
    if t1 <= span:
        crmr = ((rmr[0] * t1) + (rmr[1] * (span - t1))) / span
    else:
        crmr = rmr[0]

    # --- Adjusted RMR ---
    adjustments = []
    depth = p["depth"]
    if depth < 250:
        depth_factor = 1.0
    elif depth < 400:
        depth_factor = 0.9
    elif depth < 600:
        depth_factor = 0.8
    else:
        depth_factor = 0.7
    armr = crmr * depth_factor
    adjustments.append(("Depth", f"{depth} m", armr))

    lat_label, lat_factor = LATERAL_STRESS_OPTIONS[p["lateral_stress"] - 1]
    armr *= lat_factor
    adjustments.append(("Lateral Stress", lat_label, armr))

    ind_label, ind_factor = INDUCED_STRESS_OPTIONS[p["induced_stress"] - 1]
    armr *= ind_factor
    adjustments.append(("Induced Stress", ind_label, armr))

    method_label, method_factor = MINING_METHOD_OPTIONS[p["mining_method"] - 1]
    armr *= method_factor
    adjustments.append(("Mining Method", method_label, armr))

    # Gallery span adjustment (same thresholds as original)
    if span < 4.8:
        pass
    elif 4.8 <= span <= 6:
        armr *= 0.85
    adjustments.append(("Gallery Width", f"{span} m", armr))

    classification = classify_rmr(armr)

    # --- Rock load ---
    mean_density = p["mean_density"]
    if mine_type == 1:  # coal
        load_height = span * (1.7 - 0.037 * armr + 0.0002 * armr ** 2)
        rock_load_gallery = mean_density * load_height
    else:  # metal
        load_height = None
        rock_load_gallery = ((100 - armr) / armr) * span * mean_density
    rock_load_junction = rock_load_gallery * 1.414

    # --- Support design (auto-optimised) ---
    sup_label, capacity = SUPPORT_TYPES[p["support_type"]]
    if p["support_type"] == "custom":
        capacity = p["custom_capacity"]
        sup_label = f"Custom Support ({capacity} tonne)"

    g_bolts, g_spacing, g_fos, g_load = _optimise_gallery_bolts(span, rock_load_gallery, capacity)
    j_row, j_spacing, j_fos, j_load = _optimise_junction_bolts(span, rock_load_junction, capacity)
    bolt_length = calculate_bolt_length(span, mine_type, crmr)

    return {
        "mine_name": p["mine_name"],
        "location": p["location"],
        "owner": p["owner"],
        "mine_type_label": "Coal Mine" if mine_type == 1 else "Metal Mine",
        "ore_type": p["ore_type"],
        "ratings": ratings,
        "rmr_ore": rmr[0],
        "rmr_roof": rmr[1],
        "t1": t1, "t2": t2, "span": span,
        "crmr": crmr,
        "depth": depth,
        "adjustments": adjustments,
        "final_armr": armr,
        "classification": classification,
        "mean_density": mean_density,
        "load_height": load_height,
        "rock_load_gallery": rock_load_gallery,
        "rock_load_junction": rock_load_junction,
        "support_label": sup_label,
        "support_capacity": capacity,
        "gallery": {"bolts": g_bolts, "spacing": g_spacing, "fos": g_fos, "load_provided": g_load},
        "junction": {"row": j_row, "total": j_row ** 2, "spacing": j_spacing, "fos": j_fos, "load_provided": j_load},
        "bolt_length": bolt_length,
    }
