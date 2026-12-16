import os
import base64
import hashlib
import re
import secrets
import sqlite3
import asyncio
from collections import deque, defaultdict
from time import monotonic
from fastapi import Request
from fastapi.responses import JSONResponse
from starlette.middleware.trustedhost import TrustedHostMiddleware
from nexus.github import import_public
from pathlib import Path
from fastapi import FastAPI, HTTPException
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, PlainTextResponse
from pydantic import BaseModel, Field, StrictInt
from nexus.core import Store, run_review, QuotaExceeded
from nexus.fixes import propose
from nexus.example_repair import example_repair
from nexus.retrieval import hybrid_search
from nexus.workspaces import Workspaces
from nexus.accounts import Accounts, PLANS
from nexus.email_delivery import configured_mailer

class Source(BaseModel):
    path: str = Field(min_length=1,max_length=240)
    content: str = Field(max_length=100000)
class Snapshot(BaseModel):
    name: str = Field(min_length=1,max_length=100)
    files: list[Source] = Field(min_length=1,max_length=100)
class Review(BaseModel):
    snapshot_id: str = Field(min_length=1,max_length=64)
    query: str = Field(min_length=1,max_length=1000)
    use_llm: bool = False
    use_embeddings: bool = False
class Search(BaseModel):
    snapshot_id: str = Field(min_length=1,max_length=64)
    query: str = Field(min_length=1,max_length=1000)
    limit: int = Field(default=5,ge=1,le=20)
    use_embeddings: bool = False
class GithubImport(BaseModel):
    repository: str = Field(min_length=3,max_length=140)
    ref: str | None = Field(default=None,max_length=160)
    limit: int = Field(default=20,ge=1,le=25)
class Edit(BaseModel):
    path: str = Field(min_length=1,max_length=240)
    before: str = Field(min_length=1,max_length=8000)
    after: str = Field(max_length=8000)
class FixRequest(BaseModel):
    snapshot_id: str = Field(min_length=1,max_length=64)
    requirement: str = Field(min_length=1,max_length=1000)
    criteria: list[str] = Field(min_length=1,max_length=8)
    edits: list[Edit] = Field(default_factory=list,max_length=3)
    use_llm: bool = False
class ExampleCase(BaseModel):
    args: list[StrictInt] = Field(min_length=1,max_length=4)
    expected: int = Field(strict=True)
class ExampleRepairRequest(BaseModel):
    snapshot_id: str = Field(min_length=1,max_length=64)
    path: str = Field(min_length=1,max_length=240)
    function: str = Field(min_length=1,max_length=80)
    examples: list[ExampleCase] = Field(min_length=3,max_length=8)
class Credentials(BaseModel):
    email: str = Field(min_length=3,max_length=254)
    password: str = Field(min_length=12,max_length=128)
class EmailRequest(BaseModel):
    email: str = Field(min_length=3,max_length=254)
class CodeRequest(BaseModel):
    code: str = Field(min_length=32,max_length=128)
class ResetRequest(CodeRequest):
    password: str = Field(min_length=12,max_length=128)
class PlanRequest(BaseModel):
    plan: str = Field(max_length=20)
class AccountAction(BaseModel):
    action: str = Field(max_length=20)
    plan: str = Field(default='free',max_length=20)
    days: int = Field(default=30,ge=1,le=365)
class Decision(BaseModel):
    approve: bool

