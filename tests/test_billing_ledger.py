import io
import json
import hashlib
import hmac
import pytest
from nexus.accounts import Accounts
from nexus.workspaces import Workspaces
from nexus.test_billing import TestBilling
from nexus.billing_ledger import TestLedger

def test_sandbox_event_reconciliation_and_deduplication(tmp_path):
    db=tmp_path/'db';ws=Workspaces('token',db)
    account=Accounts(ws.stores['owner'],ws,db,enabled=True)
    account.register('test@example.test','long-test-password')
    aid=account.list_accounts()[0]['id']
    account.admin_update(aid,'approve')
    calls=[];status={'id':'sub_test123','plan_id':'plan_pro123','status':'active','current_end':2000000000}
    def transport(req,timeout):
        calls.append(req.full_url)
        return io.BytesIO(json.dumps(status).encode())
    provider=TestBilling('rzp_test_example','test-secret',{'pro':'plan_pro123','business':'plan_business123'},transport=transport)
    ledger=TestLedger(ws.stores['owner'],provider)
    ledger.map_created(aid,{'subscription_id':'sub_test123','plan':'pro','mode':'test'})
    raw=b'{"event":"subscription.charged","payload":{"subscription":{"entity":{"id":"sub_test123"}}}}'
    secret='fixture-secret'
    sign=lambda body:hmac.new(secret.encode(),body,hashlib.sha256).hexdigest()
    assert ledger.reconcile(raw,sign(raw),secret,'evt1')['provider_status']=='active'
    assert ledger.reconcile(raw,sign(raw),secret,'evt2')['status']=='duplicate'
    assert len(calls)==1
    assert account.profile(aid)['plan']=='free'
    with pytest.raises(ValueError): ledger.reconcile(raw+b' ',sign(raw+b' '),secret,'evt1')
    status['plan_id']='plan_business123'
    with pytest.raises(ValueError): ledger.reconcile(raw+b' ',sign(raw+b' '),secret,'evt3')
    assert account.profile(aid)['plan']=='free'
