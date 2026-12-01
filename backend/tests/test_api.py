from datetime import datetime, timezone
from decimal import Decimal
from uuid import uuid4
from fastapi.testclient import TestClient
from app.main import app, SessionLocal, User, PasswordReset, password_hash, token, Audit, select

client=TestClient(app)
def test_health(): assert client.get('/health').json()['status']=='ok'
def test_user_isolation_and_transaction_crud():
    a=client.post('/api/v1/auth/register',json={'email':f'a-{uuid4()}@test.invalid','password':'strong-pass-a'}).json()
    b=client.post('/api/v1/auth/register',json={'email':f'b-{uuid4()}@test.invalid','password':'strong-pass-b'}).json()
    ah={'Authorization':'Bearer '+a['access_token']}; bh={'Authorization':'Bearer '+b['access_token']}
    tx=client.post('/api/v1/transactions',headers=ah,json={'kind':'expense','amount':'12.50','occurred_at':datetime.now(timezone.utc).isoformat(),'notes':'coffee'})
    assert tx.status_code==200,tx.text
    assert client.get('/api/v1/transactions',headers=bh).json()==[]
    assert client.put('/api/v1/transactions/'+tx.json()['id'],headers=bh,json={'kind':'expense','amount':'99','occurred_at':datetime.now(timezone.utc).isoformat()}).status_code==404
    assert client.delete('/api/v1/transactions/'+tx.json()['id'],headers=ah).json()['ok']
def test_summary_uses_decimal():
    x=client.post('/api/v1/auth/register',json={'email':f'c-{uuid4()}@test.invalid','password':'strong-pass-c'}).json();h={'Authorization':'Bearer '+x['access_token']}
    for kind, amount in [('income','100.10'),('expense','25.05')]:
        r=client.post('/api/v1/transactions',headers=h,json={'kind':kind,'amount':amount,'occurred_at':datetime.now(timezone.utc).isoformat()});assert r.status_code==200,r.text
    r=client.get('/api/v1/reports/summary',headers=h).json();assert Decimal(str(r['savings']))==Decimal('75.05')


def test_refresh_rotation_rejects_replay():
    x=client.post('/api/v1/auth/register',json={'email':f'r-{uuid4()}@test.invalid','password':'strong-pass-r'}).json()
    first=client.post('/api/v1/auth/refresh',json={'refresh_token':x['refresh_token']})
    assert first.status_code==200
    replay=client.post('/api/v1/auth/refresh',json={'refresh_token':x['refresh_token']})
    assert replay.status_code==401


def test_account_transfers_and_balances():
    x=client.post('/api/v1/auth/register',json={'email':f'w-{uuid4()}@test.invalid','password':'strong-pass-w'}).json();h={'Authorization':'Bearer '+x['access_token']}
    a=client.post('/api/v1/accounts',headers=h,json={'name':'Cash','kind':'cash','currency':'INR','opening_balance':'100.00'});b=client.post('/api/v1/accounts',headers=h,json={'name':'Bank','kind':'bank','currency':'INR'})
    assert a.status_code==200 and b.status_code==200,(a.text,b.text)
    transfer=client.post('/api/v1/transactions',headers=h,json={'kind':'transfer','amount':'25.00','currency':'INR','occurred_at':datetime.now(timezone.utc).isoformat(),'account_id':a.json()['id'],'to_account_id':b.json()['id'],'client_id':str(uuid4())})
    assert transfer.status_code==200,transfer.text
    assert client.get('/api/v1/accounts/'+a.json()['id']+'/balance',headers=h).json()['balance']=='75.00'
    assert client.get('/api/v1/accounts/'+b.json()['id']+'/balance',headers=h).json()['balance']=='25.00'
def test_personal_tokens_are_hashed_scoped_and_revocable():
    x=client.post('/api/v1/auth/register',json={'email':f't-{uuid4()}@test.invalid','password':'strong-pass-t'}).json();h={'Authorization':'Bearer '+x['access_token']}
    response=client.post('/api/v1/tokens',headers=h,json={'name':'report reader','scopes':['read']});assert response.status_code==200,response.text
    secret=response.json()['token']; assert secret.startswith('et_')
    token_header={'Authorization':'Bearer '+secret}
    assert client.get('/api/v1/transactions',headers=token_header).status_code==200
    denied=client.post('/api/v1/transactions',headers=token_header,json={'kind':'expense','amount':'1.00','occurred_at':datetime.now(timezone.utc).isoformat()});assert denied.status_code==403
    assert client.delete('/api/v1/tokens/'+response.json()['id'],headers=h).status_code==200
    assert client.get('/api/v1/transactions',headers=token_header).status_code==401
