#!/usr/bin/env python3
"""Weekly commercial dashboard.

Turns an order export into the one-page review a commercial team actually looks
at: revenue, units and gross margin for the latest week, the change against last
week and the same week a year earlier, the SKUs that moved, the accounts that
went quiet, and the category mix.

Writes a self-contained dashboard.html plus a short summary.md.

Usage:
    python3 build_dashboard.py
    python3 build_dashboard.py --orders orders.csv --weeks 12
"""
from __future__ import annotations

import argparse
import csv
from collections import defaultdict
from datetime import date
from html import escape


def parse_date(value):
    year, month, day = (int(part) for part in value.split("-"))
    return date(year, month, day)


def load_orders(path):
    with open(path, newline="", encoding="utf-8") as fh:
        return [
            {
                "order_id": row["order_id"],
                "date": parse_date(row["order_date"]),
                "account": row["account_id"],
                "channel": row["channel"],
                "sku": row["sku"],
                "category": row["category"],
                "units": float(row["units"]),
                "revenue": float(row["units"]) * float(row["unit_price"]),
                "cost": float(row["units"]) * float(row["unit_cost"]),
            }
            for row in csv.DictReader(fh)
        ]


def week_key(day):
    iso = day.isocalendar()
    return iso[0], iso[1]


def totals(orders):
    revenue = sum(o["revenue"] for o in orders)
    cost = sum(o["cost"] for o in orders)
    units = sum(o["units"] for o in orders)
    margin = (revenue - cost) / revenue if revenue else 0.0
    return {"revenue": revenue, "cost": cost, "units": units, "margin": margin}


def change(current, previous):
    if not previous:
        return None
    return (current - previous) / previous


def by_key(orders, key):
    grouped = defaultdict(list)
    for order in orders:
        grouped[key(order)].append(order)
    return grouped


def top_movers(this_week, last_week, count=3):
    current = {k: sum(o["revenue"] for o in rows) for k, rows in by_key(this_week, lambda o: o["sku"]).items()}
    previous = {k: sum(o["revenue"] for o in rows) for k, rows in by_key(last_week, lambda o: o["sku"]).items()}
    moves = []
    for sku in set(current) | set(previous):
        now, before = current.get(sku, 0.0), previous.get(sku, 0.0)
        moves.append({"sku": sku, "now": now, "before": before, "delta": now - before})
    moves.sort(key=lambda m: m["delta"], reverse=True)
    return moves[:count], moves[-count:][::-1]


def dormant_accounts(orders, weeks_recent=4, weeks_before=8):
    weeks = sorted({week_key(o["date"]) for o in orders})
    if len(weeks) < weeks_recent + weeks_before:
        return []
    recent = set(weeks[-weeks_recent:])
    earlier = set(weeks[-(weeks_recent + weeks_before):-weeks_recent])
    recent_accounts = {o["account"] for o in orders if week_key(o["date"]) in recent}
    earlier_revenue = defaultdict(float)
    for order in orders:
        if week_key(order["date"]) in earlier:
            earlier_revenue[order["account"]] += order["revenue"]
    gone = [(acct, rev) for acct, rev in earlier_revenue.items() if acct not in recent_accounts]
    gone.sort(key=lambda item: item[1], reverse=True)
    return gone


def category_mix(this_week, last_week):
    now = {k: sum(o["revenue"] for o in rows) for k, rows in by_key(this_week, lambda o: o["category"]).items()}
    before = {k: sum(o["revenue"] for o in rows) for k, rows in by_key(last_week, lambda o: o["category"]).items()}
    total_now = sum(now.values()) or 1
    total_before = sum(before.values()) or 1
    rows = []
    for category in sorted(set(now) | set(before)):
        share_now = now.get(category, 0.0) / total_now
        share_before = before.get(category, 0.0) / total_before
        rows.append({"category": category, "revenue": now.get(category, 0.0),
                     "share": share_now, "share_change": share_now - share_before})
    rows.sort(key=lambda r: r["revenue"], reverse=True)
    return rows


def pct(value, signed=False):
    if value is None:
        return "n/a"
    return f"{value:+.1%}" if signed else f"{value:.1%}"


def money(value):
    return f"{value:,.0f}"


