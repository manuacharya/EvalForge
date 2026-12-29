import base64
import csv
from collections import Counter
from html import escape
from pathlib import Path

import plotly.graph_objects as go
import streamlit as st
from pydantic import ValidationError

from evalforge.cli import demo
from evalforge.models import Config, Gates, Prompt, read_dataset
from evalforge.store import Store

st.set_page_config(page_title="EvalForge", layout="wide", initial_sidebar_state="expanded")
path = Path(__file__).parent
html = st.html
logo = base64.b64encode(path.joinpath("mark.svg").read_bytes()).decode()
html(
    "<style>"
    + path.joinpath("style.css").read_text()
    + ".brand::before{content:'';width:42px;height:42px;background:url(data:image/svg+xml;base64,"
    + logo
    + ") center/contain no-repeat}</style>"
)
db = Store()
db.init()
pages = [
    "Evaluation Command Centre",
    "Experiment Lab",
    "Response Inspector",
    "Regression Observatory",
    "Evaluation Reports",
]
nav = [
    "◈   Command Centre",
    "⚗   Experiment Lab",
    "◎   Response Inspector",
    "▦   Regression Observatory",
    "↗   Evaluation Reports",
]
with st.sidebar:
    html('<div class="brand">' + ' EvalForge</div><div class="cap">Workspace</div>')
    page = nav.index(st.radio("Workspace", nav, label_visibility="collapsed"))
    html(
        '<div class="foot">Test Intelligence.<br>Measure Quality.<br>Ship with Confidence.<br><br><span style="color:#cdf971">●</span> &nbsp; Local SQLite &nbsp; / &nbsp; v1.0.0</div>'
    )
runs = db.history()
ids = [r["id"] for r in runs]
base = db.baseline()


def source(r):
    return (
        "Simulated · " + r["config"]["profile"]
        if r["config"]["provider"] == "offline"
        else "Live · " + r["prompt"]["model"]
    ) + (" + live judge" if r["config"]["judge"] else "")


def label(i):
    r = next((r for r in runs if r["id"] == i), None) or db.run(i)
    return f"#{i:03}  ·  {source(r)}  ·  {r['status']}"


def select(key, options=None):
    values = options or ids
    return st.selectbox("Experiment", values, format_func=label, key=key)


def panel(title, body):
    return f'<div class="panel"><div class="section">{title}</div>{body}</div>'


def row(a, b):
    return f'<div class="row"><span>{a}</span><b>{b}</b></div>'


def pct(v):
    return "—" if v is None else f"{v:.1%}"


def show(v):
    return "Unavailable" if v is None else f"{v:.6g}" if isinstance(v, float) else str(v)


def progress():
    bar = st.progress(0)
    return lambda i, n: bar.progress(i / n, text=f"Evaluated {i} of {n}")


html(
    f'<div class="head"><div><div class="mono">EvalForge &nbsp; / &nbsp; 0{page + 1}</div><div class="title">{pages[page]}</div></div><span class="tag">● &nbsp; LOCAL WORKSPACE</span></div>'
)
if not ids:
    st.info("Start with three simulated experiments, or configure your own in Experiment Lab.")
    if st.button("Run offline demonstration", type="primary"):
        demo(db, progress())
        st.rerun()
    if page != 1:
        st.stop()


def bars(a, b):
    body = '<div class="sub" style="margin-bottom:13px">Candidate pass rate &nbsp; · &nbsp; Black tick marks baseline &nbsp; · &nbsp; Δ in pp</div>'
    for cat, v in b["categories"].items():
        ref = a["categories"].get(cat)
        d = v - ref if ref is not None else None
        color = "#ad393c" if d and d < 0 else "#397342"
        fill = "#ee796c" if d and d < 0 else "#8962ce"
        delta = "—" if d is None else f"{d * 100:+.1f}"
        tick = "" if ref is None else f'<div class="tick" style="left:{ref * 100}%"></div>'
        body += f'<div class="line"><span>{escape(cat)}</span><div class="track"><div class="bar" style="width:{v * 100}%;background:{fill}"></div>{tick}</div><span class="num">{v:.0%}</span><span class="num" style="color:{color}">{delta}</span></div>'
    html(panel("Category performance", body))


