# China A-share daily data

Daily unadjusted OHLCV and SVG candlestick charts for Shanghai, Shenzhen and Beijing A shares, collected through AKShare's Eastmoney interfaces. No provider token is required. The resumable historical collector requests daily data from 1990-01-01 through the latest closed trading session. Actual start dates depend on listing date and provider coverage. This is not an intraday feed or a guaranteed archive of delisted securities.

## Historical backfill

The workflow also runs at 10:37, 14:37, 22:37 and 02:37 China time, including weekends, to download history in batches of up to 400 stocks or 30 minutes. Progress is saved on the `data` branch and resumes automatically. Missing histories are downloaded first. Once downloaded, histories are refreshed incrementally with a seven-calendar-day overlap to repair gaps and recent corrections. Old files are preserved when a provider request fails. Empty initial responses are errors and never count as completed history.

`history-status.json` reports each stock's first/last available dates, row count, last checked session and errors. `downloaded_symbols` counts successful initial downloads; `complete_for_target` indicates whether every currently listed stock has been checked through the target session. A checked suspended stock can have an older last bar. `universe.json` lists the current provider universe. Do not interpret partial progress as complete market history. History backfill does not reconstruct old whole-market `daily/` snapshots; read `stocks/` for historical bars. Retired stock files are retained, but discovery of already delisted companies is outside this provider universe.

The initial full-market backfill takes multiple runs and can take several days, depending on upstream availability. Daily closing snapshots update the current bars for all stocks independently of backfill progress; periodic historical refreshes also repair missed sessions. There is no guaranteed completion time. To start immediately, manually run the workflow with `mode: history`. Use `mode: daily` for a same-day snapshot after 18:00 China time.

## Schedule

GitHub Actions runs weekdays at **18:17 Asia/Shanghai** (10:17 UTC), with a **21:47** fallback (13:47 UTC). One successful publication per trading day; the fallback skips an already published date. The primary time leaves over three hours after the regular 15:00 close for vendor processing. These are conservative starting times, not a measured provider delivery guarantee. Review Actions logs after several weeks before moving earlier. No intraday polling is needed for daily bars.

The provider trading calendar skips holidays and fails if outdated. A dated 000001 history response must match today's snapshot close. This detects common stale responses, but cannot prove the timestamp of every individual quote. Invalid prices, duplicate codes, an unexpectedly small universe or provider errors stop publication. Zero-volume securities are listed separately rather than given fabricated candles. Suspensions, delistings and corporate actions need care when interpreting accumulated history.

Scheduled Actions can be delayed or dropped and public-repository schedules can be disabled after 60 days without repository activity. There is no uptime SLA. Check `manifest.json` before consuming data, and enable GitHub Actions failure notifications.

## Activate

1. Put these files on the repository's default `main` branch.
2. Enable Actions and allow the workflow's `contents: write` permission. No personal access token secret is needed.
3. Run **Collect A-share daily data** manually with `mode: history` to begin downloading historical data immediately. The first successful batch creates the public `data` branch.
4. Confirm its manifest trade date and inspect the first workflow logs. Scheduled runs then maintain it.

## Public consumption

Files on the `data` branch:

| Path | Contents |
| --- | --- |
| `manifest.json` | Schema, trade date, collection time, source, counts, skipped zero-volume codes, snapshot SHA-256 |
| `history-status.json` | Historical coverage, per-stock progress and provider errors |
| `universe.json` | Currently listed stock codes and names |
| `daily/YYYY-MM-DD.csv` | Whole-market daily snapshot |
| `stocks/000001.csv` | Accumulated daily bars for a six-character stock code |
| `charts/000001.svg` | Latest 120 available daily candles; red up, green down |

CSV columns: `date,symbol,name,open,high,low,close,volume,amount`. UTF-8; symbols must be read as strings. Prices and amounts are CNY; volume is lots of 100 shares. Bars are unadjusted: do not calculate total returns across corporate actions without adjustment data. Charts contain daily candles only, not week/month or minute bars.

Example from any other repository (no GitHub authentication required):

```python
import requests
import pandas as pd

base = 'https://raw.githubusercontent.com/water80email/stock-data-china/data'
manifest = requests.get(f'{base}/manifest.json', timeout=30)
manifest.raise_for_status()
print(manifest.json()['trade_date'])
bars = pd.read_csv(f'{base}/stocks/000001.csv', dtype={'symbol': str})
```

For a consistent multi-file snapshot, resolve the `data` branch commit SHA through GitHub's API and use that SHA instead of `data` in all raw URLs. GitHub raw delivery has caching and rate limits. Archive the manifest and verify its snapshot hash for reproducibility.

## Local development

Python 3.12 recommended:

```sh
pip install -r requirements.txt
python -m unittest discover -s tests
python scripts/collect.py
```

AKShare APIs change; dependency upgrades should be validated against live responses. Tests check duplicate codes, invalid prices, NaN handling, zero-volume exclusion and SVG generation. They do not establish live provider availability or complete market coverage.

## Data usage and sources

Publicly downloadable does not mean unrestricted reuse. No independent license to Eastmoney/exchange market data is granted here. Confirm the provider and exchange terms for redistribution and your downstream use, especially commercial use. AKShare's software license is separate from underlying data rights. This repository does not promise unrestricted commercial redistribution.

- Trading sessions/calendar: https://english.sse.com.cn/start/trading/schedule/
- AKShare: https://github.com/akfamily/akshare
- Workflow scheduling limitations: https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows#schedule
