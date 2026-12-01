from datetime import datetime, timezone
from decimal import Decimal
from uuid import uuid4
from fastapi.testclient import TestClient
from app.main import app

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
    first=client.post('/api/v1/auth/refresh',params={'refresh_token':x['refresh_token']})
    assert first.status_code==200
    replay=client.post('/api/v1/auth/refresh',params={'refresh_token':x['refresh_token']})
    assert replay.status_code==401
