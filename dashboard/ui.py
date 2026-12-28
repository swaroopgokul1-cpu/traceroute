"""The look and the words of the dashboard: colours, plain-language names and small helpers.

Everything from logs or the AI goes through safe() or escape(), so it is always shown as plain
text and can never add links, pictures or formatting to the page.
"""
from __future__ import annotations

import re
from base64 import b64encode
from html import escape
from pathlib import Path
from typing import Any

import streamlit as st

STATUS = {      # status: (text, colour, icon)
    "pending": ("Needs your decision", "orange", ":material/hourglass_top:"),
    "approved": ("Approved", "green", ":material/check_circle:"),
    "rejected": ("Rejected", "red", ":material/cancel:"),
    "sent_back": ("Sent back to the agent", "blue", ":material/undo:"),
}

# Plain names for the contract's words. Anything new still shows up, just in its own words.
KINDS = {
    "data_delay": "Data is arriving late", "data_loss": "Data has gone missing",
    "data_quality": "Data is wrong", "code_regression": "A code change broke something",
    "config_change": "A settings change broke something", "infrastructure": "Equipment or power failed",
    "upstream_source": "Incoming data changed", "demand_change": "Demand changed",
    "false_alarm": "False alarm", "unknown": "Cause not known yet",
}
PLACES = {
    "etl": "Delivery updates", "ingestion": "Scan intake", "generator": "Hub scanners",
    "carrier_api": "Delivery partner link", "alert": "Alerting", "db": "Database",
}

# One sentence per failure type, for people who don't know the system.
PLAIN = {
    "config_change": "Someone changed a setting, and {place} stopped working as it should.",
    "code_regression": "A new version of {place} contained a mistake.",
    "data_quality": "The data is arriving, but some of it is wrong, so later steps can't use it properly.",
    "infrastructure": "Something the system relies on, such as power, storage or a login, stopped working.",
    "upstream_source": "Something outside our own system changed, slowed down or stopped.",
    "data_delay": "The data is still coming, but later than it should.",
    "data_loss": "Some records are missing, and they won't arrive by themselves.",
    "demand_change": "The system works. More or fewer parcels than usual are moving.",
    "false_alarm": "The agent found a harmless reason for the alert.",
    "unknown": "The agent couldn't prove a cause, so it lists what is still missing.",
}

FONT = b64encode((Path(__file__).parent / "fonts" / "instrument-sans-latin-wght-normal.woff2")
                 .read_bytes()).decode()

