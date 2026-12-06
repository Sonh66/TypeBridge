"""Reconstruct recorded feature states; never claim original lost builds.

v1.2 preserves an actual pre-Chinese-change workspace/executable snapshot.
v1.0 and v1.1 are explicitly marked reconstructions made today.
"""
from pathlib import Path
import shutil

ROOT=Path(__file__).resolve().parent.parent
BASE=ROOT/'.release-work/snapshots/v1.2'
OUT=ROOT/'.release-work/snapshots'


def text(path):return path.read_text(encoding='utf-8-sig')
def write(path,value):
    path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text(value,encoding='utf-8')


def replace(value,old,new):
    if old not in value:raise RuntimeError('Reconstruction context missing: '+old[:100])
    return value.replace(old,new)


def copy_base(destination,tests=False):
    if destination.exists():raise RuntimeError('Refusing to overwrite '+str(destination))
    destination.mkdir(parents=True)
    for name in ['src','THIRD_PARTY']+(['tests'] if tests else []):
        shutil.copytree(BASE/name,destination/name,ignore=shutil.ignore_patterns('artifacts','__pycache__','*.exe'))
    for name in ['.gitignore','app.manifest','build.ps1']:
        shutil.copy2(BASE/name,destination/name)


def add_version(path,version):
    write(path/'src/VersionInfo.cs','using System.Reflection;\n[assembly: AssemblyTitle("TypeBridge")]\n[assembly: AssemblyVersion("'+version+'.0")]\n[assembly: AssemblyFileVersion("'+version+'.0")]\n')


auto=OUT/'v1.1.0'
copy_base(auto,tests=True)
profile=text(auto/'src/TargetProfile.cs')
profile=replace(profile,'else if(p=="vncviewer"||p=="tvnviewer"||p=="vncviewer64"||p=="uvnc"||p=="ultravnc"||p=="turbovnc")\n                return new TargetProfile { Name="VNC（逐层按键转发）",IsConsole=true,MinimumDelayMs=50,KeyHoldMs=20 };','else if(p=="vncviewer"||p=="tvnviewer"||p=="vncviewer64"||p=="uvnc"||p=="ultravnc"||p=="turbovnc") name="VNC";')
profile=replace(profile,'Name="网页虚拟机控制台（逐层按键转发）",IsConsole=true,MinimumDelayMs=50,KeyHoldMs=20','Name="网页虚拟机控制台",IsConsole=true,MinimumDelayMs=30,KeyHoldMs=10')
write(auto/'src/TargetProfile.cs',profile)
main=text(auto/'src/MainForm.cs').replace('自动识别目标。VNC 内再开虚拟机时，请先点入最内层输入框；保留换行会按回车。','自动识别目标。虚拟机需先点入内部输入框；保留换行会按回车。')
write(auto/'src/MainForm.cs',main)
tests=text(auto/'tests/AutoRoutingTests.cs')
begin=tests.index('        Test("vnc_conservative_timing_without_inner_vm_detection"')
end=tests.index('        Test("local_mixed_unicode_auto"',begin)
write(auto/'tests/AutoRoutingTests.cs',tests[:begin]+tests[end:])
for name in ['run_nested_dynamic.py','nested_key_relay.py','UnicodeTransportProbe.cs','probe_unicode_transport.py']:
    (auto/'tests'/name).unlink(missing_ok=True)
write(auto/'README.md','# TypeBridge 1.1.0 — 历史功能重建\n\n按修改记录重建的自动识别版本，原始旧构建未保存，附件为现在重新编译的构建。不是原始历史二进制，不保证源码逐字节一致。\n\n支持剪贴板/预览、自动区分普通窗口与已识别控制台、扫描码输入、倒计时、Esc 停止与宿主输入法恢复。本机中文使用 Unicode，控制台中文仍主动拒绝。\n\n编译：`powershell -ExecutionPolicy Bypass -File build.ps1`。实际虚拟机兼容性未经此重建版实测，不建议替代最新版本。\n')
write(auto/'VALIDATION.md','# 验证范围\n\n历史功能重建，原始构建丢失。仅本次重新编译及生产识别/事件计划检查；不把这些检查写成实际远端 Windows 或 VMware 测试。\n')
add_version(auto,'1.1.0')

