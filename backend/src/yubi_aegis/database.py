import os, json
from pathlib import Path
from sqlalchemy import create_engine, String, Integer, Float, Text, UniqueConstraint, Index, select
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, sessionmaker
from sqlalchemy.exc import IntegrityError

PROJECT_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_DB_PATH = PROJECT_ROOT / "data" / "yubi_aegis.db"
DB_URL=os.getenv("DATABASE_URL", f"sqlite:///{DEFAULT_DB_PATH.as_posix()}")
if DB_URL.startswith("sqlite:///") and not DB_URL.startswith("sqlite:////"):
    db_path=DB_URL.removeprefix("sqlite:///")
    os.makedirs(os.path.dirname(db_path) or ".",exist_ok=True)
elif DB_URL.startswith("sqlite:////"):
    absolute_db_path="/"+DB_URL.removeprefix("sqlite:////")
    os.makedirs(os.path.dirname(absolute_db_path) or "/",exist_ok=True)
connect_args={"check_same_thread":False,"timeout":5} if DB_URL.startswith("sqlite") else {}
engine=create_engine(DB_URL,connect_args=connect_args,pool_pre_ping=True)
if DB_URL.startswith("sqlite"):
    from sqlalchemy import event
    @event.listens_for(engine,"connect")
    def sqlite_pragmas(dbapi_conn, _):
        cur=dbapi_conn.cursor(); cur.execute("PRAGMA journal_mode=WAL"); cur.execute("PRAGMA busy_timeout=5000"); cur.execute("PRAGMA foreign_keys=ON"); cur.close()
SessionLocal=sessionmaker(bind=engine,expire_on_commit=False)
class Base(DeclarativeBase): pass
class Simulation(Base):
    __tablename__="simulations"
    id:Mapped[str]=mapped_column(String(64),primary_key=True); status:Mapped[str]=mapped_column(String(40),index=True); created_at:Mapped[str]=mapped_column(String(40)); seed:Mapped[int]=mapped_column(Integer); num_clients:Mapped[int]=mapped_column(Integer); horizon_days:Mapped[int]=mapped_column(Integer); stress:Mapped[int]=mapped_column(Integer); summary_json:Mapped[str]=mapped_column(Text)
class ClientResult(Base):
    __tablename__="client_results"
    id:Mapped[str]=mapped_column(String(160),primary_key=True); simulation_id:Mapped[str]=mapped_column(String(64),index=True); client_id:Mapped[str]=mapped_column(String(32)); data_json:Mapped[str]=mapped_column(Text)
    __table_args__=(Index("ix_client_sim_client","simulation_id","client_id"),)
class Trade(Base):
    __tablename__="trades"
    trade_id:Mapped[str]=mapped_column(String(160),primary_key=True); simulation_id:Mapped[str]=mapped_column(String(64),index=True); client_id:Mapped[str]=mapped_column(String(32)); day:Mapped[int]=mapped_column(Integer); data_json:Mapped[str]=mapped_column(Text)
    __table_args__=(Index("ix_trade_sim_client_day","simulation_id","client_id","day"),)
class Audit(Base):
    __tablename__="audit_records"
    id:Mapped[str]=mapped_column(String(160),primary_key=True); simulation_id:Mapped[str]=mapped_column(String(64),index=True); client_id:Mapped[str]=mapped_column(String(32)); day:Mapped[int]=mapped_column(Integer); data_json:Mapped[str]=mapped_column(Text)
    __table_args__=(Index("ix_audit_sim_client_day","simulation_id","client_id","day"),)
class Snapshot(Base):
    __tablename__="portfolio_snapshots"
    id:Mapped[str]=mapped_column(String(160),primary_key=True); simulation_id:Mapped[str]=mapped_column(String(64),index=True); client_id:Mapped[str]=mapped_column(String(32)); day:Mapped[int]=mapped_column(Integer); data_json:Mapped[str]=mapped_column(Text)
    __table_args__=(Index("ix_snapshot_sim_client_day","simulation_id","client_id","day"),)
class LedgerRecord(Base):
    __tablename__="ledger_events"
    id:Mapped[str]=mapped_column(String(180),primary_key=True); simulation_id:Mapped[str]=mapped_column(String(64),index=True); client_id:Mapped[str]=mapped_column(String(32)); sequence:Mapped[int]=mapped_column(Integer); data_json:Mapped[str]=mapped_column(Text)
    __table_args__=(Index("ix_ledger_sim_client_sequence","simulation_id","client_id","sequence"),)
class Idempotency(Base):
    __tablename__="idempotency_keys"
    key:Mapped[str]=mapped_column(String(200),primary_key=True); simulation_id:Mapped[str]=mapped_column(String(64),unique=True); request_hash:Mapped[str]=mapped_column(String(64))

