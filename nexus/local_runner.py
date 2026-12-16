"""Opt-in local Python test runner for trusted repositories.

Runs a verified approved candidate in a fresh temporary source copy.
A local container is defense-in-depth, NOT a hostile multi-tenant sandbox.
Never invoke this from a web request.
"""
import argparse
import hashlib
import json
import re
import subprocess
import tempfile
import uuid
from pathlib import Path
from nexus.apply_patch import verify,git
from nexus.core import clean_path,safe_text

def stage(report,repo,dest):
    verify(report,repo)
    root=Path(repo).resolve()
    dest=Path(dest)
    changed={c['path']:c for c in report['changes']}
    files=git(root,'ls-files','-z').stdout.decode('utf-8').split('\0')
    total=0;count=0
    for path in filter(None,files):
        try: clean_path(path)
        except ValueError: continue
        if any(ord(c)<32 for c in path): raise ValueError('Unsupported path')
        target=root/path
        if any(p.is_symlink() for p in [target,*target.parents] if p!=root and p.is_relative_to(root)): raise ValueError('Symlinks not supported')
        if not target.is_file() or not target.resolve().is_relative_to(root): raise ValueError('Unsupported tracked source')
        if target.stat().st_size>100000: raise ValueError('Source exceeds size limit')
        content=target.read_bytes().decode('utf-8')
        safe_text(content)
        if path in changed:
            change=changed[path]
            if hashlib.sha256(content.encode()).hexdigest()!=change['original_sha256']: raise ValueError('Source changed during staging')
            candidate=change.get('candidate')
            if not isinstance(candidate,str) or hashlib.sha256(candidate.encode()).hexdigest()!=change['candidate_sha256']: raise ValueError('Candidate missing or invalid')
            content=safe_text(candidate)
            del changed[path]
        total+=len(content.encode());count+=1
        if total>1000000 or count>100: raise ValueError('Staging limit exceeded')
        output=dest/path;output.parent.mkdir(parents=True,exist_ok=True)
        output.write_bytes(content.encode());output.chmod(0o644)
    if changed: raise ValueError('Changed file not staged')
    if not (dest/'tests').is_dir() or not list((dest/'tests').glob('test*.py')):
        raise ValueError('Provide trusted unittest files under tests/test*.py')
    dest.chmod(0o755)
    return count

def run(report,repo,image,*,confirmed=False):
    if not confirmed: raise ValueError('Explicit confirmation required for local test execution')
    if not re.fullmatch(r'sha256:[0-9a-f]{64}',image): raise ValueError('Use a trusted local immutable image ID (sha256:...)')
    name='nexus-test-'+uuid.uuid4().hex
    with tempfile.TemporaryDirectory(prefix='nexus-check-') as tmp:
        dest=Path(tmp)/'source';dest.mkdir()
        count=stage(report,repo,dest)
        if ',' in str(dest): raise ValueError('Unsupported staging path')
        command=['docker','run','--rm','--name',name,'--pull=never','--network=none','--read-only','--cap-drop=ALL','--security-opt=no-new-privileges','--pids-limit=64','--memory=256m','--cpus=0.5','--user=65534:65534','--log-driver=none','--tmpfs','/tmp:rw,noexec,nosuid,size=32m','--mount','type=bind,src='+str(dest)+',dst=/workspace,readonly','--workdir','/workspace','--entrypoint','python',image,'-B','-m','unittest','discover','-s','tests','-v']
        # Do not retain unbounded output or source data. On timeout, remove only this named container.
        try:
            result=subprocess.run(command,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=60)
            status='passed' if result.returncode==0 else ('runner_error' if result.returncode in (125,126,127) else 'failed')
        except subprocess.TimeoutExpired:
            status='timeout'
        finally:
            try: subprocess.run(['docker','rm','-f',name],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=10)
            except (OSError,subprocess.TimeoutExpired): pass
    return {'status':status,'files_staged':count,'suite':'python_unittest','original_unchanged':True,'hosted_execution':False}

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--report',required=True,type=Path);p.add_argument('--repo',required=True,type=Path);p.add_argument('--image',required=True)
    a=p.parse_args()
    if input('Type RUN TRUSTED TESTS to execute the local test suite: ')!='RUN TRUSTED TESTS': raise SystemExit('Cancelled')
    print(json.dumps(run(json.loads(a.report.read_text()),a.repo,a.image,confirmed=True)))

if __name__=='__main__': main()