def create_app(db_path=None):
    hosted=os.getenv('NEXUS_HOSTED','0')=='1'
    token=os.getenv('NEXUS_ACCESS_TOKEN','')
    hosts=['localhost','127.0.0.1','testserver','[::1]']
    extra=[h.strip() for h in os.getenv('NEXUS_ALLOWED_HOSTS','').split(',') if h.strip()]
    if os.getenv('RENDER_EXTERNAL_HOSTNAME'): extra.append(os.environ['RENDER_EXTERNAL_HOSTNAME'])
    if hosted and (len(token)<32 or not extra or any('*' in h or '/' in h for h in extra)):
        raise RuntimeError('Hosted mode requires a strong 32+ character token and explicit allowed hostnames')
    workspaces=Workspaces(token,db_path or os.getenv('NEXUS_DB','nexus.sqlite3'),configured=os.getenv('NEXUS_WORKSPACE_HASHES',''),database_url=os.getenv('NEXUS_DATABASE_URL',''),hosted=hosted)
    store=workspaces.stores['owner']
    accounts_enabled=os.getenv('NEXUS_ENABLE_ACCOUNTS','0')=='1'
    if accounts_enabled and hosted and not workspaces.database_url:
        raise RuntimeError('Hosted accounts require persistent PostgreSQL')
    mailer=configured_mailer() if accounts_enabled else None
    if hosted and accounts_enabled and not mailer: raise RuntimeError('Hosted accounts require configured email verification')
    accounts=Accounts(store,workspaces,db_path or os.getenv('NEXUS_DB','nexus.sqlite3'),enabled=accounts_enabled,mailer=mailer)
    auth_budget=deque()
    auth_gate=asyncio.Semaphore(1)
    app=FastAPI(title='NEXUS AI',version='0.8.1',description='Invite-only repository intelligence beta',docs_url=None if hosted else '/docs',redoc_url=None if hosted else '/redoc',openapi_url=None if hosted else '/openapi.json')
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=hosts+extra)
    dashboard=Path(os.getenv('NEXUS_DASHBOARD') or Path(__file__).resolve().parents[1]/'web/index.html')
    # CSP hashes bind allowed inline script/style to the shipped dashboard bytes.
    html=dashboard.read_text(encoding='utf-8')
    def csp_hashes(tag):
        return ' '.join("'sha256-"+base64.b64encode(hashlib.sha256(x.encode()).digest()).decode()+"'" for x in re.findall(r'<'+tag+r'>(.*?)</'+tag+r'>',html,re.S))
    policy=("default-src 'none'; script-src "+(csp_hashes('script') or "'none'")+"; style-src "+(csp_hashes('style') or "'none'")+"; connect-src 'self'; img-src 'self' data:; base-uri 'none'; frame-ancestors 'none'; form-action 'none'; object-src 'none'")
    requests=defaultdict(deque)
    @app.exception_handler(RequestValidationError)
    async def invalid_request(request, exc):
        # Avoid reflecting source text, credentials or other submitted values.
        return JSONResponse({'detail':'Invalid request payload'},status_code=422)
    gate=asyncio.Semaphore(2)
    remote_allowed=not hosted or os.getenv('NEXUS_ALLOW_REMOTE_AI','0')=='1'

    def secure(response):
        response.headers['X-Content-Type-Options']='nosniff'
        response.headers['Referrer-Policy']='no-referrer'
        response.headers['Cache-Control']='no-store'
        response.headers['X-Frame-Options']='DENY'
        if hosted:
            response.headers['Content-Security-Policy']=policy
            response.headers['Permissions-Policy']='camera=(), microphone=(), geolocation=()'
            response.headers['Strict-Transport-Security']='max-age=31536000'
        return response

    async def dispatch_bounded(request,call_next):
        if request.method=='POST':
            size=0; parts=[]
            async for chunk in request.stream():
                size+=len(chunk)
                if size>2_000_000:
                    return JSONResponse({'detail':'Request too large'},status_code=413)
                parts.append(chunk)
            request._body=b''.join(parts)
        return await call_next(request)

    @app.middleware('http')
    async def guard(request:Request, call_next):
        if request.url.path in ('/auth/register','/auth/login','/auth/send-verification','/auth/verify','/auth/forgot-password','/auth/reset-password'):
            if not accounts_enabled: return secure(JSONResponse({'detail':'Accounts disabled'},status_code=404))
            current=monotonic()
            while auth_budget and current-auth_budget[0]>=60: auth_budget.popleft()
            if len(auth_budget)>=15 or auth_gate.locked():
                return secure(JSONResponse({'detail':'Authentication rate limit'},status_code=429))
            auth_budget.append(current)
            async with auth_gate: return secure(await dispatch_bounded(request,call_next))
        protected=request.url.path not in ('/','/health','/config','/docs','/openapi.json','/redoc')
        if protected:
            workspace=workspaces.authenticate(request.headers.get('authorization',''))
            if workspace is None: workspace=accounts.authenticate(request.headers.get('authorization',''))
            if workspace is None:
                return secure(JSONResponse({'detail':'Unauthorized'},status_code=401,headers={'WWW-Authenticate':'Bearer'}))
            request.state.store=workspaces.stores[workspace]
            request.state.workspace=workspace
        if hosted and protected:
            current=monotonic()
            budget=requests[request.state.workspace]
            while budget and current-budget[0]>=60: budget.popleft()
            if len(budget)>=60:
                return secure(JSONResponse({'detail':'Rate limit reached'},status_code=429,headers={'Retry-After':'60'}))
            budget.append(current)
            if gate.locked():
                return secure(JSONResponse({'detail':'Workspace is busy'},status_code=429,headers={'Retry-After':'5'}))
            async with gate:
                response=await dispatch_bounded(request,call_next)
        else:
            response=await dispatch_bounded(request,call_next)
        return secure(response)
    def call(fn,*args,**kwargs):
        try: return fn(*args,**kwargs)
        except KeyError as exc: raise HTTPException(404,str(exc)) from exc
        except QuotaExceeded as exc: raise HTTPException(429,str(exc)) from exc
        except ValueError as exc: raise HTTPException(400,str(exc)) from exc
    @app.api_route('/', methods=['GET','HEAD'])
    def home(): return FileResponse(dashboard)
    @app.get('/health')
    def health():
        try:
            with store.db() as db: db.execute('SELECT 1').fetchone()
        except Exception:
            return JSONResponse({'status':'unavailable','version':'0.8.1'},status_code=503)
        return {'status':'ok','version':'0.8.1'}
    @app.get('/config')
    def config():
        return {'hosted':hosted,'authentication_required':bool(token or workspaces.entries),'remote_ai_enabled':remote_allowed,'storage':'postgresql' if workspaces.database_url else ('ephemeral' if os.getenv('RENDER') or os.getenv('NEXUS_DB','').startswith('/tmp/') else 'local'),'workspace_mode':'invite_only','accounts_enabled':accounts_enabled,'email_actions_enabled':bool(mailer),'payment_enabled':False}
    def customer(request):
        name=request.state.workspace
        if not name.startswith('acct_'): raise HTTPException(403,'Customer account required')
        return name
    def administrator(request):
        # Local unauthenticated mode must never expose administration.
        if not token or request.state.workspace!='owner': raise HTTPException(403,'Owner required')
    @app.post('/auth/register',status_code=202)
    def register(data:Credentials): return call(accounts.register,data.email,data.password)
    @app.post('/auth/login')
    def login(data:Credentials):
        try: return accounts.login(data.email,data.password)
        except ValueError: raise HTTPException(401,'Invalid credentials or account unavailable')
    @app.post('/auth/send-verification',status_code=202)
    def send_verification(data:EmailRequest): return call(accounts.issue_code,data.email,'verify')
    @app.post('/auth/verify')
    def verify_email(data:CodeRequest): return call(accounts.consume_code,data.code,'verify')
    @app.post('/auth/forgot-password',status_code=202)
    def forgot_password(data:EmailRequest): return call(accounts.issue_code,data.email,'reset')
    @app.post('/auth/reset-password')
    def reset_password(data:ResetRequest): return call(accounts.consume_code,data.code,'reset',data.password)
    @app.post('/auth/logout')
    def logout(request:Request):
        customer(request)
        return accounts.logout(request.headers.get('authorization',''))
    @app.get('/account')
    def account(request:Request): return call(accounts.profile,customer(request))
    @app.get('/plans')
    def plans(request:Request): return {'plans':PLANS,'payment_enabled':False}
    @app.post('/account/plan')
    def plan(data:PlanRequest,request:Request): return call(accounts.request_plan,customer(request),data.plan)
    @app.get('/admin/accounts')
    def list_accounts(request:Request):
        administrator(request)
        return accounts.list_accounts()
    @app.post('/admin/accounts/{name}')
    def admin_account(name:str,data:AccountAction,request:Request):
        administrator(request)
        return call(accounts.admin_update,name,data.action,data.plan,data.days)
    @app.get('/usage')
    def usage(request:Request): return request.state.store.usage()
    @app.post('/fixes/examples',status_code=201)
    def repair_examples(data:ExampleRepairRequest,request:Request):
        return call(example_repair,request.state.store,data.snapshot_id,data.path,data.function,[c.model_dump() for c in data.examples])
    @app.post('/fixes',status_code=201)
    def fix(data:FixRequest,request:Request):
        if data.use_llm and not remote_allowed: raise HTTPException(403,'Remote AI is disabled by the host')
        if any(len(c)>500 for c in data.criteria): raise HTTPException(400,'Acceptance criterion too long')
        return call(propose,request.state.store,data.snapshot_id,data.requirement,data.criteria,[e.model_dump() for e in data.edits],data.use_llm)
    @app.get('/reviews/{run_id}/patch')
    def patch(run_id:str,request:Request):
        report=call(request.state.store.get,run_id)
        if report['state']!='approved': raise HTTPException(409,'Report requires approval')
        if report.get('kind')!='fix_proposal': raise HTTPException(404,'No patch for this report')
        return PlainTextResponse(''.join(c['diff'] for c in report['changes']),headers={'Content-Disposition':'attachment; filename="nexus-proposal.patch"'})
    @app.get('/snapshots')
    def snapshots(request:Request): return call(request.state.store.list_snapshots)
    @app.get('/snapshots/{snapshot_id}/reviews')
    def history(snapshot_id:str,request:Request): return call(request.state.store.list_reviews,snapshot_id)
    @app.delete('/snapshots/{snapshot_id}')
    def remove(snapshot_id:str,request:Request): return call(request.state.store.delete_snapshot,snapshot_id)
    @app.post('/snapshots',status_code=201)
    def index(data:Snapshot,request:Request): return call(request.state.store.index,data.name,[f.model_dump() for f in data.files])
    @app.post('/github/import',status_code=201)
    def github_import(data:GithubImport,request:Request): return call(import_public,request.state.store,data.repository,data.ref,data.limit)
    @app.post('/search')
    def search(data:Search,request:Request):
        if data.use_embeddings and not remote_allowed: raise HTTPException(403,'Remote AI is disabled by the host')
        if data.use_embeddings: call(request.state.store.reserve_review)
        return call(hybrid_search,request.state.store,data.snapshot_id,data.query,data.limit,data.use_embeddings)
    @app.post('/reviews',status_code=201)
    def review(data:Review,request:Request):
        if (data.use_llm or data.use_embeddings) and not remote_allowed: raise HTTPException(403,'Remote AI is disabled by the host')
        return call(run_review,request.state.store,data.snapshot_id,data.query,data.use_llm,use_embeddings=data.use_embeddings)
    @app.get('/reviews/{run_id}')
    def get(run_id:str,request:Request): return call(request.state.store.get,run_id)
    @app.post('/reviews/{run_id}/decision')
    def decision(run_id:str,data:Decision,request:Request): return call(request.state.store.decide,run_id,data.approve)
    @app.get('/reviews/{run_id}/export')
    def export(run_id:str,request:Request):
        report=call(request.state.store.get,run_id)
        if report['state']!='approved': raise HTTPException(409,'Report requires approval')
        return report
    return app
