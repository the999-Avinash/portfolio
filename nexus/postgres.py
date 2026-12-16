"""PostgreSQL persistence, with a dedicated schema per operator-approved workspace.

Only server-side validated workspace IDs may select schemas. All SQL values remain
parameterized. A transaction-level lock serializes each workspace's store operations.
"""
import re
from contextlib import contextmanager
from nexus.core import Store

class Row(dict):
    def __getitem__(self,key):
        return list(self.values())[key] if isinstance(key,int) else super().__getitem__(key)

def row_factory(cursor):
    names=[c.name for c in cursor.description] if cursor.description else []
    return lambda values: Row(zip(names,values))

class Adapter:
    def __init__(self,conn):
        self.conn=conn
    def execute(self,query,args=()):
        if query=='BEGIN IMMEDIATE':
            return self.conn.execute('SELECT 1')
        query=query.replace('?','%s').replace('path,start,end,body','path,start,"end",body')
        if query.startswith('INSERT OR IGNORE INTO '):
            query=query.replace('INSERT OR IGNORE INTO ','INSERT INTO ',1)+' ON CONFLICT DO NOTHING'
        if query.startswith('INSERT OR REPLACE INTO vectors'):
            query=query.replace('INSERT OR REPLACE INTO vectors VALUES','INSERT INTO vectors(snapshot,path,start,model,vector) VALUES',1)+' ON CONFLICT(snapshot,path,start,model) DO UPDATE SET vector=EXCLUDED.vector'
        if query.startswith('DELETE FROM vectors WHERE rowid'):
            query='DELETE FROM vectors WHERE seq IN (SELECT seq FROM vectors ORDER BY seq DESC OFFSET 1024)'
        query=query.replace('ORDER BY rowid','ORDER BY seq')
        if query.startswith('INSERT INTO events VALUES'):
            query=query.replace('INSERT INTO events VALUES','INSERT INTO events(run,state,at) VALUES',1)
        return self.conn.execute(query,args)
    def executemany(self,query,rows):
        with self.conn.cursor() as cur:
            cur.executemany(query.replace('INSERT INTO events VALUES','INSERT INTO events(run,state,at) VALUES').replace('?','%s'),rows)

class PostgresStore(Store):
    def __init__(self,url,workspace,*,require_tls=True,max_snapshots=100,max_runs=500):
        import psycopg
        from psycopg import sql
        if not re.fullmatch(r'[a-z][a-z0-9_]{0,31}',workspace):
            raise ValueError('Invalid workspace identifier')
        self.url=url
        self.schema='nexus_'+workspace
        self.require_tls=require_tls
        self.max_snapshots=max_snapshots
        self.max_runs=max_runs
        with self._connect() as conn:
            conn.execute('SELECT pg_advisory_xact_lock(hashtextextended(%s,0))',(self.schema,))
            conn.execute(sql.SQL('CREATE SCHEMA IF NOT EXISTS {}').format(sql.Identifier(self.schema)))
            self._scope(conn)
            for stmt in [
                'CREATE TABLE IF NOT EXISTS snapshots(id TEXT PRIMARY KEY, name TEXT, created TEXT)',
                'CREATE TABLE IF NOT EXISTS chunks(snapshot TEXT,path TEXT,start INTEGER,"end" INTEGER,body TEXT,PRIMARY KEY(snapshot,path,start))',
                'CREATE TABLE IF NOT EXISTS origins(snapshot TEXT PRIMARY KEY,repository TEXT NOT NULL,revision TEXT NOT NULL)',
                'CREATE TABLE IF NOT EXISTS source_files(snapshot TEXT,path TEXT,body TEXT,PRIMARY KEY(snapshot,path))',
                'CREATE TABLE IF NOT EXISTS usage_month(month TEXT PRIMARY KEY,count INTEGER NOT NULL)',
                'CREATE TABLE IF NOT EXISTS runs(id TEXT PRIMARY KEY,snapshot TEXT,state TEXT,report TEXT,created TEXT)',
                'CREATE TABLE IF NOT EXISTS events(run TEXT,state TEXT,at TEXT,seq BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY)',
                'CREATE TABLE IF NOT EXISTS vectors(snapshot TEXT,path TEXT,start INTEGER,model TEXT,vector BYTEA,seq BIGINT GENERATED ALWAYS AS IDENTITY,PRIMARY KEY(snapshot,path,start,model))'
            ]:
                conn.execute(stmt)
    def _connect(self):
        import psycopg
        return psycopg.connect(self.url,connect_timeout=5,sslmode='require' if self.require_tls else 'disable',row_factory=row_factory,options='-c statement_timeout=10000 -c lock_timeout=5000')
    def _scope(self,conn):
        from psycopg import sql
        conn.execute(sql.SQL('SET LOCAL search_path TO {}, pg_catalog').format(sql.Identifier(self.schema)))
    @contextmanager
    def db(self):
        with self._connect() as conn:
            conn.execute('SELECT pg_advisory_xact_lock(hashtextextended(%s,0))',(self.schema,))
            self._scope(conn)
            yield Adapter(conn)
