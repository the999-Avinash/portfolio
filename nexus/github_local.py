"""Local opt-in GitHub connector. No hosted token or remote write endpoint.

Use a short-lived, repository-scoped token in NEXUS_GITHUB_TOKEN.
Only an explicitly confirmed invocation may create a branch and draft PR.
"""
import argparse
import base64
import difflib
import hashlib
import json
import os
import re
from pathlib import Path
from urllib.parse import quote
from urllib.request import Request,build_opener
from nexus.github import NoRedirect,import_repository
from nexus.core import Store,clean_path,safe_text

def sha256(value): return hashlib.sha256(value.encode('utf-8')).hexdigest()
def sha(value):
    if not isinstance(value,str) or not re.fullmatch(r'[0-9a-f]{40}',value): raise ValueError('Invalid GitHub object SHA')
    return value
def repo_path(repository):
    if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9-]{0,38}/[A-Za-z0-9_.-]{1,100}',repository) or repository.split('/')[1] in ('.','..'): raise ValueError('Use owner/repository')
    return '/repos/'+repository

class GitHub:
    def __init__(self,token):
        if not token or len(token)>512: raise ValueError('Configure a repository-scoped GitHub token locally')
        self.token=token
    def __call__(self,path,body=None):
        request=Request('https://api.github.com'+path,headers={'Authorization':'Bearer '+self.token,'Accept':'application/vnd.github+json','User-Agent':'Nexus-local','X-GitHub-Api-Version':'2022-11-28','Content-Type':'application/json'},data=None if body is None else json.dumps(body).encode(),method='GET' if body is None else 'POST')
        try:
            with build_opener(NoRedirect()).open(request,timeout=20) as response: raw=response.read(3_000_001)
            if len(raw)>3_000_000: raise ValueError()
            return json.loads(raw)
        except Exception as exc: raise ValueError('GitHub operation failed; check permissions and inspect any created draft branch before retrying') from exc

def create_draft(report,repository,base,fetch,*,publish=False):
    root=repo_path(repository)
    if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.\/-]{0,159}',base) or '..' in base or '//' in base or base.endswith(('/', '.lock')): raise ValueError('Invalid base branch')
    if report.get('kind')!='fix_proposal' or report.get('state')!='approved': raise ValueError('Approved fix report required')
    origin=report.get('origin') or {}
    if origin.get('repository')!=repository: raise ValueError('Report is not bound to this repository')
    revision=sha(origin.get('revision'))
    run=report.get('run_id','')
    if not re.fullmatch(r'[0-9a-f]{32}',run): raise ValueError('Invalid run identifier')
    changes=report.get('changes')
    if not isinstance(changes,list) or not 1<=len(changes)<=3: raise ValueError('Invalid change count')
    current=sha(fetch(root+'/git/ref/heads/'+quote(base,safe='/'))['object']['sha'])
    if current!=revision: raise ValueError('Base branch moved; re-import and review')
    tree_sha=sha(fetch(root+'/git/commits/'+revision)['tree']['sha'])
    tree=fetch(root+'/git/trees/'+tree_sha+'?recursive=1')
    if tree.get('truncated'): raise ValueError('Repository tree too large')
    entries={item['path']:item for item in tree['tree']}
    changed=[];seen=set()
    for change in changes:
        path=clean_path(change['path'])
        if path in seen or any(ord(c)<32 for c in path): raise ValueError('Invalid edit path')
        seen.add(path)
        item=entries.get(path,{})
        if item.get('type')!='blob' or item.get('mode') not in ('100644','100755') or not 0<=item.get('size',-1)<=100000: raise ValueError('Only existing regular source files may change')
        blob=fetch(root+'/git/blobs/'+sha(item.get('sha')))
        if blob.get('encoding')!='base64': raise ValueError('Invalid source blob')
        original=base64.b64decode(blob['content'].replace('\n',''),validate=True).decode('utf-8')
        candidate=change.get('candidate')
        if not isinstance(candidate,str): raise ValueError('Recreate proposal with current Nexus version')
        safe_text(candidate)
        if sha256(original)!=change['original_sha256'] or sha256(candidate)!=change['candidate_sha256']: raise ValueError('Source or candidate hash mismatch')
        diff=''.join(difflib.unified_diff(original.splitlines(keepends=True),candidate.splitlines(keepends=True),fromfile='a/'+path,tofile='b/'+path))
        if not diff or diff!=change['diff']: raise ValueError('Report patch mismatch')
        changed.append({'path':path,'mode':item['mode'],'type':'blob','content':candidate})
    branch='nexus/review-'+run
    result={'repository':repository,'base':base,'revision':revision,'branch':branch,'files':[c['path'] for c in changed],'published':False,'tests_executed':False}
    if not publish: return result
    # Recheck base before writing; even if it subsequently moves, the new
    # branch stays rooted at the reviewed immutable commit, never overwrites base.
    if sha(fetch(root+'/git/ref/heads/'+quote(base,safe='/'))['object']['sha'])!=revision: raise ValueError('Base moved during verification')
    new_tree=sha(fetch(root+'/git/trees',{'base_tree':tree_sha,'tree':changed})['sha'])
    commit=sha(fetch(root+'/git/commits',{'message':'Nexus: approved change proposal '+run[:12],'tree':new_tree,'parents':[revision]})['sha'])
    fetch(root+'/git/refs',{'ref':'refs/heads/'+branch,'sha':commit})
    pr=fetch(root+'/pulls',{'title':'Nexus: approved change proposal '+run[:12],'head':branch,'base':base,'draft':True,'body':'Human-approved proposal. Source and candidate hashes verified. Build and acceptance tests have not been run by Nexus. Review before merging.'})
    result.update(published=True,pull_request_number=pr['number'])
    return result

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    sub=parser.add_subparsers(dest='command',required=True)
    imp=sub.add_parser('import');imp.add_argument('repository');imp.add_argument('--db',required=True);imp.add_argument('--ref');imp.add_argument('--limit',type=int,default=20)
    pr=sub.add_parser('draft-pr');pr.add_argument('repository');pr.add_argument('--base',required=True);pr.add_argument('--report',type=Path,required=True);pr.add_argument('--publish',action='store_true')
    args=parser.parse_args()
    fetch=GitHub(os.getenv('NEXUS_GITHUB_TOKEN',''))
    if args.command=='import':
        print(json.dumps(import_repository(Store(args.db),args.repository,args.ref,args.limit,fetch,allow_private=True)))
    else:
        result=create_draft(json.loads(args.report.read_text()),args.repository,args.base,fetch)
        print(json.dumps(result))
        if args.publish:
            if input('Type the exact repository name to create a draft PR: ')!=args.repository: raise SystemExit('Cancelled')
            print(json.dumps(create_draft(json.loads(args.report.read_text()),args.repository,args.base,fetch,publish=True)))

if __name__=='__main__': main()
