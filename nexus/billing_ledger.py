"""Test-mode billing reconciliation ledger; no entitlement changes.

Only a previously mapped sandbox subscription can be reconciled. Notification
payload is not treated as evidence of payment. This module is not an HTTP route.
"""
import hashlib
import json
import re
from nexus.test_billing import TestBilling,verify_webhook

class TestLedger:
    __test__=False
    def __init__(self,store,provider):
        if not isinstance(provider,TestBilling): raise ValueError('Test-mode provider required')
        self.store=store
        self.provider=provider
        with store.db() as db:
            db.execute('CREATE TABLE IF NOT EXISTS sandbox_subscriptions(id TEXT PRIMARY KEY,account TEXT NOT NULL,plan TEXT NOT NULL,status TEXT NOT NULL,period_end INTEGER NOT NULL)')
            db.execute('CREATE TABLE IF NOT EXISTS sandbox_events(id TEXT PRIMARY KEY,body_hash TEXT UNIQUE NOT NULL,subscription TEXT NOT NULL)')
    def map_created(self,account,created):
        if not re.fullmatch(r'acct_[0-9a-f]{24}',account) or created.get('mode')!='test' or created.get('plan') not in self.provider.plan_ids or not re.fullmatch(r'sub_[A-Za-z0-9]+',created.get('subscription_id','')):
            raise ValueError('Invalid test subscription mapping')
        with self.store.db() as db:
            db.execute('BEGIN IMMEDIATE')
            if not db.execute('SELECT 1 FROM accounts WHERE id=?',(account,)).fetchone(): raise ValueError('Account unavailable')
            existing=db.execute('SELECT account,plan FROM sandbox_subscriptions WHERE id=?',(created['subscription_id'],)).fetchone()
            if existing and (existing['account'],existing['plan'])!=(account,created['plan']): raise ValueError('Subscription already mapped')
            db.execute('INSERT OR IGNORE INTO sandbox_subscriptions VALUES(?,?,?,?,?)',(created['subscription_id'],account,created['plan'],'created',0))
    def reconcile(self,raw,signature,secret,event_id):
        verify_webhook(raw,signature,secret,event_id)
        event=json.loads(raw)
        sid=event.get('payload',{}).get('subscription',{}).get('entity',{}).get('id','')
        if not isinstance(sid,str) or not re.fullmatch(r'sub_[A-Za-z0-9]+',sid): raise ValueError('Subscription event required')
        body_hash=hashlib.sha256(raw).hexdigest()
        with self.store.db() as db:
            existing=db.execute('SELECT body_hash FROM sandbox_events WHERE id=?',(event_id,)).fetchone()
            if existing:
                if existing['body_hash']!=body_hash: raise ValueError('Conflicting event identifier')
                return {'status':'duplicate','mode':'test','entitlements_changed':False}
            if db.execute('SELECT 1 FROM sandbox_events WHERE body_hash=?',(body_hash,)).fetchone(): return {'status':'duplicate','mode':'test','entitlements_changed':False}
            row=db.execute('SELECT account,plan FROM sandbox_subscriptions WHERE id=?',(sid,)).fetchone()
        if not row: raise ValueError('Unknown subscription')
        actual=self.provider.request('/subscriptions/'+sid)
        status=actual.get('status')
        end=actual.get('current_end') or 0
        if actual.get('id')!=sid or actual.get('plan_id')!=self.provider.plan_ids[row['plan']] or status not in ('created','authenticated','active','pending','halted','cancelled','completed','expired','paused') or type(end) is not int or end<0: raise ValueError('Provider subscription mismatch')
        with self.store.db() as db:
            db.execute('BEGIN IMMEDIATE')
            existing=db.execute('SELECT body_hash FROM sandbox_events WHERE id=?',(event_id,)).fetchone()
            if existing and existing['body_hash']!=body_hash: raise ValueError('Conflicting event identifier')
            if existing or db.execute('SELECT 1 FROM sandbox_events WHERE body_hash=?',(body_hash,)).fetchone():
                return {'status':'duplicate','mode':'test','entitlements_changed':False}
            db.execute('INSERT INTO sandbox_events VALUES(?,?,?)',(event_id,body_hash,sid))
            db.execute('UPDATE sandbox_subscriptions SET status=?,period_end=? WHERE id=?',(status,end,sid))
        return {'status':'reconciled','provider_status':status,'mode':'test','entitlements_changed':False}