Base.metadata.create_all(engine)

def persist_result(sim_id:str,result:dict):
    db=SessionLocal()
    try:
        sim=db.get(Simulation,sim_id)
        if sim is None: raise RuntimeError("RUNNING simulation record disappeared")
        sim.status=result["status"]; sim.summary_json=json.dumps({k:v for k,v in result.items() if k not in {"clients","trades","audit_messages","ledger_events","daily_snapshots","rejections"}},default=str)
        db.bulk_insert_mappings(ClientResult,[{"id":f"{sim_id}:{x['client_id']}","simulation_id":sim_id,"client_id":x["client_id"],"data_json":json.dumps(x,default=str)} for x in result["clients"]])
        db.bulk_insert_mappings(Trade,[{"trade_id":f"{sim_id}:{x['trade_id']}","simulation_id":sim_id,"client_id":x["client_id"],"day":x["day"],"data_json":json.dumps(x,default=str)} for x in result["trades"]])
        db.bulk_insert_mappings(Audit,[{"id":f"{sim_id}:{i}","simulation_id":sim_id,"client_id":x["client_id"],"day":x["day"],"data_json":json.dumps(x,default=str)} for i,x in enumerate(result["audit_messages"])])
        db.bulk_insert_mappings(Snapshot,[{"id":f"{sim_id}:{x['client_id']}:{x['day']}","simulation_id":sim_id,"client_id":x["client_id"],"day":x["day"],"data_json":json.dumps(x,default=str)} for x in result["daily_snapshots"]])
        db.bulk_insert_mappings(LedgerRecord,[{"id":f"{sim_id}:{x['client_id']}:{x['sequence']}","simulation_id":sim_id,"client_id":x["client_id"],"sequence":x["sequence"],"data_json":json.dumps(x,default=str)} for x in result["ledger_events"]])
        db.flush()
        # Independent replay over the persisted ledger rows, not the live engine state.
        for client in result["clients"]:
            cash=__import__('decimal').Decimal(str(client["initial_capital"]))
            holdings={"EQUITY":__import__('decimal').Decimal("0"),"DEBT":__import__('decimal').Decimal("0"),"GOLD":__import__('decimal').Decimal("0")}
            rows=db.scalars(select(LedgerRecord).where(LedgerRecord.simulation_id==sim_id,LedgerRecord.client_id==client["client_id"]).order_by(LedgerRecord.sequence)).all()
            expected=1
            for row in rows:
                event=json.loads(row.data_json)
                if row.sequence!=expected: raise RuntimeError(f"persisted ledger sequence gap for {client['client_id']}")
                expected+=1
                if event["profile_hash"]!=client["profile_hash"]: raise RuntimeError("persisted ledger profile hash mismatch")
                holdings[event["asset"]]+=__import__('decimal').Decimal(event["quantity"])
                cash+=__import__('decimal').Decimal(event["cash_delta"])
            if cash<0: raise RuntimeError(f"persisted ledger has negative cash for {client['client_id']}")
            if cash.quantize(__import__('decimal').Decimal("0.01"))!=__import__('decimal').Decimal(str(client["cash"])).quantize(__import__('decimal').Decimal("0.01")):
                raise RuntimeError(f"persisted ledger cash reconciliation failed for {client['client_id']}")
            for asset in holdings:
                if holdings[asset]<0: raise RuntimeError(f"persisted ledger has negative {asset} units")
                if asset in client.get("restricted_assets",[]) and holdings[asset]!=0: raise RuntimeError(f"persisted ledger contains restricted asset {asset}")
                if holdings[asset].quantize(__import__('decimal').Decimal("0.000001"))!=__import__('decimal').Decimal(str(client["holdings"][asset])).quantize(__import__('decimal').Decimal("0.000001")):
                    raise RuntimeError(f"persisted ledger holdings reconciliation failed for {client['client_id']}:{asset}")
            trade_rows=db.scalars(select(Trade).where(Trade.simulation_id==sim_id,Trade.client_id==client["client_id"])).all()
            trade_data=[json.loads(row.data_json) for row in trade_rows]
            ledger_trade_ids=[json.loads(row.data_json).get("trade_id") for row in rows]
            persisted_trade_ids=[item.get("trade_id") for item in trade_data]
            if len(ledger_trade_ids)!=len(set(ledger_trade_ids)) or set(ledger_trade_ids)!=set(persisted_trade_ids): raise RuntimeError("persisted trade IDs do not match ledger IDs")
            if any(not item.get("compliance_passed") or not item.get("suitability_passed") for item in trade_data): raise RuntimeError("persisted executed trade lacks both approvals")
        db.commit()
    except Exception:
        db.rollback(); raise
    finally: db.close()
