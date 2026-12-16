"""End-to-end behavior test on a developer-owned synthetic fixture only."""
import subprocess
import sys
from nexus.core import Store
from nexus.fixes import propose
from nexus.apply_patch import verify

def test_approved_patch_repairs_fixture(tmp_path):
    repo=tmp_path/'fixture';repo.mkdir()
    src='def add(a,b):\n    return a-b\n'
    (repo/'math_demo.py').write_text(src)
    # This fixture is authored by the developer; never execute imported customer code.
    check='from math_demo import add\nassert add(2,3)==5\nassert add(-1,1)==0\n'
    (repo/'check.py').write_text(check)
    def run(*args,check=True): return subprocess.run(args,cwd=repo,check=check,capture_output=True,timeout=10)
    run('git','init');run('git','config','user.name','Nexus Test');run('git','config','user.email','test@example.test');run('git','add','.');run('git','commit','-m','fixture')
    assert run(sys.executable,'-B','check.py',check=False).returncode!=0
    store=Store(tmp_path/'fixture.db')
    sid=store.index('fixture',[{'path':'math_demo.py','content':src}])['snapshot_id']
    r=propose(store,sid,'fix add arithmetic',['returns sum'],use_llm=True,provider=lambda *_:[{'path':'math_demo.py','before':'return a-b','after':'return a+b'}])
    verify(store.decide(r['run_id'],True),repo,apply=True)
    run(sys.executable,'-B','check.py')
