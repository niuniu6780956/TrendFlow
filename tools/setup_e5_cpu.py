"""Download only the pinned public E5-small INT8 ONNX and tokenizer artifacts."""
import hashlib
import json
from pathlib import Path
import shutil
import subprocess

import httpx
import psutil
from trendflow.config import ROOT
from trendflow.news.semantic_config import load_semantic_settings
from trendflow.service import save,now

REPO='Xenova/multilingual-e5-small'
REVISION='761b726dd34fb83930e26aab4e9ac3899aa1fa78'
FILES={
 'onnx/model_quantized.onnx':(118308185,'f80102d3f2a1229f387d3c81909990d8945513e347b0eab049f7de3c6f98c193'),
 'tokenizer.json':(17082730,'0b44a9d7b51c3c62626640cda0e2c2f70fdacdc25bbbd68038369d14ebdf4c39')}


def digest(path):
    result=hashlib.sha256()
    with path.open('rb') as stream:
        for chunk in iter(lambda:stream.read(1024*1024),b''):result.update(chunk)
    return result.hexdigest()


def main():
    cfg=load_semantic_settings();target=cfg.model_path();target.mkdir(parents=True,exist_ok=True)
    memory=psutil.virtual_memory();disk=shutil.disk_usage(target)
    def cim(name,properties):
        command='Get-CimInstance '+name+' | Select-Object '+','.join(properties)+' | ConvertTo-Json -Compress'
        run=subprocess.run(['powershell','-NoProfile','-Command',command],capture_output=True,timeout=30)
        return json.loads(run.stdout.decode('utf-8-sig',errors='replace')) if run.returncode==0 else None
    hardware={'observed_at':now(),'memory_total_bytes':memory.total,'memory_available_bytes':memory.available,'project_disk_free_bytes':disk.free,
        'cpu_logical':psutil.cpu_count(),'cpu_physical':psutil.cpu_count(logical=False),
        'cpu':cim('Win32_Processor',['Name','NumberOfCores','NumberOfLogicalProcessors']),
        'gpu':cim('Win32_VideoController',['Name','AdapterRAM']),'requested_execution_provider':'CPUExecutionProvider'}
    (ROOT/'logs/semantic').mkdir(parents=True,exist_ok=True);save(ROOT/'logs/semantic/hardware-before.json',hardware)
    required=sum(size for file,(size,_) in FILES.items() if not (target/file).exists())
    if memory.available<cfg.min_available_memory_mb*1024**2:raise RuntimeError('Insufficient available memory; no model downloaded')
    reserve=max(2048,cfg.min_free_disk_mb) if required else cfg.min_free_disk_mb
    if disk.free-required<reserve*1024**2:raise RuntimeError('Insufficient free disk after model download reserve')
    files=[]
    with httpx.Client(timeout=httpx.Timeout(120,connect=20),follow_redirects=True) as client:
        for file,(size,sha) in FILES.items():
            path=target/file;path.parent.mkdir(parents=True,exist_ok=True)
            if not path.exists() or path.stat().st_size!=size or digest(path)!=sha:
                temporary=path.with_name(path.name+'.part');count=0
                with client.stream('GET',f'https://huggingface.co/{REPO}/resolve/{REVISION}/{file}') as response:
                    response.raise_for_status()
                    with temporary.open('wb') as stream:
                        for chunk in response.iter_bytes(1024*1024):
                            count+=len(chunk)
                            if count>size:raise RuntimeError('Model download exceeded pinned size')
                            stream.write(chunk)
                if count!=size or digest(temporary)!=sha:raise RuntimeError('Model checksum verification failed')
                temporary.replace(path)
            files.append({'file':file,'bytes':size,'sha256':sha});print(json.dumps(files[-1]),flush=True)
    # Fixed tokenizer/model data only; no repository Python code, pickle or Torch.
    manifest={'model':'intfloat/multilingual-e5-small','onnx_distribution':REPO,'revision':REVISION,'quantization':'generic ONNX INT8',
        'files':files,'embedding_dimensions':384,'pooling':'attention-mask mean pooling + L2 normalization','prefix':'query: ',
        'license':'MIT','source_url':f'https://huggingface.co/{REPO}/tree/{REVISION}','original_model_card':'https://huggingface.co/intfloat/multilingual-e5-small',
        'downloaded_at':now(),'cuda_required':False,'bge_m3_downloaded':False}
    save(target/'manifest.json',manifest)
    print(json.dumps({'hardware':hardware,'model_bytes':sum(size for size,_ in FILES.values()),'directory':str(target),'free_disk_after':shutil.disk_usage(target).free},ensure_ascii=False,indent=2))


if __name__=='__main__':main()
