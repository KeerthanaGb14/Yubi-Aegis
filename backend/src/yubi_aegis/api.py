from __future__ import annotations
import json, uuid, hashlib, threading
from datetime import datetime, timezone
from typing import Annotated
from fastapi import FastAPI, HTTPException, Header, Query
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field, ConfigDict
from sqlalchemy import select, func
from .engine import SimulationEngine
from .database import SessionLocal, Simulation, ClientResult, Trade, Audit, Snapshot, Idempotency

app=FastAPI(title="Yubi Aegis API",version="3.0.0",description="Auditable multi-agent portfolio simulation and invariant verification")
simulation_lock=threading.Lock()
app.add_middleware(CORSMiddleware,allow_origins=["http://localhost:5173","http://localhost:8080"],allow_credentials=True,allow_methods=["*"],allow_headers=["*"])
class RunRequest(BaseModel):
    model_config=ConfigDict(extra="forbid")
    num_clients:int=Field(default=50,ge=1,le=1000); horizon_days:int=Field(default=504,ge=1,le=2520); seed:int=20261205; stress:bool=False

def page(query,limit,offset,db):
    total=db.scalar(select(func.count()).select_from(query.subquery())) or 0
    rows=db.scalars(query.limit(limit).offset(offset)).all()
    return {"total":total,"limit":limit,"offset":offset,"items":rows}

@app.get("/health")
def health(): return {"status":"ok","version":"3.0.0"}
def _run_simulation_impl(req:RunRequest,idempotency_key:Annotated[str|None,Header(alias="Idempotency-Key")]=None):
    key=idempotency_key or str(uuid.uuid4()); req_hash=hashlib.sha256(req.model_dump_json().encode()).hexdigest(); db=SessionLocal()
    try:
        existing=db.get(Idempotency,key)
        if existing:
            if existing.request_hash!=req_hash: raise HTTPException(409,"idempotency key reused with different request")
            sim=db.get(Simulation,existing.simulation_id); return {"simulation_id":sim.id,"status":sim.status,"idempotent_replay":True}
        sim_id=str(uuid.uuid4()); created=datetime.now(timezone.utc).isoformat()
        # Mark RUNNING first so UI can distinguish empty from unexecuted. Final data is one atomic bulk transaction.
        db.add(Simulation(id=sim_id,status="RUNNING",created_at=created,seed=req.seed,num_clients=req.num_clients,horizon_days=req.horizon_days,stress=int(req.stress),summary_json="{}")); db.add(Idempotency(key=key,simulation_id=sim_id,request_hash=req_hash)); db.commit()
    finally: db.close()
    try:
        result=SimulationEngine(req.seed).run(req.num_clients,req.horizon_days,req.stress)
        from .database import persist_result
        # idempotency row and all result rows commit atomically
        persist_result(sim_id,result)
        return {"simulation_id":sim_id,"status":result["status"],"runtime_seconds":result["runtime_seconds"],"trade_count":result["trade_count"],"invariant_checks":result["invariant_checks"]}
    except Exception as exc:
        db=SessionLocal()
        try:
            sim=db.get(Simulation,sim_id); sim.status="FAILED_INVARIANT_BREACH"; sim.summary_json=json.dumps({"error":str(exc)}); db.commit()
        finally: db.close()
        raise HTTPException(500,f"simulation failed verification: {exc}")

@app.post("/api/simulations/run",status_code=202)
def run_simulation(req:RunRequest,idempotency_key:Annotated[str|None,Header(alias="Idempotency-Key")]=None):
    if not simulation_lock.acquire(blocking=False):
        raise HTTPException(409,"another simulation is currently running; retry after it completes")
    try:
        return _run_simulation_impl(req,idempotency_key)
    finally:
        simulation_lock.release()

@app.get("/api/simulations")
def simulations(limit:int=Query(20,ge=1,le=100),offset:int=Query(0,ge=0)):
    db=SessionLocal()
    try:
        q=select(Simulation).order_by(Simulation.created_at.desc()); data=page(q,limit,offset,db)
        return {"total":data["total"],"limit":limit,"offset":offset,"items":[{"simulation_id":x.id,"status":x.status,"created_at":x.created_at,"seed":x.seed,"num_clients":x.num_clients,"horizon_days":x.horizon_days,"stress":bool(x.stress),"summary":json.loads(x.summary_json or "{}") } for x in data["items"]]}
    finally:db.close()
@app.get("/api/simulations/{simulation_id}")
def simulation_detail(simulation_id:str):
    db=SessionLocal()
    try:
        x=db.get(Simulation,simulation_id)
        if not x: raise HTTPException(404,"simulation not found")
        return {"simulation_id":x.id,"status":x.status,"created_at":x.created_at,"summary":json.loads(x.summary_json or "{}")}
    finally:db.close()
@app.get("/api/dashboard")
def dashboard():
    db=SessionLocal()
    try:
        s=db.scalars(select(Simulation).where(Simulation.status=="COMPLETED_VERIFIED").order_by(Simulation.created_at.desc()).limit(1)).first()
        if not s:return {"status":"UNEXECUTED","latest_simulation":None,"clients":0,"trades":0,"invariant_checks":0,"compliance_breaches":None,"unsuitable_executed_trades":None,"metrics":None}
        summary=json.loads(s.summary_json or "{}")
        clients=db.scalar(select(func.count()).select_from(ClientResult).where(ClientResult.simulation_id==s.id)) or 0
        trades=db.scalar(select(func.count()).select_from(Trade).where(Trade.simulation_id==s.id)) or 0
        return {"status":s.status,"latest_simulation":{"simulation_id":s.id,"created_at":s.created_at,"horizon_days":s.horizon_days,"stress":bool(s.stress)},"clients":clients,"trades":trades,"invariant_checks":summary.get("invariant_checks",0),"compliance_breaches":summary.get("compliance_breaches"),"unsuitable_executed_trades":summary.get("unsuitable_executed_trades"),"metrics":summary.get("metrics"),"runtime_seconds":summary.get("runtime_seconds")}
    finally:db.close()