def test_sync_push_is_idempotent_and_conflicts_are_reported():
    x=client.post('/api/v1/auth/register',json={'email':f's-{uuid4()}@test.invalid','password':'strong-pass-s'}).json();h={'Authorization':'Bearer '+x['access_token']}
    client_id=str(uuid4()); payload={'client_id':client_id,'operation':'upsert','transaction':{'kind':'expense','amount':'11.25','currency':'INR','occurred_at':datetime.now(timezone.utc).isoformat()}}
    first=client.post('/api/v1/sync/push',headers=h,json=[payload]);second=client.post('/api/v1/sync/push',headers=h,json=[payload])
    assert first.json()['results'][0]['transaction_id']==second.json()['results'][0]['transaction_id']
    changed={**payload,'transaction':{**payload['transaction'],'amount':'12.25'}}
    retried=client.post('/api/v1/sync/push',headers=h,json=[changed]);assert retried.json()['results'][0]['status']=='conflict'
    assert retried.json()['results'][0]['server']['amount']=='11.25'
    row=first.json()['results'][0]; conflict=client.post('/api/v1/sync/push',headers=h,json=[{'client_id':client_id,'transaction_id':row['transaction_id'],'base_version':9,'operation':'upsert','transaction':payload['transaction']}])
    assert conflict.json()['results'][0]['status']=='conflict'
    deletion={'client_id':client_id,'operation':'delete'}
    assert client.post('/api/v1/sync/push',headers=h,json=[deletion]).json()['results'][0]['status']=='applied'
    assert client.post('/api/v1/sync/push',headers=h,json=[deletion]).json()['results'][0]['status']=='applied'


def test_admin_financial_access_is_authorized_and_audited():
    x=client.post('/api/v1/auth/register',json={'email':f'u-{uuid4()}@test.invalid','password':'strong-pass-u'}).json(); user_id=x['user_id']
    with SessionLocal() as db:
        admin=User(email=f'admin-{uuid4()}@test.invalid',password=password_hash.hash('strong-admin-pass'),is_admin=True,role='super_admin');db.add(admin);db.commit();db.refresh(admin);admin_id=admin.id;admin_token=token(admin)
    headers={'Authorization':'Bearer '+admin_token};assert client.get('/api/v1/admin/users/'+user_id+'/summary',headers=headers).status_code==200
    assert client.get('/api/v1/admin/users/'+user_id+'/transactions',headers=headers).status_code==200
    assert client.patch('/api/v1/admin/users/'+admin_id+'/role',headers=headers,json={'role':'admin'}).status_code==409
    assert client.delete('/api/v1/admin/users/'+admin_id,headers=headers).status_code==400
    with SessionLocal() as db: assert db.scalar(select(Audit).where(Audit.admin_id==admin_id,Audit.target_user==user_id)) is not None
    assert client.get('/api/v1/admin/users',headers={'Authorization':'Bearer '+x['access_token']}).status_code==403
def test_backup_restore_merge_and_exports():
    x=client.post('/api/v1/auth/register',json={'email':f'bak-{uuid4()}@test.invalid','password':'strong-pass-b'}).json();h={'Authorization':'Bearer '+x['access_token']}
    tx=client.post('/api/v1/transactions',headers=h,json={'kind':'income','amount':'42.75','occurred_at':datetime.now(timezone.utc).isoformat()});assert tx.status_code==200
    backup=client.get('/api/v1/backup',headers=h);assert backup.json()['schema_version']==1
    restored=client.post('/api/v1/backup/restore',headers=h,json=backup.json());assert restored.status_code==200,restored.text
    assert client.get('/api/v1/transactions',headers=h).status_code==200
    assert client.get('/api/v1/transactions/export.csv',headers=h).headers['content-type'].startswith('text/csv')
    pdf=client.get('/api/v1/transactions/export.pdf',headers=h);assert pdf.status_code==200 and pdf.content.startswith(b'%PDF-')


