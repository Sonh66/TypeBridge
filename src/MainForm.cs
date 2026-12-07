using System;
using System.Drawing;
using System.IO;
using System.Runtime.InteropServices;
using System.Threading;
using System.Threading.Tasks;
using System.Web.Script.Serialization;
using System.Windows.Forms;

namespace TypeBridge
{
    public sealed class Preferences
    {
        public int Source,Hotkey,KeyDelay=25,StartDelay=3,LineDelay;
        public bool NewlinesAsSpaces,TabsAsSpaces=true,AppendEnter;
    }
    internal sealed class MainForm : Form
    {
        private readonly TextBox preview=new TextBox();
        private readonly Label status=new Label(), hint=new Label(), count=new Label();
        private readonly ComboBox source=new ComboBox(), hotkey=new ComboBox();
        private readonly NumericUpDown keyDelay=new NumericUpDown(), startDelay=new NumericUpDown(), lineDelay=new NumericUpDown();
        private readonly CheckBox newlines=new CheckBox(), tabs=new CheckBox(), append=new CheckBox();
        private readonly Button read=new Button(), start=new Button(), pick=new Button(), stop=new Button(), vmware=new Button();
        private RfbEndpoint vmwareEndpoint;
        private readonly ProgressBar progress=new ProgressBar();
        private readonly NotifyIcon tray=new NotifyIcon();
        private readonly TypingEngine engine=new TypingEngine();
        private CancellationTokenSource cancellation;
        private Native.HookProc keyboardProc,mouseProc;
        private IntPtr keyboardHook,mouseHook;
        private bool picking,exiting,loading=true,hotkeyOk,suppressEscape;
        private string pendingText;
        private TypingOptions pendingOptions;
        private readonly string settingsPath=Path.Combine(AppDomain.CurrentDomain.BaseDirectory,"settings.json");
        private bool Busy { get { return cancellation!=null || picking; } }

