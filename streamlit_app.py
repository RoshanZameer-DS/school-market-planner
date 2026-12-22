"""School Market Planner: where is served enrolment growing, who serves it, and how sure are we?"""
import json
from pathlib import Path
import numpy as np
import pandas as pd
import plotly.graph_objects as go
import pydeck as pdk
import streamlit as st

from planner import score as S

D = Path(__file__).parent / "app_data"
CITY = "ALL DUBAI"
INK, BLUE, OCHRE, RULE = "#15233B", "#1D4E89", "#B7860B", "#C9D3CF"
# Ratings are ordered, so one blue ramp (dark = best); unrated is grey.
RATING_RGB = {"Outstanding": [12, 45, 92], "Very good": [29, 78, 137], "Good": [90, 135, 190],
              "Acceptable": [176, 200, 225], "Not rated": [150, 150, 150]}

st.set_page_config(page_title="School Market Planner", page_icon=None, layout="wide")
st.markdown("""<style>
@import url('https://fonts.googleapis.com/css2?family=Newsreader:opsz,wght@6..72,400;6..72,600&family=Public+Sans:wght@400;600&display=swap');
html, body, [class*="css"], .stApp {font-family:'Public Sans',system-ui,sans-serif}
h1,h2,h3,.hero,.note-serif {font-family:'Newsreader',Georgia,serif !important; letter-spacing:-.005em}
.block-container{padding-top:2.2rem; max-width:1100px}
h1{font-size:2rem !important; font-weight:600 !important; margin-bottom:.1rem}
h2,h3{font-weight:600 !important}
div[data-testid="stMarkdownContainer"] p.sub{font-family:'Newsreader',Georgia,serif; font-size:1.1rem; color:#44546b; margin:0 0 1.2rem; max-width:62ch}
div[data-testid="stMarkdownContainer"] p.hero{font-size:clamp(1.4rem,3vw,2.15rem); line-height:1.25; font-weight:400; max-width:30em; margin:1.3rem 0 .6rem; color:#15233B}
div[data-testid="stMarkdownContainer"] p.note{font-size:.92rem; line-height:1.55; color:#44546b; max-width:70ch}
.rule{border-top:1px solid #C9D3CF; margin:1.4rem 0 1rem}
div[data-testid="stMarkdownContainer"] p.foot{font-size:.8rem; color:#5b6b80; max-width:80ch; border-top:1px solid #C9D3CF; padding-top:.8rem; margin-top:2.4rem}
button[data-baseweb="tab"]{font-family:'Public Sans',sans-serif; font-weight:600}
.key span{margin-right:1.1rem; white-space:nowrap}
</style>""", unsafe_allow_html=True)


@st.cache_data
def load():
    r = {n: pd.read_csv(D / f"{n}.csv") for n in ["series", "forecast", "backtest_summary", "community_scores", "growth_sources", "school_points"]}
    r["report"] = json.loads((D / "forecast_report.json").read_text())
    r["dq"] = json.loads((D / "dq_report.json").read_text())
    return r


def rnd(x, base=1000):
    return f"{int(round(x / base) * base):,}"


def forecast_chart(name, data, height=400):
    h = data["series"][data["series"].community == name].sort_values("year")
    f = data["forecast"][(data["forecast"].community == name) & data["forecast"].champion].sort_values("year")
    x_f = [h.year.iloc[-1]] + f.year.tolist()
    fig = go.Figure()
    fig.add_scatter(x=f.year.tolist() + f.year.tolist()[::-1], y=f.hi.tolist() + f.lo.tolist()[::-1], fill="toself", mode="lines",
                    line=dict(width=0), fillcolor="rgba(232,184,32,.28)", hoverinfo="skip", showlegend=False)
    fig.add_scatter(x=h.year, y=h.enrolment, mode="lines", line=dict(color=BLUE, width=3), showlegend=False,
                    hovertemplate="%{x}: %{y:,.0f} students<extra></extra>")
    fig.add_scatter(x=x_f, y=[h.enrolment.iloc[-1]] + f.point.tolist(), mode="lines", line=dict(color=OCHRE, width=3, dash="dash"),
                    showlegend=False, hovertemplate="%{x}: about %{y:,.0f} students<extra></extra>")
    mid = len(h) // 2
    fig.add_annotation(x=h.year.iloc[mid], y=h.enrolment.iloc[mid], text="Enrolled students", showarrow=False, yshift=18, xanchor="right", font=dict(color=BLUE, size=13))
    fig.add_annotation(x=f.year.iloc[0], y=f.hi.iloc[0], text="Forecast and 80% range", showarrow=False, yshift=28, xanchor="left", font=dict(color="#7a5a05", size=13))
    fig.update_layout(template="simple_white", height=height, margin=dict(l=0, r=10, t=10, b=0), paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
                      font=dict(family="Public Sans, sans-serif", color=INK, size=13), xaxis_title=None, yaxis_title=None,
                      yaxis=dict(tickformat=",", gridcolor=RULE, gridwidth=1, rangemode="tozero"), xaxis=dict(dtick=2, showgrid=False))
    return fig