def render_html(context, path):
    weeks = context["week_series"]
    peak = max(w["revenue"] for w in weeks) or 1
    bars = "\n".join(
        f'      <div class="bar-row"><span class="bar-label">{w["label"]}</span>'
        f'<span class="bar" style="width:{max(2, w["revenue"] / peak * 100):.1f}%"></span>'
        f'<span class="bar-value">{money(w["revenue"])}</span></div>'
        for w in weeks
    )
    movers_up = "\n".join(
        f"<tr><td>{escape(m['sku'])}</td><td>{money(m['before'])}</td><td>{money(m['now'])}</td>"
        f"<td class='pos'>{money(m['delta'])}</td></tr>" for m in context["movers_up"]
    )
    movers_down = "\n".join(
        f"<tr><td>{escape(m['sku'])}</td><td>{money(m['before'])}</td><td>{money(m['now'])}</td>"
        f"<td class='neg'>{money(m['delta'])}</td></tr>" for m in context["movers_down"]
    )
    dormant = "\n".join(
        f"<li>{escape(acct)} &middot; last 8 weeks {money(rev)}</li>" for acct, rev in context["dormant"]
    ) or "<li>None</li>"
    mix = "\n".join(
        f"<tr><td>{escape(c['category'])}</td><td>{money(c['revenue'])}</td>"
        f"<td>{c['share']:.0%}</td><td class='{'pos' if c['share_change'] >= 0 else 'neg'}'>"
        f"{c['share_change']:+.1%}</td></tr>" for c in context["mix"]
    )
    html = f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>Weekly commercial dashboard &middot; week {context['week_label']}</title>
