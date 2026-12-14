"""Run from repository root with the MCP environment and Node on PATH."""
import asyncio
import json
from pathlib import Path
import subprocess
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "chatgpt-edition"))
from server import Part, calculate_cut_plan, mcp

JS = """
const html=require('fs').readFileSync('index.html','utf8');
const script=html.split('<script>')[1].split('</script>')[0];
new Function(script);
const st=JSON.parse(process.argv[1]);
const code=script.slice(script.indexOf('function ticks('),script.indexOf('function barSVG('));
const run=new Function('st',code+';return {plan,checkCounts,nestTable}');
const {plan,checkCounts,nestTable}=run(st);
"""


def web(parts, stock=6000, kerf=3, trim=0, **options):
    state = dict(parts=[dict(n=str(i), s='角管', l=l, q=q) for i, (l, q) in enumerate(parts)],
                 specs={'角管': dict(stock=stock, mat='鋼', b=1, mode='mix', max=4)},
                 units=1, inventory=[], reuse=True, kerf=kerf, trim=trim)
    expr = options.pop('expr', "plan('角管')")
    state.update(options)
    return json.loads(subprocess.check_output(
        ['node', '-e', JS + 'console.log(JSON.stringify(' + expr + '))', json.dumps(state)],
        cwd=ROOT))


def part(l, q):
    return Part(spec='角管', material='鋼', length_mm=l, quantity=q)


class Plans(unittest.TestCase):
    def test_parity(self):
        for parts, stock, kerf, trim in [
            ([(2000.5, 2)], 6000, 3, 0),
            ([(0.1, 10)], 3, 0.2, 0),
            ([(5996.999, 1)], 6000, 3, 0.001),
            ([(6000, 1)], 6000, 0, 0),
            ([(3210.23, 2), (1100.001, 5), (777, 3)], 6000.25, 2.7, 1.01),
        ]:
            with self.subTest(parts=parts):
                w = web(parts, stock, kerf, trim)
                g = calculate_cut_plan([part(*p) for p in parts], stock, kerf, trim, True)['groups'][0]
                self.assertEqual(w['total'], g['stock_count'])
                self.assertEqual(w['yield'], g['yield'])
                self.assertEqual(w['ops'], g['cut_count'])
                self.assertEqual(g['quantity'], sum(q for _, q in parts))
                self.assertEqual([dict(cuts_mm=[c['len'] for c in b['cuts']],
                                       remaining_mm=b['left']) for b in w['pats']], g['bars'])
                for b in g['bars']:
                    self.assertAlmostEqual(trim + sum(b['cuts_mm']) + kerf * len(b['cuts_mm'])
                                           + b['remaining_mm'], stock)
        self.assertEqual(web([(0.1, 10)], 3, 0.2)['yield'], 1/3)
        self.assertEqual(web([(2000.5, 2)])['pats'][0]['left'], 1993)

    def test_reject(self):
        for l, q in [(5999, 1), (6001, 1), (1.0001, 1), (2, 0), (2, .5), (1, -1)]:
            with self.subTest(l=l, q=q):
                self.assertIn('err', web([(l, q)], units=2))
                with self.assertRaises(ValueError):
                    calculate_cut_plan([part(l, q)], confirmed=True)

    def test_shortage(self):
        self.assertIn('数量不足', web([], expr="""(()=>{
          try{checkCounts({A:{need:2,made:0}},[{cuts:[{n:'A'}],k:1,m:1}])}
          catch(e){return e.message}
        })()"""))

    def test_inventory(self):
        inv = [dict(spec='角管', mat='鋼', len=2500, qty=1, id='r')]
        w = web([(2000.5, 2)], inventory=inv, stock='2003,6000')
        self.assertEqual(w['newLen'], 6000)
        self.assertEqual(w['total'], 2)
        self.assertEqual(w['pats'][0]['left'], 496.5)
        self.assertEqual(w['yield'], 4001/8500)

    def test_bundles(self):
        for mode, made in [('mix', 3), ('ceil', 4)]:
            w = web([(2000.5, 3)], expr=f"plan('角管',2,'{mode}')")
            self.assertEqual(w['need']['0']['made'], made)
            self.assertEqual(w['surplus'], made-3)
            self.assertEqual(w['yield'], 6001.5/w['stockLen'])
        for priority, size in [('work', 2), ('material', 1), ('balance', 1)]:
            self.assertEqual(web([(2000.5, 2)], priority=priority,
                                 expr="nestTable('角管')[0].B"), size)

    def test_mcp_tool(self):
        args = dict(parts=[part(2000.5, 2).model_dump()])
        self.assertEqual(calculate_cut_plan([part(1, 1)])['status'], 'review_required')
        result = asyncio.run(mcp.call_tool('calculate_cut_plan', dict(args, confirmed=True)))
        self.assertEqual(json.loads(result[0].text)['groups'][0]['bars'][0]['remaining_mm'], 1993)


if __name__ == '__main__':
    unittest.main()
