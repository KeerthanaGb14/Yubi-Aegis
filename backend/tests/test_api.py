import os
from fastapi.testclient import TestClient
from yubi_aegis.api import app

client=TestClient(app)
def test_health_and_unexecuted_status():
    assert client.get('/health').json()['status']=='ok'
    assert client.get('/api/compliance').status_code==200

def test_api_bounds():
    assert client.post('/api/simulations/run',json={'num_clients':0,'horizon_days':10}).status_code==422
    assert client.post('/api/simulations/run',json={'num_clients':2,'horizon_days':2521}).status_code==422

def test_run_idempotency_and_persistence():
    import uuid
    key='test-idempotency-api-'+str(uuid.uuid4()); payload={'num_clients':2,'horizon_days':10,'seed':88,'stress':False}
    r=client.post('/api/simulations/run',json=payload,headers={'Idempotency-Key':key})
    assert r.status_code==202, r.text
    sim=r.json()['simulation_id']; assert r.json()['status']=='COMPLETED_VERIFIED'
    again=client.post('/api/simulations/run',json=payload,headers={'Idempotency-Key':key})
    assert again.status_code==202 and again.json()['simulation_id']==sim and again.json()['idempotent_replay']
    assert client.get('/api/simulations/'+sim).json()['status']=='COMPLETED_VERIFIED'
    assert client.get('/api/clients?simulation_id='+sim).json()['total']==2
    assert client.get('/api/snapshots?simulation_id='+sim+'&limit=100').json()['total']==20
    assert client.get('/api/dashboard').json()['status']=='COMPLETED_VERIFIED'

def test_idempotency_key_payload_conflict():
    import uuid
    key='conflict-'+str(uuid.uuid4())
    first=client.post('/api/simulations/run',json={'num_clients':1,'horizon_days':2,'seed':5},headers={'Idempotency-Key':key})
    assert first.status_code==202
    second=client.post('/api/simulations/run',json={'num_clients':1,'horizon_days':3,'seed':5},headers={'Idempotency-Key':key})
    assert second.status_code==409
