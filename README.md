# Weekly Commercial Dashboard

An order export goes in, the one-page weekly commercial review comes out: revenue,
units and gross margin for the latest week, the change against last week and the
same week a year earlier, the SKUs that moved, the accounts that went quiet, and the
category mix.

Part of a small set of supply-chain and commercial operations tools. All data here is
synthetic: no company or customer names and no real figures.

## What it does

- **Latest week, measured three ways**: against last week, against the same ISO week a year earlier, and against the margin the business ran at a year ago.
- **Movers**: the SKUs whose revenue changed most in either direction, so the review starts from the exception rather than the whole catalogue.
- **Quiet accounts**: anything that ordered through the previous eight weeks and has not ordered in the last four, which is the list the account owners get.
- **Category mix** with the share change, because a revenue number that holds while the mix shifts is a different story.
- **Two outputs**: `dashboard.html` (self-contained, no external assets) and `summary.md` with the three or four actions the week needs.

## Run it

```bash
python3 build_dashboard.py
python3 build_dashboard.py --weeks 12
```

Python 3 standard library only. Open `dashboard.html` in a browser.

## Sample output

```
Week 48/2026: revenue 6,515 (+12.6% WoW, +37.1% YoY), margin 33.3%
Wrote dashboard.html and summary.md
```

## Files

| File | What it is |
| --- | --- |
| `build_dashboard.py` | builds both outputs |
| `orders.csv` | synthetic order lines, two years, eighteen accounts |
| `dashboard.html` | the dashboard itself (generated) |
| `summary.md` | the week's actions (generated) |

## Where it comes from

Built from the reporting I do for a weekly commercial meeting: turning an order
export into the few numbers that decide where the week's attention goes, and writing
the follow-up as an owner and a next step rather than a chart.
