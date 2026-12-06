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

`run-routing.ps1` 执行生产目标识别与事件规划逻辑，独立解码扫描码并比对结果，不调用 SendInput。`run_console_simulation.py` 将本测试接收器编译成带常见客户端进程名的测试二进制，用真实 SendInput 验证自动识别、扫描码、按键释放和宿主输入法状态恢复。它们仍然是明确标识的独立 Windows 测试接收器，**不是真实 VMware、VirtualBox、Hyper-V 或原生 VNC 软件**。窗口标题始终为 TypeBridge Test Receiver，报告也明确标记 `actual_virtual_machines_tested=false`。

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

测试会暂时切换前台窗口、使用键盘鼠标和剪贴板，请暂时停止手动操作。所有输入样例以 `TBTEST:` 开头。独立接收器会尝试保留原剪贴板的可读取格式；仅当测试结束时剪贴板仍以测试前缀开头才恢复。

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
