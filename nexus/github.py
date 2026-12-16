"""Bounded, read-only import of public GitHub source at an immutable commit."""
import base64
import json
import re
from urllib.parse import quote
from urllib.request import Request, build_opener, HTTPRedirectHandler
from nexus.core import clean_path, safe_text

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None

def github_json(path):
    req = Request('https://api.github.com'+path, headers={'Accept':'application/vnd.github+json','User-Agent':'NexusAI-local-review','X-GitHub-Api-Version':'2022-11-28'})
    try:
        with build_opener(NoRedirect()).open(req, timeout=12) as r:
            raw = r.read(3_000_001)
        if len(raw)>3_000_000: raise ValueError('GitHub response too large')
        return json.loads(raw)
    except Exception as exc:
        raise ValueError('GitHub read failed (network, rate limit, or repository unavailable)') from exc

def import_public(store, repository, ref=None, limit=20, fetch=github_json):
    return import_repository(store,repository,ref,limit,fetch,allow_private=False)

def import_repository(store, repository, ref=None, limit=20, fetch=github_json, *, allow_private=False):
    if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9-]{0,38}/[A-Za-z0-9_.-]{1,100}', repository) or repository.split('/')[1] in ('.','..'):
        raise ValueError('Use owner/repository format')
    if not 1<=limit<=25: raise ValueError('File limit must be 1–25')
    root='/repos/'+repository
    metadata=fetch(root)
    if type(metadata.get('private')) is not bool or (metadata['private'] and not allow_private): raise ValueError('Only public repositories supported')
    selected=ref or metadata.get('default_branch')
    if not selected or len(selected)>160 or any(ord(c)<32 for c in selected): raise ValueError('Invalid reference')
    commit=fetch(root+'/commits/'+quote(selected,safe=''))
    sha=commit.get('sha',''); tree_sha=commit.get('commit',{}).get('tree',{}).get('sha','')
    if not all(re.fullmatch(r'[0-9a-f]{40}', s) for s in (sha,tree_sha)): raise ValueError('Invalid GitHub revision')
    tree=fetch(root+'/git/trees/'+tree_sha+'?recursive=1')
    if tree.get('truncated'): raise ValueError('Repository tree too large; use local file import')
    candidates=[]
    for item in tree.get('tree',[]):
        if item.get('type')!='blob' or item.get('mode') not in ('100644','100755') or not 0<=item.get('size',-1)<=100000: continue
        try: path=clean_path(item['path'])
        except (ValueError,KeyError): continue
        if not re.fullmatch(r'[0-9a-f]{40}',item.get('sha','')): continue
        candidates.append((path,item['sha']))
    candidates.sort(key=lambda item: (not item[0].lower().endswith(('.py','.swift','.ts','.js','.tsx')),item[0]))
    files=[]; skipped=0; total=0
    for path,blob_sha in candidates[:limit]:
        blob=fetch(root+'/git/blobs/'+blob_sha)
        try:
            if blob.get('encoding')!='base64': raise ValueError('Unsupported blob')
            body=base64.b64decode(blob['content'].replace('\n',''),validate=True).decode('utf-8')
            safe_text(body)
            if total+len(body.encode())>1_000_000: raise ValueError('Snapshot limit')
        except (ValueError,KeyError,UnicodeError):
            skipped+=1; continue
        total+=len(body.encode()); files.append({'path':path,'content':body})
    if not files: raise ValueError('No eligible non-sensitive text files found')
    result=store.index(repository+'@'+sha[:12],files)
    store.bind_origin(result['snapshot_id'],repository,sha)
    return {**result,'repository':repository,'commit_sha':sha,'eligible_files':len(candidates),'skipped':skipped,'partial':len(files)<len(candidates)}
