// Standalone scalar symbolic algebra. No expression strings are executed.
import {createHash} from 'node:crypto'
import {readSync} from 'node:fs'
import {createInterface} from 'node:readline'
import {ComputeEngine,version} from '@cortex-js/compute-engine'
import type {MathJsonExpression as MathJSON} from '@cortex-js/compute-engine/math-json'

type Binary = '+' | '-' | '*' | '/'
type Term = ['int',number] | ['input',string] | ['result'] | ['exp',Term] |
  ['pow',Term,number] | [Binary,Term,Term]
type Guard = ['='|'≠'|'≥'|'≤'|'>'|'<',Term,Term]
const zero: Term = ['int',0]
function check(ok:unknown, message:string): asserts ok {
  if (!ok) throw new Error(message)
}
function hash(obj:unknown) {
  const text = JSON.stringify(obj, (_,v) => v && typeof v==='object' && !Array.isArray(v)
    ? Object.fromEntries(Object.keys(v).sort().map(k=>[k,v[k]])) : v)
  return createHash('sha256').update(text).digest('hex')
}
function record(x:unknown): x is Record<string,unknown> {
  return typeof x==='object' && x!==null && !Array.isArray(x)
}
function id(x:unknown): x is string {
  return typeof x==='string' && /^[A-Za-z][A-Za-z0-9_]{0,63}$/.test(x) && x!=='exp'
}
function occurs(x:Term):number {
  switch(x[0]) {
    case 'result': return 1
    case 'int': case 'input': return 0
    case 'pow': case 'exp': return occurs(x[1])
    default: return occurs(x[1])+occurs(x[2])
  }
}
function negate(x:Term):Term {
  if (x[0]==='*' || x[0]==='/') return [x[0],negate(x[1]),x[2]]
  return ['-',zero,x]
}
function render(x:Term):string {
  switch(x[0]) {
    case 'input': return x[1]
    case 'int': return String(x[1])
    case 'result': throw new Error('unresolved result')
    case 'exp': return 'exp('+render(x[1])+')'
    case 'pow': return '('+render(x[1])+'**'+x[2]+')'
    default: return '('+render(x[1])+x[0]+render(x[2])+')'
  }
}

// Derive order consequences over identical subtrees and integer constants.
// Passing this check does not prove satisfiability of nonlinear premises.
function checkOrder(guards:Guard[]) {
  const nodes=[...new Set(guards.flatMap(([,l,r])=>[JSON.stringify(l),JSON.stringify(r)]))]
  const index=(t:Term)=>nodes.indexOf(JSON.stringify(t))
  const values:Term[]=nodes.map(x=>JSON.parse(x))
  // 0 unknown, 1 <=, 2 <
  const edges:number[][]=values.map((x,i)=>values.map((y,j)=> i===j?1:
    x[0]==='int' && y[0]==='int' && x[1]<y[1]?2:0))
  function edge(i:number,j:number,d:number) {edges[i]![j]=Math.max(edges[i]![j]!,d)}
  for(const [op,l,r] of guards) {
    const i=index(l),j=index(r)
    if(op==='=' || op==='≤' || op==='<') edge(i,j,op==='<'?2:1)
    if(op==='=' || op==='≥' || op==='>') edge(j,i,op==='>'?2:1)
  }
  for(let k=0;k<nodes.length;k++) for(let i=0;i<nodes.length;i++) {
    if(!edges[i]![k]) continue
    for(let j=0;j<nodes.length;j++)
      if(edges[k]![j]) edge(i,j,Math.max(edges[i]![k]!,edges[k]![j]!))
  }
  check(edges.every((row,i)=>row[i]!==2),'contradictory order constraints')
  for(const [op,l,r] of guards) if(op==='≠')
    check(!(edges[index(l)]![index(r)] && edges[index(r)]![index(l)]),'contradictory inequality')
}

