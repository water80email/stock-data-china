"""Resumable provider-available history; checkpoints are public coverage metadata."""
import csv
import json
import time
from datetime import datetime, timedelta
from pathlib import Path
from collect import FIELDS, normalize, retry, svg


def merge_history(old, new):
    return sorted({r['date']: r for r in old + new}.values(), key=lambda r: r['date'])


def historical_rows(records, symbol, name):
    result = []
    for row in records:
        date = str(row['日期'])[:10]
        datetime.strptime(date, '%Y-%m-%d')
        mapped = {'代码': symbol, '名称': name, '今开': row['开盘'], '最高': row['最高'],
                  '最低': row['最低'], '最新价': row['收盘'], '成交量': row['成交量'], '成交额': row['成交额']}
        if float(row['成交量']) == 0:
            continue
        bars, _ = normalize([mapped], date)
        result.extend(bars)
    if not result:
        raise ValueError('No valid historical bars returned')
    if len({r['date'] for r in result}) != len(result):
        raise ValueError('Duplicate historical dates')
    return result


def write_json(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')


def main():
    from zoneinfo import ZoneInfo
    import akshare as ak
    root = Path('data')
    for folder in ['stocks', 'charts']:
        (root / folder).mkdir(parents=True, exist_ok=True)
    state_path = root / 'history-status.json'
    state = json.loads(state_path.read_text(encoding='utf-8')) if state_path.exists() else {'symbols': {}}
    now = datetime.now(ZoneInfo('Asia/Shanghai'))
    # Never collect an unfinished session, including during manual daytime backfills.
    cutoff = now.date() if now.hour >= 18 else now.date() - timedelta(days=1)
    calendar = retry(ak.calendar_trade_date_hist_sina)
    dates = sorted(str(d)[:10] for d in calendar['trade_date'])
    if max(dates) < cutoff.isoformat():
        raise RuntimeError('Outdated trading calendar')
    target = max(d for d in dates if d <= cutoff.isoformat())
    universe_path = root / 'universe.json'
    if universe_path.exists() and time.time() - universe_path.stat().st_mtime < 86400:
        universe = json.loads(universe_path.read_text(encoding='utf-8'))
    else:
        quotes = retry(ak.stock_info_a_code_name).to_dict('records')
        universe = {str(r['code']).zfill(6): str(r['name']) for r in quotes}
        if len(universe) < 4000 or len(universe) != len(quotes):
            raise RuntimeError('Incomplete or duplicate stock universe')
        write_json(universe_path, universe)
    # Missing histories first, then least recently refreshed. Errors retry on the next run.
    symbols = sorted(universe, key=lambda s: (bool(state['symbols'].get(s, {}).get('first_date')), state['symbols'].get(s, {}).get('checked_through', ''), s))
    deadline = time.monotonic() + 1800
    attempted = 0
    batch_limit = 400 if state_path.exists() else 10
    for symbol in symbols:
        if attempted >= batch_limit or time.monotonic() > deadline:
            break
        status = state['symbols'].get(symbol, {})
        if status.get('checked_through') == target:
            continue
        attempted += 1
        try:
            path = root / 'stocks' / f'{symbol}.csv'
            old = list(csv.DictReader(path.open(encoding='utf-8'))) if path.exists() else []
            start = '19900101'
            if status.get('first_date') and old:
                start = (datetime.strptime(old[-1]['date'], '%Y-%m-%d') - timedelta(days=7)).strftime('%Y%m%d')
            frame = retry(lambda: ak.stock_zh_a_hist_em(symbol=symbol, period='daily', start_date=start, end_date=target.replace('-', ''), adjust=''))
            if frame.empty and status.get('first_date'):
                rows = old  # Suspended stocks can have no bars in the requested interval.
            else:
                new = historical_rows(frame.to_dict('records'), symbol, universe[symbol])
                if any(r['date'] > target for r in new):
                    raise ValueError('Provider returned a future bar')
                rows = merge_history(old, new)
            with path.open('w', newline='', encoding='utf-8') as f:
                writer = csv.DictWriter(f, FIELDS)
                writer.writeheader()
                writer.writerows(rows)
            (root / 'charts' / f'{symbol}.svg').write_text(svg(rows, symbol), encoding='utf-8')
            state['symbols'][symbol] = dict(first_date=rows[0]['date'], last_date=rows[-1]['date'], rows=len(rows), checked_through=target)
        except Exception as exc:
            state['symbols'][symbol] = dict(status, error=str(exc)[:300])
            print(f'{symbol}: {type(exc).__name__}', flush=True)
            if type(exc).__name__ == 'Push2RateLimitError':
                write_json(state_path, state)
                break
        state.update(target_date=target, updated_at=now.isoformat(), universe_count=len(universe), source='Eastmoney via AKShare', adjustment='none', requested_start='1990-01-01', coverage='Currently listed Shanghai/Shenzhen/Beijing A shares available from provider; delisted history not guaranteed')
        state['downloaded_symbols'] = sum(bool(state['symbols'].get(s, {}).get('first_date')) for s in universe)
        state['current_symbols'] = sum(state['symbols'].get(s, {}).get('checked_through') == target for s in universe)
        state['complete_for_target'] = state['current_symbols'] == len(universe)
        write_json(state_path, state)
        time.sleep(1)
    print(f'History progress: {state.get("downloaded_symbols", 0)}/{len(universe)} downloaded; {state.get("current_symbols", 0)} checked through {target}')


if __name__ == '__main__':
    main()
