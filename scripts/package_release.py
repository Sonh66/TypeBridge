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
 '1.4.0':('.','VMware 内置 VNC 键盘直连',False),
 '1.5.0':('.','VMware 自动免驱键盘输入',False),
}


def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()


def package(version):
    folder,title,reconstructed=SPECS[version]
    source=ROOT/folder
    exe=source/'dist/TypeBridge.exe'
    if not exe.exists():raise RuntimeError('Missing executable '+str(exe))
    if ('AssemblyInformationalVersion("'+version+'")') not in (source/'src/VersionInfo.cs').read_text(encoding='utf-8-sig'):
        raise RuntimeError('Source version does not match requested release; use the matching historical checkout to rebuild old assets')
    if (version+'.0\0').encode('utf-16-le') not in exe.read_bytes():
        raise RuntimeError('Executable version does not match requested release')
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
    if version in ['1.3.0','1.4.0','1.5.0']:
        dynamic=json.loads((ROOT/'tests/artifacts/report.json').read_text(encoding='utf-8'))
        nested=json.loads((ROOT/'tests/artifacts/nested-report.json').read_text(encoding='utf-8'))
        if dynamic.get('error') or nested.get('error') or not all(t['passed'] for d in [dynamic,nested] for t in d['tests']):
            raise RuntimeError('Latest release is gated on passing dynamic and nested tests')
        if not any(t['name']=='novnc_chinese_unicode_auto_input' and t['passed'] for t in dynamic['tests']):
            raise RuntimeError('Latest Chinese input must have an actual passing end-to-end result')
        info['dynamic_checks']={name:dict(total=len(data['tests']),passed=sum(t['passed'] for t in data['tests'])) for name,data in [('windows_and_novnc',dynamic),('nested_simulated_boundary',nested)]}
        if version in ['1.4.0','1.5.0']:
            vmware_file='cli-production-report.json' if version=='1.5.0' else 'production-report.json'
            vmware=json.loads((ROOT/'tests/artifacts/real-vmware'/vmware_file).read_text(encoding='utf-8'))
            if len(vmware.get('tests',[]))!=9 or not all(t['passed'] for t in vmware['tests']):
                raise RuntimeError('Real VMware production checks must all pass')
            if any(report.get('binary_sha256')!=sha(exe) for report in [dynamic,nested,vmware]):
                raise RuntimeError('Validation reports must match this exact executable')
            if len(dynamic['tests'])!=16 or len(nested['tests'])!=5:
                raise RuntimeError('Full existing Windows/noVNC and nested regressions must pass')
            info.update(real_vmware_ascii_verified=True,vmware_version=vmware['vmware_version'],
                vmware_guest='independent diskless BIOS receiver; not Windows',real_vmware_windows_guest_verified=False,
                real_nested_vmware_verified=False,real_vmware_chinese_supported=False)
            info['dynamic_checks']['real_vmware_bios_guest']=dict(total=9,passed=9)
            if version=='1.5.0':
                if vmware.get('vnc_used') is not False or vmware.get('installed_driver') is not False:
                    raise RuntimeError('Driverless release must be verified without VNC or input drivers')
                independent=json.loads((ROOT/'tests/artifacts/real-vmware/vmcli-without-vnc-report.json').read_text(encoding='utf-8'))
                if independent.get('vnc_enabled') is not False or independent.get('vnc_port_accepts_connection') is not False or not independent.get('tests') or not all(t['passed'] for t in independent['tests']):
                    raise RuntimeError('Installed CLI must also work with the VM VNC server disabled')
                info.update(vmware_backend='automatic installed vmcli MKS sendKeySequence',
                    input_driver_installed=False,vmware_vnc_required=False,guest_helper_required=False,
                    installed_cli_with_vm_vnc_disabled_verified=True)
                independent_dir=staging/'verification';independent_dir.mkdir(exist_ok=True)
                (independent_dir/'vmcli-without-vnc.json').write_text(json.dumps(independent,ensure_ascii=False,indent=2),encoding='utf-8')
            # Share fixed test strings/status and measured results, never local
            # endpoint credentials, VM inventory, paths, or screenshots.
            public=staging/'verification';public.mkdir(exist_ok=True)
            (public/'real-vmware.json').write_text(json.dumps(vmware,ensure_ascii=False,indent=2),encoding='utf-8')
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
    elif version=='1.5.0':notes+=['本机 VMware Workstation 自动匹配当前虚拟机，调用其自带的键盘接口。**无需安装输入驱动、配置 VNC 或在来宾运行辅助程序。**','使用方法：复制文字、点入 VMware 输入位置、启动输入；没有模式或连接参数需要选择。旧版的 VNC 连接仅作为外层 VNC 的可选兼容功能保留。','真实 Workstation 17.6.4 的独立 BIOS 来宾串口逐字验证英文数字、大小写、整套 ASCII 标点、多行与 Tab。停止、目标切换和关机错误检查也通过。**这不是 Windows 来宾或真实嵌套 VNC 的验证。**','验证：真实 VMware 9/9，本机 Windows/官方 noVNC 16/16，模拟中间边界的两层 noVNC 5/5。发布程序的 SHA-256 与这三份报告一致，接收证据见 ZIP 内 verification。','**VMware 中文仍未实现，遇到非 ASCII 文本整段拒绝；拒绝检查不表示支持中文。** 本机和已有 noVNC 中文路径保留。','按字符调用接口以便停止，实际速度受 VMware 启动命令的耗时影响。产品“已提交”仍不是接收确认。']
    elif version=='1.4.0':notes+=['新增 VMware 内置 VNC 键盘直连，连接信息设置后自动选路，来宾无需辅助程序。','先在 VMware 宿主的虚拟机设置中启用内置 VNC；工具内点「VMware 连接…」填写宿主地址、端口和密码，本机地址用 `127.0.0.1`。密码仅保留本次进程。','**实际 Workstation 17.6.4 的独立 BIOS 来宾接收器已逐字收到英文数字、大小写、ASCII 标点及多行。不是 Windows 来宾，也不是嵌套 VNC 实机验证。**','真实 VMware 检查 9/9；本机 Windows 与官方 noVNC 回归 16/16；模拟中间边界的嵌套回归 5/5。接收证据见 ZIP 内 verification。','**VMware 直连中文尚未实现，遇到中文整段拒绝；不能把拒绝检查通过算作中文支持。** 其他已有本机/noVNC 中文路径保留。','没有配置直连时原生 VMware 明确停止并提示设置，不再继续提交已知可能无效的宿主按键。','传统 VNC 无 TLS，请限制为本机回环或受保护的可信网络；切勿暴露到公网。','产品的“已提交”仍不是远端回读确认；用户现有 Windows 来宾尚需核对。']
    else:notes+=['中文自动使用 Unicode 文字事件，可映射控制台字符使用扫描码，无需手动模式选择。','实际 Windows 接收器与官方 noVNC 路径逐字验证；嵌套测试中间 Windows/虚拟机边界仍是模拟。','**不承诺任意 VMware / VirtualBox / Hyper-V / VNC 组合都支持中文；原生 VMware 中文尚未实机验证。**','产品的“已提交”不等于远端确认收到，不能把模拟接收器冒充真实来宾系统。']
    notes+=['','旧版本仅供回溯；优先使用最新版本。源码和版本变化见仓库的 `CHANGELOG.md`、`VALIDATION.md`。']
    (output/'notes.md').write_text('\n'.join(notes)+'\n',encoding='utf-8')
    print(version,sha(exe),archive)


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('versions',nargs='+',choices=SPECS)
    for version in parser.parse_args().versions:package(version)
