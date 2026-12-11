import sys
import unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from collect import normalize, svg

class ValidationTests(unittest.TestCase):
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
