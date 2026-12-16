"""Operator-provisioned bearer credentials; no public signup or shared workspaces."""
import hashlib
import json
import re
import secrets
from pathlib import Path
from nexus.core import Store

class Workspaces:
    def __init__(self,owner_token,db_path,*,configured='',database_url='',hosted=False):
        self.owner_token=owner_token
        self.database_url=database_url
        self.hosted=hosted
        self.entries={}
        raw=json.loads(configured or '{}')
        if not isinstance(raw,dict) or len(raw)>20:
            raise ValueError('Configure at most 20 invited workspaces')
        owner_digest=hashlib.sha256(owner_token.encode()).hexdigest() if owner_token else None
        seen={owner_digest}
        for name,digest in raw.items():
            if name=='owner' or name.startswith('acct_') or not re.fullmatch(r'[a-z][a-z0-9_]{0,31}',name) or not isinstance(digest,str) or not re.fullmatch(r'[0-9a-f]{64}',digest) or digest in seen:
                raise ValueError('Invalid or duplicate workspace configuration')
            seen.add(digest)
            self.entries[name]=digest
        self.stores={'owner':self.make('owner',db_path)}
        for name in self.entries:
            # Names are configured by the operator, never selected from request input.
            self.stores[name]=self.make(name,Path(db_path).with_name(Path(db_path).name+'.'+name))
        limits=json.loads(__import__('os').getenv('NEXUS_WORKSPACE_LIMITS','{}'))
        if not isinstance(limits,dict) or any(k not in self.stores or type(v) is not int or not 1<=v<=1000 for k,v in limits.items()):
            raise ValueError('Invalid workspace review limits')
        for name,store in self.stores.items():
            store.monthly_limit=limits.get(name,100 if name=='owner' else 5)
    def make(self,name,path):
        if self.database_url:
            from nexus.postgres import PostgresStore
            return PostgresStore(self.database_url,name,require_tls=self.hosted)
        return Store(path)
    def authenticate(self,authorization):
        if not self.owner_token and not self.entries:
            return 'owner'
        if not authorization.startswith('Bearer ') or len(authorization)>512:
            return None
        supplied=authorization[7:]
        digest=hashlib.sha256(supplied.encode()).hexdigest()
        if self.owner_token and secrets.compare_digest(digest,hashlib.sha256(self.owner_token.encode()).hexdigest()):
            return 'owner'
        match=None
        for name,expected in self.entries.items():
            if secrets.compare_digest(digest,expected):
                match=name
        return match
