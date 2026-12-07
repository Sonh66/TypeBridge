# 动态测试

`run_dynamic.py` 驱动真实的 TypeBridge UI，使用固定样例。它没有“测试模式”替换生产输入引擎，也不直接给接收端填入期望文字。

需要解锁的 Windows 交互桌面、Python 3、Playwright Python 包以及 Microsoft Edge：

```
powershell -ExecutionPolicy Bypass -File .\build.ps1
python tests/run_dynamic.py
```

也可以双击项目根目录的 `run-tests.cmd`。

其他验证入口：

```
powershell -ExecutionPolicy Bypass -File tests/run-routing.ps1
python tests/run_console_simulation.py
python tests/run_dynamic.py --preview-only
python tests/run_dynamic.py --preview-only --novnc-only
python tests/run_nested_dynamic.py
```

`run-routing.ps1` 执行生产目标识别与事件规划逻辑，独立解码扫描码并比对结果，不调用 SendInput。`run_console_simulation.py` 将本测试接收器编译成带常见客户端进程名的测试二进制，用真实 SendInput 验证自动识别、扫描码、按键释放和宿主输入法状态恢复。1.5.0 的模拟 VMware 用例只检查改名接收器缺少真实 Workstation 接口时明确拒绝，不表示来宾输入成功。它们仍然是明确标识的独立 Windows 测试接收器，**不是真实 VMware、VirtualBox、Hyper-V 或原生 VNC 软件**。窗口标题始终为 TypeBridge Test Receiver，报告也明确标记 `actual_virtual_machines_tested=false`。

## 实际 VMware 测试

1.5.0 使用 `python tests/run_vmware_cli_dynamic.py`。先正常打开独立测试虚拟机的 VMware 控制台；脚本从实际预览框和开始按钮进入产品，自动解析当前窗口对应的 VMX，真实调用 `vmcli MKS sendKeySequence`，从 BIOS 来宾串口逐字读回。9 项结果在 `artifacts/real-vmware/cli-production-report.json`；最后一项只关闭这台隔离测试 VM。此路径不使用 VNC 或安装输入驱动。中文明确记为尚不支持，拒绝检查不冒充支持。

`probe_vmcli_without_vnc.py` 须在这台隔离 VM 已停止时运行。它临时禁用该 VM 的内置 VNC，验证端口不可连接后直接测试 vmcli 的实际来宾输入；结束后停止测试 VM 并恢复原配置。该项不触碰宿主键鼠，也不冒充生产界面流程。

以下 RFB 说明对应历史 1.4.0，不能与 1.5.0 的默认免驱路径混为一谈。

`prepare_real_vmware.py` 只在 `tests/artifacts/real-vmware/` 生成无硬盘、无网卡的独立 BIOS 测试虚拟机和 1.44MB 软盘接收器。内置 VNC 仅监听回环地址，随机密码只写入被忽略的本地配置。用安装的 `vmrun.exe` 启动这台测试 VM，并打开它的 VMware 窗口，再运行 `python tests/run_real_vmware.py`。

测试通过真实产品的预览框、连接设置及开始/停止按钮，使用产品 RFB 客户端发送按键；从实际来宾的 COM1 日志读取接收值逐字比对。包含英文数字、ASCII 标点、大小写、多行、Tab 展开、停止按钮、Shift 释放、目标窗口名称检查和错误密码。中文拒绝用例只证明整段未发送，不表示中文支持；来宾也不是 Windows。测试结束只关闭这台独立测试 VM，不能关闭或改动用户原有虚拟机。

`probe_vmware_rfb.py` 是独立 Python 参考客户端，`probe_real_vmware_gui.py` 用来复现原生 MKS 不接收 1.3.0 模拟按键的问题；后者须配合 1.3.0 可执行文件运行，不能用于判定 1.4.0 直连。生产验证报告为 `artifacts/real-vmware/production-report.json`，不得把 BIOS 来宾通过写成 Windows 来宾通过。

`--preview-only` 只验证实际的预览框来源，不能替代系统剪贴板验证。`--novnc-only` 单独运行生产 SendInput 到 noVNC 的完整链路。相应报告分别为 `preview-report.json` 与 `novnc-report.json`。