        internal MainForm()
        {
            Text="TypeBridge · 剪贴板模拟输入"; Name="TypeBridge";
            AutoScaleMode=AutoScaleMode.Dpi; Font=new Font("Microsoft YaHei UI",10F);
            ClientSize=new Size(760,660); MinimumSize=new Size(700,650); StartPosition=FormStartPosition.CenterScreen;
            var layout=new TableLayoutPanel { Dock=DockStyle.Fill,ColumnCount=1,RowCount=10,Padding=new Padding(18) };
            int[] rows={36,42,28,0,42,42,38,48,26,88};
            for(int i=0;i<rows.Length;i++) layout.RowStyles.Add(i==3?new RowStyle(SizeType.Percent,100):new RowStyle(SizeType.Absolute,rows[i]));
            Controls.Add(layout);
            layout.Controls.Add(new Label { Text="复制文字，点好位置，再开始输入",AutoSize=true,Font=new Font(Font.FontFamily,13F,FontStyle.Bold) },0,0);
            var top=Flow();
            source.Name="Source"; source.DropDownStyle=ComboBoxStyle.DropDownList; source.Width=180; source.Items.AddRange(new object[]{"从剪贴板直接输入","从下方预览框输入"});
            read.Text="读取剪贴板"; read.AutoSize=true; read.Height=32; read.Click+=delegate { CapturePreview(); };
            vmware.Text="VMware 连接…"; vmware.AutoSize=true; vmware.Height=32;
            vmware.Click+=delegate {
                using(var dialog=new VmwareConnectionDialog(vmwareEndpoint)) {
                    DialogResult result=dialog.ShowDialog(this);
                    if(result==DialogResult.OK) vmwareEndpoint=dialog.Endpoint;
                    else if(result==DialogResult.Abort) vmwareEndpoint=null;
                    UpdateHint();
                }
            };
            top.Controls.Add(source); top.Controls.Add(read); top.Controls.Add(vmware); layout.Controls.Add(top,0,1);
            count.Text="预览 / 可编辑"; count.AutoSize=true; layout.Controls.Add(count,0,2);
            preview.Name="Preview"; preview.AccessibleName="输入文字预览"; preview.Multiline=true; preview.AcceptsReturn=true; preview.AcceptsTab=true;
            preview.ScrollBars=ScrollBars.Both; preview.WordWrap=false; preview.Dock=DockStyle.Fill; preview.Font=new Font("Consolas",11F);
            preview.TextChanged+=delegate { count.Text="预览 / 可编辑 · "+preview.Text.Length+" 个 UTF-16 单元"; };
            layout.Controls.Add(preview,0,3);
            var row1=Flow();
            hotkey.Name="Hotkey"; hotkey.DropDownStyle=ComboBoxStyle.DropDownList; hotkey.Width=145;
            hotkey.Items.AddRange(new object[]{"Ctrl + Alt + V","F8","Ctrl + Shift + F8"});
            hotkey.SelectedIndexChanged+=delegate { if(!loading) { RegisterShortcut(); SaveSettings(); } };
            row1.Controls.Add(new Label { Text="自动识别目标",AutoSize=true,Padding=new Padding(0,6,20,0) });
            row1.Controls.Add(new Label { Text="启动 / 停止",AutoSize=true,Padding=new Padding(6,6,0,0) }); row1.Controls.Add(hotkey); layout.Controls.Add(row1,0,4);
            var row2=Flow();
            SetupNumber(keyDelay,"KeyDelay",0,1000,25); SetupNumber(startDelay,"StartDelay",0,60,3); SetupNumber(lineDelay,"LineDelay",0,60000,0);
            AddNumber(row2,"字符间隔 ms",keyDelay); AddNumber(row2,"开始延迟 秒",startDelay); AddNumber(row2,"行间隔 ms",lineDelay); layout.Controls.Add(row2,0,5);
            var row3=Flow();
            newlines.Text="换行转空格"; tabs.Text="Tab 转四个空格"; tabs.Checked=true; append.Text="结束时额外按回车";
            foreach(CheckBox box in new[]{newlines,tabs,append}) { box.AutoSize=true; box.CheckedChanged+=delegate { SaveSettings(); }; row3.Controls.Add(box); }
            layout.Controls.Add(row3,0,6);
            var actions=Flow();
            start.Text="倒计时后输入"; pick.Text="点击目标后输入"; stop.Text="停止（Esc）";
            foreach(Button b in new[]{start,pick,stop}) { b.Width=172; b.Height=36; actions.Controls.Add(b); }
            start.Click+=async delegate { await BeginRun(false); }; pick.Click+=async delegate { await BeginRun(true); }; stop.Click+=delegate { Cancel(); };
            stop.Enabled=false; layout.Controls.Add(actions,0,7);
            progress.Dock=DockStyle.Fill; layout.Controls.Add(progress,0,8);
            var bottom=new TableLayoutPanel { Dock=DockStyle.Fill,ColumnCount=1,RowCount=2 };
            bottom.RowStyles.Add(new RowStyle(SizeType.Absolute,42)); bottom.RowStyles.Add(new RowStyle(SizeType.Percent,100));
            status.Name="Status"; status.AccessibleName="运行状态"; status.Dock=DockStyle.Fill; status.Text="就绪。输入完成仅表示已提交按键，接收端内容需核对。";
            hint.Dock=DockStyle.Fill; hint.ForeColor=Color.FromArgb(78,78,78); bottom.Controls.Add(status,0,0); bottom.Controls.Add(hint,0,1); layout.Controls.Add(bottom,0,9);
            var menu=new ContextMenuStrip(); menu.Items.Add("打开窗口",null,delegate { Restore(); });
            menu.Items.Add("点击目标后输入",null,async delegate { await BeginRun(true); });
            menu.Items.Add("停止",null,delegate { Cancel(); }); menu.Items.Add("退出",null,delegate { exiting=true; Close(); });
            tray.Icon=SystemIcons.Application; tray.Text="TypeBridge · 剪贴板模拟输入"; tray.ContextMenuStrip=menu; tray.DoubleClick+=delegate { Restore(); }; tray.Visible=true;
            LoadSettings(); loading=false; UpdateHint();
            Shown+=delegate {
                RegisterShortcut();
                keyboardProc=KeyboardCallback; keyboardHook=Native.SetWindowsHookEx(13,keyboardProc,Native.GetModuleHandle(null),0);
                if(keyboardHook==IntPtr.Zero) { start.Enabled=pick.Enabled=false; Status("无法安装 Esc 停止监听，输入功能未启用。",true); }
            };
            FormClosing+=delegate(object sender,FormClosingEventArgs e) {
                if(!exiting && e.CloseReason==CloseReason.UserClosing) { Cancel(); e.Cancel=true; Hide(); tray.ShowBalloonTip(1500,"TypeBridge","已收起到托盘。右键托盘图标可退出。",ToolTipIcon.Info); return; }
                Cancel(); SaveSettings(); Native.UnregisterHotKey(Handle,1);
                if(keyboardHook!=IntPtr.Zero) Native.UnhookWindowsHookEx(keyboardHook);
                keyboardHook=IntPtr.Zero;
                RemoveMouseHook(); tray.Visible=false; tray.Dispose();
            };
        }
        protected override void Dispose(bool disposing)
        {
            if(disposing) {
                if(IsHandleCreated) Native.UnregisterHotKey(Handle,1);
                if(keyboardHook!=IntPtr.Zero) { Native.UnhookWindowsHookEx(keyboardHook); keyboardHook=IntPtr.Zero; }
                RemoveMouseHook(); tray.Visible=false; tray.Dispose();
            }
            base.Dispose(disposing);
        }
        private static FlowLayoutPanel Flow() { return new FlowLayoutPanel { Dock=DockStyle.Fill,WrapContents=false,AutoSize=false,Margin=Padding.Empty }; }
        private void SetupNumber(NumericUpDown n,string name,int min,int max,int value) { n.Name=name; n.AccessibleName=name; n.Minimum=min; n.Maximum=max; n.Value=value; n.Width=78; n.ValueChanged+=delegate { SaveSettings(); }; }
        private static void AddNumber(FlowLayoutPanel row,string title,NumericUpDown n) { row.Controls.Add(new Label { Text=title,AutoSize=true,Padding=new Padding(0,5,0,0) }); row.Controls.Add(n); }
        private void Status(string text,bool error) { status.Text=text; status.ForeColor=error?Color.FromArgb(160,30,30):SystemColors.ControlText; }
        private void UpdateHint() { hint.Text=vmwareEndpoint==null?"自动识别目标。VMware 自动匹配当前虚拟机，使用本机自带的免驱键盘接口。":"VNC 兼容连接目标："+vmwareEndpoint.ServerName+"。请确认最内层输入位置。"; }
        private void Restore() { Show(); WindowState=FormWindowState.Normal; Activate(); }
        private void RegisterShortcut()
        {
            Native.UnregisterHotKey(Handle,1); uint mods=0x4000,key=0x77;
            if(hotkey.SelectedIndex==0) { mods|=3; key=0x56; } else if(hotkey.SelectedIndex==2) mods|=6;
            hotkeyOk=Native.RegisterHotKey(Handle,1,mods,key);
            int error=Marshal.GetLastWin32Error();
            Status(hotkeyOk?"快捷键已注册。Esc 或再次按快捷键可停止。":"注册快捷键失败（Windows 错误 "+error+"）。可更换组合键；按钮输入仍可使用。",!hotkeyOk);
        }
        protected override void WndProc(ref Message m)
        {
            if(m.Msg==0x0312 && m.WParam.ToInt32()==1) {
                if(Busy) Cancel(); else { var task=BeginRun(false); }
                return;
            }
            base.WndProc(ref m);
        }
        private IntPtr KeyboardCallback(int code,IntPtr wParam,IntPtr lParam)
        {
            if(code>=0) {
                var data=(Native.KeyboardHookData)Marshal.PtrToStructure(lParam,typeof(Native.KeyboardHookData));
                if(data.vk==27) {
                    bool down=wParam.ToInt32()==0x100 || wParam.ToInt32()==0x104;
                    if(down && Busy) { suppressEscape=true; Cancel(); return new IntPtr(1); }
                    if(!down && suppressEscape) { suppressEscape=false; return new IntPtr(1); }
                }
            }
            return Native.CallNextHookEx(keyboardHook,code,wParam,lParam);
        }
        private IntPtr MouseCallback(int code,IntPtr wParam,IntPtr lParam)
        {
            if(code>=0 && wParam.ToInt32()==0x202 && picking) {
                var data=(Native.MouseHookData)Marshal.PtrToStructure(lParam,typeof(Native.MouseHookData));
                IntPtr target=Native.GetAncestor(Native.WindowFromPhysicalPoint(data.point),2);
                picking=false; RemoveMouseHook();
                BeginInvoke(new Action(async delegate { await Run(pendingText,pendingOptions,target); }));
            }
            return Native.CallNextHookEx(mouseHook,code,wParam,lParam);
        }
        private void RemoveMouseHook() { if(mouseHook!=IntPtr.Zero) { Native.UnhookWindowsHookEx(mouseHook); mouseHook=IntPtr.Zero; } }
        private void CapturePreview()
        {
            try { preview.Text=ReadClipboard(); Status("已读取剪贴板。默认来源仍按上方选择。",false); }
            catch(Exception ex) { Status(ex.Message,true); }
        }
        private static string ReadClipboard()
        {
            if(!Clipboard.ContainsText(TextDataFormat.UnicodeText)) throw new InvalidOperationException("剪贴板中没有文字，未开始输入。");
            return Clipboard.GetText(TextDataFormat.UnicodeText);
        }
        private void LockControls(bool locked)
        {
            foreach(Control c in new Control[]{source,hotkey,keyDelay,startDelay,lineDelay,newlines,tabs,append,preview,read,start,pick,vmware}) c.Enabled=!locked;
            stop.Enabled=locked;
        }
        private async Task BeginRun(bool chooseClick)
        {
            if(Busy) return;
            try {
                if(keyboardHook==IntPtr.Zero) throw new InvalidOperationException("停止监听不可用，未开始输入。");
                pendingText=source.SelectedIndex==0?ReadClipboard():preview.Text;
                if(pendingText.Length==0) throw new InvalidOperationException("没有可输入的文字。");
                if(pendingText.Length>100000) throw new InvalidOperationException("单次最多 100000 个 UTF-16 单元，请分段输入。");
                pendingOptions=new TypingOptions { KeyDelayMs=(int)keyDelay.Value,LineDelayMs=(int)lineDelay.Value,NewlinesAsSpaces=newlines.Checked,TabsAsSpaces=tabs.Checked,AppendEnter=append.Checked };
                cancellation=new CancellationTokenSource(); LockControls(true); progress.Value=0;
                if(chooseClick) {
                    picking=true; mouseProc=MouseCallback; mouseHook=Native.SetWindowsHookEx(14,mouseProc,Native.GetModuleHandle(null),0);
                    if(mouseHook==IntPtr.Zero) throw new InvalidOperationException("无法监听目标点击，未开始输入。");
                    Status("请点击目标输入框；Esc 取消。文字已在启动时读取。",false); return;
                }
                await Run(pendingText,pendingOptions,IntPtr.Zero);
            } catch(Exception ex) { Finish(); Status(ex.Message,true); }
        }
        private async Task Run(string text,TypingOptions options,IntPtr selected)
        {
            try {
                var token=cancellation.Token; int milliseconds=(int)startDelay.Value*1000;
                var clock=System.Diagnostics.Stopwatch.StartNew();
                while(clock.ElapsedMilliseconds<milliseconds) {
                    token.ThrowIfCancellationRequested();
                    Status("将在 "+Math.Ceiling((milliseconds-clock.ElapsedMilliseconds)/1000.0)+" 秒后输入，请点击目标输入框。",false);
                    await Task.Delay(50,token);
                }
                // Allow the click that selected the target to finish activating its window.
                if(selected!=IntPtr.Zero) await Task.Delay(100,token);
                token.ThrowIfCancellationRequested();
                IntPtr target=selected==IntPtr.Zero?Native.GetForegroundWindow():selected;
                Status("正在识别目标和准备输入…",false);
                TargetProfile profile=TargetProfile.Inspect(target);
                VmwareCliTarget cliTarget=null;
                if(profile.IsVmware) {
                    VmwareCliKeyboard.Validate(TypingEngine.Normalize(text,options));
                    cliTarget=await VmwareCliKeyboard.ResolveAsync(target,token);
                }
                bool direct=cliTarget==null && vmwareEndpoint!=null && profile.IsVnc;
                string title=TypingEngine.CheckTarget(target,!direct&&cliTarget==null);
                if(direct) RfbKeyboardClient.GuardTarget(target,vmwareEndpoint.ServerName,profile.IsVmware);
                hint.Text="已识别："+profile.Name+" · "+title+"。请在完成后核对目标文字。";
                if(direct) hint.Text="VMware 内置 VNC 直连："+vmwareEndpoint.ServerName+"。仅英文数字和 ASCII 标点已验证；中文尚未实现。";
                if(cliTarget!=null) hint.Text="VMware 免驱键盘接口："+cliTarget.Name+"。已自动匹配目标；中文尚未实现。";
                Status("向「"+title+"」提交按键；接收端内容尚未核对。",false);
                Action<int,int> onProgress=delegate(int done,int total) {
                    if(IsDisposed || !IsHandleCreated) return;
                    BeginInvoke(new Action(delegate { progress.Maximum=Math.Max(1,total); progress.Value=Math.Min(done,progress.Maximum); status.Text="已提交 "+done+" / "+total+" 个字符；尚未核对接收端。"; }));
                };
                SendReport report;
                if(cliTarget!=null) report=await VmwareCliKeyboard.SendAsync(text,cliTarget,target,options,token,onProgress);
                else if(direct) {
                    RfbKeyboardClient.ValidateText(TypingEngine.Normalize(text,options));
                    using(var client=new RfbKeyboardClient()) {
                        await client.ConnectAsync(vmwareEndpoint,token);
                        if(client.ServerName!=vmwareEndpoint.ServerName) throw new InvalidOperationException("VNC 接口的虚拟机名称发生变化，未发送。请重新设置连接。");
                        report=await client.SendTextAsync(text,options,token,onProgress,delegate { RfbKeyboardClient.GuardTarget(target,vmwareEndpoint.ServerName,profile.IsVmware); });
                    }
                } else report=await Task.Run(async delegate { return await engine.SendAsync(text,target,options,token,onProgress).ConfigureAwait(false); });
                string partial=report.PartialStroke?" 最后一次按键可能已到达目标。":"";
                if(report.Outcome=="failed") Status("已停止："+report.Error+"（完整提交 "+report.Submitted+"）"+partial,true);
                else if(report.Outcome=="cancelled") Status("已取消。完整提交 "+report.Submitted+" / "+report.Total+" 个字符。"+partial,false);
                else Status("已提交 "+report.Submitted+" 个字符。请核对目标文字；此状态不代表接收成功。",false);
                if(!String.IsNullOrEmpty(report.Warning)) {
                    hint.Text=report.Warning;
                    if(report.Outcome=="submitted") Status("已提交 "+report.Submitted+" 个字符（含自动文字事件）。请核对目标文字；接收结果未核实。",false);
                    else Status(status.Text,true);
                }
            } catch(OperationCanceledException) { Status("已取消，倒计时期间未发送按键。",false); }
            catch(Exception ex) { Status("未开始输入："+ex.Message,true); }
            finally { Finish(); }
        }
        private void Cancel()
        {
            if(cancellation!=null) cancellation.Cancel();
            if(picking) { picking=false; RemoveMouseHook(); Finish(); Status("已取消目标选择，未发送按键。",false); }
        }
        private void Finish()
        {
            picking=false; RemoveMouseHook(); pendingText=null; pendingOptions=null;
            if(cancellation!=null) { cancellation.Dispose(); cancellation=null; }
            if(!IsDisposed) LockControls(false);
        }
        private void LoadSettings()
        {
            Preferences p=new Preferences();
            try { if(File.Exists(settingsPath)) p=new JavaScriptSerializer().Deserialize<Preferences>(File.ReadAllText(settingsPath)); }
            catch(Exception ex) { Status("设置读取失败，使用默认值："+ex.Message,true); }
            if(p==null) p=new Preferences();
            source.SelectedIndex=Math.Max(0,Math.Min(1,p.Source)); hotkey.SelectedIndex=Math.Max(0,Math.Min(2,p.Hotkey));
            keyDelay.Value=Math.Max(0,Math.Min(1000,p.KeyDelay)); startDelay.Value=Math.Max(0,Math.Min(60,p.StartDelay)); lineDelay.Value=Math.Max(0,Math.Min(60000,p.LineDelay));
            newlines.Checked=p.NewlinesAsSpaces; tabs.Checked=p.TabsAsSpaces; append.Checked=p.AppendEnter;
        }
        private void SaveSettings()
        {
            if(loading) return;
            try {
                var p=new Preferences { Source=source.SelectedIndex,Hotkey=hotkey.SelectedIndex,KeyDelay=(int)keyDelay.Value,StartDelay=(int)startDelay.Value,LineDelay=(int)lineDelay.Value,NewlinesAsSpaces=newlines.Checked,TabsAsSpaces=tabs.Checked,AppendEnter=append.Checked };
                File.WriteAllText(settingsPath,new JavaScriptSerializer().Serialize(p));
            } catch(Exception ex) { Status("设置未保存："+ex.Message,true); }
        }
    }
    internal static class Program
    {
        [STAThread] private static void Main()
        {
            bool created;
            using(var mutex=new Mutex(true,"Local\\TypeBridge-ClipboardTyper",out created)) {
                if(!created) { MessageBox.Show("TypeBridge 已在运行，请查看托盘。","TypeBridge"); return; }
                Native.SetProcessDPIAware(); Application.EnableVisualStyles(); Application.SetCompatibleTextRenderingDefault(false); Application.Run(new MainForm());
            }
        }
    }
}
