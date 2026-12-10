"""Extension E17 — "Ask ThermOS": plain-English questions about the 369 wards, answered by a single read-only SQL
query over the ward indicator table (DuckDB). The SQL is written by Claude (Anthropic API, structured JSON output);
every answer shows the SQL and the rows it came from, so nothing is invented. Without an API key the page falls back
to a small built-in keyword mode.
Credentials: set ANTHROPIC_API_KEY (or log in with `ant auth login`) before `streamlit run`.
"""
import json
import os
import re

import duckdb
import pandas as pd
import streamlit as st

from common import page_setup, wards

page_setup("Ask ThermOS", "💬")
W = wards().drop(columns="geometry")
for c in W.columns:
    if W[c].dtype == object:
        W[c] = W[c].astype(str)
con = duckdb.connect()
con.register("wards", W)
schema = ", ".join(f"{c} ({str(t)})" for c, t in zip(W.columns, W.dtypes))

SYSTEM = f"""You translate questions about Bengaluru's 369 GBA wards into ONE DuckDB SQL SELECT over the table `wards`.
Columns: {schema}.
Units: *_lst_* in °C; hvi in 0–1 (higher = more vulnerable), hvi_rank 1 = most vulnerable; pop2025 persons;
pop_density persons/km²; canopy_cover, park_access_share, age65plus, under5, scst_share are fractions 0–1;
dT_day / dT_night = predicted LST change (K) under the optimised ₹50 crore cooling plan; spend_lakh = plan spend.
Rules: SELECT only (no DDL/DML), always include ward_name, LIMIT 25 unless the user asks for a count or aggregate.
If the question cannot be answered from these columns, return sql = "" and say why in `explanation`."""

SCHEMA = {"type": "object", "additionalProperties": False, "required": ["sql", "explanation"],
          "properties": {"sql": {"type": "string"}, "explanation": {"type": "string"}}}


def ask_claude(q: str) -> dict:
    import anthropic
    client = anthropic.Anthropic()
    resp = client.beta.messages.create(
        model="claude-opus-5-5",
        max_tokens=4000,
        system=SYSTEM,
        output_config={"effort": "low", "format": {"type": "json_schema", "schema": SCHEMA}},
        betas=["server-side-fallback-2026-07-01"],
        fallbacks="default",          # on a safety decline the API retries on a fallback model in the same call
        messages=[{"role": "user", "content": q}],
    )
    if resp.stop_reason == "refusal":
        return {"sql": "", "explanation": "The model declined this request."}
    text = "".join(b.text for b in resp.content if b.type == "text")
    return json.loads(text)


def keyword_fallback(q: str) -> dict:
    ql = q.lower()
    n = int(m.group(1)) if (m := re.search(r"\b(\d{1,3})\b", ql)) else 10
    if "night" in ql and ("hot" in ql or "warm" in ql):
        return {"sql": f"SELECT ward_name, Corporation, night_lst_mean FROM wards ORDER BY night_lst_mean DESC LIMIT {n}", "explanation": "Hottest wards at night."}
    if "day" in ql and ("hot" in ql or "warm" in ql):
        return {"sql": f"SELECT ward_name, Corporation, day_lst_mean FROM wards ORDER BY day_lst_mean DESC LIMIT {n}", "explanation": "Hottest wards by day."}
    if "vulnerab" in ql:
        return {"sql": f"SELECT ward_name, Corporation, hvi, hvi_rank FROM wards ORDER BY hvi DESC LIMIT {n}", "explanation": "Most heat-vulnerable wards."}
    if "tree" in ql or "canopy" in ql:
        return {"sql": f"SELECT ward_name, Corporation, canopy_cover FROM wards ORDER BY canopy_cover ASC LIMIT {n}", "explanation": "Wards with the least tree canopy."}
    if "corporation" in ql:
        return {"sql": "SELECT Corporation, COUNT(*) wards, AVG(night_lst_mean) night_lst, AVG(hvi) hvi FROM wards GROUP BY 1 ORDER BY hvi DESC", "explanation": "Summary by corporation."}
    return {"sql": "", "explanation": "Keyword mode understands: hottest wards (day/night), most vulnerable, least canopy, by corporation. Set ANTHROPIC_API_KEY for free-form questions."}


has_key = bool(os.environ.get("ANTHROPIC_API_KEY") or os.environ.get("ANTHROPIC_AUTH_TOKEN") or os.path.isdir(os.path.expanduser("~/.config/anthropic")))
st.caption("Mode: " + ("Claude (claude-opus-5-5) text-to-SQL" if has_key else "built-in keyword mode (no Anthropic credentials found)"))
examples = ["Which 10 wards are hottest at night?", "Most vulnerable wards in the East corporation",
            "Wards with less than 10% canopy and more than 30,000 people", "Average night LST by corporation"]
q = st.text_input("Ask about heat, people or the cooling plan", examples[0])
if q:
    try:
        out = ask_claude(q) if has_key else keyword_fallback(q)
    except Exception as e:
        st.warning(f"Claude unavailable ({type(e).__name__}); using keyword mode.")
        out = keyword_fallback(q)
    st.write(out.get("explanation", ""))
    sql = out.get("sql", "").strip()
    if sql:
        if not re.match(r"(?is)^\s*(select|with)\b", sql) or re.search(r"(?i)\b(insert|update|delete|drop|create|alter|attach|copy|pragma|install|load)\b", sql):
            st.error("Refused: only read-only SELECT queries are executed.")
        else:
            st.code(sql, language="sql")
            st.dataframe(con.execute(sql).df(), hide_index=True)
