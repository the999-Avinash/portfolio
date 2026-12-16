import pytest
from fastapi.testclient import TestClient
from nexus.api import create_app
TOKEN='test-owner-'+'x'*40
OWNER={'Authorization':'Bearer '+TOKEN}
CREDS={'email':'developer@example.test','password':'long-test-password'}
@pytest.fixture
def client(tmp_path,monkeypatch):
    monkeypatch.setenv('NEXUS_HOSTED','1')
    monkeypatch.setenv('NEXUS_ALLOWED_HOSTS','testserver')
    monkeypatch.setenv('NEXUS_ACCESS_TOKEN',TOKEN)
    monkeypatch.setenv('NEXUS_ALLOW_REMOTE_AI','0')
    monkeypatch.setenv('NEXUS_ENABLE_ACCOUNTS','1')
    monkeypatch.setenv('NEXUS_TEST_ACCOUNTS','1')
    monkeypatch.delenv('NEXUS_DATABASE_URL',raising=False)
    with TestClient(create_app(tmp_path/'owner.db')) as c: yield c

def test_account_and_plan_lifecycle(client):
    assert client.post('/auth/register',json=CREDS).status_code==202
    assert client.post('/auth/login',json=CREDS).status_code==401
    rows=client.get('/admin/accounts',headers=OWNER).json()
    aid=rows[0]['id']
    assert 'password_hash' not in rows[0]
    assert client.post('/admin/accounts/'+aid,headers=OWNER,json={'action':'approve'}).status_code==200
    s=client.post('/auth/login',json=CREDS)
    assert s.status_code==200,s.text
    h={'Authorization':'Bearer '+s.json()['access_token']}
    assert client.get('/account',headers=h).json()['plan']=='free'
    assert client.get('/usage',headers=h).json()['limit']==5
    assert client.get('/admin/accounts',headers=h).status_code==403
    assert client.post('/account/plan',headers=h,json={'plan':'pro'}).json()['plan']=='free'
    assert client.get('/usage',headers=h).json()['limit']==5
    assert client.post('/admin/accounts/'+aid,headers=OWNER,json={'action':'grant','plan':'pro'}).status_code==200
    assert client.get('/usage',headers=h).json()['limit']==100
    assert client.post('/account/plan',headers=h,json={'plan':'free'}).json()['plan']=='free'
    assert client.get('/usage',headers=h).json()['limit']==5
    assert client.post('/auth/logout',headers=h,json={}).status_code==200
    assert client.get('/account',headers=h).status_code==401

def test_account_store_isolation_and_suspension(client):
    client.post('/auth/register',json=CREDS)
    aid=client.get('/admin/accounts',headers=OWNER).json()[0]['id']
    client.post('/admin/accounts/'+aid,headers=OWNER,json={'action':'approve'})
    h={'Authorization':'Bearer '+client.post('/auth/login',json=CREDS).json()['access_token']}
    data={'name':'owner only','files':[{'path':'a.py','content':'x=1\n'}]}
    sid=client.post('/snapshots',headers=OWNER,json=data).json()['snapshot_id']
    assert client.get('/snapshots',headers=h).json()==[]
    assert client.delete('/snapshots/'+sid,headers=h).status_code==404
    client.post('/admin/accounts/'+aid,headers=OWNER,json={'action':'suspend'})
    assert client.get('/snapshots',headers=h).status_code==401

def test_hosted_registration_requires_database(tmp_path,monkeypatch):
    monkeypatch.setenv('NEXUS_HOSTED','1')
    monkeypatch.setenv('NEXUS_ACCESS_TOKEN',TOKEN)
    monkeypatch.setenv('NEXUS_ALLOWED_HOSTS','testserver')
    monkeypatch.setenv('NEXUS_ENABLE_ACCOUNTS','1')
    monkeypatch.delenv('NEXUS_TEST_ACCOUNTS',raising=False)
    monkeypatch.delenv('NEXUS_DATABASE_URL',raising=False)
    with pytest.raises(RuntimeError,match='persistent PostgreSQL'): create_app(tmp_path/'db')
