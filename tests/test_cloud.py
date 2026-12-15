import pytest
from fastapi.testclient import TestClient
from nexus.api import create_app

@pytest.fixture
def client(tmp_path,monkeypatch):
    monkeypatch.setenv('NEXUS_HOSTED','1')
    monkeypatch.setenv('NEXUS_ACCESS_TOKEN','test-only-'+'x'*40)
    monkeypatch.setenv('NEXUS_ALLOWED_HOSTS','testserver')
    monkeypatch.setenv('NEXUS_ALLOW_REMOTE_AI','0')
    with TestClient(create_app(tmp_path/'review.sqlite3')) as c:
        yield c

def auth():
    return {'Authorization':'Bearer test-only-'+'x'*40}

def test_health_and_public_configuration(client):
    assert client.get('/health').json()=={'status':'ok','version':'0.4.1'}
    assert client.head('/').status_code==200
    config=client.get('/config').json()
    assert config['hosted'] and config['authentication_required']
    assert config['remote_ai_enabled'] is False
    assert 'token' not in config

def test_auth_required(client):
    assert client.get('/snapshots').status_code==401
    assert client.get('/snapshots',headers={'Authorization':'Bearer invalid'}).status_code==401
    assert client.get('/docs').status_code==404

def test_repository_review_approval_export_delete(client):
    h=auth()
    data={'name':'synthetic','files':[{'path':'auth.py','content':'def authenticate(user):\n    # TODO validate credentials\n    return user\n'}]}
    index=client.post('/snapshots',json=data,headers=h)
    assert index.status_code==201
    sid=index.json()['snapshot_id']
    assert client.post('/search',json={'snapshot_id':sid,'query':'authenticate'},headers=h).json()['hits']
    review=client.post('/reviews',json={'snapshot_id':sid,'query':'authenticate'},headers=h)
    assert review.status_code==201
    report=review.json()
    assert len(report['agents'])==5 and report['evidence']
    assert report['state']=='awaiting_review'
    rid=report['run_id']
    assert client.get('/reviews/'+rid+'/export',headers=h).status_code==409
    assert client.post('/reviews/'+rid+'/decision',json={'approve':True},headers=h).status_code==200
    assert client.get('/reviews/'+rid+'/export',headers=h).json()['state']=='approved'
    assert client.get('/snapshots/'+sid+'/reviews',headers=h).json()[0]['run_id']==rid
    assert client.delete('/snapshots/'+sid,headers=h).status_code==200
    assert client.get('/reviews/'+rid,headers=h).status_code==404

def test_hosted_remote_ai_disabled(client):
    for route,extra in [('/search',{'use_embeddings':True}),('/reviews',{'use_llm':True})]:
        assert client.post(route,json={'snapshot_id':'test','query':'test',**extra},headers=auth()).status_code==403

def test_unsafe_paths_rejected(client):
    assert client.post('/snapshots',json={'name':'bad','files':[{'path':'../bad.py','content':'x=1'}]},headers=auth()).status_code==400