data = load()
rep, dq = data["report"], data["dq"]
fc_city = data["forecast"][(data["forecast"].community == CITY) & data["forecast"].champion].sort_values("year")
last = data["series"][data["series"].community == CITY].sort_values("year").iloc[-1]

st.title("School Market Planner")
st.markdown('<p class="sub">Where private-school enrolment is growing in Dubai, who serves it, and how far to trust the forecast.</p>', unsafe_allow_html=True)

tabs = st.tabs(["Overview", "Shortlist", "Map", "Community", "Method and accuracy", "Data and credits"])

with tabs[0]:
    end = fc_city.iloc[-1]
    y0, y1 = int(last.year), int(end.year)
    st.markdown(f'<p class="hero">Dubai\'s private schools enrol {int(last.enrolment):,} students in {y0}/{str(y0 + 1)[2:]}. '
                f'We expect about {rnd(end.point)} by {y1}/{str(y1 + 1)[2:]}, most likely between {rnd(end.lo)} and {rnd(end.hi)}.</p>', unsafe_allow_html=True)
    st.plotly_chart(forecast_chart(CITY, data, 420), width="stretch")
    st.markdown(f'<p class="note">Years show the start of each school year. In past tests the 80% range held {rep["interval_80_coverage_out_of_sample"]:.0%} of the time, '
                'so read it as a minimum for the real uncertainty.</p>', unsafe_allow_html=True)
    g = data["growth_sources"]
    d = g[g.year >= 2019]
    tot = d.continuing.sum() + d.entrants.sum() + d.exits.sum()
    st.markdown('<div class="rule"></div>', unsafe_allow_html=True)
    st.subheader(f"Most growth came from schools already open: new schools added about {d.entrants.sum() / tot:.0%} since 2019")
    fig = go.Figure()
    for col, color, nm in [("continuing", BLUE, "Schools already reporting"), ("entrants", "#7fa6d1", "New schools reporting"), ("exits", "#8a3b3b", "Schools no longer reporting")]:
        fig.add_bar(x=g.year, y=g[col], name=nm, marker_color=color)
    fig.update_layout(barmode="relative", template="simple_white", height=320, margin=dict(l=0, r=10, t=10, b=0), paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
                      font=dict(family="Public Sans, sans-serif", color=INK, size=13), yaxis=dict(tickformat=",", gridcolor=RULE), xaxis=dict(dtick=2),
                      legend=dict(orientation="h", y=1.12, x=0), yaxis_title=None, xaxis_title=None)
    st.plotly_chart(fig, width="stretch")
    st.markdown('<p class="note">Change in students from one year to the next. The 2020 dip coincides with the pandemic. '
                'Schools that opened recently keep filling for years, so part of the "already reporting" growth is really new-school ramp-up. '
                'The file lists schools open in 2024/25, so schools that closed earlier are missing, and past growth may be slightly overstated.</p>', unsafe_allow_html=True)