const engine = new ComputeEngine()
function isolate(task:unknown) {
  check(record(task) && task.schema==='nsforge.equation/v1' &&
    Object.keys(task).sort().join(',')==='equation,inputs,output,requires,schema','invalid equation envelope')
  const {inputs,output,equation,requires}=task
  check(record(inputs) && id(output) && !Object.hasOwn(inputs,output),'invalid symbols')
  const names=Object.keys(inputs).sort()
  check(names.length>=1 && names.length<=32 && names.every(k=>id(k) &&
    typeof inputs[k]==='string' && inputs[k].trim() && inputs[k].length<=100),'invalid inputs')
  let remaining=256
  function term(x:unknown,depth=0):Term {
    check(depth<=32 && --remaining>=0 && Array.isArray(x),'invalid or oversized tree')
    const [op,a,b]=x
    if(op==='result' && x.length===1) return [op]
    if(op==='input' && x.length===2 && id(a) && names.includes(a)) return [op,a]
    if(op==='int' && x.length===2 && Number.isSafeInteger(a) && a>=0) return [op,a]
    if(op==='exp' && x.length===2) return [op,term(a,depth+1)]
    if(op==='pow' && x.length===3 && Number.isInteger(b) && b>=1 && b<=8)
      return [op,term(a,depth+1),b]
    if(x.length===3 && ['+','-','*','/'].includes(op))
      return [op,term(a,depth+1),term(b,depth+1)]
    throw new Error('unknown symbol, invalid arity or unsupported operator')
  }
  check(Array.isArray(requires) && requires.length<=16,'invalid assumptions')
  const guards:Guard[]=requires.map(g=>{
    check(Array.isArray(g) && g.length===3 && ['=','≠','<','>','≤','≥'].includes(g[0]),'invalid guard')
    const l=term(g[1]),r=term(g[2])
    check(occurs(l)+occurs(r)===0,'guard depends on result')
    return [g[0],l,r]
  })
  check(Array.isArray(equation) && equation.length===3 && equation[0]==='=','expected equality')
  const lhs=term(equation[1]),rhs=term(equation[2])
  check(occurs(lhs)+occurs(rhs)===1,'target must occur exactly once')
  check(version==='0.219.0','unreviewed Cortex version')
  checkOrder(guards)
  // Restrict to a single affine occurrence. Preserve the preconditions that
  // a CAS may cancel away, including factors along the path to the target.
  const coefficients:Term[]=[]
  function affine(x:Term):void {
    if(x[0]==='result') return
    check(x[0]==='+'||x[0]==='-'||x[0]==='*'||x[0]==='/','target under power or exponential')
    const left=occurs(x[1])>0
    check(x[0]!=='/' || left,'target in denominator requires branch analysis')
    if(x[0]==='*') coefficients.push(left?x[2]:x[1])
    affine(left?x[1]:x[2])
  }
  affine(occurs(lhs)?lhs:rhs)
  // Never let domain labels shadow built-ins or become CAS syntax.
  const aliases=names.map((_,i)=>'v'+i)
  function encode(t:Term):MathJSON {
    switch(t[0]){
      case 'input': return aliases[names.indexOf(t[1])]!
      case 'int': return t[1]
      case 'result': return 'x'
      case 'pow': return ['Power',encode(t[1]),t[2]]
      case 'exp': return ['Exp',encode(t[1])]
      default: return [{'+':'Add','-':'Subtract','*':'Multiply','/':'Divide'}[t[0]],encode(t[1]),encode(t[2])]
    }
  }
  function decode(t:unknown):Term {
    if(typeof t==='number' && Number.isSafeInteger(t))
      return t>=0?['int',t]:['-',zero,['int',-t]]
    if(typeof t==='string' && aliases.includes(t)) return ['input',names[aliases.indexOf(t)]!]
    check(Array.isArray(t),'unmapped MathJSON symbol or number')
    const [op,a,b]=t
    if(op==='Negate' && t.length===2) return negate(decode(a))
    if(op==='Exp' && t.length===2) return ['exp',decode(a)]
    if(op==='Power' && t.length===3) {
      if(a==='ExponentialE') return ['exp',decode(b)]
      if(Number.isInteger(b) && b>=1 && b<=8) return ['pow',decode(a),b]
    }
    if((op==='Add'||op==='Multiply') && t.length>=3){
      if(op==='Add' && t.length===3 && Array.isArray(b) && b[0]==='Negate') return ['-',decode(a),decode(b[1])]
      return t.slice(2).reduce<Term>((v,f)=>[op==='Add'?'+':'*',v,decode(f)],decode(a))
    }
    if(op==='Subtract' && t.length===3) return ['-',decode(a),decode(b)]
    if(op==='Divide' && t.length===3) {
      // Normalize reciprocal exponentials for the existing circuit IR.
      const top=decode(a),bottom=decode(b)
      if(bottom[0]==='exp') return ['*',top,['exp',negate(bottom[1])]]
      if(bottom[0]==='*' && bottom[2][0]==='exp')
        return ['/', ['*',top,['exp',negate(bottom[2][1])]],bottom[1]]
      return ['/',top,bottom]
    }
    throw new Error('unsupported MathJSON result')
  }
  const residual:MathJSON=['Subtract',encode(lhs),encode(rhs)]
  const roots=engine.expr(residual).solve('x')
  check(Array.isArray(roots) && roots.length===1 && roots[0]?.json!==undefined,'expected one symbolic solution')
  const answer=roots[0].json
  const value=term(decode(answer))
  const steps=[{operator:'encode',symbols:Object.fromEntries(names.map((n,i)=>[n,aliases[i]])),residual},
    {operator:'solve',engine:'@cortex-js/compute-engine',version,target:'x',answer},
    {operator:'decode',expression:value}]
  // Include guards for all divisions in the isolated form AND original task.
  const denominators=new Map<string,Term>()
  function visit(x:Term):void {
    if(x[0]==='int'||x[0]==='input'||x[0]==='result') return
    visit(x[1])
    if(x[0]==='pow'||x[0]==='exp') return
    visit(x[2])
    if(x[0]==='/') denominators.set(JSON.stringify(x[2]),x[2])
  }
  visit(value);visit(lhs);visit(rhs)
  for(const [,l,r] of guards){visit(l);visit(r)}
  for(const c of coefficients) {
    if(c[0]==='exp' || (c[0]==='int' && c[1]>0)) continue
    denominators.set(JSON.stringify(c),c)
  }
  for(const d of denominators.values()) guards.push(['≠',d,zero])
  checkOrder(guards)
  const model={schema:'nsforge.real/v1',inputs,output,expression:value,requires:guards,equation}
  return {backend:'cortex/v1',input_digest:hash(task),derived_expression:output+' = '+render(value),
    steps,formal:{status:'unchecked',model,arguments:names,model_sha256:hash(model)}}
}

