"""Create reviewed release assets; reconstructed versions are labelled."""
from pathlib import Path
import argparse
import hashlib
import json
import shutil
import zipfile

ROOT=Path(__file__).resolve().parent.parent
SPECS={
 '1.0.0':('.release-work/snapshots/v1.0.0','手动模式初版（历史功能重建）',True),
 '1.1.0':('.release-work/snapshots/v1.1.0','自动识别与扫描码（历史功能重建）',True),
 '1.2.0':('.release-work/snapshots/v1.2','嵌套 VNC 转发',False),
 '1.3.0':('.','自动中文文字事件兼容',False),
}


def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()


def package(version):
    folder,title,reconstructed=SPECS[version]
    source=ROOT/folder
    exe=source/'dist/TypeBridge.exe'
    if not exe.exists():raise RuntimeError('Missing executable '+str(exe))
    output=ROOT/'release-artifacts'/('v'+version)
    staging=output/'portable'
    staging.mkdir(parents=True,exist_ok=True)
    shutil.copy2(exe,staging/'TypeBridge.exe')
    for name in ['README.md','VALIDATION.md','CHANGELOG.md']:
        if (source/name).exists():shutil.copy2(source/name,staging/name)
    shutil.copytree(source/'THIRD_PARTY',staging/'THIRD_PARTY',dirs_exist_ok=True)
    info=dict(version=version,reconstructed_from_recorded_changes=reconstructed,
              original_historical_build=version=='1.2.0',sha256=sha(exe),
              real_vmware_chinese_verified=False,unconditional_universal_chinese_claim=False)
    if version=='1.3.0':
        dynamic=json.loads((ROOT/'tests/artifacts/report.json').read_text(encoding='utf-8'))
        nested=json.loads((ROOT/'tests/artifacts/nested-report.json').read_text(encoding='utf-8'))
        if dynamic.get('error') or nested.get('error') or not all(t['passed'] for d in [dynamic,nested] for t in d['tests']):
            raise RuntimeError('Latest release is gated on passing dynamic and nested tests')
        if not any(t['name']=='novnc_chinese_unicode_auto_input' and t['passed'] for t in dynamic['tests']):
            raise RuntimeError('Latest Chinese input must have an actual passing end-to-end result')
        info['dynamic_checks']={name:dict(total=len(data['tests']),passed=sum(t['passed'] for t in data['tests'])) for name,data in [('windows_and_novnc',dynamic),('nested_simulated_boundary',nested)]}
        verify=staging/'verification';verify.mkdir(exist_ok=True)
        # Public artifacts contain counts/scope, not screenshots, clipboard data,
        # foreground window handles, or absolute local paths.
        (verify/'summary.json').write_text(json.dumps(info,ensure_ascii=False,indent=2),encoding='utf-8')
    (staging/'VERSION.txt').write_text(version+'\n'+('Historical feature reconstruction; not the original lost build.\n' if reconstructed else ''),encoding='utf-8')
    (staging/'BUILD_INFO.json').write_text(json.dumps(info,ensure_ascii=False,indent=2),encoding='utf-8')
    standalone=output/('TypeBridge-v'+version+'.exe')
    shutil.copy2(exe,standalone)
    archive=output/('TypeBridge-v'+version+'-windows.zip')
    with zipfile.ZipFile(archive,'w',zipfile.ZIP_DEFLATED) as z:
        for path in sorted(staging.rglob('*')):
            if path.is_file():z.write(path,Path('TypeBridge-v'+version)/path.relative_to(staging))
    (output/'SHA256SUMS.txt').write_text(''.join(sha(p)+'  '+p.name+'\n' for p in [standalone,archive]),encoding='ascii')
    notes=['# '+title,'','下载 ZIP 解压后运行 `TypeBridge.exe`，或直接下载独立 EXE。运行需要 Windows 的 .NET Framework 4.x。','']
    if reconstructed:
        notes+=['**历史功能重建版**：原始旧构建没有保存，本附件根据记录恢复相应功能并在现在重新编译，不保证与原始源码或二进制逐字节一致。提交和发布时间均为实际创建时间。','']
    if version=='1.0.0':notes+=['保留手动 VNC 按键 / Unicode 模式、剪贴板与预览、快捷键、倒计时和 Esc 停止。仅完成重建编译检查。']
    elif version=='1.1.0':notes+=['自动识别目标、扫描码输入与宿主输入法状态保护。重建版编译及 21 项识别/事件计划检查通过；不是实际虚拟机验证。控制台中文仍主动拒绝。']
    elif version=='1.2.0':notes+=['保留了中文修改前的实际工作区与 EXE 快照。VNC 使用较保守的逐层转发节奏，已有单层和两层模拟测试。控制台中文仍主动拒绝；相关拒绝检查通过不表示中文支持。']
    else:notes+=['中文自动使用 Unicode 文字事件，可映射控制台字符使用扫描码，无需手动模式选择。','实际 Windows 接收器与官方 noVNC 路径逐字验证；嵌套测试中间 Windows/虚拟机边界仍是模拟。','**不承诺任意 VMware / VirtualBox / Hyper-V / VNC 组合都支持中文；原生 VMware 中文尚未实机验证。**','产品的“已提交”不等于远端确认收到，不能把模拟接收器冒充真实来宾系统。']
    notes+=['','旧版本仅供回溯；优先使用最新版本。源码和版本变化见仓库的 `CHANGELOG.md`、`VALIDATION.md`。']
    (output/'notes.md').write_text('\n'.join(notes)+'\n',encoding='utf-8')
    print(version,sha(exe),archive)


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('versions',nargs='+',choices=SPECS)
    for version in parser.parse_args().versions:package(version)
