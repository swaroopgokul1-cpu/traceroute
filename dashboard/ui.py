"""The look and the words of the dashboard: colours, plain-language names and small helpers.

Everything from logs or the AI goes through safe() or escape(), so it is always shown as plain
text and can never add links, pictures or formatting to the page.
"""
from __future__ import annotations

import re
from html import escape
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
    "carrier_api": "Delivery partner link", "alert": "Alerting",
}

CSS = """
<style>
:root { --ink:#18233A; --muted:#55617A; --line:#D5DCE7; --teal:#0B6E6E;
        --yellow:#FFC53D; --sign:Bahnschrift,"DIN Alternate","Roboto Condensed","Segoe UI",sans-serif; }
[data-testid="stMainBlockContainer"] { max-width:1120px; padding-top:2.25rem; padding-bottom:5rem; }
h1,h2,h3,h4 { letter-spacing:-.005em !important; }
[data-testid="stHeadingWithActionElements"] h1 { padding-top:.25rem; }
[data-testid="stHeadingWithActionElements"] h2 { padding-top:1.5rem; }

.tr-top { display:flex; flex-wrap:wrap; gap:.5rem 1.5rem; align-items:center; justify-content:space-between;
          background:var(--ink); color:#fff; border-radius:6px; padding:.85rem 1.25rem; }
.tr-top b { font-family:var(--sign); font-size:1.5rem; font-weight:600; }
.tr-top span { font-size:1rem; } .tr-top span strong { color:var(--yellow); font-weight:600; }

.tr-route { list-style:none !important; display:flex; margin:1.25rem 0 .5rem !important; padding:0 !important; }
.tr-route li { flex:1; position:relative; padding:2.5rem .75rem 0 0; margin:0 !important; color:var(--muted); font-size:.92rem; line-height:1.4; }
.tr-route li::before { content:""; position:absolute; top:.6rem; left:0; right:0; height:6px; background:var(--line); }
.tr-route li:last-child::before { display:none; }
.tr-route li::after { content:""; position:absolute; top:0; left:0; width:1.6rem; height:1.6rem; box-sizing:border-box;
                      border-radius:50%; background:#fff; border:5px solid var(--line); }
.tr-route b { display:block; font-family:var(--sign); font-size:1.12rem; font-weight:600; color:var(--muted); }
.tr-route .done::before { background:var(--teal); }
.tr-route .done::after { background:var(--teal); border-color:var(--teal); }
.tr-route .done b { color:var(--teal); }
.tr-route .now::after { background:var(--yellow); border-color:var(--ink); }
.tr-route .now b { color:var(--ink); } .tr-route .now { color:var(--ink); }

.tr-facts { display:grid; grid-template-columns:repeat(auto-fit,minmax(150px,1fr)); margin:.25rem 0 0 !important; padding:0 !important; }
.tr-facts div { padding:.1rem 1rem .5rem 0; }
.tr-facts dt { color:var(--muted); font-size:.92rem; font-weight:400; }
.tr-facts dd { margin:.1rem 0 0; font-family:var(--sign); font-size:1.3rem; font-weight:600; color:var(--ink); line-height:1.25; overflow-wrap:anywhere; }
.tr-facts small { display:block; font-family:"Segoe UI",system-ui,sans-serif; font-size:.88rem; font-weight:400; color:var(--muted); }

.tr-stops { list-style:none !important; margin:.5rem 0 1rem !important; padding:0 !important; }
.tr-stops li { position:relative; margin:0 !important; padding:0 0 1.1rem 2rem; line-height:1.5; max-width:72ch; overflow-wrap:anywhere; }
.tr-stops li::before { content:""; position:absolute; left:.42rem; top:.6rem; bottom:-.6rem; width:4px; background:#9CCBC7; }
.tr-stops li:last-child::before { display:none; }
.tr-stops li::after { content:""; position:absolute; left:0; top:.28rem; width:1.1rem; height:1.1rem; box-sizing:border-box;
                      border-radius:50%; background:#fff; border:4px solid var(--teal); }
.tr-stops small { display:block; color:var(--muted); font-size:.88rem; }

[data-testid="stCaptionContainer"], [data-testid="stCaptionContainer"] p { color:var(--muted) !important; opacity:1; }
[data-testid="stTextInputRootElement"], [data-testid="stTextAreaRootElement"],
[data-testid="stTextInputRootElement"] input, [data-testid="stTextAreaRootElement"] textarea { background:#fff !important; }
[data-testid="stColumn"]:has(.st-key-decide) { position:sticky; top:1rem; align-self:flex-start; }
.st-key-decide, .st-key-journey { background:#fff; }
[class*="st-key-row-"] { border-bottom:1px solid var(--line); padding:.4rem 0 1rem; }
.st-key-journey button p { font-size:1.05rem; }

@media (max-width:760px) {
  .tr-route { display:block; }
  .tr-route li { padding:0 0 1.1rem 2.5rem; }
  .tr-route li::before { top:.8rem; bottom:-.8rem; left:.62rem; right:auto; width:6px; height:auto; }
  [data-testid="stColumn"]:has(.st-key-decide) { position:static; }
}
</style>
"""

HEADER = """<div class="tr-top"><b>TraceRoute</b>
<span><strong>Advisor only: no changes are ever applied.</strong> The agent suggests. A person decides.</span></div>"""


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
    name, component = diagnosis.get("failure_class"), str(diagnosis.get("affected_component") or "")
    title = KINDS.get(str(name), words(name))
    if component in PLACES:
        title = title.replace("something", PLACES[component].lower())
    return f"{title} at {component}" if component.startswith("hub ") else title


def place(component: Any) -> tuple[str, str]:
    """(plain name, technical name). The second is empty when there is only one name."""
    name = str(component or "").strip()
    if name in PLACES:
        return PLACES[name], name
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


def show_route(stops: list[tuple[str, str]], current: int) -> None:
    """The tracking line. Stops before `current` are done."""
    items = []
    for number, (name, text) in enumerate(stops):
        state = "done" if number < current else "now" if number == current else "todo"
        mark = ' aria-current="step"' if state == "now" else ""
        items.append(f'<li class="{state}"{mark}><b>{escape(name)}</b>{escape(text)}</li>')
    st.html(f'<ol class="tr-route">{"".join(items)}</ol>')


def show_facts(facts: list[tuple[str, str, str]]) -> None:
    """(question, answer, small print)"""
    st.html('<dl class="tr-facts">' + "".join(
        f"<div><dt>{escape(q)}</dt><dd>{escape(a)}{f'<small>{escape(small)}</small>' if small else ''}</dd></div>"
        for q, a, small in facts) + "</dl>")


def show_stops(stops: list[tuple[str, str]]) -> None:
    """A vertical line of events: (text, small print)."""
    st.html('<ol class="tr-stops">' + "".join(
        f"<li>{escape(readable(text))}{f'<small>{escape(small)}</small>' if small else ''}</li>"
        for text, small in stops) + "</ol>")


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
