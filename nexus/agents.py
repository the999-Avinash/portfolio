"""Deterministic specialist orchestration; no autonomous source execution."""
from time import perf_counter
from nexus.core import analyze

def specialist_review(chunks, evidence):
    results=[]
    def execute(name, fn):
        started=perf_counter()
        value=fn()
        results.append({'agent':name,'status':'completed','duration_ms':round((perf_counter()-started)*1000,3),'result':value})
        return value
    execute('Planning',lambda:{'steps':['retrieve evidence','inspect code patterns','identify test evidence','validate citations','request approval']})
    execute('Retrieval',lambda:{'citations':[e['citation'] for e in evidence]})
    flags=execute('Security & Code Review',lambda:analyze(chunks))
    def qa():
        paths=sorted({x['path'] for x in chunks})
        return {'test_files':[p for p in paths if 'test' in p.lower().split('/')[-1]],'executed':False,'note':'Test discovery only; untrusted source is never executed.'}
    execute('QA',qa)
    def supervise():
        known={(x['path'],x['start'],x['end']) for x in chunks}
        ok=all((x['path'],x['start'],x['end']) in known for x in evidence)
        return {'evidence_locations_valid':ok,'requires_human_review':True,'note':'Checks retrieved locations, not factual correctness of generated model text.'}
    execute('Supervisor',supervise)
    return results,flags
