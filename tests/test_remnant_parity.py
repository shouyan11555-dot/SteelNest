"""Synthetic MCP/Web comparisons. No live service or real inventory."""
import unittest
from test_plan import part, web, calculate_cut_plan, mcp
from server import Remnant


def rem(n, length, qty=1, mat='鋼', spec='角管'):
    return Remnant(id=n, length_mm=length, quantity=qty, material=mat, spec=spec)


class RemnantPlans(unittest.TestCase):
    def test_parity(self):
        rows = [rem('a', 2007.5, 2), rem('b', 1004.25), rem('c', 1500, mat='N'),
                rem('d', 1500, spec='L'), rem('e', 0.5)]
        original = [r.model_dump() for r in rows]
        inv = [dict(id=r.id, spec=r.spec, mat=r.material, len=r.length_mm, qty=r.quantity)
               for r in rows]
        for pieces in [[(1000.25, 6)], [(800, 3), (500, 4)], [(5996, 1)], [(2003.5, 2)]]:
            w = web(pieces, trim=1, inventory=inv)
            g = calculate_cut_plan([part(*p) for p in pieces], trim_mm=1, confirmed=True,
                                   remnants=rows)['groups'][0]
            self.assertEqual((g['stock_count'], g['yield'], g['cut_count'], g['new_stock_count']*6000),
                             (w['total'], w['yield'], w['ops'], w['newLen']))
            self.assertEqual(sorted((b.get('source_id',''),b['remaining_mm']) for b in g['bars']),
                             sorted((b.get('source',''),b['left']) for b in w['pats']))
            for b in g['bars']:
                self.assertEqual(sum(b['cuts_mm'])+3*len(b['cuts_mm'])+1+b['remaining_mm'],
                                 b.get('stock_mm',6000))
        self.assertEqual(original, [r.model_dump() for r in rows])

    def test_boundary(self):
        for rows in [[rem('a', 7000),rem('a',7000)], [rem('a',6004.0001)], [rem('a',6003.999)]]:
            with self.assertRaises(ValueError):
                calculate_cut_plan([part(6001,1)],confirmed=True,remnants=rows)
        g = calculate_cut_plan([part(6001,1)],confirmed=True,remnants=[rem('a',6004)])['groups'][0]
        self.assertEqual((g['new_stock_count'],g['remnant_count'],g['bars'][0]['remaining_mm']),(0,1,0))

    def test_legacy(self):
        args = [part(1100, 2)]
        old = calculate_cut_plan(args, confirmed=True)
        self.assertEqual(old, calculate_cut_plan(args, confirmed=True, remnants=[]))
        self.assertNotIn('remnant_count',old['groups'][0])
        self.assertEqual(calculate_cut_plan(args, remnants=[rem('a',1500)])['status'],'review_required')


if __name__ == '__main__':
    unittest.main()
