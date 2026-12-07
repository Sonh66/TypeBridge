"""Measure text, Raw Input and injected flags for actual host input APIs.

No driver installation, package installation, synthetic receiver content or
replacement of the production executable. Raw Input presence is measured,
never inferred from a method name or from successful text entry.
"""
import ctypes as C
from ctypes import wintypes as W
import json
from pathlib import Path
import subprocess
import time
import winio as w
from run_dynamic import ART,ROOT,poll

OUT=ART/'keyboard-backends'
OUT.mkdir(parents=True,exist_ok=True)
path=OUT/'observations.json'
handles=Path(str(path)+'.handles')
handles.unlink(missing_ok=True)
receiver=None
results=[]


def observations():
    try:return json.loads(path.read_text(encoding='utf-8-sig'))
    except (OSError,ValueError):return None


try:
    capability=OUT/'input-injector-capability.json'
    subprocess.run([str(ART/'ProbeInputInjector.exe'),str(capability)],check=True)
    receiver=subprocess.Popen([str(ART/'RawKeyboardReceiver.exe'),str(path)],cwd=ROOT)
    poll(lambda:handles.exists())
    hwnd,edit=map(int,handles.read_text().split(','))
    for backend in ['sendinput_vk','sendinput_scan','keybd_event','winrt_vk','winrt_scan','winrt_unicode']:
        w.focus(hwnd);w.click(edit)
        w.u.SendMessageW(w.child(hwnd,'Clear raw keyboard observations'),0xf5,0,0)
        time.sleep(.15)
        outcome=OUT/(backend+'-sender.json')
        process=subprocess.run([str(ART/'KeyboardInjectionProbe.exe'),backend,str(hwnd),str(outcome)],capture_output=True,timeout=12)
        time.sleep(.3)
        sender=json.loads(outcome.read_text(encoding='utf-8-sig'))
        actual=observations()
        (OUT/(backend+'-receiver.json')).write_text(json.dumps(actual,indent=2),encoding='utf-8')
        item=dict(backend=backend,expected=sender['sample'],actual=actual['text'],text_matches=actual['text']==sender['sample'],
            raw_input_registered=actual['raw_input_registered'],raw_event_count=len(actual['raw_keyboard_events']),
            raw_nonzero_device_events=sum(e['device']!=0 for e in actual['raw_keyboard_events']),
            injected_hook_events=sum(e['injected'] for e in actual['low_level_hook_events']),
            total_hook_events=len(actual['low_level_hook_events']),hook_installed=actual['hook_installed'],hook_error=actual['hook_error'],sender_error=sender['error'],
            real_vmware_tested=False)
        results.append(item)
        print(json.dumps(item,ensure_ascii=True),flush=True)
    report=dict(scope='Actual Windows input APIs and independent Raw Input/TextBox receiver; not VMware',
        installed_driver=False,modified_system_settings=False,input_injector=json.loads(capability.read_text(encoding='utf-8-sig')),tests=results)
    (OUT/'report.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
finally:
    if receiver and receiver.poll() is None:
        w.u.PostMessageW(hwnd,16,0,0)
        try:receiver.wait(timeout=4)
        except subprocess.TimeoutExpired:receiver.terminate()
if len(results)!=6 or not all(x['text_matches'] for x in results):raise SystemExit(1)
