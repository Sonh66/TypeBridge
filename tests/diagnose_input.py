"""Small real-UI diagnostic: fresh receiver for each case, focus trace."""
import json
from pathlib import Path
import subprocess
import time
import run_dynamic as t
import winio as w

t.PREVIEW_ONLY=True
backup=t.SETTINGS.read_bytes() if t.SETTINGS.exists() else None
reports=[]
for name,sample in [('mixed','TBTEST: 中文输入，全角标点。 café Ω 😀\n第二行\tend'),('ascii','TBTEST: Hello 123 @#$%^&*()_+-=[]{}')]:
    path=t.ART/(name+'-diagnostic.txt')
    handles=Path(str(path)+'.handles');handles.unlink(missing_ok=True)
    receiver=subprocess.Popen([str(t.ART/'Receiver.exe'),str(path)])
    app=None
    try:
        t.poll(lambda:handles.exists());hwnd,edit=map(int,handles.read_text().split(','))
        app=t.App(KeyDelay=50)
        t.set_sample(app,sample)
        t.receiver_focus(hwnd,edit)
        trace=[]
        w.hotkey()
        until=time.monotonic()+10
        while time.monotonic()<until:
            fg=w.u.GetForegroundWindow()
            state=dict(foreground=fg,window_class=w.class_name(fg) if fg else '',status=app.status())
            if not trace or state!=trace[-1]:trace.append(state)
            s=app.status()
            if s.startswith(('已停止：','已取消','未开始输入：')) or '请核对目标文字' in s:break
            time.sleep(.025)
        time.sleep(.15)
        actual=path.read_text(encoding='utf-8')
        textboxes=[h for h in w.windows(hwnd) if '.EDIT.' in w.class_name(h)]
        native=w.text(textboxes[0]) if textboxes else None
        report=dict(name=name,expected=sample.replace('\t','    '),actual=actual,native_text=native,trace=trace)
        reports.append(report);print(json.dumps(report,ensure_ascii=True),flush=True)
    finally:
        if app:app.close()
        if receiver.poll() is None:
            w.u.PostMessageW(hwnd,0x10,0,0)
            try:receiver.wait(timeout=2)
            except subprocess.TimeoutExpired:receiver.terminate()
(t.ART/'input-diagnostic.json').write_text(json.dumps(reports,ensure_ascii=False,indent=2),encoding='utf-8')
if backup is None:t.SETTINGS.unlink(missing_ok=True)
else:t.SETTINGS.write_bytes(backup)