@app.get("/api/metrics")
def metrics():
    d=dashboard(); return {"status":d["status"],"metrics":d["metrics"],"runtime_seconds":d.get("runtime_seconds")}
@app.get("/api/compliance")
def compliance():
    d=dashboard(); return {"status":d["status"],"compliance_breaches":d["compliance_breaches"],"unsuitable_executed_trades":d["unsuitable_executed_trades"],"verification":"ledger replay and execution-boundary revalidation" if d["status"]=="COMPLETED_VERIFIED" else None}
@app.get("/api/portfolios")
@app.get("/api/clients")
def clients(simulation_id:str|None=None,limit:int=Query(50,ge=1,le=200),offset:int=Query(0,ge=0)):
    db=SessionLocal()
    try:
        if not simulation_id:
            sim=db.scalars(select(Simulation).where(Simulation.status=="COMPLETED_VERIFIED").order_by(Simulation.created_at.desc()).limit(1)).first()
            if not sim:return {"total":0,"limit":limit,"offset":offset,"items":[]}
            simulation_id=sim.id
        q=select(ClientResult).where(ClientResult.simulation_id==simulation_id).order_by(ClientResult.client_id); data=page(q,limit,offset,db)
        return {"total":data["total"],"limit":limit,"offset":offset,"items":[json.loads(x.data_json) for x in data["items"]]}
    finally:db.close()
@app.get("/api/portfolios/{client_id}")
@app.get("/api/clients/{client_id}")
def client_detail(client_id:str,simulation_id:str|None=None):
    db=SessionLocal()
    try:
        if not simulation_id:
            sim=db.scalars(select(Simulation).where(Simulation.status=="COMPLETED_VERIFIED").order_by(Simulation.created_at.desc()).limit(1)).first()
            if not sim:raise HTTPException(404,"no completed simulation")
            simulation_id=sim.id
        x=db.get(ClientResult,f"{simulation_id}:{client_id}")
        if not x:raise HTTPException(404,"client not found")
        return json.loads(x.data_json)
    finally:db.close()
@app.get("/api/trades")
def trades(simulation_id:str|None=None,client_id:str|None=None,limit:int=Query(50,ge=1,le=200),offset:int=Query(0,ge=0)):
    db=SessionLocal()
    try:
        if not simulation_id:
            sim=db.scalars(select(Simulation).where(Simulation.status=="COMPLETED_VERIFIED").order_by(Simulation.created_at.desc()).limit(1)).first()
            if not sim:return {"total":0,"limit":limit,"offset":offset,"items":[]}
            simulation_id=sim.id
        q=select(Trade).where(Trade.simulation_id==simulation_id)
        if client_id:q=q.where(Trade.client_id==client_id)
        q=q.order_by(Trade.day,Trade.trade_id); data=page(q,limit,offset,db)
        return {"total":data["total"],"limit":limit,"offset":offset,"items":[json.loads(x.data_json) for x in data["items"]]}
    finally:db.close()
@app.get("/api/audit")
def audit(simulation_id:str|None=None,client_id:str|None=None,limit:int=Query(50,ge=1,le=200),offset:int=Query(0,ge=0)):
    db=SessionLocal()
    try:
        if not simulation_id:
            sim=db.scalars(select(Simulation).where(Simulation.status=="COMPLETED_VERIFIED").order_by(Simulation.created_at.desc()).limit(1)).first()
            if not sim:return {"total":0,"limit":limit,"offset":offset,"items":[]}
            simulation_id=sim.id
        q=select(Audit).where(Audit.simulation_id==simulation_id)
        if client_id:q=q.where(Audit.client_id==client_id)
        q=q.order_by(Audit.day,Audit.id); data=page(q,limit,offset,db)
        return {"total":data["total"],"limit":limit,"offset":offset,"items":[json.loads(x.data_json) for x in data["items"]]}
    finally:db.close()
@app.get("/api/snapshots")
def snapshots(client_id:str|None=None,simulation_id:str|None=None,limit:int=Query(100,ge=1,le=1000),offset:int=Query(0,ge=0)):
    db=SessionLocal()
    try:
        if not simulation_id:
            sim=db.scalars(select(Simulation).where(Simulation.status=="COMPLETED_VERIFIED").order_by(Simulation.created_at.desc()).limit(1)).first()
            if not sim:return {"total":0,"limit":limit,"offset":offset,"items":[]}
            simulation_id=sim.id
        q=select(Snapshot).where(Snapshot.simulation_id==simulation_id)
        if client_id:q=q.where(Snapshot.client_id==client_id)
        q=q.order_by(Snapshot.day,Snapshot.client_id); data=page(q,limit,offset,db)
        return {"total":data["total"],"limit":limit,"offset":offset,"items":[json.loads(x.data_json) for x in data["items"]]}
    finally:db.close()
