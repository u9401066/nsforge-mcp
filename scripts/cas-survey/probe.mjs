// Fixed synthetic inputs only. Surface the unmodified answers, including failures.
import {ComputeEngine} from '@cortex-js/compute-engine'
import nerdamer from 'nerdamer'
import algebrite from 'algebrite'

const ce = new ComputeEngine()
const cases = [
  ['ppv', 'h-l-x*(h+l)/200', ['Subtract',['Subtract','h','l'],['Divide',['Multiply','x',['Add','h','l']],200]]],
  ['bolus', 'm-x*v*exp(k*t/v)', ['Subtract','m',['Multiply','x','v',['Exp',['Divide',['Multiply','k','t'],'v']]]]],
  ['biexponential', 'b-(x-a*exp(-p*t))*exp(q*t)', ['Subtract','b',['Multiply',['Subtract','x',['Multiply','a',['Exp',['Negate',['Multiply','p','t']]]]],['Exp',['Multiply','q','t']]]]],
  ['branches', 'x^2-4', ['Subtract',['Power','x',2],4]],
  ['removable singularity', '(x^2-1)/(x-1)-2', ['Subtract',['Divide',['Subtract',['Power','x',2],1],['Subtract','x',1]],2]]
]
for(const [name,expr,tree] of cases) {
  const row = {name}
  for (const [engine,solve] of Object.entries({
    nerdamer:()=>nerdamer.solve(expr,'x').text(),
    cortex:()=>ce.expr(tree).solve('x')?.map(e=>e.json) ?? null,
    algebrite:()=>algebrite.run('roots('+expr+',x)')
  })) {
    try { row[engine]=solve() }
    catch(e){row[engine]={error:String(e).slice(0,120)}}
  }
  console.log(JSON.stringify(row))
}
