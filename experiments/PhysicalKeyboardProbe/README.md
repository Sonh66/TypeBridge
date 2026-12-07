# 真实键盘输入路径实验

日期：2026-12-07。此目录保留 HID 研究阶段的探针与原始观察，不宣称 HID 驱动路径已通过；用户选择暂不安装驱动，实际也未安装。后续免驱研究找到并接入 VMware 自带 `vmcli MKS sendKeySequence`，1.5.0 的真实来宾结果见 [VALIDATION.md](../../VALIDATION.md)。下面的测量记录是早期研究快照。

用户目标：复制文字、点输入位置即可工作；只在本机运行，不在来宾安装辅助程序，不要求配置 VNC。需要分别验证物理按键传递与中文文字生成。

## 查到的相关项目

| 项目 | 实际研究的方向 | 本次判断 |
|---|---|---|
| [Interception](https://github.com/oblitum/Interception) | 键盘/鼠标内核过滤驱动及用户态 API；库通过设备 IOCTL 发送 KEYBOARD_INPUT_DATA | 直接相关；公开库源码，但完整驱动源码和商业授权另有条件。官方说明测试范围 XP–10，不能推断当前 Win11 一定可用。安装涉及本机输入栈。 |
| [physkb](https://github.com/Click2x/physkb) | 检测软件注入，再通过 Interception 驱动重新发送 | 和用户的思路直接对应。它仍要求安装 Interception，不能把 PowerShell 外壳当成免驱动实现。 |
| [HIDMaestro](https://github.com/hifihedgehog/HIDMaestro) | 创建 HID 键盘设备、提交按下/松开报告；UMDF2 或 USB/IP 设备后端 | 已核对源码、下载官方包、校验哈希、编译最小探针。驱动尚未安装，真实 HID → VMware 尚待验证。 |
| [WinUHid](https://github.com/cgutman/WinUHid) | 用户态驱动与虚拟 HID 设备框架 | 有实际 INF/驱动/IOCTL 实现；检查时没有可直接使用的 Release 附件，需要独立构建及部署。 |
| [vmulti](https://github.com/djpnewton/vmulti) | 虚拟多种 HID 设备，含键盘 | 与目标相关，但原版工具链较旧，x64 签名部署不是开箱即用。 |
| [libvirtualhid](https://github.com/LizardByte/libvirtualhid) | 跨平台虚拟 HID，含 Windows 键盘 | 有相关实现；Windows 驱动与授权条件须另审，不能把许可不足时的普通输入回退当成硬件路径通过。 |

## 已做的动态对照

独立 `RawKeyboardReceiver` 同时记录 TextBox 实际内容、WM_INPUT 及原始设备句柄，不接受期望字符串。发送程序只发送固定 `probe123`，并检查目标前台窗口。结果见本目录 [measurements.json](measurements.json)，原始记录保存在被忽略的 `tests/artifacts/keyboard-backends/` 与 `tests/artifacts/real-vmware/`。

| 本机 API | 独立本机实际文字 | Raw Input 设备来源 | 真实 VMware BIOS 来宾 |
|---|---|---|---|
| SendInput 虚拟键 | 逐字一致 | 设备句柄为 0 | 该次被前台窗口保护中止，不作为兼容性判定 |
| SendInput 扫描码 | 逐字一致 | 设备句柄为 0 | 无 API 报错，实际收到空内容 |
| keybd_event | 逐字一致 | 设备句柄为 0 | 无 API 报错，实际收到空内容 |
| InputInjector 虚拟键 | 逐字一致 | 收到非零设备句柄 | 无 API 报错，实际收到空内容 |
| InputInjector 扫描码 | 逐字一致 | 收到非零设备句柄 | 无 API 报错，实际收到空内容 |
| InputInjector Unicode | 逐字一致 | 没有 WM_INPUT | 无 API 报错，实际收到空内容 |

这是本机 Windows build 26200.9457 与 VMware 17.6.4 的观察，**不是对这些 API 在所有机器上的断言**。InputInjector 只有创建接口成功、甚至出现非零 Raw Input 设备，都不能代替来宾接收验证。低级键盘钩子虽然注册成功，但本次没有观察到回调，因此不对“注入标记是否被清除”作结论。

首次本机实验还发现中文输入法会将 `probe123` 改写为 `probe23`，原始失败报告保留。加入已有宿主输入法关闭/恢复逻辑后，六项本机实际文字均逐字一致。没有修改来宾输入法。

VMware 观察使用工作区中独立无硬盘、无网卡的 BIOS 接收器，实际键盘数据由来宾通过 COM1 写出。此次没有用 VNC 输入；测试后已关闭这台测试机。没有启动或改动用户已有虚拟机。**它仍不是 Windows 来宾或真实嵌套 VNC 测试。**

## 已准备的 HID 探针

固定依赖：HIDMaestro `v2.4.2`，标签提交 `17f87c8c9124943d4c3ca96e86848c240f4d2036`。

- 发布包 SHA-256：`3ad70c8e93a8984eb340faab3cbc72549432971cb8677b9c5eae5faa51a15f36`。
- SDK DLL SHA-256：`ad4ca788f37a29cc4ef23e4d43e71f7352712cf7593afeee69580c2ead6072b0`。
- 使用微软校验过的便携 .NET SDK 10.0.404，仅解压到测试目录；探针编译 0 警告、0 错误。
- `preflight`、`extract-for-review` 已实际运行，不创建 SDK Context、不安装驱动、不发送输入。上游 Context 构造函数会启动预暂存任务，故不能把构造它当作只读操作。
- 非管理员运行 `install-and-test-umdf2` 已验证返回明确的 `requires_administrator`，在初始化 SDK Context 之前停止。没有降级成 SendInput。
- 实际发送命令只允许独立接收器和这台隔离 VMware 窗口，只发送固定样例，并在 finally 中松开按键。输出始终标明 `receiverVerified=false`，由独立接收器负责确认。

### 安装前核对出的改动

UMDF2 路径的原始 DLL 未签名，上游安装逻辑会建立并信任本机代码签名证书、暂存并注册驱动；不能无提示执行。

USB/IP 路径附带的 `usbip2_ude.sys`、`usbip2_filter.sys` 及 catalog 已实际验证为有效的 **Microsoft Windows Hardware Compatibility Publisher** 签名。SDK 源码说明创建它自己的虚拟 USB 控制器，并把 hub filter 绑定到该控制器的虚拟 root hub；本次审查的 SDK 不运行会重启全部 USB root hub 的原厂通用过滤安装步骤。它仍然会安装内核驱动和系统服务，**必须取得本机管理员安装授权后才能继续实际测试**。不关闭 Secure Boot、不启用测试签名。

签名有效只证明发布者与完整性，不能证明 VMware 已兼容。这两条 HID 路径目前都没有记为输入成功。

## 复现

先准备依赖并编译（不安装驱动）：

```powershell
.\experiments\PhysicalKeyboardProbe\prepare.ps1
.\experiments\PhysicalKeyboardProbe\build.ps1
.\tests\build-keyboard-probes.ps1
python tests/probe_keyboard_backends.py
```

只读探针：

```powershell
$taskDotnet = '.\tests\artifacts\hid-research\dotnet\dotnet.exe'
$taskProbe = '.\tests\artifacts\hid-research\probe\net10.0-windows\PhysicalKeyboardProbe.dll'
& $taskDotnet $taskProbe preflight
& $taskDotnet $taskProbe extract-for-review
```

授权并在管理员进程中运行后，才可使用 `install-and-test-usbip <测试窗口句柄>` 或 `install-and-test-umdf2 <测试窗口句柄>`。这不是安装成功的声明，也不能直接运行来替代独立的接收验证。源码接口来自 MIT 许可项目，依赖包原始 LICENSE 和第三方声明保留在解压目录。

后续通过条件：实际 HID 设备枚举、本机独立接收、真实 VMware 原生 MKS 的逐字回读、停止与松键检查；中文再用实际 Windows 来宾独立验证。驱动把按键送到来宾，并不自动解决任意输入法的中文选字。