def centre():
    r = db.run(ids[0])
    s = r["summary"]
    if not base or base == ids[0]:
        st.info("Select a separate baseline in Regression Observatory to assess the latest run.")
        st.write(label(ids[0]))
        st.json(s)
        return
    comp = db.assessment(base, r["id"], Gates(), False)
    a = comp["before"]
    status = comp["status"]
    color = {"FAIL": "#ff998c", "PASS": "#cffa78"}.get(status, "#ffcf79")
    reg = [k for k, v in comp["changes"].items() if v == "regressed"]
    html(f"""<div class="hero"><div><div class="mono">Latest run &nbsp; / &nbsp; #{r["id"]:03}</div><div class="big">{pct(s["rate"])}</div><div class="sub">{escape(source(r))} · {s["passed"]}/{s["total"]} passed</div></div>
 <div><div class="mono">Baseline &nbsp; / &nbsp; #{base:03}</div><div class="big" style="color:#deccff">{pct(a["rate"])}</div><div class="sub">{escape(source(db.run(base)))}</div></div>
 <div><div class="mono">Release gate · defaults</div><div class="stamp" style="background:{color}">{status}</div><div class="sub">{escape(comp["limitation"]) or str(len(reg)) + " regressions · " + str(s["error"]) + " execution errors"}</div></div></div>""")
    l, h = st.columns([1.45, 1])
    with l:
        if not comp["limitation"]:
            bars(a, s)
        else:
            st.warning(comp["limitation"])
    with h:
        recent = [
            x
            for x in runs[:20][::-1]
            if x["summary"] and x["dataset"] == r["dataset"] and x["status"] == "complete"
        ]
        st.markdown("**Pass rate trend** · same dataset")
        fig = go.Figure(
            go.Scatter(
                x=["#" + str(x["id"]) for x in recent],
                y=[x["summary"]["rate"] for x in recent],
                mode="lines+markers",
                line={"color": "#7541bd", "width": 3},
                marker={"size": 10},
                fill="tozeroy",
                fillcolor="rgba(146,92,214,.12)",
            )
        )
        fig.update_layout(
            height=155,
            margin={"t": 10, "l": 46, "r": 22, "b": 28},
            paper_bgcolor="rgba(0,0,0,0)",
            plot_bgcolor="rgba(0,0,0,0)",
            yaxis={"range": [0, 1.06], "tickformat": ".0%", "gridcolor": "#e6dfeb"},
            xaxis={"type": "category", "range": [-0.2, max(0.2, len(recent) - 0.8)]},
        )
        st.plotly_chart(fig, config={"displayModeBar": False}, theme=None)
        html(
            panel(
                "Regression watch",
                "".join(
                    row(escape(cat), str(n) + " lost")
                    for cat, n in sorted(
                        Counter(x["category"] for x in r["rows"] if x["id"] in reg).items(),
                        key=lambda v: -v[1],
                    )[:3]
                )
                or "No matched losses",
            )
        )
    html(
        panel(
            "Recent experiments",
            "".join(
                row(
                    escape(label(x["id"])), pct(x["summary"]["rate"]) if x["summary"] else "Running"
                )
                for x in runs[:5]
            ),
        )
    )