LOGO = "data:image/svg+xml;base64," + b64encode(b"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 50 28">
<path d="M5 22H20L32 7H44" fill="none" stroke="#5FB3AE" stroke-width="3.5" stroke-linejoin="round"/>
<circle cx="6" cy="22" r="4" fill="#18233A" stroke="#fff" stroke-width="2.5"/>
<circle cx="43" cy="7" r="5.5" fill="#FFC53D"/></svg>""").decode()

CSS = """
<style>
@font-face { font-family:"Instrument Sans"; font-weight:400 700; font-display:swap;
             src:url(data:font/woff2;base64,FONT_DATA) format("woff2"); }
:root { --ink:#18233A; --soft:#2A3856; --muted:#55617A; --line:#DDE3EC; --teal:#0B6E6E; --mint:#E3F0EF;
        --yellow:#FFC53D; --paper:#F7F9FB; --ease:cubic-bezier(.22,.8,.3,1);
        --sans:"Instrument Sans",system-ui,sans-serif; --mono:ui-monospace,"SF Mono",Menlo,Consolas,monospace; }
html { scroll-behavior:smooth; }
.stApp, .stApp p, .stApp li, .stApp label, .stApp button, .stApp input, .stApp textarea,
.stApp h1, .stApp h2, .stApp h3, .stApp h4, .stApp dt, .stApp dd, .stApp table { font-family:var(--sans); }
[data-testid="stHeader"] { background:transparent; }
[data-testid="stMainBlockContainer"] { max-width:1160px; padding-top:1.5rem; padding-bottom:6rem; }
.stApp h1 { font-size:clamp(2rem,4.2vw,3.1rem) !important; line-height:1.08 !important; font-weight:600 !important;
            letter-spacing:-.025em !important; text-wrap:balance; }
.stApp h2 { font-size:1.6rem !important; font-weight:600 !important; letter-spacing:-.02em !important; }
.stApp h3 { font-size:1.3rem !important; font-weight:600 !important; letter-spacing:-.015em !important; }
.stApp h4 { font-size:1.08rem !important; font-weight:600 !important; letter-spacing:-.005em !important; }
[data-testid="stHeadingWithActionElements"] h2 { padding-top:1.75rem; }

/* top bar: the brand and the switch */
.st-key-topbar { background:var(--ink); border-radius:14px; padding:.7rem .8rem .7rem 1.25rem; align-items:center; }
.tr-brand { display:flex; align-items:center; gap:.7rem; color:#fff; font-size:1.25rem; font-weight:600; letter-spacing:-.02em; }
.tr-brand::before { content:""; width:2.6rem; height:1.45rem; flex:none; background:center/contain no-repeat url("LOGO_DATA"); }
.st-key-topbar [data-testid="stButtonGroup"] > div { background:rgba(255,255,255,.09); border-radius:10px; padding:3px; gap:2px; }
.st-key-topbar [data-testid="stButtonGroup"] button { border:0 !important; background:transparent !important; border-radius:8px !important;
            color:#C9D2E3 !important; min-height:2.1rem; padding:.2rem 1rem; transition:background .25s var(--ease),color .25s var(--ease); }
.st-key-topbar [data-testid="stButtonGroup"] button:hover { color:#fff !important; }
.st-key-topbar [data-testid="stButtonGroup"] button[aria-checked="true"],
.st-key-topbar [data-testid="stButtonGroup"] button[kind$="Active"] { background:#fff !important; color:var(--ink) !important; }
.st-key-topbar [data-testid="stButtonGroup"] button p { font-size:.95rem; font-weight:550; }
.tr-rule { color:var(--muted); font-size:.95rem; margin:.1rem 0 0; }
.tr-rule strong { color:var(--ink); font-weight:600; }

/* changing the view or the page settles in softly */
[class*="st-key-view-"] { animation:tr-settle .45s var(--ease); }
@keyframes tr-settle { from { opacity:0; transform:translateY(6px); } to { opacity:1; transform:none; } }

/* the tracking line */
.tr-route { list-style:none !important; display:flex; margin:1.5rem 0 .75rem !important; padding:0 !important; }
.tr-route li { flex:1; position:relative; padding:2.5rem 1rem 0 0; margin:0 !important; color:var(--muted); font-size:.92rem; line-height:1.45; }
.tr-route li::before { content:""; position:absolute; top:.66rem; left:0; right:0; height:3px;
                       background:linear-gradient(90deg,var(--teal) 50%,var(--line) 50%); background-size:200% 100%; background-position:100% 0;
                       transition:background-position .9s var(--ease); }
.tr-route li:last-child::before { display:none; }
.tr-route li::after { content:""; position:absolute; top:0; left:0; width:1.5rem; height:1.5rem; box-sizing:border-box;
                      border-radius:50%; background:#fff; border:3px solid #C3CCDA; transition:background .5s,border-color .5s; }
.tr-route b { display:block; font-size:1.05rem; font-weight:600; color:var(--muted); letter-spacing:-.01em; }
.tr-route .done::before { background-position:0 0; }
.tr-route .done::after { background:var(--teal); border-color:var(--teal); }
.tr-route .done b { color:var(--teal); }
.tr-route .now::after { background:var(--yellow); border-color:var(--ink); }
.tr-route .now b, .tr-route .now { color:var(--ink); }
.tr-route.busy .now::before { background:repeating-linear-gradient(90deg,var(--teal) 0 10px,var(--line) 10px 20px); background-size:20px 100%;
                              animation:tr-move .7s linear infinite; }
@keyframes tr-move { to { background-position:20px 0; } }

/* facts */
.tr-facts { display:grid; grid-template-columns:repeat(auto-fit,minmax(140px,1fr)); margin:.5rem 0 .5rem !important; padding:0 !important;
            border-top:1px solid var(--line); border-bottom:1px solid var(--line); }
.tr-facts div { padding:.95rem 1rem 1rem 0; }
.tr-facts dt { color:var(--muted); font-size:.88rem; font-weight:400; }
.tr-facts dd { margin:.2rem 0 0; font-size:1.18rem; font-weight:600; letter-spacing:-.015em; color:var(--ink); line-height:1.3; overflow-wrap:anywhere; }
.tr-facts small { display:block; font-size:.86rem; font-weight:400; letter-spacing:0; color:var(--muted); margin-top:.1rem; }
.tr-facts.dense { grid-template-columns:repeat(auto-fit,minmax(166px,1fr)); }
.tr-facts.dense div { padding:.7rem .9rem .75rem 0; }
.tr-facts.dense dd { font-size:1rem; font-variant-numeric:tabular-nums; }
.tr-facts.dense dt { font-size:.82rem; }

/* the short answer */
.tr-lead { font-size:1.3rem; line-height:1.5; letter-spacing:-.01em; color:var(--soft); max-width:54ch; margin:.25rem 0 1rem; text-wrap:pretty; }
.tr-quote { background:var(--mint); border-radius:12px; padding:1.05rem 1.25rem; margin:.75rem 0 1rem; line-height:1.6; max-width:75ch; overflow-wrap:anywhere; }
.tr-quote small { display:block; color:var(--teal); font-weight:600; font-size:.88rem; margin-bottom:.25rem; }

/* events in order */
.tr-stops { list-style:none !important; margin:.75rem 0 1rem !important; padding:0 !important; }
.tr-stops li { position:relative; margin:0 !important; padding:0 0 1.15rem 2rem; line-height:1.55; max-width:74ch; overflow-wrap:anywhere; }
.tr-stops li::before { content:""; position:absolute; left:.45rem; top:.7rem; bottom:-.4rem; width:2px; background:#B5D5D2; }
.tr-stops li:last-child::before { display:none; }
.tr-stops li::after { content:""; position:absolute; left:0; top:.32rem; width:1rem; height:1rem; box-sizing:border-box;
                      border-radius:50%; background:#fff; border:3px solid var(--teal); }
.tr-stops small { display:block; color:var(--muted); font-size:.86rem; margin-top:.1rem; }
.tr-stops.dense li { padding-bottom:.7rem; font-size:.95rem; }
.tr-stops.dense small { font-family:var(--mono); font-size:.8rem; }

/* tables for the technical view */
.tr-table { width:100%; border-collapse:collapse; margin:.5rem 0 1rem; font-size:.94rem; }
.tr-table th { text-align:left; font-weight:500; color:var(--muted); font-size:.84rem; padding:.45rem 1rem .45rem 0; border:0; border-bottom:1px solid #C3CCDA; }
.tr-table td { padding:.65rem 1rem .65rem 0; border:0; border-bottom:1px solid var(--line); vertical-align:top; line-height:1.5; overflow-wrap:anywhere; }
.tr-table td:not(:first-child), .tr-table th { white-space:nowrap; }
.tr-table code, .tr-id { font-family:var(--mono); font-size:.85em; background:none; color:var(--soft); padding:0; }
.tr-table .supported { color:var(--teal); font-weight:600; } .tr-table .refuted { color:#9A3412; }

/* surfaces and controls */
[data-testid="stCaptionContainer"], [data-testid="stCaptionContainer"] p { color:var(--muted) !important; opacity:1; }
.st-key-decide, .st-key-journey { background:#fff; border:1px solid var(--line) !important; border-radius:16px !important; padding:1.5rem !important;
            box-shadow:0 1px 2px rgba(24,35,58,.04),0 12px 32px -18px rgba(24,35,58,.22); }
.st-key-decide h3, .st-key-journey h3 { padding-top:0; }
[data-testid="stColumn"]:has(.st-key-decide) { position:sticky; top:1rem; align-self:flex-start; }
[data-testid="stTextInputRootElement"], [data-testid="stTextAreaRootElement"] { border-radius:10px; }
[data-testid="stTextInputRootElement"] input, [data-testid="stTextAreaRootElement"] textarea { background:#fff !important; border-radius:9px; }
.stButton button, .stFormSubmitButton button { border-radius:10px; min-height:2.7rem; font-weight:550;
            transition:background .2s var(--ease),border-color .2s var(--ease),transform .15s var(--ease),box-shadow .2s var(--ease); }
.stButton button:active, .stFormSubmitButton button:active { transform:scale(.985); }
.st-key-journey button { padding:.35rem 1.35rem; }
.stApp button:focus-visible { outline:3px solid var(--yellow) !important; outline-offset:2px; }
[class*="st-key-row-"] { border-bottom:1px solid var(--line); padding:.9rem 0 1.15rem; }
[data-testid="stExpander"] details { background:#fff; border-color:var(--line); border-radius:12px; }
[data-testid="stTabs"] button p { font-size:.98rem; }
[data-testid="stCode"] pre { border-radius:10px; }

@media (max-width:760px) {
  .tr-route { display:block; }
  .tr-route li { padding:0 0 1.2rem 2.4rem; }
  .tr-route li::before { top:.8rem; bottom:-.8rem; left:.68rem; right:auto; width:3px; height:auto; background:var(--line); }
  .tr-route .done::before { background:var(--teal); }
  .tr-table { display:block; overflow-x:auto; }
  .tr-rule { margin-left:0; }
  [data-testid="stColumn"]:has(.st-key-decide) { position:static; }
}
@media (prefers-reduced-motion:reduce) { *, *::before, *::after { animation:none !important; transition:none !important; scroll-behavior:auto !important; } }
</style>
""".replace("FONT_DATA", FONT).replace("LOGO_DATA", LOGO)

BRAND = '<div class="tr-brand">TraceRoute</div>'
RULE = """<p class="tr-rule"><strong>Advisor only: no changes are ever applied.</strong> The agent suggests. A person decides.</p>"""


# ---------------------------------------------------------------- text

def readable(text: str) -> str:
    """Turn 2026-12-24T08:16:43Z inside a sentence into 24 Dec 2026, 08:16:43 UTC."""
    return re.sub(r"\b\d{4}-(?:0[1-9]|1[0-2])-\d\dT\d\d:\d\d(?::\d\d)?(?:\.\d+)?(?:Z|\+00:00)",
                  lambda found: when(found.group(), seconds=True), text)


def safe(value: Any, empty: str = "Not stated") -> str:
    """Plain text for st.markdown."""
    text = readable(" ".join(str("" if value is None else value).split()))
    text = re.sub(r"(?<=:)(?=//)|(?<=www)(?=\.)", "\u200b", text, flags=re.I)     # stops automatic links
    return re.sub(r"([!-/:-@\[-`{-~])", r"\\\1", text) or empty


def words(value: Any) -> str:
    """config_change -> Config change"""
    return str(value or "not stated").replace("_", " ").capitalize()


def when(value: Any, seconds: bool = False) -> str:
    """2026-12-24T08:17:03Z -> 24 Dec 2026, 08:17 UTC"""
    found = re.match(r"(\d{4})-(\d\d)-(\d\d)T(\d\d:\d\d(?::\d\d)?)", str(value or ""))
    if not found:
        return "Not known"
    months = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()
    year, month, day, clock = found.groups()
    return f"{int(day)} {months[(int(month) - 1) % 12]} {year}, {clock if seconds else clock[:5]} UTC"


def kind(diagnosis: dict[str, Any]) -> str:
    """What went wrong, in plain words."""
    if not diagnosis.get("is_real_incident"):
        return "False alarm: nothing is broken"
    name = diagnosis.get("failure_class")
    title = KINDS.get(str(name), words(name))
    where, technical = place(diagnosis.get("affected_component"))
    if technical:
        title = title.replace("something", where.lower())
    return f"{title} at {where}" if re.search(r"\bhub\b|^[A-Z]{3}-\d\d$", where, re.I) else title


def plain(diagnosis: dict[str, Any]) -> str:
    """One sentence that needs no technical knowledge."""
    name = "false_alarm" if not diagnosis.get("is_real_incident") else str(diagnosis.get("failure_class"))
    where, technical = place(diagnosis.get("affected_component"))
    return PLAIN.get(name, PLAIN["unknown"]).format(place=where.lower() if technical else "part of the system")


def place(component: Any) -> tuple[str, str]:
    """(plain name, technical name). The second is empty when there is only one name."""
    name = str(component or "").strip()
    for key, text in PLACES.items():        # also understands "ETL service" and "ingestion job"
        if re.search(rf"\b{key}\b", name.lower()):
            return text, name
    name = name.replace("_", " ")
    return (name[:1].upper() + name[1:] or "Not stated"), ""


def how_sure(confidence: Any) -> tuple[str, str]:
    """0.95 -> ("Very sure", "95%")"""
    if not isinstance(confidence, (int, float)):
        return "Not stated", ""
    level = "Very sure" if confidence >= 0.85 else "Fairly sure" if confidence >= 0.6 else "Not sure"
    return level, f"{confidence:.0%}"


# ---------------------------------------------------------------- drawing

def show_status(status: Any) -> None:
    text, colour, icon = STATUS.get(status, (words(status), "gray", None))
    st.badge(text, color=colour, icon=icon)


def show_route(stops: list[tuple[str, str]], current: int, busy: bool = False, short: bool = False) -> None:
    """The tracking line. Stops before `current` are done. `busy` makes the line move."""
    items = []
    for number, (name, text) in enumerate(stops):
        state = "done" if number < current else "now" if number == current else "todo"
        mark = ' aria-current="step"' if state == "now" else ""
        items.append(f'<li class="{state}"{mark}><b>{escape(name)}</b>{"" if short else escape(text)}</li>')
    st.html(f'<ol class="tr-route{" busy" if busy else ""}">{"".join(items)}</ol>')


def show_facts(facts: list[tuple[str, str, str]], dense: bool = False) -> None:
    """(question, answer, small print)"""
    st.html(f'<dl class="tr-facts{" dense" if dense else ""}">' + "".join(
        f"<div><dt>{escape(q)}</dt><dd>{escape(a).replace('_', '_<wbr>')}{f'<small>{escape(small)}</small>' if small else ''}</dd></div>"
        for q, a, small in facts) + "</dl>")


def show_stops(stops: list[tuple[str, str]], dense: bool = False) -> None:
    """A vertical line of events: (text, small print)."""
    st.html(f'<ol class="tr-stops{" dense" if dense else ""}">' + "".join(
        f"<li>{escape(readable(text))}{f'<small>{escape(small)}</small>' if small else ''}</li>"
        for text, small in stops) + "</ol>")


def show_lead(text: str) -> None:
    st.html(f'<p class="tr-lead">{escape(readable(text))}</p>')


def show_quote(label: str, text: Any) -> None:
    st.html(f'<div class="tr-quote"><small>{escape(label)}</small>{escape(readable(str(text or "Not stated")))}</div>')


def show_table(head: list[str], rows: list[list[str]], mark: int = -1) -> None:
    """A plain table. `mark` is a column whose word also becomes its style, such as "supported"."""
    def cell(number: int, text: str) -> str:
        style = f' class="{re.sub("[^a-z]", "", text.lower())}"' if number == mark else ""
        return f"<td{style}>{escape(text)}</td>"
    st.html('<table class="tr-table"><thead><tr>' + "".join(f"<th>{escape(h)}</th>" for h in head)
            + "</tr></thead><tbody>" + "".join("<tr>" + "".join(cell(n, t) for n, t in enumerate(row)) + "</tr>"
                                                for row in rows) + "</tbody></table>")


def show_list(items: Any, numbered: bool = False) -> None:
    items = [items] if isinstance(items, str) else items or []
    if not items:
        st.caption("Not provided.")
        return
    st.markdown("\n".join(f"{n}. {safe(i)}" if numbered else f"- {safe(i)}"
                          for n, i in enumerate(items, 1)))


def sources(ids: Any) -> str:
    """["E1", "E5"] -> "Proof: E1, E5" """
    ids = [str(i) for i in ids or [] if i] if isinstance(ids, list) else []
    return f"Proof: {', '.join(ids)}" if ids else ""
