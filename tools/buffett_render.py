"""Run unchanged renderer, sampling real CPU/RSS while streaming 1200 frames."""
import subprocess,time,json,hashlib,os
from pathlib import Path
import psutil
from trendflow.render_bridge import host_runtime
from trendflow.mcp_client import clean_env
from trendflow.resource_gate import HeavyWorkGate

P=Path('D:/TrendFlow-Productions/Buffett-001/chapters/00-opening')
ENGINE='c928f4b44a9913643bf2999a80df07b484e4e28e19c39ea9a015c83245df1f94'
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()

def main():
 assert sha(P/'tools/render.mjs')==ENGINE,'Do not replace the verified renderer'
 assert json.loads((P/'qa/layout-review.json').read_text(encoding='utf-8'))['passed']
 # User explicitly requested an actual 30–45s MP4 sample for approval; this is
 # authorization for this opening export, never for the full documentary.
 review=P/'qa/independent/pre-export-review.json'
 assert review.exists() and json.loads(review.read_text(encoding='utf-8'))['proceed_to_sample_export']
 gate={'scope':'opening MP4 only, per explicit user staged-production request','source_hashes':{str(f.relative_to(P)):sha(f) for f in (P/'src').rglob('*') if f.is_file()},'audio_sha256':sha(P/'audio/final.wav'),'original_narration_sha256':sha(P/'audio/narration.wav'),'engine_sha256':ENGINE,'layout_sha256':sha(P/'qa/layout-review.json'),'independent_review_sha256':sha(review),'full_documentary_export_authorized':False}
 (P/'qa/pre-export-gate.json').write_text(json.dumps(gate,ensure_ascii=False,indent=2),encoding='utf-8')
 runtime=host_runtime();env=clean_env();(P/'tmp').mkdir(exist_ok=True);env['TEMP']=env['TMP']=str(P/'tmp')
 samples=[];started=time.monotonic();cpu_total=psutil.cpu_count() or 6
 with HeavyWorkGate('documentary-render'),(P/'logs/render-host.log').open('wb') as log:
  process=subprocess.Popen([runtime['node'],str(P/'tools/render.mjs'),'final'],cwd=P,env=env,stdout=log,stderr=log,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
  seen={}
  while process.poll() is None:
   rss=0;cpu=0
   try:
    for p in [psutil.Process(process.pid),*psutil.Process(process.pid).children(recursive=True)]:
     if p.pid not in seen:seen[p.pid]=p;seen[p.pid].cpu_percent(None)
     rss+=p.memory_info().rss;cpu+=seen[p.pid].cpu_percent(None)
   except (psutil.NoSuchProcess,psutil.AccessDenied):pass
   samples.append({'seconds':round(time.monotonic()-started,3),'tree_rss_bytes':rss,'tree_cpu_percent_one_core_units':cpu,'machine_cpu_percent':psutil.cpu_percent(None),'available_memory_bytes':psutil.virtual_memory().available})
   time.sleep(1)
  code=process.wait()
 assert gate['source_hashes']=={str(f.relative_to(P)):sha(f) for f in (P/'src').rglob('*') if f.is_file()}
 report={'returncode':code,'elapsed_seconds':round(time.monotonic()-started,3),'sample_interval_seconds':1,'peak_tree_rss_mib':round(max((s['tree_rss_bytes'] for s in samples),default=0)/2**20,2),'peak_tree_cpu_percent_machine_capacity':round(max((s['tree_cpu_percent_one_core_units'] for s in samples),default=0)/cpu_total,2),'peak_system_cpu_percent':max((s['machine_cpu_percent'] for s in samples),default=0),'resource_method':'Sum of sampled process-tree RSS may double count shared pages; CPU sampled, not continuous measurement; system CPU includes unrelated apps. Not a private-memory peak.','samples':samples,'engine_unchanged':sha(P/'tools/render.mjs')==ENGINE,'new_paid_requests':0}
 (P/'qa/render-resources.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
 print(json.dumps({k:v for k,v in report.items() if k!='samples'},ensure_ascii=False),flush=True)
 if code:raise SystemExit(code)

if __name__=='__main__':main()
