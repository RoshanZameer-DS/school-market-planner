# School Market Planner

Where is private-school enrolment growing in Dubai, who serves it, and how far should you trust the forecast?

**Live site:** https://roshanzameer-ds.github.io/school-market-planner/

An interactive site (plus a Streamlit app) on open data: a community-level enrolment forecast with an honest backtest, a transparent opportunity score with a stability check, and a map. Independent portfolio project. **Not affiliated with, endorsed by, or built for any school, school group or authority.** Figures are estimates for illustration, not advice.

## What it does

- **Forecast.** Students enrolled per community, 3 years ahead, from 15 years of history. Four fixed methods are compared in a rolling-origin backtest (3,120 past forecasts, each using only data available at the time). The winner is picked only if it beats a naive "same as last year" guess by at least 5%.
- **Honest accuracy.** On the 3-year-ahead horizon the champion's error is about 12% lower than naive. The 80% range caught 76% of later outcomes it was not fitted on, so it is slightly too narrow. The app says so.
- **Opportunity score.** Five percentile-rank components with weights you set yourself: forecast demand, organic growth (same schools only), fee headroom, quality gap, few premium rivals. A stability check redraws the weights 1,000 times and shows how often each community stays in the top five.
- **Growth source split.** Separates schools already open from new schools. Since 2019 about nine in ten added students came from schools already open; new schools added about one in ten.
- **Map** of schools by rating and size, with school names removed.

## The site (story/index.html)

A single static page (plain HTML, CSS and JavaScript; the only outside requests are the MapLibre map library and OpenFreeMap street map, loaded when you scroll to the map) with a top menu: **Story** (the enrolment line draws itself as you scroll, then the forecast test and the growth split), **Shortlist** (five priority sliders re-rank all 47 communities live, with CSV download), **Map** (every school by rating and size on a street map; English labels; zoom with wheel, pinch or buttons, drag to pan, pick a community to zoom to it, click to open that spot in Google Maps; names removed), **Communities** (pick any community for its own forecast), **Method** (backtest table and limits) and **Data** (credits). Every number is generated from `app_data/` by `planner/build_story.py`, so it cannot disagree with the Streamlit app. Open `story/index.html` in a browser, or host the `story/` folder on any static host.

## Limits

1. Served demand, not unmet demand: the data has enrolment, not waiting lists or seat capacity.
2. Recently opened schools keep filling for years, so some "already open" growth is really new-school ramp-up.
3. The 2020 dip and the 2022 to 2024 rebound sit inside the training window.
4. Fees are the average of published grade fees for 2024/25; schools without a match count as unknown.
5. Term-split years keep the autumn count.
6. The file lists schools open in 2024/25, so schools that closed earlier are missing and past growth may be slightly overstated.
7. The score is a screening heuristic, not a validated predictor.

## Data and credits

School, enrolment, inspection-rating and fee data: **Knowledge and Human Development Authority (KHDA)**, Dubai private-schools open data (November 2025 release), used under the authority's open-data terms for non-profit purposes. The original data is not altered; cleaning happens in a separate copy, and the raw file is not redistributed in this repository.

School locations were cross-checked against map data by **OpenStreetMap contributors** (ODbL). The site's street map is served by **OpenFreeMap** (OpenMapTiles schema) and drawn with MapLibre GL JS (BSD-3), version pinned with an integrity hash.

Privacy: school names, contact details and principal names appear nowhere in the app or its data files. Schools are anonymous IDs.

## Run it

```bash
pip install -r requirements.txt
streamlit run streamlit_app.py
```

The `app_data/` folder holds everything the app reads. To rebuild it from the raw workbook (download it from the authority's open-data page into `data/bronze/`):

```bash
pip install -r requirements-full.txt
python planner/silver.py && python planner/forecast.py && python planner/score.py && python planner/export.py
pytest
```

## Layout

| File | Job |
| --- | --- |
| `planner/silver.py` | raw to clean tables, coordinate fixes, fuzzy match to map data, data-quality report |
| `planner/forecast.py` | four models, backtest, champion rule, interval calibration |
| `planner/score.py` | opportunity score and weight-stability check |
| `planner/export.py` | anonymised public data |
| `planner/build_story.py` | builds the site from the public data |
| `tests/` | 45 checks, including a hygiene scan for names and contacts |
