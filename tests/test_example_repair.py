import pytest
from fastapi.testclient import TestClient
from nexus.api import create_app
from nexus.core import Store
from nexus.example_repair import example_repair

EXAMPLES=[{'args':[2,3],'expected':5},{'args':[4,1],'expected':5},{'args':[-1,1],'expected':0}]
SOURCE='def add(a,b):\n    return a-b\n'
def index(store,source=SOURCE):
    return store.index('math',[{'path':'math.py','content':source}])['snapshot_id']

def test_unique_local_fix(tmp_path):
    s=Store(tmp_path/'test.db');sid=index(s)
    p=example_repair(s,sid,'math.py','add',EXAMPLES)
    assert p['mode']=='local_example_repair'
    assert p['state']=='awaiting_review'
    assert p['changes'][0]['candidate']=='def add(a,b):\n    return a + b\n'
    assert [c['original_result'] for c in p['example_checks']]==[-1,3,-2]
    assert all(c['status']=='example_matched' for c in p['acceptance_criteria'])
    assert s.source_file(sid,'math.py')==SOURCE
    assert s.usage()['used']==1

@pytest.mark.parametrize('source',[
    'def add(a,b):\n    return a+b\n',
    'def add(a,b):\n    return call(a,b)\n',
    'def add(a,b):\n    print(a)\n    return a-b\n',
    '@decorator\ndef add(a,b):\n    return a-b\n',
    'def add(a,b):\n    return a**b\n',
])
def test_unsupported_or_already_correct(tmp_path,source):
    s=Store(tmp_path/'test.db')
    with pytest.raises(ValueError): example_repair(s,index(s,source),'math.py','add',EXAMPLES)

def test_ambiguous_and_malformed_examples(tmp_path):
    s=Store(tmp_path/'test.db');sid=index(s)
    for examples in [
        EXAMPLES[:2], [EXAMPLES[0]]*3,
        [{'args':[True,1],'expected':2},*EXAMPLES[1:]],
        [{'args':[2,3],'expected':999},*EXAMPLES[1:]],
        [{'args':[1000001,1],'expected':2},*EXAMPLES[1:]]
    ]:
        with pytest.raises(ValueError): example_repair(s,sid,'math.py','add',examples)

def test_example_route_approval(tmp_path,monkeypatch):
    monkeypatch.setenv('NEXUS_HOSTED','0')
    monkeypatch.setenv('NEXUS_ACCESS_TOKEN','test-owner')
    monkeypatch.delenv('NEXUS_DATABASE_URL',raising=False)
    h={'Authorization':'Bearer test-owner'}
    with TestClient(create_app(tmp_path/'api.db')) as c:
        sid=c.post('/snapshots',headers=h,json={'name':'math','files':[{'path':'math.py','content':SOURCE}]}).json()['snapshot_id']
        payload={'snapshot_id':sid,'path':'math.py','function':'add','examples':EXAMPLES}
        assert c.post('/fixes/examples',json=payload).status_code==401
        r=c.post('/fixes/examples',json=payload,headers=h)
        assert r.status_code==201,r.text
        rid=r.json()['run_id']
        assert c.get('/reviews/'+rid+'/patch',headers=h).status_code==409
        c.post('/reviews/'+rid+'/decision',headers=h,json={'approve':True})
        assert '+    return a + b' in c.get('/reviews/'+rid+'/patch',headers=h).text


@pytest.mark.parametrize('target', [
    'def add(a,b):\n    # a-b\n    return a-b  # keep this\n',
    'def add(a,b): return a-b\n',
    'def add(α,β): return α-β\n',
])
def test_only_selected_definition_changes(tmp_path, target):
    store = Store(tmp_path / 'scoped.db')
    prefix = 'def subtract(a,b):\n    return a-b\n\n'
    source = prefix + target
    sid = index(store, source)
    proposal = example_repair(store, sid, 'math.py', 'add', EXAMPLES)
    expected = target.replace('return a-b', 'return a + b').replace('return α-β', 'return α + β')
    assert proposal['changes'][0]['candidate'] == prefix + expected
    assert store.source_file(sid, 'math.py') == source


@pytest.mark.parametrize('source', [
    SOURCE + SOURCE,
    'def add(a,b):\n    return (a  # preserve me\n            - b)\n',
    'def add(a,a): return a-a\n',
    'text = """' + SOURCE + '"""\n' + SOURCE,
])
def test_unsafe_definition_rejected(tmp_path, source):
    store = Store(tmp_path / 'reject.db')
    with pytest.raises(ValueError):
        example_repair(store, index(store, source), 'math.py', 'add', EXAMPLES)