def lab():
    with st.expander("Import a dataset"):
        name = st.text_input("Dataset name")
        f = st.file_uploader("UTF-8 · up to 1 MB", type=["json", "csv"])
        if f and st.button("Validate and save"):
            db.add_dataset(read_dataset(name, f.getvalue(), f.name.split(".")[-1].lower()))
            st.success("Dataset saved")
    with st.expander("Create prompt version"), st.form("prompt"):
        a, b, c = st.columns(3)
        p = a.text_input("Prompt name")
        ver = b.text_input("Version")
        model = c.text_input("Model identifier", "simulator")
        ins = st.text_area("System instruction")
        desc = st.text_input("Description")
        temp = st.slider("Temperature", 0.0, 2.0, 0.0)
        if st.form_submit_button("Save version"):
            db.add_prompt(
                Prompt(
                    name=p,
                    version=ver,
                    model=model,
                    instruction=ins,
                    description=desc,
                    temperature=temp,
                )
            )
            st.success("Version saved")
    ds = {d["id"]: d for d in db.datasets()}
    prompts = {p["id"]: p for p in db.prompts()}

    def pl(i):
        p = prompts[i]
        return f"{p['name']} v{p['version']} · {p['model']}"

    l, r = st.columns(2)
    d = l.selectbox(
        "Evaluation dataset",
        list(ds),
        format_func=lambda k: f"{ds[k]['name']} · {ds[k]['n']} cases · {k[:8]}",
    )
    p = r.selectbox("Prompt version", list(prompts), format_func=pl)
    with st.expander("Preview cases and compare prompt versions"):
        st.dataframe(
            [
                x.model_dump(include={"id", "category", "input", "method", "difficulty"})
                for x in db.dataset(d).cases
            ],
            hide_index=True,
        )
        other = st.selectbox(
            "Compare with", list(prompts), format_func=pl, index=min(1, len(prompts) - 1)
        )
        st.dataframe([prompts[p], prompts[other]], hide_index=True)
        st.text(prompts[p]["instruction"] + "\n↔\n" + prompts[other]["instruction"])
    l, r = st.columns(2)
    provider = l.radio("Provider", ["offline", "gemini"], horizontal=True)
    judge = r.checkbox("Add live Gemini judge to dataset rules")
    live = judge or provider == "gemini"
    profile = l.selectbox(
        "Simulation profile",
        [
            "baseline",
            "improved",
            "regressed",
            "correct",
            "incorrect",
            "malformed",
            "missing",
            "instruction",
        ],
        disabled=provider == "gemini",
    )
    n = min(ds[d]["n"], 10 if live else 200)
    limit = r.number_input("First N cases", 1, n, min(n, 5) if live else n)
    workers = 1 if live else r.slider("Offline workers", 1, 3, 1)
    auth = False
    prices = {}
    if live:
        st.warning(
            "Live requests send content to Google and may incur charges. Use a Gemini model identifier in the saved prompt. A judge sends references and responses too."
        )
        if provider == "gemini":
            prices = {
                k: st.number_input(k + " USD per million tokens", min_value=0.0, value=None)
                for k in ["input_price", "output_price"]
            }
        auth = st.checkbox("I authorize this live evaluation")
    else:
        st.caption(
            "Simulated responses use saved references. Prompt wording does not control the simulator."
        )
    if st.button("Run evaluation", type="primary", disabled=live and not auth):
        key = db.execute(
            Config(
                dataset=d,
                prompt=p,
                provider=provider,
                profile=profile,
                limit=limit,
                workers=workers,
                authorize_live=auth,
                judge=judge,
                **prices,
            ),
            progress(),
        )
        run = db.run(key)
        st.write(label(key))
        st.json(run["summary"])


def inspector():
    key = select("inspect")
    r = db.run(key)
    cases = {x.id: x for x in db.dataset(r["dataset"]).cases}
    rows = {x["id"]: x for x in r["rows"]}
    l, h = st.columns([1, 2])
    state = l.selectbox("Outcome", ["all", "failed", "passed", "error", "not_evaluated"])
    options = [k for k, x in rows.items() if state == "all" or x["status"] == state]
    if not options:
        st.info("No matching cases")
        return
    k = h.selectbox(
        "Test case",
        options,
        format_func=lambda k: f"{k}  ·  {rows[k]['category']}  /  {rows[k]['status']}",
    )
    c, x = cases[k], rows[k]
    html(panel("Original input", escape(c.input)))
    l, h = st.columns(2)
    l.markdown("**Expected reference**")
    l.code(c.expected, language=None, wrap_lines=True)
    h.markdown("**Generated response**")
    h.code(x.get("response") or "Unavailable", language=None, wrap_lines=True)
    if "error" in x:
        st.error(x["error"])
    html(
        panel(
            "Deterministic checks · " + escape(c.method),
            "".join(
                row(
                    escape(v["explanation"]),
                    f"{v['score']:.2f} &nbsp; {'✓' if v['passed'] else '✕'}",
                )
                for v in x["checks"].values()
            )
            or "Not evaluated",
        )
    )
    st.caption(
        f"{source(r)} / {r['prompt']['model']} · {show(x.get('ms'))} ms · Judge: "
        + ("Gemini" if r["config"]["judge"] else "disabled")
    )
    if x.get("judge"):
        st.json(x["judge"])
    with st.expander("Case criteria, model and prompt snapshot"):
        st.json(
            {
                "case": c.model_dump(),
                "prompt": r["prompt"],
                "config": r["config"],
                "usage": x.get("usage"),
            }
        )


