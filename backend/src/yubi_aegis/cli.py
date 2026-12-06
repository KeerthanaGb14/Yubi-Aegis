import argparse,json
from .engine import SimulationEngine

def main():
 p=argparse.ArgumentParser(description='Yubi Aegis synthetic portfolio simulation')
 p.add_argument('--clients',type=int,default=50);p.add_argument('--days',type=int,default=504);p.add_argument('--seed',type=int,default=20261205);p.add_argument('--stress',action='store_true');p.add_argument('--output',default='artifacts/summary.json');a=p.parse_args()
 r=SimulationEngine(a.seed).run(a.clients,a.days,a.stress)
 report={k:r[k] for k in ('seed','status','stress','runtime_seconds','num_clients','horizon_days','prices','metrics','invariant_status','invariant_checks','compliance_breaches','unsuitable_executed_trades','trade_count','rejected_count','clients')}
 import os;os.makedirs(os.path.dirname(a.output) or '.',exist_ok=True)
 with open(a.output,'w',encoding='utf-8') as f:json.dump(report,f,indent=2,default=str)
 print(json.dumps({k:report[k] for k in ('status','runtime_seconds','num_clients','horizon_days','trade_count','rejected_count','invariant_checks','compliance_breaches','unsuitable_executed_trades','metrics')},indent=2))
 print(f'Report: {a.output}')
if __name__=='__main__':main()
