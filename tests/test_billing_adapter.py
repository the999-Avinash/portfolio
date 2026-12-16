import io
import json
import hmac
import hashlib
import pytest
from nexus.test_billing import TestBilling,verify_webhook

def test_sandbox_subscription_requests():
    calls=[]
    def mock(req,timeout):
        data=json.loads(req.data)
        calls.append((req.full_url,data))
        if req.full_url.endswith('/cancel'):
            return io.BytesIO(b'{"id":"sub_test123","status":"active"}')
        return io.BytesIO(b'{"id":"sub_test123","plan_id":"plan_pro123"}')
    c=TestBilling('rzp_test_example','test-secret',{'pro':'plan_pro123','business':'plan_business123'},transport=mock)
    assert c.create_test_subscription('pro')['mode']=='test'
    assert c.cancel_test_subscription('sub_test123')['subscription_id']=='sub_test123'
    assert calls[0][1]['plan_id']=='plan_pro123'
    assert calls[1][1]['cancel_at_cycle_end']==1
    with pytest.raises(ValueError): c.cancel_test_subscription('../bad')

def test_no_live_credentials():
    with pytest.raises(ValueError): TestBilling('rzp_live_example','secret',{})

def test_webhook_validation_only():
    raw=b'{"event":"subscription.charged"}';secret='synthetic-secret'
    sig=hmac.new(secret.encode(),raw,hashlib.sha256).hexdigest()
    result=verify_webhook(raw,sig,secret,'evt_test')
    assert result['requires_reconciliation']
    with pytest.raises(ValueError): verify_webhook(raw+b' ',sig,secret,'evt_test')
    with pytest.raises(ValueError): verify_webhook(raw,'bad',secret,'evt_test')
