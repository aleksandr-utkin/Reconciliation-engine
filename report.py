import html
import pandas as pd
from recon import KEY


def money(x):
    return "-" if pd.isna(x) else f"{x:,.2f}"


def rows_for(df, brk):
    """Rows of df that belong to one break (same key values)."""
    mask = pd.Series(True, index=df.index)
    for col in KEY:
        mask &= df[col] == brk[col]
    return df[mask]


def build_report(all_breaks, lines_result, trades, lines,scope_info, path="report.html"):
    n_already = int((lines_result["outcome"] == "ALREADY_AFFIRMED").sum())
    affirm = lines_result[lines_result["outcome"] == "AFFIRM"]
    n_breaks = len(all_breaks)

    trade_cols = ["trade_id", "account", "volume", "fee_rate_per_lot", "revenue_gross"]
    line_cols = ["reference_id", "participant_id", "volume", "give_up_rate",
                 "give_up_amount", "payer_state", "receiver_state"]

    cards = []
    for _, b in all_breaks.iterrows():
        t = rows_for(trades, b)[trade_cols]
        l = rows_for(lines, b)[line_cols]
        t_html = t.to_html(index=False, border=0) if len(t) else "<p>No trades on our side.</p>"
        l_html = l.to_html(index=False, border=0) if len(l) else "<p>No line on the platform.</p>"
        cards.append(f"""
<details class="brk">
  <summary>
    <b>{html.escape(b['break_type'])}</b>
    <span>{b['client_group_code']} · {b['contract_code']} {b['contract_month']} {b['contract_year']} · {b['trade_date']:%Y-%m-%d}</span>
    <span class="amt">{money(b['amount_at_risk'])}</span>
    <span>{b['age_days']} d</span>
  </summary>
  <div class="body">
    <p><b>Why:</b> {html.escape(b['reason'])}</p>
    <p><b>Next step:</b> {html.escape(b['next_step'])}</p>
    <p>Our side: volume {b['trade_volume']}, amount {money(b['trade_revenue'])}.
       Platform: volume {b['line_volume']}, amount {money(b['line_amount'])}.</p>
    <h4>Our trades</h4>{t_html}
    <h4>Platform lines</h4>{l_html}
  </div>
</details>""")

    affirm_html = affirm[["reference_id", "trade_date", "client_group_code",
                          "volume", "give_up_rate", "give_up_amount"]].to_html(index=False, border=0)

    page = f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Reconciliation report</title>
<style>
  :root {{ --bg:#fff; --fg:#1d1d1f; --line:#d9d9de; --card:#f6f6f8; --accent:#b3261e; }}
  @media (prefers-color-scheme: dark) {{
    :root {{ --bg:#16161a; --fg:#ececf1; --line:#34343c; --card:#212127; --accent:#ff8a80; }} }}
  body {{ background:var(--bg); color:var(--fg); font:15px/1.5 system-ui,sans-serif; margin:0 auto; max-width:1000px; padding:16px; }}
  .sum {{ display:flex; gap:12px; flex-wrap:wrap; margin-bottom:24px; }}
  .sum div {{ background:var(--card); border:1px solid var(--line); border-radius:8px; padding:12px 16px; flex:1; min-width:180px; }}
  .sum b {{ display:block; font-size:28px; }}
  details.brk {{ border:1px solid var(--line); border-radius:8px; margin-bottom:8px; background:var(--card); }}
  summary {{ cursor:pointer; padding:10px 14px; display:flex; gap:16px; flex-wrap:wrap; align-items:baseline; }}
  summary .amt {{ margin-left:auto; color:var(--accent); font-weight:600; }}
  .body {{ padding:0 14px 12px; overflow-x:auto; }}
  table {{ border-collapse:collapse; font-size:13px; }}
  th, td {{ border-bottom:1px solid var(--line); padding:4px 10px; text-align:left; }}
</style></head><body>
<h1>Reconciliation report</h1>
<div class="sum">
  <div><b>{n_already}</b>already affirmed before</div>
  <div><b>{len(affirm)}</b>affirmed by the engine</div>
  <div><b>{n_breaks}</b>breaks left for the analyst</div>
  <div><b>{scope_info['ignored_lines'] + scope_info['manual_trades']}</b>out of scope: {scope_info['ignored_lines']} lines flagged ignore,
    {scope_info['manual_trades']} trades with manual invoicing</div>
</div>
<h2>Breaks, most urgent first</h2>
{''.join(cards)}
<h2>Lines the engine would affirm</h2>
<details><summary>Show {len(affirm)} lines</summary><div class="body">{affirm_html}</div></details>
</body></html>"""

    with open(path, "w", encoding="utf-8") as f:
        f.write(page)