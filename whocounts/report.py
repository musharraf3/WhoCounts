"""Render results.json as a self-contained HTML page.

The convention across this series: the interface shows its own reasoning. Here
that means the gates are printed before the numbers, the suppressed metrics are
shown as suppressed rather than quietly omitted, and every declared gate carries
the publisher's own words so a reader can go check them.
"""

from __future__ import annotations

import html
import json
from pathlib import Path

_CSS = """
:root{--s:#fcfcfb;--p:#f9f9f7;--ink:#0b0b0b;--ink2:#52514e;--mut:#898781;
--ring:rgba(11,11,11,.10);--grid:#e1e0d9;--band:#f2f1ec;
--b:#2a78d6;--good:#0ca30c;--crit:#d03b3b}
*{box-sizing:border-box;margin:0;padding:0}
body{background:var(--p);color:var(--ink);font:15px/1.55 system-ui,-apple-system,"Segoe UI",sans-serif}
.wrap{max-width:1080px;margin:0 auto;padding:40px 28px 64px}
h1{font-size:38px;letter-spacing:-.02em;margin-bottom:8px}
.sub{font-size:17px;color:var(--ink2);max-width:760px;margin-bottom:28px}
h2{font-size:21px;margin:34px 0 12px;letter-spacing:-.01em}
.card{background:var(--s);border:1px solid var(--ring);border-radius:11px;padding:20px 22px;margin-bottom:16px}
.gate{display:grid;grid-template-columns:34px 1fr 92px;gap:14px;align-items:start;
padding:14px 0;border-bottom:1px solid var(--grid)}
.gate:last-child{border-bottom:0}
.gate .k{font-weight:700;color:var(--ink2)}
.gate h3{font-size:15px;font-weight:640;margin-bottom:3px}
.gate .m{font-size:13px;color:var(--ink2);font-variant-numeric:tabular-nums}
.gate .w{font-size:12.5px;color:var(--mut);margin-top:6px;line-height:1.5}
.gate blockquote{font-size:12.5px;color:var(--ink2);border-left:3px solid var(--grid);
padding:6px 0 6px 12px;margin-top:8px;line-height:1.5}
.pill{font-size:11px;font-weight:700;letter-spacing:.06em;padding:4px 10px;border-radius:20px;
text-align:center;white-space:nowrap}
.pill.p{background:#e7f7e7;color:#0a7d0a;border:1px solid #b9e6b9}
.pill.f{background:#fbeaea;color:#a82c2c;border:1px solid #f0c6c6}
.pill.u{background:var(--band);color:var(--ink2);border:1px solid var(--ring)}
.verdict{border-radius:10px;padding:16px 20px;font-weight:600;line-height:1.5;margin-bottom:18px}
.verdict.bad{background:#fbeaea;color:#8f2525;border:1px solid #f0c6c6}
.verdict.ok{background:#e7f7e7;color:#0a5f0a;border:1px solid #b9e6b9}
table{width:100%;border-collapse:collapse;font-size:14px}
th{text-align:left;font-size:11.5px;letter-spacing:.07em;text-transform:uppercase;
color:var(--mut);padding:8px 10px;border-bottom:1px solid var(--rule,#c3c2b7)}
td{padding:10px;border-bottom:1px solid var(--grid);font-variant-numeric:tabular-nums}
td.l{font-variant-numeric:normal}
tr:last-child td{border-bottom:0}
.supp{color:var(--mut);font-style:italic;font-variant-numeric:normal}
.note{font-size:13px;color:var(--ink2);line-height:1.55;margin-top:10px}
footer{margin-top:40px;padding-top:18px;border-top:1px solid #c3c2b7;font-size:12.5px;color:var(--mut);line-height:1.6}
"""

_PILL = {"pass": ("p", "PASS"), "fail": ("f", "FAIL"), "unknown": ("u", "UNKNOWN")}


def _e(s: str) -> str:
    return html.escape(str(s))


def _gates(gates: list[dict]) -> str:
    out = []
    for g in gates:
        cls, txt = _PILL[g["verdict"]]
        ev = (f'<blockquote>{_e(g["evidence"])}</blockquote>'
              if g.get("evidence") else "")
        out.append(f"""<div class="gate"><div class="k">{_e(g['gate'])}</div>
          <div><h3>{_e(g['title'])}</h3><div class="m">{_e(g['measured'])}</div>
          <div class="w">{_e(g['why'])}</div>{ev}</div>
          <div class="pill {cls}">{txt}</div></div>""")
    return "".join(out)


def _cohorts(cohorts: list[dict]) -> str:
    """Rows tolerate a leaner shape — the control reports sizes, not confusion."""
    rows = []
    for c in cohorts:
        supp = '<span class="supp">suppressed</span>'
        sens_v, ppv_v = c.get("sensitivity"), c.get("ppv")
        sens = f"{sens_v * 100:.1f}%" if sens_v is not None else supp
        ppv = f"{ppv_v * 100:.1f}%" if ppv_v is not None else supp
        version = (f' <span style="color:#898781">v{_e(c["version"])}</span>'
                   if c.get("version") else "")
        label = (f'<br><span style="font-size:12.5px;color:#52514e">'
                 f'{_e(c["label"])}</span>' if c.get("label") else "")
        share = (f'{c["share"] * 100:.1f}%' if c.get("share") is not None else "—")
        rows.append(f"""<tr><td class="l"><b>{_e(c['id'])}</b>{version}{label}</td>
          <td>{c['n']:,}</td><td>{share}</td>
          <td>{c.get('tp', 0):,}</td><td>{c.get('fp', 0):,}</td>
          <td>{c.get('fn', 0):,}</td><td>{sens}</td><td>{ppv}</td></tr>""")
    return "".join(rows)


