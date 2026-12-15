"""Hybrid ranking with explicit provenance and optional remote embeddings."""
from collections import Counter
import math
import re
import json
import os
from urllib.request import Request, urlopen


def terms(text):
    text = re.sub(r'([a-z0-9])([A-Z])', r'\1 \2', text)
    return re.findall(r'[a-z0-9]+', text.lower())


def grams(text):
    return Counter(g for word in terms(text) for g in
                   (word[i:i+3] for i in range(max(0,len(word)-2))))


def cosine(a,b):
    norm = math.sqrt(sum(x*x for x in a.values()) * sum(x*x for x in b.values()))
    return sum(v*b.get(k,0) for k,v in a.items())/norm if norm else 0.0


def embeddings(texts):
    key, model = os.getenv('OPENAI_API_KEY'), os.getenv('NEXUS_EMBEDDING_MODEL')
    if not key or not model:
        raise ValueError('Configure OPENAI_API_KEY and NEXUS_EMBEDDING_MODEL')
    payload = {'model':model,'input':texts}
    req = Request('https://api.openai.com/v1/embeddings',data=json.dumps(payload).encode(),
                  headers={'Authorization':'Bearer '+key,'Content-Type':'application/json'},method='POST')
    try:
        with urlopen(req,timeout=30) as res: data=json.load(res)['data']
        ordered=sorted(data,key=lambda x:x['index'])
        if [x['index'] for x in ordered] != list(range(len(texts))): raise ValueError('Invalid embedding indices')
        return [x['embedding'] for x in ordered]
    except Exception as exc:
        raise RuntimeError('Embedding provider unavailable') from exc


def dense_scores(query, candidates, provider):
    vectors = provider([query]+[x['path']+'\n'+x['body'] for x in candidates])
    if len(vectors)!=len(candidates)+1 or not vectors[0]: raise ValueError('Invalid embedding response')
    size=len(vectors[0])
    if any(len(v)!=size or any(not isinstance(x,(int,float)) or not math.isfinite(x) for x in v) for v in vectors):
        raise ValueError('Invalid embedding vectors')
    q=dict(enumerate(vectors[0]))
    return [cosine(q,dict(enumerate(v))) for v in vectors[1:]]


def cached_dense_scores(store,snapshot,query,candidates,provider,model):
    cached=store.cached_vectors(snapshot,model)
    missing=[c for c in candidates if (c['path'],c['start']) not in cached]
    vectors=provider([query]+[c['path']+'\n'+c['body'] for c in missing])
    if len(vectors)!=len(missing)+1 or not vectors[0]: raise ValueError('Invalid embedding response')
    size=len(vectors[0])
    if not 1<=size<=4096 or any(len(v)!=size or any(not isinstance(x,(int,float)) or not math.isfinite(x) or abs(x)>1e10 for x in v) for v in vectors): raise ValueError('Invalid embedding vectors')
    # Model dimensions may change; fall back to a fresh uncached request in that case.
    if any(len(v)!=size for v in cached.values()): return dense_scores(query,candidates,provider),0
    store.cache_vectors(snapshot,model,list(zip(missing,vectors[1:])))
    cached.update({(c['path'],c['start']):v for c,v in zip(missing,vectors[1:])})
    q=dict(enumerate(vectors[0]))
    return [cosine(q,dict(enumerate(cached[(c['path'],c['start'])]))) for c in candidates],len(candidates)-len(missing)

def hybrid_search(store,snapshot,query,limit=5,use_embeddings=False,provider=embeddings,cache_model=None):
    if not 1<=limit<=20: raise ValueError('limit must be 1–20')
    chunks=store.chunks(snapshot)
    lexical=store.retrieve(snapshot,query,limit=64)
    q=grams(query)
    fuzzy=sorted(((cosine(q,grams(c['path']+' '+c['body'])),c) for c in chunks),
                 key=lambda item:(-item[0],item[1]['path'],item[1]['start']))
    def identity(c): return (c['path'],c['start'])
    records={}; scores={}
    def add(rows):
        for rank,c in enumerate(rows,1):
            k=identity(c); records[k]=c; scores[k]=scores.get(k,0)+1/(60+rank)
    add(lexical)
    add([c for score,c in fuzzy[:64] if score>=0.12])
    mode='local_hybrid'; error=None; cache_hits=0
    if use_embeddings:
        # Bound the remote data transfer. For small snapshots search every chunk;
        # for larger ones rerank only the local candidate pool.
        candidates=chunks if len(chunks)<=64 else [records[k] for k in sorted(scores,key=lambda k:(-scores[k],k))[:64]]
        candidates=[c for c in candidates if len(c['body'])<=12000]
        if candidates:
            try:
                model=cache_model or (os.getenv('NEXUS_EMBEDDING_MODEL') if provider is embeddings else None)
                if model: dense,cache_hits=cached_dense_scores(store,snapshot,query,candidates,provider,model)
                else: dense=dense_scores(query,candidates,provider)
                add([c for score,c in sorted(zip(dense,candidates),key=lambda x:(-x[0],identity(x[1]))) if score>0])
                mode='embedding_hybrid'
            except (ValueError,RuntimeError,TypeError) as exc: error=str(exc)
        else: error='No eligible chunks for embedding search'
    hits=[]
    for k in sorted(scores,key=lambda k:(-scores[k],k))[:limit]:
        c=records[k]; hits.append({**c,'score':round(scores[k],6),'citation':f"{c['path']}:{c['start']}-{c['end']}"})
    return {'mode':mode,'error':error,'hits':hits,'candidate_count':len(records),'embedding_cache_hits':cache_hits}