def observatory():
    l, h = st.columns(2)
    values = list(dict.fromkeys(([base] if base else []) + ids))
    a = l.selectbox("Baseline", values, format_func=label)
    b = h.selectbox("Candidate", ids, format_func=label)
    if l.button("Set as baseline"):
        db.select(a)
        st.success("Baseline saved")
    with st.expander("Configure release gates"):
        u, v = st.columns(2)
        minimum = u.slider("Minimum pass %", 0, 100, 85)
        decline = v.slider("Maximum decline (pp)", 0, 100, 5)
        compliance = u.slider("Minimum schema % · zero disables", 0, 100, 90)
        errors = v.slider("Maximum error %", 0, 100, 0)
        latency = u.number_input("P95 limit (ms)", min_value=0.01, value=None)
        cats = v.multiselect("Critical categories", list(db.run(b)["summary"]["categories"]))
        critical = {cat: st.slider(cat + " minimum %", 0, 100, 90) / 100 for cat in cats}
        save = st.button("Save assessment")
    comp = db.assessment(
        a,
        b,
        Gates(
            minimum=minimum / 100,
            decline=decline / 100,
            compliance=compliance / 100,
            errors=errors / 100,
            latency_ms=latency,
            critical=critical,
        ),
        save,
    )
    if save:
        st.success("Assessment recorded")
    if comp["limitation"]:
        st.warning(comp["limitation"])
    changes = comp["changes"]
    colors = {
        "improved": "#bef076",
        "regressed": "#ff8979",
        "unchanged": "#60526c",
        "changed failure": "#efb852",
        "missing baseline": "#c5a7f7",
        "missing candidate": "#c5a7f7",
    }
    cells = "".join(
        f'<span title="{escape(k)} · {v}" style="display:block;height:17px;border-radius:3px;background:{colors[v]}"></span>'
        for k, v in changes.items()
    )
    html(f"""<div class="hero" style="display:block"><div class="section">Release gate &nbsp; / &nbsp; {comp["status"]}</div>
 <div class="sub">{pct(comp["before"]["rate"])} → {pct(comp["after"]["rate"])} passed &nbsp; · &nbsp; <span style="color:#bef076">{list(changes.values()).count("improved")} improved</span> &nbsp; · &nbsp; <span style="color:#ff998c">{list(changes.values()).count("regressed")} regressed</span> &nbsp; · &nbsp; Gray unchanged · Violet missing · Amber changed failure</div>
 <div style="display:grid;grid-template-columns:repeat(18,1fr);gap:4px;margin-top:16px">{cells}</div></div>""")
    left, right = st.columns(2)
    with left:
        if not comp["limitation"]:
            bars(comp["before"], comp["after"])
    with right:
        html(
            panel(
                "Decision log",
                "".join(row(escape(d["reason"]), d["status"]) for d in comp["decisions"]),
            )
        )
    st.markdown("**Execution metrics**")
    st.dataframe(
        [
            {"Metric": k, "Baseline": show(comp["before"][k]), "Candidate": show(comp["after"][k])}
            for k in [
                "total",
                "passed",
                "failed",
                "error",
                "not_evaluated",
                "compliance",
                "mean_ms",
                "median_ms",
                "p95_ms",
                "tokens",
                "cost_usd",
            ]
        ],
        hide_index=True,
    )
    ra, rb = db.run(a), db.run(b)
    with st.expander("Compare experiment snapshots"):
        for col, item in zip(st.columns(2), (ra, rb)):
            col.json({"prompt": item["prompt"], "config": item["config"]})
    if changes:
        kind = st.selectbox("Response changes", ["all", *sorted(set(changes.values()))])
        x, y = [{z["id"]: z for z in item["rows"]} for item in (ra, rb)]
        st.dataframe(
            [
                {
                    "case": k,
                    "change": v,
                    "baseline": x.get(k, {}).get("response"),
                    "candidate": y.get(k, {}).get("response"),
                }
                for k, v in changes.items()
                if kind in ("all", v)
            ],
            hide_index=True,
        )


def reports():
    offset = st.number_input("History page", min_value=1, value=1)
    history = db.history((offset - 1) * 100)
    term = st.text_input("Filter by model, profile or status")
    history = [
        r for r in history if term.lower() in (label(r["id"]) + " " + r["prompt"]["model"]).lower()
    ]
    if not history:
        st.info("No matching runs")
        return
    key = select("report", [r["id"] for r in history])
    cols = st.columns(3)
    for col, fmt, mime in zip(
        cols, ["csv", "json", "txt"], ["text/csv", "application/json", "text/plain"]
    ):
        col.download_button(
            "Download " + fmt.upper(),
            db.report(key, fmt),
            f"evalforge-{key}.{fmt}",
            mime,
            on_click="ignore",
            use_container_width=True,
        )
    st.code(db.report(key, "txt"), language=None, wrap_lines=True, height=260)
    html(
        panel(
            "Experiment history",
            "".join(
                row(escape(label(r["id"])), r["created"][:16].replace("T", " ") + " UTC")
                for r in history
            ),
        )
    )


try:
    [centre, lab, inspector, observatory, reports][page]()
except ValidationError as e:
    for item in e.errors()[:6]:
        st.error(" / ".join(map(str, item["loc"])) + " — " + item["msg"])
except (ValueError, LookupError, csv.Error) as e:
    st.error(str(e))
