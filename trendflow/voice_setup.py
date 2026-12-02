"""Local masked user entry. Never prints, logs or exposes the key to Codex."""
import json
import threading
import queue
from pathlib import Path
import tkinter as tk
from tkinter import ttk,messagebox
import httpx
from .config import ROOT
from .credentials import store_elevenlabs_key,elevenlabs_key
from .service import save

def main():
    root=tk.Tk();root.title('TrendFlow — ElevenLabs 安全配置')
    root.geometry('650x380');root.resizable(False,False);root.attributes('-topmost',True)
    frame=ttk.Frame(root,padding=22);frame.pack(fill='both',expand=True)
    ttk.Label(frame,text='请在这里输入 Key；不要发到聊天中。',font=('Microsoft YaHei UI',13)).pack(anchor='w')
    ttk.Label(frame,text='仅验证额度并读取音色。不会生成语音，不会扣除合成字符。').pack(anchor='w',pady=(6,15))
    ttk.Label(frame,text='ElevenLabs API Key').pack(anchor='w')
    key=tk.StringVar();entry=ttk.Entry(frame,textvariable=key,show='●',width=75);entry.pack(fill='x',pady=5)
    ttk.Label(frame,text='验证后选择音色，也可以直接填入 Voice ID：').pack(anchor='w',pady=(10,0))
    voice=tk.StringVar();combo=ttk.Combobox(frame,textvariable=voice,width=73);combo.pack(fill='x',pady=6)
    status=tk.StringVar(value='等待本机输入。');ttk.Label(frame,textvariable=status,wraplength=590).pack(anchor='w',pady=10)
    result=queue.Queue();voices={};checked={}
    def verify():
        supplied=key.get().strip() or elevenlabs_key()
        if not supplied: status.set('请先输入 API Key。');return
        verify_btn.configure(state='disabled');status.set('正在连接 ElevenLabs 官方 API，验证账号和读取音色……')
        def work():
            try:
                with httpx.Client(timeout=30,follow_redirects=False) as client:
                    headers={'xi-api-key':supplied}
                    quota=client.get('https://api.elevenlabs.io/v1/user/subscription',headers=headers)
                    catalog=client.get('https://api.elevenlabs.io/v2/voices',headers=headers,params={'page_size':100})
                    if quota.status_code!=200 or catalog.status_code!=200:
                        result.put(('error',f'验证失败：额度接口 HTTP {quota.status_code}，音色接口 HTTP {catalog.status_code}。请检查 Key 的 User/Voices 权限。'));return
                    data=quota.json();items=catalog.json().get('voices',[])
                    result.put(('ok',supplied,data,items))
            except Exception:
                result.put(('error','无法连接 ElevenLabs 官方 API。未保存 Key，请检查网络后重试。'))
        threading.Thread(target=work,daemon=True).start()
    def poll():
        try:
            item=result.get_nowait();verify_btn.configure(state='normal')
            if item[0]=='error': status.set(item[1])
            else:
                _,supplied,quota,items=item
                checked.clear();checked.update(key=supplied,quota=quota)
                voices.clear()
                free_plan=quota.get('tier')=='free'
                for v in items:
                    if free_plan and v.get('category') in ('professional','high_quality'): continue
                    label=f"{v.get('name','Voice')} — {v['voice_id']}"
                    voices[label]=v['voice_id']
                combo['values']=list(voices)
                if voices:
                    saved_path=ROOT/'voice-settings.json'
                    saved=json.loads(saved_path.read_text(encoding='utf-8')) if saved_path.exists() else {}
                    preferred=next((label for label,vid in voices.items() if vid==saved.get('voice_id')),next(iter(voices)))
                    combo.set(preferred)
                status.set(f"验证成功，可选音色 {len(voices)} 个。已用额度 {quota.get('character_count')} / {quota.get('character_limit')}。"+('免费套餐已过滤需付费的音色库音色。' if free_plan else '请选择音色后保存。'))
        except queue.Empty: pass
        root.after(150,poll)
    def persist():
        supplied=key.get().strip() or elevenlabs_key()
        if not checked or checked.get('key')!=supplied:
            status.set('请先点击验证，再保存。');return
        selected=voices.get(voice.get(),voice.get()).strip()
        import re
        if not re.fullmatch('[A-Za-z0-9_-]+',selected): status.set('请选择或填写有效 Voice ID。');return
        try:
            store_elevenlabs_key(supplied)
            settings={'voice_id':selected,'model':'eleven_multilingual_v2','credential_store':'Windows Credential Manager','paid_synthesis_authorized':False}
            save(ROOT/'voice-settings.json',settings)
            out=ROOT/'logs/voice-setup';out.mkdir(parents=True,exist_ok=True)
            save(out/'status.json',{'configured':True,'credential_store':'Windows Credential Manager','voice_id':selected,'model':settings['model'],'quota':{k:checked['quota'].get(k) for k in ('character_count','character_limit')},'synthesis_requests':0})
            key.set('');checked.clear()
            messagebox.showinfo('TrendFlow','已保存到 Windows 凭据管理器。Key 未写入项目文件。\n默认不授权计费合成。',parent=root)
            root.destroy()
        except Exception as exc:
            code=getattr(exc,'winerror',None)
            status.set(f'安全存储失败（{type(exc).__name__}'+(f' / Windows {code}' if code else '')+'）。Key 未输出，请保留窗口联系助手修复。')
    buttons=ttk.Frame(frame);buttons.pack(fill='x',pady=8)
    verify_btn=ttk.Button(buttons,text='验证并加载音色',command=verify);verify_btn.pack(side='left')
    ttk.Button(buttons,text='保存安全配置',command=persist).pack(side='right')
    entry.focus_set();poll();root.mainloop()

if __name__=='__main__': main()
