import sys
import unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from collect import normalize, svg
from backfill import merge_history, historical_rows

class ValidationTests(unittest.TestCase):
    def test_history_merge_replaces_overlap_and_fills_gap(self):
        rows = merge_history([{'date': '2020-01-01', 'close': 1}, {'date': '2020-01-03', 'close': 3}],
                             [{'date': '2020-01-02', 'close': 2}, {'date': '2020-01-03', 'close': 4}])
        self.assertEqual([r['close'] for r in rows], [1, 2, 4])

    def test_empty_history_is_not_marked_complete(self):
        with self.assertRaises(ValueError):
            historical_rows([], '000001', 'Test')

    def row(self, **changes):
        return dict({'代码': '000001', '名称': 'Test', '今开': 10, '最高': 12, '最低': 9, '最新价': 11, '成交量': 100, '成交额': 110000}, **changes)

    def test_reject_bad_high(self):
        with self.assertRaises(ValueError):
            normalize([self.row(最高=8)], '2026-12-11')

    def test_reject_duplicates(self):
        with self.assertRaises(ValueError):
            normalize([self.row(), self.row()], '2026-12-11')

    def test_suspension_and_chart(self):
        rows, skipped = normalize([self.row(), self.row(代码='000002', 成交量=0)], '2026-12-11')
        self.assertEqual(skipped, ['000002'])
        self.assertIn('<svg', svg(rows, '000001'))

    def test_nan_fails(self):
        with self.assertRaises(ValueError):
            normalize([self.row(最新价=float('nan'))], '2026-12-11')
