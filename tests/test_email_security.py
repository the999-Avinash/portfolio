import pytest
from nexus.accounts import Accounts
from nexus.workspaces import Workspaces
from nexus.core import Store

def test_email_verification_and_reset(tmp_path):
    db=tmp_path/'owner.db'
    ws=Workspaces('test-token',db)
    sent=[]
    a=Accounts(ws.stores['owner'],ws,db,enabled=True,mailer=lambda address,purpose,code:sent.append((address,purpose,code)))
    email='test@example.test';old='old-long-password';new='new-long-password'
    a.register(email,old)
    name=a.list_accounts()[0]['id']
    with pytest.raises(ValueError): a.admin_update(name,'approve')
    assert a.issue_code('absent@example.test','verify')==a.issue_code(email,'verify')
    assert len(sent)==1
    verification=sent[-1][2]
    a.issue_code(email,'verify')
    assert len(sent)==1
    a.consume_code(verification,'verify')
    with pytest.raises(ValueError): a.consume_code(verification,'verify')
    a.admin_update(name,'approve')
    old_token=a.login(email,old)['access_token']
    assert a.authenticate('Bearer '+old_token)==name
    a.issue_code(email,'reset')
    code=sent[-1][2]
    with pytest.raises(ValueError): a.consume_code(code,'verify')
    a.consume_code(code,'reset',new)
    assert a.authenticate('Bearer '+old_token) is None
    with pytest.raises(ValueError): a.login(email,old)
    with pytest.raises(ValueError): a.consume_code(code,'reset',new)
    assert a.login(email,new)['access_token']

def test_expired_code(tmp_path):
    db=tmp_path/'owner.db';ws=Workspaces('token',db);sent=[]
    a=Accounts(ws.stores['owner'],ws,db,enabled=True,mailer=lambda _,__,code:sent.append(code))
    a.register('test@example.test','long-password')
    a.issue_code('test@example.test','verify')
    with ws.stores['owner'].db() as conn: conn.execute('UPDATE email_codes SET expires=0')
    with pytest.raises(ValueError): a.consume_code(sent[0],'verify')
