"""Bounded account lifecycle and operator-managed entitlements.
No payment processing or self-service paid activation.
"""
import hashlib
import re
import secrets
import time
import uuid
from threading import RLock
from pathlib import Path

PLANS={'free':{'monthly_reviews':5,'price_inr':0},'pro':{'monthly_reviews':100,'price_inr':999},'business':{'monthly_reviews':500,'price_inr':4999}}
def digest(token): return hashlib.sha256(token.encode()).hexdigest()
def password_hash(password,salt):
    return hashlib.scrypt(password.encode(),salt=bytes.fromhex(salt),n=16384,r=8,p=1,dklen=32).hex()

class Accounts:
    def __init__(self,registry,workspaces,db_path,*,enabled=False):
        self.registry=registry
        self.workspaces=workspaces
        self.db_path=Path(db_path)
        self.enabled=enabled
        self.lock=RLock()
        with registry.db() as db:
            db.execute('CREATE TABLE IF NOT EXISTS accounts(id TEXT PRIMARY KEY,email TEXT UNIQUE NOT NULL,salt TEXT NOT NULL,password_hash TEXT NOT NULL,status TEXT NOT NULL,plan TEXT NOT NULL,plan_until INTEGER NOT NULL,requested_plan TEXT NOT NULL)')
            db.execute('CREATE TABLE IF NOT EXISTS sessions(digest TEXT PRIMARY KEY,account TEXT NOT NULL,expires INTEGER NOT NULL)')
    def register(self,email,password):
        if not self.enabled: raise ValueError('Registration is disabled')
        email=email.strip().lower()
        if not re.fullmatch(r'[^@\s]{1,64}@[^@\s.]+(?:\.[^@\s.]+)+',email) or len(email)>254 or not 12<=len(password)<=128: raise ValueError('Invalid account details')
        salt=secrets.token_hex(16); hashed=password_hash(password,salt)
        with self.registry.db() as db:
            db.execute('BEGIN IMMEDIATE')
            if db.execute('SELECT COUNT(*) FROM accounts').fetchone()[0]>=20: raise ValueError('Account capacity reached')
            if db.execute('SELECT id FROM accounts WHERE email=?',(email,)).fetchone(): return {'status':'pending_approval'}
            db.execute('INSERT INTO accounts VALUES(?,?,?,?,?,?,?,?)',('acct_'+uuid.uuid4().hex[:24],email,salt,hashed,'pending','free',0,''))
        return {'status':'pending_approval'}
    def login(self,email,password):
        if not self.enabled: raise ValueError('Account login is disabled')
        with self.registry.db() as db:
            row=db.execute('SELECT * FROM accounts WHERE email=?',(email.strip().lower(),)).fetchone()
        salt=row['salt'] if row else '0'*32
        valid=secrets.compare_digest(password_hash(password,salt),row['password_hash'] if row else '0'*64)
        if not valid or not row or row['status']!='active': raise ValueError('Invalid credentials or account unavailable')
        token=secrets.token_urlsafe(32); expires=int(time.time())+86400
        with self.registry.db() as db:
            db.execute('BEGIN IMMEDIATE')
            current=db.execute('SELECT status FROM accounts WHERE id=?',(row['id'],)).fetchone()
            if not current or current['status']!='active': raise ValueError('Account unavailable')
            db.execute('DELETE FROM sessions WHERE expires<=?',(int(time.time()),))
            db.execute('DELETE FROM sessions WHERE account=?',(row['id'],))
            db.execute('INSERT INTO sessions VALUES(?,?,?)',(digest(token),row['id'],expires))
        return {'access_token':token,'expires_at':expires}
    def effective(self,row):
        plan=row['plan'] if row['plan_until']>int(time.time()) else 'free'
        return plan
    def authenticate(self,authorization):
        if not self.enabled or not authorization.startswith('Bearer ') or len(authorization)>512: return None
        with self.registry.db() as db:
            row=db.execute('SELECT a.* FROM accounts a JOIN sessions s ON a.id=s.account WHERE s.digest=? AND s.expires>? AND a.status=?',(digest(authorization[7:]),int(time.time()),'active')).fetchone()
        if not row: return None
        name=row['id']
        with self.lock:
            if name not in self.workspaces.stores:
                self.workspaces.stores[name]=self.workspaces.make(name,self.db_path.with_name(self.db_path.name+'.'+name))
            store=self.workspaces.stores[name]
            store.monthly_limit=PLANS[self.effective(row)]['monthly_reviews']
        return name
    def profile(self,name):
        with self.registry.db() as db:
            row=db.execute('SELECT * FROM accounts WHERE id=?',(name,)).fetchone()
        if not row: raise KeyError('Account not found')
        return {'id':name,'email':row['email'],'status':row['status'],'plan':self.effective(row),'plan_until':row['plan_until'],'requested_plan':row['requested_plan'],'payment_enabled':False}
    def request_plan(self,name,plan):
        if plan not in ('pro','business','free'): raise ValueError('Unknown plan')
        with self.registry.db() as db:
            if plan=='free':
                db.execute('UPDATE accounts SET plan=?,plan_until=?,requested_plan=? WHERE id=?',('free',0,'',name))
            else:
                db.execute('UPDATE accounts SET requested_plan=? WHERE id=?',(plan,name))
        return self.profile(name)
    def logout(self,authorization):
        with self.registry.db() as db:
            db.execute('DELETE FROM sessions WHERE digest=?',(digest(authorization[7:]),))
        return {'status':'logged_out'}
    def list_accounts(self):
        with self.registry.db() as db:
            return [dict(r) for r in db.execute('SELECT id,email,status,plan,plan_until,requested_plan FROM accounts ORDER BY email')]
    def admin_update(self,name,action,plan='free',days=30):
        if action not in ('approve','suspend','grant','cancel') or plan not in PLANS or not 1<=days<=365: raise ValueError('Invalid account action')
        with self.registry.db() as db:
            db.execute('BEGIN IMMEDIATE')
            row=db.execute('SELECT status FROM accounts WHERE id=?',(name,)).fetchone()
            if not row: raise KeyError('Account not found')
            if action=='approve': db.execute('UPDATE accounts SET status=? WHERE id=?',('active',name))
            elif action=='suspend':
                db.execute('UPDATE accounts SET status=? WHERE id=?',('suspended',name))
                db.execute('DELETE FROM sessions WHERE account=?',(name,))
            elif action=='grant':
                if row['status']!='active': raise ValueError('Account not active')
                db.execute('UPDATE accounts SET plan=?,plan_until=?,requested_plan=? WHERE id=?',(plan,int(time.time())+days*86400,'',name))
            else: db.execute('UPDATE accounts SET plan=?,plan_until=?,requested_plan=? WHERE id=?',('free',0,'',name))
        return self.profile(name)
