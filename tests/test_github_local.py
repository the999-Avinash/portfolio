import base64
import pytest
from nexus.core import Store
from nexus.github import import_repository,import_public
from nexus.github_local import create_draft
from nexus.fixes import propose

REV='a'*40; TREE='b'*40; BLOB='c'*40
SOURCE='def add(a,b):\n    return a-b\n'
class Fake:
    def __init__(self):
        self.writes=[];self.revision=REV
    def __call__(self,path,body=None):
        if body is not None:
            self.writes.append((path,body))
            if path.endswith('/git/trees'): return {'sha':'d'*40}
            if path.endswith('/git/commits'): return {'sha':'e'*40}
            if path.endswith('/git/refs'): return {}
            if path.endswith('/pulls'): return {'number':7}
            raise AssertionError(path)
        if path=='/repos/example/math': return {'private':True,'default_branch':'main'}
        if '/commits/main' in path: return {'sha':REV,'commit':{'tree':{'sha':TREE}}}
        if '/git/ref/heads/' in path: return {'object':{'sha':self.revision}}
        if '/git/commits/' in path: return {'tree':{'sha':TREE}}
        if '/git/trees/' in path: return {'tree':[{'path':'math.py','type':'blob','mode':'100644','size':len(SOURCE),'sha':BLOB}]}
        if '/git/blobs/' in path: return {'encoding':'base64','content':base64.b64encode(SOURCE.encode()).decode()}
        raise AssertionError(path)

def test_private_import_and_approved_draft(tmp_path):
    store=Store(tmp_path/'repo.db');gh=Fake()
    with pytest.raises(ValueError): import_public(store,'example/math',fetch=gh)
    sid=import_repository(store,'example/math',fetch=gh,allow_private=True)['snapshot_id']
    report=propose(store,sid,'fix add arithmetic',['2+3=5'],edits=[{'path':'math.py','before':'return a-b','after':'return a+b'}])
    with pytest.raises(ValueError): create_draft(report,'example/math','main',gh,publish=True)
    report=store.decide(report['run_id'],True)
    assert not create_draft(report,'example/math','main',gh)['published']
    assert gh.writes==[]
    assert create_draft(report,'example/math','main',gh,publish=True)['pull_request_number']==7
    assert gh.writes[-1][1]['draft'] is True
    assert gh.writes[-2][1]['ref'].startswith('refs/heads/nexus/')
    assert gh.writes[0][1]['tree'][0]['content'].endswith('return a+b\n')

def test_stale_and_tampered_reports(tmp_path):
    store=Store(tmp_path/'repo.db');gh=Fake()
    sid=import_repository(store,'example/math',fetch=gh,allow_private=True)['snapshot_id']
    p=propose(store,sid,'fix add',['returns sum'],edits=[{'path':'math.py','before':'return a-b','after':'return a+b'}])
    p=store.decide(p['run_id'],True)
    gh.revision='f'*40
    with pytest.raises(ValueError): create_draft(p,'example/math','main',gh,publish=True)
    gh.revision=REV;p['changes'][0]['candidate']='x=1\n'
    with pytest.raises(ValueError): create_draft(p,'example/math','main',gh,publish=True)
    assert not gh.writes