## VNC 后再开虚拟机的两层转发测试

`run_nested_dynamic.py` 运行下面的测试路径：

1. 生产 TypeBridge 从实际预览框读取样例，用 Win32 SendInput 向可见 Edge 中的官方 noVNC 输入。
2. 第一套 RFB 服务只把**实际收到的按下/松开事件**放入队列。
3. `NestedKeyRelay` 逐个将收到的 RFB 事件转换成第二个独立浏览器的 DOM 键盘事件，加入小幅可变延迟，模拟远端 Windows 向内部控制台转发。它不接收期望文字，不使用 `rfb.sendKey` 或直接插入字符串。
4. 第二个未修改的官方 noVNC 处理实际 DOM 键盘事件，再经独立 WebSocket/RFB 链路到最终接收器。
5. 从最终接收器读取实际文字逐字比对，同时检查修饰键已释放。

第一跳使用产品实际 SendInput；中间 Windows/虚拟机键盘边界**由 CDP 模拟**，最终接收器仍为测试服务。没有安装实际来宾操作系统或运行对应厂商的虚拟化软件。报告明确记录 `real_remote_windows_tested=false`、`real_nested_hypervisor_tested=false`，不能据此宣称真实嵌套客户端已兼容。

覆盖英文、标点、多行、Tab、Esc 停止源头、焦点变化停止、支持 Unicode 的模拟中间边界上的中文转发，以及故意丢一个按键后验证能否发现不一致。取消后允许已经发出的事件排空；网络途中已有的按键无法撤回。故障注入检查通过表示**测试验证器发现了缺字**，不表示产品具有通用远端回读能力。

报告为 `artifacts/nested-report.json`，每个用例的两端原始按键事件与中间转发记录在 `artifacts/nested/`。

测试会暂时切换前台窗口、使用键盘鼠标和剪贴板，请暂时停止手动操作。本机/noVNC 回归输入样例以 `TBTEST:` 开头，隔离 VMware 测试使用独立固定样例。独立接收器会尝试保留原剪贴板的可读取格式；仅当测试结束时剪贴板仍以测试前缀开头才恢复。

## 判定依据

1. **本机实际接收**：独立 WinForms 进程中的多行 TextBox，监听 `TextChanged`，把实际内容写入文件。主测试读取该文件逐字比对。覆盖英文标点、Unicode 中文和 emoji、多行、Tab、来源、倒计时、停止、焦点切换、点击选目标、速度。
2. **VNC 协议链路**：未修改的官方 noVNC 客户端运行于真实可见的 Edge。测试通过本工具的 Win32 SendInput 向 Edge 输入，服务端记录真实 WebSocket 中的 RFB KeyEvent 消息，再解码比对。服务端只监听 127.0.0.1，不接受期望文字；ClientCutText 不计为键盘输入。
3. **真实远端 Windows**：本测试不具备独立 Windows 虚拟机，此项始终标记未测。协议测试不代表特定 VNC 服务端对字符的最终解释一定正确。

`artifacts/report.json` 保存每项实际值、期望值、状态和测试范围。未通过的兼容性观察仍记录为失败，不会伪装成通过。`rfb-events.json` 保存协议端实际收到的按键事件及时间。截图仅为辅助证据，最终以接收数据比对为准。

## 不依赖解锁桌面的测试

```
python tests/protocol_smoke.py
```

此脚本在无头 Edge 中，通过 Playwright **模拟浏览器键盘事件**，验证 noVNC 客户端和 RFB 测试服务本身工作正常。报告为 `artifacts/protocol-smoke.json`。它不调用产品 SendInput，不读取系统剪贴板，不能证明产品已实现键盘注入，不能替代前两项测试。

测试工具依赖不影响 TypeBridge 程序本身。程序运行只需要 Windows 的 .NET Framework 4.x。历史版本报告里的中文拒绝检查不能当作中文支持；1.3.0 的正式中文检查必须从接收端读回“签退二维码，中文输入！”并逐字比对。

`probe_unicode_transport.py` 是不带产品浏览器松键补偿的底层诊断，用于复现普通 SendInput 对全角标点的失败路径；它的结果不能替代 `run_dynamic.py` 对完整产品路径的中文验证。
