"""Offline example-driven repair for a deliberately small Python subset.

No exec, eval, imports of customer code, shell commands, or model requests.
Only a single return expression with a binary integer arithmetic operator
can be changed. Examples constrain a proposal, not general correctness.
"""
import ast
import operator
import re
from nexus.core import clean_path
from nexus.fixes import propose

OPS={ast.Add:operator.add,ast.Sub:operator.sub,ast.Mult:operator.mul,ast.FloorDiv:operator.floordiv,ast.Mod:operator.mod}
BOUND=1_000_000

def checked_int(value):
    if type(value) is not int or abs(value)>BOUND: raise ValueError('Examples require bounded integers')
    return value

def operand(node,bindings):
    if isinstance(node,ast.Name) and node.id in bindings: return bindings[node.id]
    if isinstance(node,ast.Constant): return checked_int(node.value)
    raise ValueError('Only argument names and integer literals are supported')

def repair_edit(source, fn, expr, candidate):
    """Anchor the edit at the selected definition, even for repeated expressions."""
    anchor = ast.get_source_segment(source, fn)
    old = ast.get_source_segment(source, expr)
    if not anchor or not old or source.find(anchor) != source.rfind(anchor):
        raise ValueError('Selected definition is not a unique edit anchor')
    if '#' in old:
        raise ValueError('Use a manual edit to preserve comments inside the expression')

    # AST columns count UTF-8 bytes. Slice at the actual expression location
    # so even a matching comment inside this function stays untouched.
    lines = anchor.encode('utf-8').split(b'\n')
    row = expr.lineno - fn.lineno
    column = expr.col_offset - (fn.col_offset if row == 0 else 0)
    start = sum(len(line) + 1 for line in lines[:row]) + column
    data = anchor.encode('utf-8')
    end = start + len(old.encode('utf-8'))
    if data[start:end] != old.encode('utf-8'):
        raise ValueError('Could not locate the selected expression')
    replacement = ast.unparse(ast.BinOp(left=expr.left, op=candidate(), right=expr.right))
    updated = data[:start] + replacement.encode('utf-8') + data[end:]
    return anchor, updated.decode('utf-8')


def example_repair(store,snapshot,path,function,examples):
    path=clean_path(path)
    if not path.endswith('.py') or not re.fullmatch(r'[A-Za-z_][A-Za-z0-9_]{0,79}',function): raise ValueError('Choose a Python file and function name')
    if not isinstance(examples,list) or not 3<=len(examples)<=8: raise ValueError('Provide 3–8 input-output examples')
    original=store.source_file(snapshot,path)
    try: tree=ast.parse(original)
    except (SyntaxError,ValueError,RecursionError) as exc: raise ValueError('Source is not valid Python') from exc
    found=[n for n in tree.body if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef)) and n.name==function]
    if len(found)!=1 or not isinstance(found[0],ast.FunctionDef): raise ValueError('Select a unique top-level synchronous function')
    fn=found[0]; args=fn.args
    if fn.decorator_list or fn.returns or args.posonlyargs or args.vararg or args.kwarg or args.kwonlyargs or args.defaults or getattr(fn,'type_params',[]) or any(a.annotation for a in args.args):
        raise ValueError('Only plain positional integer arguments are supported')
    names=[a.arg for a in args.args]
    if len(set(names)) != len(names) or not 1<=len(names)<=4 or len(fn.body)!=1 or not isinstance(fn.body[0],ast.Return) or not isinstance(fn.body[0].value,ast.BinOp):
        raise ValueError('Supported functions contain a single arithmetic return expression')
    expr=fn.body[0].value
    if type(expr.op) not in OPS: raise ValueError('Unsupported arithmetic operator')
    seen=set(); cases=[]
    for row in examples:
        if not isinstance(row,dict) or set(row)!={'args','expected'} or not isinstance(row['args'],list) or len(row['args'])!=len(names):
            raise ValueError('Each example needs args and expected')
        inputs=tuple(checked_int(v) for v in row['args']); expected=checked_int(row['expected'])
        if inputs in seen: raise ValueError('Use distinct example inputs')
        seen.add(inputs); bindings=dict(zip(names,inputs))
        cases.append((inputs,expected,operand(expr.left,bindings),operand(expr.right,bindings)))
    def run(op):
        out=[]
        for _,_,a,b in cases:
            try: out.append(checked_int(OPS[op](a,b)))
            except (ValueError,ArithmeticError): out.append(None)
        return out
    expected=[c[1] for c in cases]; before=run(type(expr.op))
    if before==expected: raise ValueError('Original expression already passes all supplied examples')
    candidates=[op for op in OPS if op is not type(expr.op) and run(op)==expected]
    if len(candidates)!=1: raise ValueError('No unique supported repair; add more distinguishing examples or use manual/model edit')
    candidate=candidates[0]
    old, new = repair_edit(original, fn, expr, candidate)
    checks=[{'args':list(c[0]),'expected':c[1],'original_result':before[i],'candidate_result':expected[i]} for i,c in enumerate(cases)]
    criteria=[function+'('+', '.join(map(str,c[0]))+') returns '+str(c[1]) for c in cases]
    return propose(store,snapshot,'Repair arithmetic examples in '+path+' '+function,criteria,[{'path':path,'before':old,'after':new}],example_checks=checks)