def test_settings_financial_year_and_trends():
    x=client.post('/api/v1/auth/register',json={'email':f'rp-{uuid4()}@test.invalid','password':'strong-pass-rp'}).json();h={'Authorization':'Bearer '+x['access_token']}
    r=client.put('/api/v1/settings',headers=h,json={'currency':'USD','financial_year_start_month':7,'date_format':'MM/dd/yyyy','theme':'dark','notifications':False});assert r.status_code==200 and r.json()['currency']=='USD'
    assert client.get('/api/v1/settings',headers=h).json()['financial_year_start_month']==7
    assert client.get('/api/v1/reports/financial-year',headers=h).status_code==200
    assert client.get('/api/v1/reports/trends?period=monthly',headers=h).status_code==422


def test_reports_do_not_add_different_currencies_together():
    x=client.post('/api/v1/auth/register',json={'email':f'fx-{uuid4()}@test.invalid','password':'strong-pass-fx'}).json();h={'Authorization':'Bearer '+x['access_token']}
    for amount,currency in [('100.00','INR'),('100.00','USD')]:
        r=client.post('/api/v1/transactions',headers=h,json={'kind':'income','amount':amount,'currency':currency,'occurred_at':datetime.now(timezone.utc).isoformat()});assert r.status_code==200,r.text
    assert client.get('/api/v1/reports/summary',headers=h).json()['income']=='100.00'
    usd=client.get('/api/v1/reports/summary?currency=USD',headers=h).json();assert usd['income']=='100.00' and usd['currency']=='USD'

def test_admin_overview_groups_financial_totals_by_currency():
    x=client.post('/api/v1/auth/register',json={'email':f'multi-{uuid4()}@test.invalid','password':'strong-pass-multi'}).json();h={'Authorization':'Bearer '+x['access_token']}
    currency_a='A'+uuid4().hex[:2].upper();currency_b='B'+uuid4().hex[:2].upper()
    for currency,amount in [(currency_a,'125.25'),(currency_b,'40.00')]:
        result=client.post('/api/v1/transactions',headers=h,json={'kind':'income','amount':amount,'currency':currency,'occurred_at':datetime.now(timezone.utc).isoformat()});assert result.status_code==200,result.text
    with SessionLocal() as db:
        admin=User(email=f'overview-admin-{uuid4()}@test.invalid',password=password_hash.hash('strong-admin-pass'),is_admin=True,role='super_admin');db.add(admin);db.commit();db.refresh(admin);admin_token=token(admin)
    result=client.get('/api/v1/admin/overview',headers={'Authorization':'Bearer '+admin_token});assert result.status_code==200,result.text
    totals=result.json();assert totals['income_by_currency'][currency_a]=='125.25';assert totals['income_by_currency'][currency_b]=='40.00';assert 'income' not in totals

def test_password_reset_is_one_time_and_revokes_sessions(monkeypatch):
    monkeypatch.setenv('SMTP_HOST','mail.example.test');monkeypatch.setenv('SMTP_FROM','ledger@example.test');monkeypatch.setenv('PUBLIC_APP_URL','https://ledger.example.test')
    sent={};monkeypatch.setattr('app.main.send_password_reset',lambda address,link:sent.update(address=address,link=link))
    email=f'pw-{uuid4()}@test.invalid';x=client.post('/api/v1/auth/register',json={'email':email,'password':'strong-pass-old'}).json()
    response=client.post('/api/v1/auth/password-reset/request',json={'email':f'pw-{uuid4()}@test.invalid'});assert response.status_code==202
    assert client.post('/api/v1/auth/password-reset/request',json={'email':email}).status_code==202
    from urllib.parse import parse_qs,urlparse
    reset_token=parse_qs(urlparse(sent['link']).query)['token'][0]
    with SessionLocal() as db:
        row=db.scalar(select(PasswordReset).where(PasswordReset.user_id==x['user_id']));assert row is not None and row.token_hash!=reset_token
    result=client.post('/api/v1/auth/password-reset/confirm',json={'token':reset_token,'new_password':'strong-pass-new'});assert result.status_code==200,result.text
    assert client.post('/api/v1/auth/password-reset/confirm',json={'token':reset_token,'new_password':'strong-pass-new'}).status_code==400
    email=sent['address'];assert client.post('/api/v1/auth/login',json={'email':email,'password':'strong-pass-old'}).status_code==401
    assert client.post('/api/v1/auth/login',json={'email':email,'password':'strong-pass-new'}).status_code==200

