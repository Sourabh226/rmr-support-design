"""
Mine Roof Support Design Portal — Flask app.

Routes:
  GET  /            -> input form
  POST /calculate   -> compute + show results page
  POST /pdf         -> compute + stream a PDF report download
"""
import datetime
import io

from flask import Flask, render_template, request, send_file, abort

import calc

app = Flask(__name__)


def _parse_inputs(form):
    """Validate and coerce the submitted form into the dict calc.run_design wants."""
    errors = []

    def num(key, label, lo=None, hi=None, cast=float):
        raw = form.get(key, "").strip()
        try:
            v = cast(raw)
        except (TypeError, ValueError):
            errors.append(f"{label}: enter a valid number.")
            return None
        if lo is not None and v < lo:
            errors.append(f"{label}: must be ≥ {lo}.")
        if hi is not None and v > hi:
            errors.append(f"{label}: must be ≤ {hi}.")
        return v

    def layer(prefix):
        return {
            "layer_thickness": num(f"{prefix}_lt", f"{prefix.title()} layer thickness", 0, 100),
            "structural_index": num(f"{prefix}_si", f"{prefix.title()} structural index", 0, 16, int),
            "slake": num(f"{prefix}_slake", f"{prefix.title()} slake durability", 0, 100),
            "rock_strength": num(f"{prefix}_rock", f"{prefix.title()} rock strength", 0),
            "ground_water": num(f"{prefix}_gw", f"{prefix.title()} ground water seepage", 0),
        }

    mine_type = 1 if form.get("mine_type") == "coal" else 2
    support_type = form.get("support_type", "cement")

    p = {
        "mine_name": form.get("mine_name", "").strip().title() or "Unnamed Mine",
        "location": form.get("location", "").strip().title() or "—",
        "owner": form.get("owner", "").strip().upper() or "—",
        "mine_type": mine_type,
        "ore_type": form.get("ore_type", "").strip().title() or "—",
        "ore": layer("ore"),
        "roof": layer("roof"),
        "overlying_strata": num("overlying_strata", "Overlying strata of ore", 0),
        "intermediate_roof": num("intermediate_roof", "Intermediate roof strata", 0),
        "gallery_span": num("gallery_span", "Gallery span width", 4.8, 6.0),
        "depth": num("depth", "Depth", 0),
        "lateral_stress": int(form.get("lateral_stress", 1)),
        "induced_stress": int(form.get("induced_stress", 1)),
        "mining_method": int(form.get("mining_method", 1)),
        "mean_density": num("mean_density", "Mean density", 0),
        "support_type": support_type,
        "custom_capacity": num("custom_capacity", "Custom support capacity", 0.01)
        if support_type == "custom" else None,
    }

    # Verify every rating lookup resolved (catches out-of-table inputs)
    for which, lyr in (("Ore", p["ore"]), ("Roof", p["roof"])):
        if None in lyr.values():
            continue
        if calc.layer_thickness_rating(lyr["layer_thickness"]) is None:
            errors.append(f"{which}: layer thickness out of table range.")
        if calc.structural_rating(lyr["structural_index"]) is None:
            errors.append(f"{which}: structural index out of table range.")
        if calc.slake_rating(lyr["slake"]) is None:
            errors.append(f"{which}: slake durability out of table range.")
        if calc.rock_strength_rating(lyr["rock_strength"]) is None:
            errors.append(f"{which}: rock strength out of table range.")
        if calc.ground_water_rating(lyr["ground_water"]) is None:
            errors.append(f"{which}: ground water seepage out of table range.")

    return p, errors


@app.route("/")
def index():
    return render_template(
        "index.html",
        lateral=calc.LATERAL_STRESS_OPTIONS,
        induced=calc.INDUCED_STRESS_OPTIONS,
        method=calc.MINING_METHOD_OPTIONS,
    )


@app.route("/calculate", methods=["POST"])
def calculate():
    p, errors = _parse_inputs(request.form)
    if errors:
        return render_template(
            "index.html", errors=errors, form=request.form,
            lateral=calc.LATERAL_STRESS_OPTIONS,
            induced=calc.INDUCED_STRESS_OPTIONS,
            method=calc.MINING_METHOD_OPTIONS,
        ), 400
    result = calc.run_design(p)
    return render_template("result.html", r=result, form=request.form,
                           now=datetime.datetime.now())


@app.route("/pdf", methods=["POST"])
def pdf():
    p, errors = _parse_inputs(request.form)
    if errors:
        abort(400, "; ".join(errors))
    result = calc.run_design(p)
    buf = _build_pdf(result)
    fname = f"{result['mine_name'].replace(' ', '_')}_support_report.pdf"
    return send_file(buf, mimetype="application/pdf",
                     as_attachment=True, download_name=fname)


