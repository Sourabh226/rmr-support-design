# Mine Roof Support Design Portal

A Flask web portal that ports the `optimised_Support_design.ipynb` workflow
(Indian RMR method for underground mine roof support) into a browser form with
a downloadable PDF report.

## What it does

1. **Rating lookup** — geological inputs (layer thickness, structural index,
   slake durability, rock strength, ground water) for the Ore and Roof layers
   are mapped to ratings via the CSV tables in `RMR_Data/`.
2. **Combined RMR** — weighted by strata thickness inside the gallery span.
3. **Adjusted RMR (ARMR)** — applies depth, lateral stress, induced stress,
   mining method, and gallery-width factors → final rock-mass classification.
4. **Rock load** — at Gallery & Junction (separate Coal / Metal formulas).
5. **Support design** — bolt count, spacing, and bolt length, with the number
   of bolts **auto-optimised** so the Factor of Safety lands in **1.45–2.0**.
6. **PDF report** — a formatted multi-section report you can download.

## Run it

```bash
cd mine_support_portal
python3 -m venv venv
./venv/bin/pip install -r requirements.txt
./venv/bin/python app.py
```

Open <http://127.0.0.1:5000> in your browser.

## Notes on the port

The portal **corrects two bugs** present in the original notebook:

- The structural-index rating was added to the RMR sum as `0` (assigned to the
  wrong variable); it is now correctly included.
- The ground-water rating stored the rock-strength value by mistake; it now
  stores the actual ground-water rating.

As a result the portal's RMR/ARMR figures are higher than (and more accurate
than) the notebook's for the same inputs.

## Deploy a live website (free, on Render)

This repo includes `render.yaml` so it deploys in a couple of clicks:

1. Go to <https://render.com> and sign up (free, can use your GitHub login).
2. Click **New +** → **Blueprint**.
3. Select this repository (`rmr-support-design`). Render reads `render.yaml`
   automatically.
4. Click **Apply**. After the build finishes you get a public URL like
   `https://rmr-support-design.onrender.com` that anyone can open.

> Note: the free tier sleeps after inactivity, so the first visit after idle
> takes ~30s to wake up.

## Files

- `app.py` — Flask routes + PDF builder (reportlab).
- `calc.py` — calculation engine (rating lookups, RMR, rock load, bolt design).
- `templates/` — `base.html`, `index.html` (form), `result.html`.
- `RMR_Data/` — the five CSV rating tables.