_ERA = {
    "rif": "PRESENT · ICD-10 · measured over FY2022 · what you would build on today",
    "rif_misused": ("THE SAME FILE, MEASURED WRONG · window set to the whole "
                    "2015–2023 extract instead of one fiscal year"),
    "desynpuf": "PREVIOUS · ICD-9 · 2008–2009 · the file most published work still uses",
    "control": "CONTROL · a properly constituted extract · must pass all five",
}
_ORDER = ("rif", "rif_misused", "desynpuf", "control")


def _verdict_block(r: dict) -> str:
    cls = "ok" if r["can_report_validity"] else "bad"
    failed = [g["gate"] for g in r["gates"] if g["verdict"] != "pass"]
    msg = ("All four gates pass — validity metrics may be reported."
           if r["can_report_validity"] else
           f"Validity metrics suppressed. Failed gates: {', '.join(failed)}. "
           f"Descriptive counts remain valid.")
    return f'<div class="verdict {cls}">{msg}</div>'


def _section(n: int, key: str, r: dict) -> str:
    body = [f"<h2>{n} · {_e(r['dataset'])}</h2>",
            f'<p class="note" style="margin:-6px 0 12px">{_e(_ERA[key])}</p>',
            _verdict_block(r),
            f'<div class="card">{_gates(r["gates"])}</div>']

    if r.get("cohorts"):
        body.append(f"""<div class="card">
        <table><thead><tr><th>definition</th><th>selected</th><th>share</th>
        <th>TP</th><th>FP</th><th>FN</th><th>sensitivity</th><th>PPV</th></tr></thead>
        <tbody>{_cohorts(r['cohorts'])}</tbody></table>
        <p class="note"><b>Confusion counts print even when validity is suppressed.</b>
        They count rows in a file, which stays factual. What is suppressed is reading
        them as a measure of how well a definition finds real patients. Where the
        dataset ships no reference standard at all, they are zero because the
        quantity is undefined rather than small.</p></div>""")

    if r.get("swing"):
        sw = r["swing"]
        pair_rows = "".join(
            f'<tr><td class="l">{_e(p["left"])} vs {_e(p["right"])}</td>'
            f'<td>{p["disagreement"]:,}</td><td>{p["jaccard"] * 100:.0f}%</td></tr>'
            for p in sorted(r["pairs"], key=lambda p: -p["disagreement"]))
        body.append(f"""<div class="card">
        <p class="note" style="margin-top:0"><b>{sw['ratio']:.2f}×</b> between the widest
        ({_e(sw['largest'][0])}, {sw['largest'][1]:,}) and narrowest
        ({_e(sw['smallest'][0])}, {sw['smallest'][1]:,}) definition —
        <b>{sw['in_larger_not_smaller']:,} people</b> sit in one list and not the other.</p>
        <table style="margin-top:14px"><thead><tr><th>definition pair</th>
        <th>people who change status</th><th>overlap</th></tr></thead>
        <tbody>{pair_rows}</tbody></table></div>""")
    return "".join(body)


def render(results: dict) -> str:
    order = [k for k in _ORDER if k in results]
    sections = "".join(_section(i, k, results[k]) for i, k in enumerate(order, 1))

    grid_rows = "".join(
        f'<tr><td class="l"><b>{_e(k)}</b><br>'
        f'<span style="font-size:12px;color:#52514e">{_e(_ERA[k])}</span></td>' +
        "".join(
            f'<td>{"PASS" if g["verdict"] == "pass" else "FAIL"}</td>'
            for g in sorted(results[k]["gates"], key=lambda g: g["gate"])) +
        f'<td class="l">{"reportable" if results[k]["can_report_validity"] else "suppressed"}</td></tr>'
        for k in order)

    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<title>WhoCounts — data fitness report</title><style>{_CSS}</style></head><body><div class="wrap">
<h1>WhoCounts</h1>
<p class="sub">Cohort definitions scored against a reference standard — and a check on
whether the data can support that score at all. Three public datasets, most recent
first. Every figure comes from the committed run.</p>

<div class="card"><table><thead><tr><th>subject</th><th>G1</th><th>G2</th>
<th>G3</th><th>G4</th><th>G5</th><th>validity</th></tr></thead>
<tbody>{grid_rows}</tbody></table>
<p class="note"><b>Every gate both fires and passes somewhere</b>, and the control
passes all five. A checker that failed everything would be indistinguishable from
a broken one, so the failures below are properties of the data rather than of this
code.</p></div>

{sections}

<footer>
Data: CMS Synthetic Medicare Enrollment, FFS Claims and Part D Events, 2015–2023 ·
CMS 2008–2010 DE-SynPUF Sample 1 · Synthea sample records (MITRE, Apache 2.0).
All public, no data use agreement. Definitions: CMS Chronic Conditions Data
Warehouse algorithms. Synthetic data throughout — no patient information of any kind.<br>
<b>This is not a validity study.</b> No number here estimates how a phenotype performs
on real patients; that is the finding rather than a caveat. Personal project, not
affiliated with or representing any employer.
</footer>
</div></body></html>"""


def write(results_path: Path, out_path: Path) -> Path:
    results = json.loads(results_path.read_text(encoding="utf-8"))
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(render(results), encoding="utf-8")
    return out_path