def _build_pdf(r):
    from reportlab.lib.pagesizes import A4
    from reportlab.lib import colors
    from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
    from reportlab.lib.units import mm
    from reportlab.platypus import (SimpleDocTemplate, Paragraph, Spacer, Table,
                                    TableStyle, HRFlowable)

    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, topMargin=18 * mm,
                            bottomMargin=18 * mm, leftMargin=18 * mm, rightMargin=18 * mm)
    styles = getSampleStyleSheet()
    h1 = ParagraphStyle("h1", parent=styles["Title"], fontSize=18, spaceAfter=2)
    sub = ParagraphStyle("sub", parent=styles["Normal"], fontSize=10,
                         textColor=colors.HexColor("#555"), alignment=1, spaceAfter=8)
    sec = ParagraphStyle("sec", parent=styles["Heading2"], fontSize=12,
                         textColor=colors.HexColor("#1a3c5e"), spaceBefore=10, spaceAfter=4)
    normal = styles["Normal"]

    def hr():
        return HRFlowable(width="100%", thickness=0.6, color=colors.HexColor("#cccccc"))

    def kv_table(rows):
        t = Table(rows, colWidths=[70 * mm, 95 * mm])
        t.setStyle(TableStyle([
            ("FONTSIZE", (0, 0), (-1, -1), 9.5),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
            ("TOPPADDING", (0, 0), (-1, -1), 3),
            ("TEXTCOLOR", (0, 0), (0, -1), colors.HexColor("#444")),
            ("FONTNAME", (1, 0), (1, -1), "Helvetica-Bold"),
            ("LINEBELOW", (0, 0), (-1, -1), 0.3, colors.HexColor("#eeeeee")),
        ]))
        return t

    e = []
    e.append(Paragraph("Mine Roof Support Design Report", h1))
    e.append(Paragraph(f"{r['mine_name']} &nbsp;|&nbsp; {r['owner']} &nbsp;|&nbsp; {r['location']}", sub))
    e.append(hr())

    e.append(Paragraph("Mine Information", sec))
    e.append(kv_table([
        ["Mine Type", f"{r['mine_type_label']} : {r['ore_type']}"],
        ["Overlying strata of ore", f"{r['t1']} m"],
        ["Intermediate roof strata", f"{r['t2']} m"],
        ["Gallery span width", f"{r['span']} m"],
        ["Depth", f"{r['depth']} m"],
        ["Mean density", f"{r['mean_density']} t/m³"],
    ]))

    e.append(Paragraph("Rating Breakdown", sec))
    rb = [["Parameter", "Ore", "Roof / Overburden"]]
    labels = [("Layer Thickness", "ltr"), ("Structural", "sr"),
              ("Slake Durability", "sdr"), ("Rock Strength", "rsr"), ("Ground Water", "gsr")]
    for lab, key in labels:
        rb.append([lab, f"{r['ratings'][0][key]:.0f}", f"{r['ratings'][1][key]:.0f}"])
    rb.append(["RMR (sum)", f"{r['rmr_ore']:.0f}", f"{r['rmr_roof']:.0f}"])
    t = Table(rb, colWidths=[75 * mm, 45 * mm, 45 * mm])
    t.setStyle(TableStyle([
        ("FONTSIZE", (0, 0), (-1, -1), 9.5),
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1a3c5e")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTNAME", (0, -1), (-1, -1), "Helvetica-Bold"),
        ("BACKGROUND", (0, -1), (-1, -1), colors.HexColor("#eef3f8")),
        ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#cccccc")),
        ("ALIGN", (1, 0), (-1, -1), "CENTER"),
        ("ROWBACKGROUNDS", (0, 1), (-1, -2), [colors.white, colors.HexColor("#f7f7f7")]),
    ]))
    e.append(t)

    e.append(Paragraph("RMR Adjustments", sec))
    ar = [["Step", "Condition", "ARMR after"]]
    ar.append(["Combined RMR", "—", f"{r['crmr']:.2f}"])
    for name, cond, val in r["adjustments"]:
        ar.append([name, cond, f"{val:.2f}"])
    t = Table(ar, colWidths=[45 * mm, 85 * mm, 35 * mm])
    t.setStyle(TableStyle([
        ("FONTSIZE", (0, 0), (-1, -1), 9),
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1a3c5e")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#cccccc")),
        ("ALIGN", (2, 0), (2, -1), "CENTER"),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f7f7f7")]),
    ]))
    e.append(t)
    e.append(Spacer(1, 6))
    e.append(kv_table([
        ["Final RMR (ARMR)", f"{r['final_armr']:.2f}"],
        ["Rock Mass Class", r["classification"]],
        ["Rock Load @ Gallery", f"{r['rock_load_gallery']:.2f} t/m²"],
        ["Rock Load @ Junction", f"{r['rock_load_junction']:.2f} t/m²"],
    ]))

    e.append(Paragraph("Support Design Recommendation", sec))
    g, j = r["gallery"], r["junction"]
    e.append(kv_table([
        ["Support type", f"{r['support_label']} ({r['support_capacity']} tonne)"],
        ["Gallery — bolts required", f"{g['bolts']}"],
        ["Gallery — bolt spacing", f"{g['spacing']:.2f} m"],
        ["Gallery — Factor of Safety", f"{g['fos']:.2f}"],
        ["Junction — bolt grid", f"{j['row']} × {j['row']} = {j['total']} bolts"],
        ["Junction — bolt spacing", f"{j['spacing']:.2f} m"],
        ["Junction — Factor of Safety", f"{j['fos']:.2f}"],
        ["Recommended bolt length", f"{r['bolt_length']} m"],
    ]))

    e.append(Spacer(1, 12))
    e.append(hr())
    e.append(Paragraph(
        f"<font size=8 color='#888'>Report generated {datetime.datetime.now():%Y-%m-%d %H:%M:%S} "
        f"· Indian RMR method · FOS target 1.45–2.0</font>", normal))

    doc.build(e)
    buf.seek(0)
    return buf


if __name__ == "__main__":
    import os
    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port, debug=False)
