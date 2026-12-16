import os
import subprocess
import pytest
from nexus.core import Store
from nexus.fixes import propose
from nexus.local_runner import stage,run

@pytest.fixture
def fixture(tmp_path):
    root=tmp_path/'repo';root.mkdir()
    src='def add(a,b):\n    return a-b\n'
    (root/'math_demo.py').write_text(src)
    (root/'tests').mkdir()
    (root/'tests/test_math.py').write_text('import unittest\nfrom math_demo import add\nclass TestMath(unittest.TestCase):\n    def test_sum(self): self.assertEqual(add(2,3),5)\n')
    def git(*args): subprocess.run(['git','-C',str(root),*args],check=True,capture_output=True)
    git('init');git('config','user.name','Test');git('config','user.email','test@example.test');git('add','.');git('commit','-m','fixture')
    store=Store(tmp_path/'store.db')
    sid=store.index('fixture',[{'path':'math_demo.py','content':src}])['snapshot_id']
    p=propose(store,sid,'fix add',['sum'],edits=[{'path':'math_demo.py','before':'return a-b','after':'return a+b'}])
    return root,store.decide(p['run_id'],True),src

def test_stage_candidate(fixture,tmp_path):
    repo,report,source=fixture;dest=tmp_path/'copy';dest.mkdir()
    assert stage(report,repo,dest)==2
    assert (dest/'math_demo.py').read_text().endswith('return a+b\n')
    assert (repo/'math_demo.py').read_text()==source
    assert not (dest/'.git').exists()
    with pytest.raises(ValueError): run(report,repo,'python:latest',confirmed=True)
    with pytest.raises(ValueError): run(report,repo,'sha256:'+'a'*64)

@pytest.mark.skipif(not os.getenv('NEXUS_TEST_IMAGE'),reason='Requires local Docker fixture image')
def test_actual_local_docker(fixture):
    repo,report,source=fixture
    result=run(report,repo,os.environ['NEXUS_TEST_IMAGE'],confirmed=True)
    assert result['status']=='passed',result
    assert (repo/'math_demo.py').read_text()==source