function solve(raw:string) {
  check(Buffer.byteLength(raw)<=65536,'input exceeds 64 KiB')
  // Preserve unique object keys before JSON.parse can overwrite them.
  const stack:Set<string>[]=[]
  for(const m of raw.matchAll(/"(?:[^"\\]|\\.)*"\s*:?|[{}]/g)){
    if(m[0]==='{') stack.push(new Set())
    else if(m[0]==='}') stack.pop()
    else if(m[0].endsWith(':')){
      const key=JSON.parse(m[0].slice(0,-1))
      const keys=stack.at(-1)
      check(keys && !keys.has(key),'duplicate JSON field')
      keys.add(key)
    }
  }
  return isolate(JSON.parse(raw))
}

// Private pipe from the host. Each request has a separate symbol map.
// The parent bounds each line and retires the worker after a fixed number of requests.
if (process.argv[2]==='--worker') {
  const input=createInterface({input:process.stdin,crlfDelay:Infinity})
  for await (const line of input) {
    try {
      console.log(JSON.stringify(solve(line)))
    } catch(error) {
      console.log(JSON.stringify({error:error instanceof Error?error.message:'invalid equation'}))
    }
  }
} else try {
  const buffer=Buffer.alloc(65537)
  let n=0
  while(n<buffer.length){
    const size=readSync(0,buffer,n,buffer.length-n,null)
    if(!size) break
    n+=size
  }
  check(n<buffer.length,'input exceeds 64 KiB')
  const raw=new TextDecoder('utf-8',{fatal:true}).decode(buffer.subarray(0,n))
  console.log(JSON.stringify(solve(raw)))
} catch(error) {
  console.log(JSON.stringify({error:error instanceof Error?error.message:'invalid equation'}))
  process.exitCode=2
}
