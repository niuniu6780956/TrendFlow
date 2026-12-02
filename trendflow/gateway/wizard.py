"""Chinese terminal UI over the existing provider/model commands and live runner."""
import argparse
import asyncio
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import uuid
from ..config import ROOT
from .cli import run as cli_run
from .config import Registry
from .live import LiveRunner, TEXT_TESTS, LABELS, ALIASES, generate_report
from .security import GatewayError

PROTOCOLS = {'OpenAI Chat Completions': 'chat', 'OpenAI Responses': 'responses',
             'Anthropic Messages': 'anthropic', 'Gemini Native': 'gemini', 'Custom Endpoint': 'custom'}


class Wizard:
    def __init__(self, config_dir=None, report_dir=None, *, ask=input, emit=print):
        self.config_dir = Path(config_dir or ROOT / 'config')
        self.report_dir = Path(report_dir or ROOT / 'reports/model-gateway-v055a1')
        self.ask = ask; self.emit = emit

    def choose(self, title, options):
        options = list(options)
        self.emit('\n' + title)
        for i, label in enumerate(options, 1): self.emit(f'{i}. {label}')
        while True:
            answer = self.ask('输入序号（回车返回）：').strip()
            if not answer: return None
            if answer.isdigit() and 1 <= int(answer) <= len(options): return options[int(answer) - 1]
            self.emit('请输入列表中的序号。')

    def field(self, title, default='', required=False):
        value = self.ask(title + (f' [{default}]' if default else '') + '：').strip() or default
        if required and not value: raise ValueError('required_field')
        return value

    def command(self, group, action, **kwargs):
        return asyncio.run(cli_run(SimpleNamespace(action=group, gateway_action=action, config_dir=str(self.config_dir), **kwargs)))

    def save_object(self, group, action, value):
        # Reuse CLI validation, reference guards, and persistence. Never stage API keys.
        from .security import nonsecret
        nonsecret(value)
        with tempfile.TemporaryDirectory(prefix='trendflow-config-') as directory:
            path = Path(directory) / 'non-sensitive.json'
            path.write_text(json.dumps(value, ensure_ascii=False), encoding='utf-8')
            return self.command(group, action, file=str(path))

    def show(self, value): self.emit(json.dumps(value, ensure_ascii=False, indent=2))

    def provider_form(self, old=None):
        old = old or {}; value = dict(old)
        value['id'] = old.get('id') or 'relay_' + uuid.uuid4().hex[:8]
        value['alias'] = self.field('服务商/中转站名称', old.get('alias', ''), True)
        value['base_url'] = self.field('Base URL（不要包含密钥或查询参数）', old.get('base_url', ''), True)
        protocol = self.choose('选择默认协议（不能按模型名推断）', PROTOCOLS)
        if not protocol: return None
        value['protocol'] = PROTOCOLS[protocol]
        auths = {'Bearer': 'bearer', 'x-api-key': 'x-api-key', 'x-goog-api-key': 'x-goog-api-key',
                 'Gemini 查询 key': 'query', '自定义安全认证 Header': 'header', '无认证': 'none'}
        auth = self.choose('选择认证方式', auths)
        if not auth: return None
        value['auth'] = {'mode': auths[auth]}
        if auths[auth] == 'header':
            value['auth']['header'] = self.field('认证头名称（头值只从凭据库读取）', required=True)
            value['auth']['prefix'] = self.ask('可选头值前缀（例如 Token 后含空格；回车留空）：')
        if value['protocol'] == 'custom':
            value['endpoint'] = self.field('完整请求 Endpoint', old.get('endpoint') or '', True)
            value['custom'] = json.loads(self.field('受控 custom 映射 JSON', json.dumps(old.get('custom', {'response_text_path': 'text'}))))
        if value['protocol'] == 'anthropic':
            version = self.field('anthropic-version', old.get('headers', {}).get('anthropic-version', '2023-06-01'))
            value['headers'] = dict(old.get('headers', {}), **{'anthropic-version': version})
        return value

    def add_provider(self):
        value = self.provider_form()
        if not value: return
        self.show(self.save_object('provider', 'add', value))
        if value['auth']['mode'] != 'none' and self.ask('现在隐藏输入 API Key？输入 是 确认：').strip() == '是':
            self.show(self.command('provider', 'credential', id=value['id']))
        if self.ask('是否获取模型列表？仅 GET，不做推理探测。输入 是：').strip() == '是':
            self.discover(value['id'])

    def select_provider(self):
        rows = self.command('provider', 'list')
        labels = {f"{r['alias'] or r['id']} ({r['id']})": r['id'] for r in rows}
        if not rows: self.emit('尚未配置供应商，请先添加中转站。'); return None
        selected = self.choose('选择供应商', labels)
        return labels.get(selected)

    def discover(self, ident=None):
        ident = ident or self.select_provider()
        if not ident: return []
        self.emit('获取模型列表；成功只代表模型被列出，不代表推理通过。')
        rows = self.command('provider', 'discover', id=ident); self.show(rows)
        return rows

    def add_model(self):
        ident = self.select_provider()
        if not ident: return
        alias = self.choose('选择稳定业务别名', ALIASES + ('其他本地别名',))
        if not alias: return
        if alias == '其他本地别名': alias = self.field('本地别名', required=True)
        if alias == 'existing_codex': raise ValueError('reserved_executor_binding')
        registry = Registry(self.config_dir); old = registry.models.get(alias)
        if old and self.ask('该别名已存在。替换其接入配置？输入 是：').strip() != '是': return
        models = []
        if self.ask('自动获取并选择模型列表？输入 是；回车手动输入：').strip() == '是': models = self.discover(ident)
        model_id = None
        if models:
            choices = {f"{r['display_name']} | ID={r['model_id']}": r['model_id'] for r in models}
            selected = self.choose('选择实际模型（回车改为手动添加）', choices)
            model_id = choices.get(selected)
        model_id = model_id or self.field('输入实际 Model ID（不能用本地别名替代）', required=True)
        selected = self.choose('选择该模型请求协议', ('继承供应商默认',) + tuple(PROTOCOLS))
        if not selected: return
        value = {'alias': alias, 'provider': ident, 'model_id': model_id, 'display_name': model_id,
                 'protocol': None if selected == '继承供应商默认' else PROTOCOLS[selected]}
        protocol = value['protocol'] or registry.providers[ident].protocol
        if protocol == 'chat':
            token = self.choose('Token 字段（按服务商实际协议选择）', ('max_completion_tokens', 'max_tokens'))
            if not token: return
            value['chat_token_field'] = token
        if protocol == 'anthropic' or self.ask('接口无原生 Schema？显式启用提示词 JSON 模式请输入 是，否则回车：').strip() == '是':
            value['prompt_json'] = self.ask('启用提示词 JSON 并本地校验？输入 是：').strip() == '是'
        self.show(self.save_object('model', 'edit' if old else 'add', value))
        self.emit('已保存实际 Model ID；尚未进行收费推理。')

    def manage(self):
        group = self.choose('修改或删除配置', ('供应商', '模型'))
        if not group: return
        group = 'provider' if group == '供应商' else 'model'
        rows = self.command(group, 'list'); key = 'id' if group == 'provider' else 'alias'
        by_id = {r[key]: r for r in rows}; selected = self.choose('选择配置', by_id)
        if not selected: return
        action = self.choose('操作', ('编辑', '删除', '更新隐藏凭据', '供应商启用/禁用') if group == 'provider' else ('编辑', '删除', '更新隐藏凭据'))
        if action == '删除':
            if self.ask('仅删除配置，保留共享凭据。输入 删除 确认：').strip() == '删除': self.show(self.command(group, 'remove', id=selected))
        elif action == '更新隐藏凭据': self.show(self.command(group, 'credential', id=selected))
        elif action == '供应商启用/禁用':
            row = by_id[selected]; row['enabled'] = not row['enabled']; self.show(self.save_object(group, 'edit', row))
        elif action == '编辑':
            if group == 'provider': value = self.provider_form(by_id[selected])
            else:
                value = dict(by_id[selected]); self.show(value)
                value['model_id'] = self.field('实际 Model ID', value['model_id'], True)
                value['provider'] = self.select_provider() or value['provider']
                p = self.choose('请求协议', ('继承供应商默认',) + tuple(PROTOCOLS))
                if not p: return
                value['protocol'] = None if p == '继承供应商默认' else PROTOCOLS[p]
                for field in ('endpoint', 'stream_endpoint'):
                    answer = self.field(field + '（输入 - 清空）', value.get(field) or '')
                    value[field] = None if answer == '-' or not answer else answer
                value['prompt_json'] = self.ask('提示词 JSON 模式？输入 是 启用，回车关闭：').strip() == '是'
                token = self.choose('Chat Token 字段', ('max_completion_tokens', 'max_tokens'))
                if token: value['chat_token_field'] = token
            if value: self.show(self.save_object(group, 'edit', value))

    def authorize(self, plan):
        self.emit('\n即将进行真实测试（不会自动重试）：')
        self.show(plan)
        self.emit('预计 1 次推理；输入 Token/媒体另计费；费用未知，请确认服务商价格。结果将脱敏保存在本地报告。')
        return self.ask('本项授权请输入 同意（其他输入均不发送）：').strip() == '同意'

    def tests(self, media=False):
        registry = Registry(self.config_dir)
        selected = self.choose('选择实际模型接入实例', registry.models)
        if not selected: return
        kinds = ('images', 'audio', 'video', 'video_timestamps') if media else TEXT_TESTS
        choices = {LABELS[k]: k for k in kinds}; choices['依次测试以上各项（仍逐项授权）'] = None
        selected_test = self.choose('选择测试', choices)
        if not selected_test: return
        kinds = kinds if choices[selected_test] is None else (choices[selected_test],)
        runner = LiveRunner(registry, self.report_dir)
        for kind in kinds:
            fixture = None
            if media:
                from .media import load_fixture
                fixture = load_fixture(self.report_dir / 'fixtures', kind)
            self.show(asyncio.run(runner.test(selected, kind, self.authorize, fixture=fixture)))
            generate_report(registry, self.report_dir)

    def status(self):
        registry = Registry(self.config_dir)
        self.show(generate_report(registry, self.report_dir)['models'])
        for alias in registry.models: self.show(self.command('model', 'capabilities', id=alias))
        self.emit('existing_codex：保留原执行器，运行时绑定；没有改动认证/WSL2。MiniMax 原配置保留。')
        self.emit('报告：' + str(self.report_dir / 'report.md'))

    def run(self):
        self.emit('TrendFlow V0.5.5-A.1 中文模型配置向导\n密钥只在本地隐藏输入，禁止粘贴到聊天或配置文件。')
        self.emit('不自动协议探测；每项真实测试必须单独授权。回车返回上一级，Ctrl+C 返回主菜单。')
        while True:
            try:
                action = self.choose('主菜单', ('添加中转站', '获取模型列表', '选择/手动添加实际模型', '修改或删除配置',
                                                '单项连接及文本测试', '生成合法短媒体夹具（本地，无上传）', '多模态专项测试',
                                                '查看能力、连接状态及更新报告', '退出'))
                if action in (None, '退出'): break
                if action == '添加中转站': self.add_provider()
                elif action == '获取模型列表': self.discover()
                elif action == '选择/手动添加实际模型': self.add_model()
                elif action == '修改或删除配置': self.manage()
                elif action == '单项连接及文本测试': self.tests()
                elif action == '生成合法短媒体夹具（本地，无上传）':
                    from .media import create_fixtures
                    self.show(create_fixtures(self.report_dir / 'fixtures'))
                    self.emit('请先在文件夹中查看图片、试听录音、播放完整视频，确认期望结果再授权上传。')
                elif action == '多模态专项测试': self.tests(media=True)
                else: self.status()
            except EOFError: break
            except KeyboardInterrupt: self.emit('\n操作已取消；已发出的请求可能产生费用，请查看报告后再决定是否重试。')
            except GatewayError as exc:
                if exc.diagnostic['category'] in ('invalid_stored_credential_reenter', 'invalid_credential'):
                    self.emit('已保存的凭据含无效字符。请选择“修改或删除配置 → 供应商 → 更新隐藏凭据”，重新粘贴实际 API Key。')
                self.show(exc.diagnostic)
            except Exception: self.emit('操作未完成。请检查非敏感配置、实际模型 ID 或本地运行依赖；未输出原始异常以保护密钥。')
        generate_report(Registry(self.config_dir), self.report_dir)
        self.emit('已保存配置与当前报告；尚未授权的项目不会自动执行。')


def main():
    parser = argparse.ArgumentParser(description='TrendFlow 中文模型配置向导')
    parser.add_argument('--config-dir', default=str(ROOT / 'config'))
    parser.add_argument('--report-dir', default=str(ROOT / 'reports/model-gateway-v055a1'))
    args = parser.parse_args(); Wizard(args.config_dir, args.report_dir).run()


if __name__ == '__main__': main()