with tabs[1]:
    st.subheader("Where is the opportunity? Set your own priorities")
    st.markdown('<p class="note">A screening tool for a premium operator, not a prediction. Each component is a percentile rank among the communities; '
                'unknown values count as neutral.</p>', unsafe_allow_html=True)
    cols = st.columns(5)
    labels = {"demand": "Forecast demand", "organic": "Organic growth", "price": "Fee headroom", "gap": "Quality gap", "room": "Few premium rivals"}
    w = {k: cols[i].slider(labels[k], 0, 20, round(S.WEIGHTS[k] * 20)) for i, k in enumerate(S.WEIGHTS)}
    if sum(w.values()) == 0:
        st.warning("Give at least one component a weight above zero.")
    else:
        m = data["community_scores"].drop(columns=["score", "rank", "top5_share"])
        out = S.score(m, w).merge(data["community_scores"][["community", "top5_share"]], on="community")
        out = out.assign(forecast_growth=out.forecast_growth * 100, organic_growth=out.organic_growth * 100, top5_share=out.top5_share * 100)
        show = out.head(15).rename(columns={"community": "Community", "students_2024": "Students 2024", "forecast_growth": "Forecast growth / yr",
                                            "organic_growth": "Organic growth / yr", "median_fee": "Median fee (AED)", "quality_gap": "Quality gap",
                                            "premium_competitors": "Premium rivals", "score": "Score", "top5_share": "Stays top 5"})
        st.dataframe(show[["rank", "Community", "Students 2024", "Forecast growth / yr", "Organic growth / yr", "Median fee (AED)", "Quality gap", "Premium rivals", "Score", "Stays top 5"]],
                     hide_index=True, width="stretch",
                     column_config={"Forecast growth / yr": st.column_config.NumberColumn(format="%.1f%%"),
                                    "Organic growth / yr": st.column_config.NumberColumn(format="%.1f%%"),
                                    "Median fee (AED)": st.column_config.NumberColumn(format="%d"),
                                    "Quality gap": st.column_config.ProgressColumn(min_value=0, max_value=1, format="%.2f"),
                                    "Score": st.column_config.ProgressColumn(min_value=0, max_value=1, format="%.2f"),
                                    "Stays top 5": st.column_config.ProgressColumn(min_value=0, max_value=100, format="%.0f%%")})
        st.markdown('<p class="note">"Stays top 5" is the share of 1,000 random weightings in which the community stays in the top five. '
                    'Low values mean the ranking depends on your priorities: read the table as a shortlist, not a verdict. '
                    'Growth is the compound annual rate. Blank organic growth means fewer than three schools existed in both 2019 and 2024.</p>',
                    unsafe_allow_html=True)
        st.download_button("Download the full ranking (CSV)", out.rename(columns={"forecast_growth": "forecast_growth_pct_per_yr", "organic_growth": "organic_growth_pct_per_yr", "top5_share": "stays_top5_pct"}).to_csv(index=False), "community_ranking.csv")

with tabs[2]:
    st.subheader("Schools by rating and size (names removed)")
    pts = data["school_points"].copy()
    pick = st.selectbox("Highlight a community", ["All"] + sorted(pts.community.unique()))
    pts["color"] = [RATING_RGB.get(r, RATING_RGB["Not rated"]) for r in pts.rating]
    pts["radius"] = np.sqrt(pts.enrolment.clip(lower=1)) * 9
    pts["alpha"] = 220 if pick == "All" else np.where(pts.community == pick, 240, 40)
    pts["rgba"] = [c + [a] for c, a in zip(pts.color, pts.alpha)]
    view = pdk.ViewState(latitude=25.16, longitude=55.27, zoom=10.1)
    layer = pdk.Layer("ScatterplotLayer", pts, get_position="[lon, lat]", get_radius="radius", get_fill_color="rgba", pickable=True,
                      stroked=True, get_line_color=[21, 35, 59, 140], line_width_min_pixels=1)
    st.pydeck_chart(pdk.Deck(layers=[layer], initial_view_state=view, map_style="light",
                             tooltip={"text": "{school}\n{community}\n{curriculum} | {rating}\n{enrolment} students"}))
    st.markdown('<p class="key note">' + "".join(f'<span><span style="color:rgb({r},{g},{b});text-shadow:0 0 1px #15233B">&#9679;</span> {k}</span>' for k, (r, g, b) in RATING_RGB.items())
                + '&nbsp; Dot size shows enrolment.</p>', unsafe_allow_html=True)

