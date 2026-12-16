"""Razorpay test-mode client and webhook validation primitives.

Not registered as a public API. No production payment or entitlement activation.
The operator must provision test plans and a separate webhook secret.
"""
import base64
import hashlib
import hmac
import json
import re
from urllib.request import Request, build_opener, HTTPRedirectHandler

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs): return None

class TestBilling:
    __test__=False
    def __init__(self,key_id,key_secret,plan_ids,*,transport=None):
        if not key_id.startswith('rzp_test_') or not key_secret:
            raise ValueError('Only Razorpay test-mode credentials are accepted')
        if set(plan_ids)!={'pro','business'} or any(not re.fullmatch(r'plan_[A-Za-z0-9]+',v) for v in plan_ids.values()):
            raise ValueError('Configure both test plan IDs')
        if len(set(plan_ids.values()))!=2: raise ValueError('Plans must be distinct')
        self.plan_ids=dict(plan_ids)
        self.authorization='Basic '+base64.b64encode((key_id+':'+key_secret).encode()).decode()
        self.transport=transport or build_opener(NoRedirect()).open
    def request(self,path,body=None):
        req=Request('https://api.razorpay.com/v1'+path,headers={'Authorization':self.authorization,'Content-Type':'application/json'},data=None if body is None else json.dumps(body).encode(),method='GET' if body is None else 'POST')
        with self.transport(req,timeout=15) as res:
            raw=res.read(200001)
        if len(raw)>200000: raise ValueError('Provider response too large')
        data=json.loads(raw)
        if not isinstance(data,dict): raise ValueError('Invalid provider response')
        return data
    def create_test_subscription(self,plan):
        if plan not in self.plan_ids: raise ValueError('Unknown plan')
        result=self.request('/subscriptions',{'plan_id':self.plan_ids[plan],'total_count':12,'quantity':1,'customer_notify':0})
        if result.get('plan_id')!=self.plan_ids[plan] or not re.fullmatch(r'sub_[A-Za-z0-9]+',result.get('id','')):
            raise ValueError('Provider subscription mismatch')
        return {'subscription_id':result['id'],'plan':plan,'mode':'test'}
    def cancel_test_subscription(self,subscription_id):
        if not re.fullmatch(r'sub_[A-Za-z0-9]+',subscription_id): raise ValueError('Invalid subscription ID')
        result=self.request('/subscriptions/'+subscription_id+'/cancel',{'cancel_at_cycle_end':1})
        if result.get('id')!=subscription_id: raise ValueError('Provider subscription mismatch')
        return {'subscription_id':subscription_id,'status':result.get('status'),'mode':'test'}

def verify_webhook(raw,signature,secret,event_id):
    if not secret or not isinstance(raw,bytes) or len(raw)>200000 or not re.fullmatch(r'[A-Za-z0-9_-]{1,128}',event_id or ''):
        raise ValueError('Invalid webhook')
    expected=hmac.new(secret.encode(),raw,hashlib.sha256).hexdigest()
    if not isinstance(signature,str) or not hmac.compare_digest(expected,signature): raise ValueError('Invalid webhook signature')
    event=json.loads(raw)
    if not isinstance(event,dict) or not isinstance(event.get('event'),str): raise ValueError('Invalid webhook payload')
    # Authenticated notification only. Entitlement grants require provider
    # reconciliation, durable event deduplication and matching account/plan.
    return {'event_id':event_id,'event':event['event'],'requires_reconciliation':True}
