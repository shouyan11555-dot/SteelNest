"""Synthetic single-stock parity, no network or real inventory."""
import asyncio
import json
import unittest
from test_plan import calculate_cut_plan, web, part, mcp
from server import Bundle, Remnant


class BundlePlans(unittest.TestCase):
    def test_web(self):
        pieces = [(1200.25, 7), (850, 4), (450, 3), (450, 2)]
        rows = [Remnant(spec='角管', material=m, length_mm=2100, quantity=1, id=m)
                for m in ('鋼', 'other')]
        for mode in ('mix', 'ceil'):
            for size in (1, 2, 3, 6, 100):
                with self.subTest(mode=mode, size=size):
                    inv = [dict(spec=r.spec, mat=r.material, id=r.id, len=2100, qty=1) for r in rows]
                    w = web(pieces, inventory=inv, trim=1.5, specs={'角管': dict(
                        mat='鋼', stock=6000, b=size, max=100, mode=mode)})
                    g = calculate_cut_plan([part(*p) for p in pieces], confirmed=True,
                        trim_mm=1.5, remnants=rows,
                        bundle=Bundle(size=size, equipment_limit=100, mode=mode))['groups'][0]
                    self.assertEqual((g['stock_count'],g['cut_count'],g['yield'],g['surplus']),
                                     (w['total'],w['ops'],w['yield'],w['surplus']))
                    self.assertEqual(g['remnant_count'],1)
                    self.assertEqual(g['made'],16+g['surplus'])
                    self.assertEqual([(b['bar_count'], b['cuts_mm'], b['remaining_mm']) for b in g['bars']],
                                     [(p['m'], [c['len'] for c in p['cuts']], p['left']) for p in w['pats']])
                    for b in g['bars']:
                        self.assertEqual(sum(b['cuts_mm'])+3*len(b['cuts_mm'])+1.5+b['remaining_mm'],
                                         b.get('stock_mm',6000))
                        self.assertNotEqual(b.get('source_id'),'other')

    def test_limit(self):
        for size in (0, 101, True, 1.5):
            with self.assertRaises(ValueError):
                Bundle(size=size, equipment_limit=100)
        with self.assertRaises(ValueError):
            calculate_cut_plan([part(30,6)], confirmed=True, bundle=Bundle(size=6,equipment_limit=2))

    def test_tool(self):
        args = dict(parts=[part(1000,5).model_dump()],bundle=dict(size=3,equipment_limit=3))
        def call():
            return json.loads(asyncio.run(mcp.call_tool('calculate_cut_plan', args))[0].text)
        self.assertEqual(call()['status'],'review_required')
        args['confirmed'] = True
        g = call()['groups'][0]
        self.assertEqual((g['made'],g['surplus'],g['stock_count'],g['cut_count']),(5,0,4,3))


if __name__ == '__main__':
    unittest.main()