with tabs[3]:
    names = sorted(data["community_scores"].community)
    name = st.selectbox("Community", names, index=0)
    row = data["community_scores"][data["community_scores"].community == name].iloc[0]
    st.markdown(f'<p class="hero">{name.title()} has {int(row.students_2024):,} students in {int(row.schools)} schools. '
                f'Forecast growth is {row.forecast_growth:.1%} a year, and {row.new_school_share:.0%} of today\'s students are in schools that were not in the 2019 data.</p>', unsafe_allow_html=True)
    st.plotly_chart(forecast_chart(name, data, 360), width="stretch")
    st.markdown(f'<p class="note">Rank {int(row["rank"])} of {len(names)} on the default weights. Median fee {row.median_fee:,.0f} AED, '
                f'{int(row.premium_competitors)} premium-priced school(s). Small communities are noisy: wide ranges are the honest answer.</p>', unsafe_allow_html=True)

with tabs[4]:
    st.subheader("How good is the forecast?")
    bs = data["backtest_summary"]
    st.markdown(f"""Four fixed methods were tested on **{rep['backtest_rows']:,} past forecasts** (origins 2017 to 2023, 1 to 3 years ahead), each using only data available at the time.
The champion is **{rep['champion']}**: it blends a community's own growth with the city's. It is only picked if it beats a naive "same as last year" guess by at least 5%.""")
    pivot = bs.pivot(index="model", columns="h", values="mase").round(2)
    pivot.columns = [f"{c} year ahead" for c in pivot.columns]
    st.dataframe(pivot, width="stretch")
    best = bs[bs.model == rep["champion"]]
    st.markdown(f"""- Scaled error (MASE, lower is better; 1.0 = the typical one-year change). The champion beats naive by about **{best.skill_vs_naive.mean():.0%}** on average.
- The 80% range caught **{rep['interval_80_coverage_out_of_sample']:.0%}** of {rep['coverage_cases']} later outcomes it was not fitted on: slightly too narrow. Treat the ranges as a floor on uncertainty.""")
    st.subheader("Limits you should know")
    st.markdown("""1. **Served, not unmet, demand.** The data has enrolment, not waiting lists or seat capacity.
2. **Most growth came from schools already open** (about nine in ten students since 2019), but recently opened schools keep filling for years, so some of that is new-school ramp-up. The organic column compares only schools present in both 2019 and 2024.
3. **The 2020 dip and the 2022 to 2024 rebound sit inside the training window,** so recent growth may flatter the trend.
4. **Fees** are the average of published grade fees for 2024/25; schools without a match are treated as unknown.
5. **Closed schools are missing.** The file lists schools open in 2024/25, so past totals may be slightly understated and past growth overstated.
6. **The score is a heuristic.** Its stability check shows how much the answer moves with your priorities.""")

with tabs[5]:
    st.subheader("Data and credits")
    st.markdown("""**Source:** school, enrolment, inspection-rating and fee data from the **Knowledge and Human Development Authority (KHDA)** Dubai private-schools open data (November 2025 release). Used under the authority's open-data terms for non-profit purposes; the original data is not altered.

**Coordinates:** cross-checked against map data by **OpenStreetMap contributors** (ODbL). Only match statistics are used here.

**Privacy:** school names, contact details and principal names are not included anywhere in this app or its data files. Schools appear as anonymous IDs.

**Independent project.** Not affiliated with, endorsed by, or built for any school, school group or authority. Figures are estimates for illustration, not advice.""")
    st.markdown(f"Data checks on load: {dq['schools']} schools; coordinates ok {dq['coord_flags'].get('ok', 0)}, "
                f"swapped and fixed {dq['coord_flags'].get('swapped', 0)}, missing or outside {dq['coord_flags'].get('missing', 0) + dq['coord_flags'].get('outside_dubai', 0)}; "
                f"{dq['enrolment_rows']:,} enrolment records for {dq['enrolment_years'][0]} to {dq['enrolment_years'][1]}.")

st.markdown('<p class="foot">Independent portfolio project, not affiliated with or endorsed by any school, school group or authority. '
            'Data: Knowledge and Human Development Authority (KHDA) open data; school locations cross-checked with OpenStreetMap contributors. Estimates for illustration, not advice.</p>', unsafe_allow_html=True)
