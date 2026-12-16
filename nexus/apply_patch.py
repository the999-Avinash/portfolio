"""Local, explicitly invoked patch verifier. Never executes project code.

Use on a clean checkout of a repository you own or are authorized to modify.
Usage: python -m nexus.apply_patch report.json --repo /path/to/repo [--apply]
"""
import argparse
import hashlib
import json
import subprocess
import tempfile
from pathlib import Path
from nexus.core import clean_path

def git(root,*args):
    return subprocess.run(['git','-C',str(root),*args],check=True,stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=30)

def verify(report,repo,apply=False):
    if report.get('kind')!='fix_proposal' or report.get('state')!='approved':
        raise ValueError('An approved fix proposal is required')
    root=Path(repo).resolve()
    if Path(git(root,'rev-parse','--show-toplevel').stdout.decode().strip()).resolve()!=root:
        raise ValueError('Specify the repository root')
    if git(root,'status','--porcelain','--untracked-files=all').stdout:
        raise ValueError('Use a clean working tree')
    changes=report.get('changes')
    if not isinstance(changes,list) or not 1<=len(changes)<=3: raise ValueError('Invalid change count')
    diffs=[]; seen=set()
    for c in changes:
        path=clean_path(c['path'])
        if path in seen or any(ord(x)<32 for x in path): raise ValueError('Invalid patch path')
        seen.add(path)
        target=root/path
        if any(p.is_symlink() for p in [target,*target.parents] if p!=root and p.is_relative_to(root)): raise ValueError('Symlinks not supported')
        if not target.is_file() or not target.resolve().is_relative_to(root): raise ValueError('Missing source file')
        if hashlib.sha256(target.read_bytes()).hexdigest()!=c['original_sha256']: raise ValueError('Source hash mismatch: '+path)
        diff=c['diff']
        # Only the exact declared file may be changed. No renames, binary patches,
        # mode changes, new files or arbitrary Git metadata.
        lines=diff.splitlines()
        if len(diff)>220000 or len(lines)<3 or lines[:2]!=['--- a/'+path,'+++ b/'+path] or any(not x.startswith((' ','+','-','@@ ')) for x in lines[2:]):
            raise ValueError('Unsupported patch format')
        if any(x.startswith(('--- ','+++ ')) for x in lines[2:]): raise ValueError('Multiple file headers not allowed')
        diffs.append(diff)
    with tempfile.TemporaryDirectory() as td:
        patch=Path(td)/'candidate.patch';patch.write_text(''.join(diffs),encoding='utf-8')
        git(root,'apply','--check','--',str(patch))
        # Validate exact candidate hashes against a temporary index, without
        # touching the actual working tree, before the user-requested apply.
        import os
        env={**os.environ,'GIT_INDEX_FILE':str(Path(td)/'index')}
        def tempgit(*args):
            return subprocess.run(['git','-C',str(root),*args],check=True,stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=30,env=env)
        tempgit('read-tree','HEAD')
        tempgit('apply','--cached','--',str(patch))
        for c in changes:
            result=tempgit('show',':'+c['path']).stdout
            if hashlib.sha256(result).hexdigest()!=c['candidate_sha256']: raise ValueError('Candidate hash mismatch')
        if apply: git(root,'apply','--',str(patch))
    return {'checked':len(changes),'applied':apply,'tests_executed':False}

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('report',type=Path)
    parser.add_argument('--repo',required=True,type=Path)
    parser.add_argument('--apply',action='store_true')
    args=parser.parse_args()
    print(json.dumps(verify(json.loads(args.report.read_text()),args.repo,args.apply)))

if __name__=='__main__': main()
