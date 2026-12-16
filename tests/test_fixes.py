import hashlib
import json
import pytest
from fastapi.testclient import TestClient
from nexus.api import create_app
from nexus.core import Store
from nexus.fixes import propose

TOKEN='test-owner-'+'x'*40
H={'Authorization':'Bearer '+TOKEN}
SOURCE='def add(a,b):\n    return a-b\n'
def payload(sid):
    return {'snapshot_id':sid,'requirement':'Fix add arithmetic','criteria':['add(2,3) returns 5'],'edits':[{'path':'math.py','before':'return a-b','after':'return a+b'}]}
@pytest.fixture
def client(tmp_path,monkeypatch):
    monkeypatch.setenv('NEXUS_HOSTED','1')
    monkeypatch.setenv('NEXUS_ALLOWED_HOSTS','testserver')
    monkeypatch.setenv('NEXUS_ACCESS_TOKEN',TOKEN)
    monkeypatch.setenv('NEXUS_ALLOW_REMOTE_AI','0')
    monkeypatch.setenv('NEXUS_WORKSPACE_HASHES',json.dumps({'guest':hashlib.sha256(b'guest-test-token').hexdigest()}))
    monkeypatch.setenv('NEXUS_WORKSPACE_LIMITS','{"owner":3}')
    monkeypatch.delenv('NEXUS_DATABASE_URL',raising=False)
    with TestClient(create_app(tmp_path/'app.db')) as c: yield c

def index(c):
    r=c.post('/snapshots',headers=H,json={'name':'math','files':[{'path':'math.py','content':SOURCE}]})
    assert r.status_code==201
    return r.json()['snapshot_id']

def test_fix_and_approval(client):
    sid=index(client); r=client.post('/fixes',headers=H,json=payload(sid))
    assert r.status_code==201,r.text
    p=r.json(); rid=p['run_id']
    assert p['changes'][0]['static_check']=='python_ast_parse_passed'
    assert p['acceptance_criteria'][0]['status']=='unverified'
    assert p['changes'][0]['original_sha256']==hashlib.sha256(SOURCE.encode()).hexdigest()
    assert client.get('/reviews/'+rid+'/patch',headers=H).status_code==409
    guest={'Authorization':'Bearer guest-test-token'}
    assert client.get('/reviews/'+rid+'/patch',headers=guest).status_code==404
    assert client.post('/reviews/'+rid+'/decision',headers=H,json={'approve':True}).status_code==200
    patch=client.get('/reviews/'+rid+'/patch',headers=H)
    assert patch.status_code==200 and '+    return a+b' in patch.text
    assert 'return a-b' in client.post('/search',headers=H,json={'snapshot_id':sid,'query':'add'}).json()['hits'][0]['body']
    assert client.get('/usage',headers=H).json()['used']==1

def test_invalid_patch_and_quota(client):
    sid=index(client)
    p=payload(sid);p['edits'][0]['after']='return ('
    assert client.post('/fixes',headers=H,json=p).status_code==400
    p=payload(sid);p['edits'][0]['before']='not present'
    assert client.post('/fixes',headers=H,json=p).status_code==400
    assert client.post('/fixes',headers=H,json=payload(sid)).status_code==201
    assert client.delete('/snapshots/'+sid,headers=H).status_code==200
    sid=index(client)
    assert client.post('/fixes',headers=H,json=payload(sid)).status_code==429
    assert client.get('/usage',headers=H).json()['remaining']==0

def test_mock_model_grounding(tmp_path):
    store=Store(tmp_path/'model.db')
    sid=store.index('math',[{'path':'math.py','content':SOURCE}])['snapshot_id']
    p=propose(store,sid,'Fix add arithmetic',['returns sum'],use_llm=True,provider=lambda *_:payload(sid)['edits'])
    assert p['mode']=='model_edit'
    with pytest.raises(ValueError): propose(store,sid,'Fix add arithmetic',['returns sum'],use_llm=True,provider=lambda *_:[{'path':'other.py','before':'x','after':'y'}])
