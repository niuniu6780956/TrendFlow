"""Generate local-only connection/capability reports. Never sends model requests."""
import argparse
import json
from datetime import datetime, timezone
from pathlib import Path
from trendflow.gateway import Registry, HTTPModelProvider
from trendflow.gateway.config import atomic_json
from trendflow.gateway.types import CAPABILITIES


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--config-dir', default='config')
    p.add_argument('--output-dir', default='docs/gateway-acceptance')
    args = p.parse_args(); registry = Registry(args.config_dir)
    rows = [HTTPModelProvider(registry, alias).capabilities() for alias in registry.models]
    report = {'generated_at': datetime.now(timezone.utc).isoformat(), 'inspection': 'local_configuration_only',
              'network_requests_sent': 0, 'providers_configured': len(registry.providers),
              'models_configured': len(registry.models), 'models': rows,
              'real_interface_acceptance': 'not_configured' if not rows else 'inspect_per_model_observations',
              'families': {name: 'not_configured_no_real_validation' if not rows else 'see_explicit_model_instances_no_name_inference' for name in ('Claude', 'Gemini', 'GPT', 'DeepSeek', 'YuCloud')},
              'codex': 'existing_executor_preserved; gateway wrapper tested offline; no live run',
              'minimax': 'existing_voice_service_preserved; no live paid voice run',
              'unknown_statistics': 'null; capability unknown means no dedicated successful verification'}
    out = Path(args.output_dir); out.mkdir(parents=True, exist_ok=True)
    atomic_json(out / 'connections.json', report)
    lines = ['# 模型能力矩阵', '', '本报告仅检查本地配置，不发送请求。协议支持不等于供应商模型实测支持。', '',
             '| 本地别名 | 实际模型 ID | 服务商 | 协议 | 最近状态 |', '|---|---|---|---|---|']
    def cell(s): return str(s).replace('|', '\\|').replace('\n', ' ')
    for row in rows: lines.append('| ' + ' | '.join(cell(v) for v in (row['alias'], row['model_id'], row['provider'], row['protocol'], row['last_connection']['status'])) + ' |')
    if not rows: lines.append('| 未配置 | 未配置 | 未配置 | 未配置 | 未进行真实接口验收 |')
    lines += ['', '| 能力 | 声明支持 | 专项实测 |', '|---|---|---|']
    for cap in CAPABILITIES:
        if not rows: lines.append(f'| {cap} | unknown | unknown |')
        else:
            for row in rows: lines.append(f"| {cell(row['alias'])}: {cap} | {cell(row['declared'].get(cap, 'unknown'))} | {cell(row['tested'][cap])} |")
    (out / 'capabilities.md').write_text('\n'.join(lines) + '\n', encoding='utf-8')
    print(json.dumps({'report_directory': str(out), 'models': len(rows), 'network_requests_sent': 0}))


if __name__ == '__main__': main()