<style>
  :root {{ --ink:#1c2430; --muted:#6b7787; --line:#e3e8ef; --accent:#2f6f6b; --pos:#1f7a4d; --neg:#b3402f; }}
  * {{ box-sizing:border-box; }}
  body {{ margin:0; padding:32px 40px; font:15px/1.5 -apple-system,Segoe UI,Roboto,Helvetica,Arial,sans-serif;
         color:var(--ink); background:#f7f9fb; }}
  h1 {{ font-size:22px; margin:0 0 4px; }}
  .sub {{ color:var(--muted); margin-bottom:24px; }}
  .cards {{ display:flex; gap:16px; flex-wrap:wrap; margin-bottom:28px; }}
  .card {{ background:#fff; border:1px solid var(--line); border-radius:8px; padding:14px 18px; min-width:170px; }}
  .card .k {{ color:var(--muted); font-size:12px; text-transform:uppercase; letter-spacing:.04em; }}
  .card .v {{ font-size:24px; font-weight:600; margin-top:4px; }}
  .card .d {{ font-size:13px; margin-top:2px; }}
  .pos {{ color:var(--pos); }} .neg {{ color:var(--neg); }}
  section {{ background:#fff; border:1px solid var(--line); border-radius:8px; padding:18px 20px; margin-bottom:20px; }}
  section h2 {{ font-size:14px; text-transform:uppercase; letter-spacing:.05em; color:var(--muted); margin:0 0 14px; }}
  .bar-row {{ display:flex; align-items:center; gap:10px; margin-bottom:6px; }}
  .bar-label {{ width:96px; color:var(--muted); font-size:13px; }}
  .bar {{ height:14px; background:var(--accent); border-radius:3px; }}
  .bar-value {{ font-size:13px; color:var(--muted); }}
  table {{ width:100%; border-collapse:collapse; font-size:14px; }}
  th, td {{ text-align:left; padding:6px 8px; border-bottom:1px solid var(--line); }}
  th {{ color:var(--muted); font-weight:500; font-size:12px; text-transform:uppercase; letter-spacing:.04em; }}
  td:last-child, th:last-child {{ text-align:right; }}
  .cols {{ display:flex; gap:20px; }}
  .cols section {{ flex:1; }}
  ul {{ margin:0; padding-left:18px; }}
  footer {{ color:var(--muted); font-size:12px; margin-top:8px; }}
</style>
</head>
<body>
  <h1>Weekly commercial dashboard</h1>
  <div class="sub">Week {context['week_label']} &middot; all figures synthetic sample data</div>

  <div class="cards">
    <div class="card"><div class="k">Revenue</div><div class="v">{money(context['now']['revenue'])}</div>
      <div class="d">week on week <span class="{'pos' if (context['wow'] or 0) >= 0 else 'neg'}">{pct(context['wow'], True)}</span></div></div>
    <div class="card"><div class="k">Units</div><div class="v">{money(context['now']['units'])}</div>
      <div class="d">week on week <span class="{'pos' if (context['units_wow'] or 0) >= 0 else 'neg'}">{pct(context['units_wow'], True)}</span></div></div>
    <div class="card"><div class="k">Gross margin</div><div class="v">{pct(context['now']['margin'])}</div>
      <div class="d">last year {pct(context['last_year']['margin'])}</div></div>
    <div class="card"><div class="k">Year on year</div><div class="v">{pct(context['yoy'], True)}</div>
      <div class="d">same week {context['last_year_week']}</div></div>
  </div>

  <section>
    <h2>Revenue by week</h2>
{bars}
  </section>

  <div class="cols">
    <section>
      <h2>Moved up</h2>
      <table><tr><th>SKU</th><th>Last week</th><th>This week</th><th>Change</th></tr>
{movers_up}
      </table>
    </section>
    <section>
      <h2>Moved down</h2>
      <table><tr><th>SKU</th><th>Last week</th><th>This week</th><th>Change</th></tr>
{movers_down}
      </table>
    </section>
  </div>

  <section>
    <h2>Category mix</h2>
    <table><tr><th>Category</th><th>Revenue</th><th>Share</th><th>Share change</th></tr>
{mix}
    </table>
  </section>

  <section>
    <h2>Accounts that went quiet</h2>
    <ul>
{dormant}
    </ul>
  </section>

  <footer>Generated by build_dashboard.py from orders.csv. Synthetic sample data.</footer>
</body>
</html>
"""
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(html)


def render_summary(context, path):
    lines = [
        f"# Week {context['week_label']} commercial summary",
        "",
        f"- Revenue {money(context['now']['revenue'])}, {pct(context['wow'], True)} week on week, "
        f"{pct(context['yoy'], True)} year on year",
        f"- Units {money(context['now']['units'])}, gross margin {pct(context['now']['margin'])} "
        f"(last year {pct(context['last_year']['margin'])})",
        "",
        "## Actions",
    ]
    for mover in context["movers_down"]:
        lines.append(f"- Check {mover['sku']}: down {money(abs(mover['delta']))} on last week.")
    for account, revenue in context["dormant"]:
        lines.append(f"- Call {account}: no order in four weeks, was {money(revenue)} over the previous eight.")
    if len(lines) == 6:
        lines.append("- Nothing needs a decision this week.")
    with open(path, "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines) + "\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--orders", default="orders.csv")
    parser.add_argument("--weeks", type=int, default=10, help="weeks of history to chart")
    parser.add_argument("--html", default="dashboard.html")
    parser.add_argument("--summary", default="summary.md")
    args = parser.parse_args()

    orders = load_orders(args.orders)
    # Drop a partial week at the end of the export: a week with fewer than four
    # trading days would read as a collapse in every comparison on the page.
    trading_days = defaultdict(set)
    for order in orders:
        trading_days[week_key(order["date"])].add(order["date"])
    weeks = sorted(week for week, days in trading_days.items() if len(days) >= 4)
    this_week, last_week = weeks[-1], weeks[-2]
    year_before = (this_week[0] - 1, this_week[1])

    this_rows = [o for o in orders if week_key(o["date"]) == this_week]
    last_rows = [o for o in orders if week_key(o["date"]) == last_week]
    last_year_rows = [o for o in orders if week_key(o["date"]) == year_before]

    now, before, last_year = totals(this_rows), totals(last_rows), totals(last_year_rows)
    series = []
    for week in weeks[-args.weeks:]:
        rows = [o for o in orders if week_key(o["date"]) == week]
        series.append({"label": f"{week[1]:02d}/{str(week[0])[2:]}", "revenue": totals(rows)["revenue"]})

    up, down = top_movers(this_rows, last_rows)
    context = {
        "week_label": f"{this_week[1]:02d}/{this_week[0]}",
        "last_year_week": f"{year_before[1]:02d}/{year_before[0]}",
        "now": now,
        "last_year": last_year,
        "wow": change(now["revenue"], before["revenue"]),
        "units_wow": change(now["units"], before["units"]),
        "yoy": change(now["revenue"], last_year["revenue"]),
        "week_series": series,
        "movers_up": up,
        "movers_down": down,
        "dormant": dormant_accounts(orders),
        "mix": category_mix(this_rows, last_rows),
    }

    render_html(context, args.html)
    render_summary(context, args.summary)
    print(f"Week {context['week_label']}: revenue {money(now['revenue'])} "
          f"({pct(context['wow'], True)} WoW, {pct(context['yoy'], True)} YoY), "
          f"margin {pct(now['margin'])}")
    print(f"Wrote {args.html} and {args.summary}")


if __name__ == "__main__":
    main()
