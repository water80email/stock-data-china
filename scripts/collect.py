"""Collect unadjusted daily bars. Publication happens only after full validation."""
import csv
import hashlib
import json
import math
import os
import time
from datetime import datetime, timedelta
from pathlib import Path

FIELDS = ['date', 'symbol', 'name', 'open', 'high', 'low', 'close', 'volume', 'amount']


def retry(fn):
    for attempt in range(3):
        try:
            return fn()
        except Exception as exc:
            if type(exc).__name__ == 'Push2RateLimitError':
                raise
            if attempt == 2:
                raise
            time.sleep(5 * (attempt + 1))


def normalize(records, date):
    bars, suspended, seen = [], [], set()
    for r in records:
        symbol = str(r['代码']).zfill(6)
        if len(symbol) != 6 or not symbol.isdigit() or symbol in seen:
            raise ValueError('Invalid or duplicate stock code')
        seen.add(symbol)
        volume = float(r['成交量'])
        if math.isfinite(volume) and volume == 0:
            suspended.append(symbol)
            continue
        values = [float(r[k]) for k in ['今开', '最高', '最低', '最新价', '成交量', '成交额']]
        o, h, l, c, v, a = values
        if not all(math.isfinite(x) for x in values) or not (0 < l <= min(o, c) <= max(o, c) <= h) or v < 0 or a < 0:
            raise ValueError(f'Invalid OHLCV: {symbol}')
        bars.append(dict(zip(FIELDS, [date, symbol, r['名称'], *values])))
    if not bars:
        raise ValueError('Empty market response')
    return sorted(bars, key=lambda r: r['symbol']), sorted(suspended)


def svg(bars, symbol):
    bars = bars[-120:]
    lo, hi = min(float(b['low']) for b in bars), max(float(b['high']) for b in bars)
    scale = lambda p: 270 - (float(p) - lo) / (hi - lo or 1) * 230
    parts = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 960 320"><rect width="960" height="320" fill="white"/><text x="20" y="22">{symbol} | unadjusted daily OHLC | {bars[-1]["date"]}</text>']
    for i, b in enumerate(bars):
        x = 25 + i * 7.5
        color = '#d32f2f' if float(b['close']) >= float(b['open']) else '#00804a'
        y = min(scale(b['open']), scale(b['close']))
        parts.append(f'<path d="M{x} {scale(b["high"])}V{scale(b["low"])}" stroke="{color}"/><rect x="{x-2.5}" y="{y}" width="5" height="{max(1, abs(scale(b["open"])-scale(b["close"])))}" fill="{color}"/>')
    return ''.join(parts) + '</svg>'


def main():
    from zoneinfo import ZoneInfo
    import akshare as ak
    now = datetime.now(ZoneInfo('Asia/Shanghai'))
    if now.hour < 18:
        raise RuntimeError('Run after 18:00 Asia/Shanghai')
    today = now.date().isoformat()
    calendar = retry(ak.calendar_trade_date_hist_sina)
    dates = {str(x)[:10] for x in calendar['trade_date']}
    if today not in dates:
        if max(dates) < today:
            raise RuntimeError('Trading calendar is outdated')
        print('Non-trading day; no publication')
        return
    root = Path('data')
    manifest_path = root / 'manifest.json'
    previous = json.loads(manifest_path.read_text()) if manifest_path.exists() else {}
    if previous.get('trade_date') == today:
        print('Already published today')
        return
    # Explicit history API verifies the snapshot date before and after collection.
    def check_date():
        frame = retry(lambda: ak.stock_zh_a_hist_em(symbol='000001', period='daily', start_date=today.replace('-', ''), end_date=today.replace('-', ''), adjust=''))
        if frame.empty or str(frame.iloc[-1]['日期'])[:10] != today:
            raise RuntimeError('Provider has not published today yet')
        return frame.iloc[-1]
    check_date()
    records = retry(ak.stock_zh_a_spot_em).to_dict('records')
    bars, suspended = normalize(records, today)
    reference = check_date()
    benchmark = next(b for b in bars if b['symbol'] == '000001')
    if abs(benchmark['close'] - float(reference['收盘'])) > 0.001:
        raise RuntimeError('Snapshot and dated history disagree')
    count = len(records)
    if count < 4000 or (previous and count < previous['universe_count'] * 0.98):
        raise RuntimeError('Potentially incomplete stock universe')
    for folder in ['daily', 'stocks', 'charts']:
        (root / folder).mkdir(parents=True, exist_ok=True)
    snapshot = root / 'daily' / f'{today}.csv'
    with snapshot.open('w', newline='', encoding='utf-8') as f:
        writer = csv.DictWriter(f, FIELDS)
        writer.writeheader()
        writer.writerows(bars)
    for bar in bars:
        path = root / 'stocks' / f'{bar["symbol"]}.csv'
        history = list(csv.DictReader(path.open(encoding='utf-8'))) if path.exists() else []
        history = [b for b in history if b['date'] != today] + [bar]
        history.sort(key=lambda b: b['date'])
        with path.open('w', newline='', encoding='utf-8') as f:
            writer = csv.DictWriter(f, FIELDS)
            writer.writeheader()
            writer.writerows(history)
        (root / 'charts' / f'{bar["symbol"]}.svg').write_text(svg(history, bar['symbol']), encoding='utf-8')
    manifest = dict(schema_version=1, trade_date=today, collected_at=now.isoformat(), source='Eastmoney via AKShare', adjustment='none', volume_unit='100 shares (lots)', amount_unit='CNY', universe_count=count, bar_count=len(bars), zero_volume_symbols=suspended, snapshot=f'daily/{today}.csv', sha256=hashlib.sha256(snapshot.read_bytes()).hexdigest(), history_status='history-status.json (backfill coverage tracked independently)')
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(f'Validated {len(bars)} bars for {today}')


if __name__ == '__main__':
    main()
