"""Local masked entry and user-selected voices; never log API keys."""
import json
import os
from pathlib import Path
import queue
import threading
import tkinter as tk
from tkinter import ttk, messagebox

from .config import ROOT
from .credentials import minimax_key, store_minimax_key
from .minimax_voice import MiniMaxProvider, MODELS
from .service import save
from .voice import VoiceError


def main():
    root=tk.Tk();root.title('TrendFlow — MiniMax 国内站语音配置')
    root.geometry('800x510');root.resizable(False,False);root.attributes('-topmost',True)
    frame=ttk.Frame(root,padding=20);frame.pack(fill='both',expand=True)
    ttk.Label(frame,text='MiniMax 国内站：输入 Key，然后自己选择音色',font=('Microsoft YaHei UI',13)).pack(anchor='w')
    ttk.Label(frame,text='Key 只存 Windows 凭据管理器，不发到聊天、不写入项目。加载音色不生成语音。').pack(anchor='w',pady=(8,12))
    ttk.Label(frame,text='API Key（留空可使用本机已保存的 MiniMax Key）').pack(anchor='w')
    key=tk.StringVar();ttk.Entry(frame,textvariable=key,show='●').pack(fill='x',pady=5)
    ttk.Label(frame,text='音色（验证后下拉选择，或直接粘贴 Voice ID；保留 ID 内部空格）').pack(anchor='w',pady=(8,0))
    voice=tk.StringVar();combo=ttk.Combobox(frame,textvariable=voice);combo.pack(fill='x',pady=5)
    ttk.Label(frame,text='模型').pack(anchor='w',pady=(8,0))
    model=tk.StringVar(value='speech-2.8-hd');ttk.Combobox(frame,textvariable=model,values=MODELS,state='readonly').pack(fill='x',pady=5)
    description=tk.StringVar(value='音色由你选择。尚未合成，也未切换当前配音设置。')
    ttk.Label(frame,textvariable=description,wraplength=750).pack(anchor='w',pady=8)
    status=tk.StringVar(value='等待输入。');ttk.Label(frame,textvariable=status,wraplength=750).pack(anchor='w',pady=8)
    buttons=ttk.Frame(frame);buttons.pack(fill='x',pady=8)
    events=queue.Queue();catalog={};checked={}
    def verify():
        supplied=key.get().strip() or minimax_key()
        if not supplied:status.set('请先输入 MiniMax API Key。');return
        verify_btn.configure(state='disabled');save_btn.configure(state='disabled');status.set('正在验证国内站 Key 并加载音色，不生成语音……')
        checked.clear()
        def work():
            provider=MiniMaxProvider(ROOT/'.voice-cache/minimax-preview',region='cn')
            try:events.put(('verified',supplied,provider.list_voices(api_key=supplied)))
            except VoiceError as exc:events.put(('error',str(exc)))
            except Exception:events.put(('error','加载失败，请检查网络；没有输出 Key。'))
            finally:provider.client.close()
        threading.Thread(target=work,daemon=True).start()
    def describe(_=None):
        item=catalog.get(voice.get())
        if item:
            description.set('；'.join(item.get('description') or [])+'（'+item['category']+'）')
        else:description.set('将使用你输入的 Voice ID。复刻/文生音色可能有首次使用费用；API 是否免费以你的账户权益为准。')
    combo.bind('<<ComboboxSelected>>',describe)
    def persist():
        supplied=key.get().strip() or minimax_key()
        if not checked or checked.get('key')!=supplied:status.set('请先验证当前 Key，再保存。');return
        selected=catalog.get(voice.get(),{}).get('voice_id',voice.get()).strip()
        if not selected or len(selected)>256 or any(ord(c)<32 for c in selected):status.set('请选择音色或填写有效 Voice ID。');return
        try:
            store_minimax_key(supplied)
            settings={'provider':'minimax','region':'cn','voice_id':selected,'model':model.get(),'credential_store':'Windows Credential Manager'}
            save(ROOT/'minimax-settings.json',settings)
            path=ROOT/'voice-settings.json'
            previous=json.loads(path.read_text(encoding='utf-8')) if path.exists() else {}
            previous.update(provider='minimax')
            save(path,previous)
            out=ROOT/'logs/minimax-setup';out.mkdir(parents=True,exist_ok=True)
            save(out/'status.json',dict(settings,configured=True,synthesis_requests=0,voice_count=len(catalog)))
            key.set('');checked.clear()
            messagebox.showinfo('TrendFlow','已安全保存，并将新任务配音切换为 MiniMax。\n未生成语音，原视频和配音未改动。',parent=root)
            root.destroy()
        except Exception as exc:
            code=getattr(exc,'winerror',None)
            status.set('保存失败：'+type(exc).__name__+(f' / Windows {code}' if code else '')+'。Key 未输出；请保留窗口联系助手。')
    def poll():
        try:
            item=events.get_nowait();verify_btn.configure(state='normal')
            if item[0]=='error':status.set(item[1])
            else:
                _,supplied,items=item;checked.update(key=supplied)
                catalog.clear()
                for value in items:
                    label=f"{value.get('voice_name') or value['voice_id']} — {value['voice_id']}"
                    catalog[label]=value
                combo['values']=list(catalog)
                save_btn.configure(state='normal')
                status.set(f'验证成功，读取到 {len(catalog)} 个音色。请自行选择后点“保存并切换”。本次语音合成请求为 0。')
        except queue.Empty:pass
        root.after(150,poll)
    verify_btn=ttk.Button(buttons,text='验证并加载音色',command=verify);verify_btn.pack(side='left')
    save_btn=ttk.Button(buttons,text='保存并切换',command=persist,state='disabled');save_btn.pack(side='right')
    poll();root.mainloop()


if __name__=='__main__':main()
