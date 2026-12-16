import subprocess
import pytest
from nexus.core import Store
from nexus.fixes import propose
from nexus.apply_patch import verify

def command(root,*args):
    subprocess.run(['git','-C',str(root),*args],check=True,capture_output=True)

def test_local_patch_dry_run_and_apply(tmp_path):
    repo=tmp_path/'repo';repo.mkdir()
    original='def add(a,b):\n    return a-b\n'
    (repo/'math.py').write_text(original)
    command(repo,'init')
    command(repo,'config','user.email','test@example.test')
    command(repo,'config','user.name','Test')
    command(repo,'add','math.py')
    command(repo,'commit','-m','fixture')
    store=Store(tmp_path/'store.db')
    sid=store.index('math',[{'path':'math.py','content':original}])['snapshot_id']
    p=propose(store,sid,'Fix add arithmetic',['returns sum'],edits=[{'path':'math.py','before':'return a-b','after':'return a+b'}])
    with pytest.raises(ValueError): verify(p,repo)
    p=store.decide(p['run_id'],True)
    assert verify(p,repo)['applied'] is False
    assert (repo/'math.py').read_text()==original
    assert verify(p,repo,apply=True)['applied'] is True
    assert (repo/'math.py').read_text()=='def add(a,b):\n    return a+b\n'
    with pytest.raises(ValueError): verify(p,repo)