manual=OUT/'v1.0.0'
copy_base(manual)
engine=text(auto/'src/TypingEngine.cs')
engine=replace(engine,'    public sealed class TypingOptions','    public enum InputMode { Physical, Unicode }\n    public sealed class TypingOptions')
engine=replace(engine,'        public int KeyDelayMs=25;','        public InputMode Mode;\n        public int KeyDelayMs=25;')
engine=replace(engine,'Plan(string text,TargetProfile profile,','Plan(string text,TypingOptions options,')
engine=replace(engine,'if(profile.IsConsole && mapped!=-1','if(options.Mode==InputMode.Physical && mapped!=-1')
start=engine.index('                        if(profile.IsConsole) throw new InvalidOperationException(')
end=engine.index('\n',start)
engine=engine[:start]+'                        if(options.Mode==InputMode.Physical) throw new InvalidOperationException("VNC 按键模式无法映射字符 U+"+((int)c).ToString("X4")+"，整段未发送。可在本机尝试 Unicode 模式。");'+engine[end:]
engine=engine.replace('Native.Scan(0x38,','Native.Key(0xA5,0x38,').replace('Native.Scan(0x2A,','Native.Key(0xA0,0x2A,').replace('Native.Scan(scan,','Native.Key(vk,scan,')
engine=replace(engine,'                TargetProfile profile=TargetProfile.Inspect(target); result.TargetKind=profile.Name;\n','')
engine=replace(engine,'Plan(normalized,profile,','Plan(normalized,options,')
engine=replace(engine,'                if(profile.IsConsole) ime=ImeScope.Prepare(target);\n','')
engine=replace(engine,'SendStroke(stroke,profile.KeyHoldMs,','SendStroke(stroke,0,')
engine=replace(engine,'Math.Max(options.KeyDelayMs,profile.MinimumDelayMs)','options.KeyDelayMs')
write(manual/'src/TypingEngine.cs',engine)
for path in [manual/'src/TargetProfile.cs']:
    path.unlink(missing_ok=True)
main=text(auto/'src/MainForm.cs')
main=replace(main,'public int Source,Hotkey,','public int Mode,Source,Hotkey,')
main=replace(main,'source=new ComboBox(), hotkey=new ComboBox()','source=new ComboBox(), mode=new ComboBox(), hotkey=new ComboBox()')
line='            row1.Controls.Add(new Label { Text="自动识别目标",AutoSize=true,Padding=new Padding(0,6,20,0) });'
replacement='''            mode.Name="Mode"; mode.DropDownStyle=ComboBoxStyle.DropDownList; mode.Width=255;
            mode.Items.AddRange(new object[]{"VNC 按键模式","Unicode 文字模式"});
            mode.SelectedIndexChanged+=delegate { UpdateHint(); SaveSettings(); };
            row1.Controls.Add(mode);'''
main=replace(main,line,replacement)
main=replace(main,'private void UpdateHint() { hint.Text="自动识别目标。虚拟机需先点入内部输入框；保留换行会按回车。"; }','private void UpdateHint() { hint.Text=mode.SelectedIndex==0?"按键模式遇到无法映射的字符会报错。换行会按回车。":"Unicode 适合本机中文；控制台兼容性未验证。换行会按回车。"; }')
main=replace(main,'new Control[]{source,hotkey,','new Control[]{source,mode,hotkey,')
main=replace(main,'pendingOptions=new TypingOptions { KeyDelayMs=','pendingOptions=new TypingOptions { Mode=(InputMode)mode.SelectedIndex,KeyDelayMs=')
main=replace(main,'                TargetProfile profile=TargetProfile.Inspect(target);\n                hint.Text="已识别："+profile.Name+"。请在完成后核对目标文字。";\n','')
main=replace(main,'source.SelectedIndex=Math.Max(0,Math.Min(1,p.Source));','mode.SelectedIndex=Math.Max(0,Math.Min(1,p.Mode)); source.SelectedIndex=Math.Max(0,Math.Min(1,p.Source));')
main=replace(main,'new Preferences { Source=','new Preferences { Mode=mode.SelectedIndex,Source=')
write(manual/'src/MainForm.cs',main)
write(manual/'README.md','# TypeBridge 1.0.0 — 历史功能重建\n\n根据修改记录恢复初版功能，原始构建没有保存，附件为现在重建并重新编译的版本，不保证与原始源码或二进制逐字节一致。\n\n保留手动 VNC 按键/Unicode 模式选择、剪贴板与预览、快捷键、倒计时、调速、Esc 停止。Unicode 在实际 VMware 等客户端的兼容性未验证。\n\n编译：`powershell -ExecutionPolicy Bypass -File build.ps1`。仅用于查看早期功能，不建议替代最新版本。\n')
write(manual/'VALIDATION.md','# 验证范围\n\n历史功能重建，仅进行本次编译检查，未宣称实际远端 Windows 或 VMware 中文输入通过。\n')
add_version(manual,'1.0.0')
print('Reconstructed snapshots:',manual,auto)