def test_user_can_delete_own_account_only_after_password_confirmation():
    email=f'del-{uuid4()}@test.invalid';x=client.post('/api/v1/auth/register',json={'email':email,'password':'strong-pass-del'}).json();h={'Authorization':'Bearer '+x['access_token']}
    assert client.request('DELETE','/api/v1/auth/account',headers=h,json={'password':'wrong-password'}).status_code==400
    assert client.request('DELETE','/api/v1/auth/account',headers=h,json={'password':'strong-pass-del'}).json()['ok']
    assert client.post('/api/v1/auth/login',json={'email':email,'password':'strong-pass-del'}).status_code==401

def test_admin_financial_filters_category_report_and_audit_details():
    user=client.post('/api/v1/auth/register',json={'email':f'filter-{uuid4()}@test.invalid','password':'strong-pass-filter'}).json();headers={'Authorization':'Bearer '+user['access_token']}
    category=client.post('/api/v1/categories',headers=headers,json={'name':'Groceries','kind':'expense','color':'#228844'}).json()
    account=client.post('/api/v1/accounts',headers=headers,json={'name':'Wallet','kind':'cash','currency':'USD','opening_balance':'0.00'}).json()
    update_category=client.put('/api/v1/categories/'+category['id'],headers=headers,json={'name':'Food','kind':'expense','color':'#228844'});assert update_category.status_code==200 and update_category.json()['name']=='Food'
    update_account=client.put('/api/v1/accounts/'+account['id'],headers=headers,json={'name':'Travel wallet','kind':'cash','currency':'USD','opening_balance':'5.00'});assert update_account.status_code==200 and update_account.json()['name']=='Travel wallet'
    other=client.post('/api/v1/auth/register',json={'email':f'filter-other-{uuid4()}@test.invalid','password':'strong-pass-other'}).json();other_headers={'Authorization':'Bearer '+other['access_token']}
    assert client.put('/api/v1/accounts/'+account['id'],headers=other_headers,json={'name':'Stolen','kind':'cash','currency':'USD','opening_balance':'0'}).status_code==404
    tx_date='2024-06-15T12:00:00+00:00'
    tx=client.post('/api/v1/transactions',headers=headers,json={'kind':'expense','amount':'19.25','currency':'USD','occurred_at':tx_date,'category_id':category['id'],'account_id':account['id'],'notes':'market'});assert tx.status_code==200,tx.text
    with SessionLocal() as db:
        admin=User(email=f'filter-admin-{uuid4()}@test.invalid',password=password_hash.hash('strong-admin-filter'),is_admin=True,role='super_admin');db.add(admin);db.commit();db.refresh(admin);admin_id=admin.id;admin_token=token(admin)
    ah={'Authorization':'Bearer '+admin_token};period='start=2024-06-01T00%3A00%3A00%2B00%3A00&end=2024-07-01T00%3A00%3A00%2B00%3A00&currency=USD'
    result=client.get(f"/api/v1/admin/users/{user['user_id']}/reports/categories?{period}",headers=ah)
    assert result.status_code==200 and result.json()['categories']==[{'category_id':category['id'],'category':'Food','amount':'19.25'}]
    filtered=client.get(f"/api/v1/admin/users/{user['user_id']}/transactions?{period}&account_id={account['id']}",headers=ah)
    assert filtered.status_code==200 and [row['id'] for row in filtered.json()]==[tx.json()['id']]
    with SessionLocal() as db:
        audit=db.scalar(select(Audit).where(Audit.admin_id==admin_id,Audit.target_user==user['user_id'],Audit.action=='view_financial_data').order_by(Audit.at.desc()))
        assert audit is not None and audit.details['currency']=='USD' and audit.details['account_id']==account['id']
