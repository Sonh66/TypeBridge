using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Text;
using System.Threading;
using System.Threading.Tasks;

namespace TypeBridge
{
    public sealed class TypingOptions
    {
        public int KeyDelayMs=25;
        public int LineDelayMs=0;
        public bool NewlinesAsSpaces;
        public bool TabsAsSpaces=true;
        public bool AppendEnter;
    }
    public sealed class SendReport
    {
        public int Submitted,Total;
        public string Outcome,Error;
        public long ElapsedMs;
        public string TargetKind;
        public int PhysicalCharacters,UnicodeCharacters;
        public string Warning;
        public bool PartialStroke;
        public bool ReceiverVerified { get { return false; } }
    }
    public sealed class TypingEngine
    {
        internal sealed class Stroke { internal Native.Input[] Events; internal bool Newline; internal bool Unicode; }
        public static string Normalize(string text,TypingOptions options)
        {
            string s=text.Replace("\r\n","\n").Replace("\r","\n");
            if(options.NewlinesAsSpaces) s=s.Replace('\n',' ');
            if(options.TabsAsSpaces) s=s.Replace("\t","    ");
            if(options.AppendEnter) s+="\n";
            return s;
        }
        internal static void Guard(IntPtr target)
        {
            if(target==IntPtr.Zero || Native.GetForegroundWindow()!=target) throw new InvalidOperationException("目标窗口已改变，已停止，防止输入到其他窗口。");
            IntPtr desktop=Native.OpenInputDesktop(0,false,1);
            if(desktop==IntPtr.Zero) throw new InvalidOperationException("当前输入桌面不可访问，已停止。");
            Native.CloseDesktop(desktop);
        }
        internal static string CheckTarget(IntPtr target,bool nativeInput=true)
        {
            Guard(target);
            uint pid; Native.GetWindowThreadProcessId(target,out pid);
            if(pid==(uint)Process.GetCurrentProcess().Id) throw new InvalidOperationException("请点击其他应用的输入框，不能向本工具自身输入。");
            if(nativeInput && Native.Integrity(pid)>Native.Integrity((uint)Process.GetCurrentProcess().Id)) throw new InvalidOperationException("目标窗口权限更高。请使用相同权限运行本工具，当前未发送。");
            StringBuilder sb=new StringBuilder(512); Native.GetWindowText(target,sb,sb.Capacity); return sb.ToString();
        }
        private static bool IsDown(int key) { return (Native.GetAsyncKeyState(key)&0x8000)!=0; }
        private static bool TriggerHeld()
        {
            int[] keys={0x10,0x11,0x12,0x5B,0x5C,0x56,0x77};
            foreach(int key in keys) if(IsDown(key)) return true;
            return false;
        }
        private static async Task Wait(int milliseconds,IntPtr target,CancellationToken token)
        {
            Stopwatch clock=Stopwatch.StartNew();
            while(clock.ElapsedMilliseconds<milliseconds) {
                token.ThrowIfCancellationRequested(); Guard(target);
                await Task.Delay(Math.Min(20,Math.Max(1,milliseconds-(int)clock.ElapsedMilliseconds)),token).ConfigureAwait(false);
            }
        }
        private static Native.Input[] KeyStroke(ushort vk,IntPtr layout,bool shift,bool altGr)
        {
            uint mapped=Native.MapVirtualKeyEx(vk,4,layout);
            ushort scan=(ushort)(mapped&255); bool extended=(mapped&0xff00)==0xe000;
            if(scan==0) throw new InvalidOperationException("无法生成目标按键的扫描码。");
            List<Native.Input> events=new List<Native.Input>();
            // Right Alt alone: avoid a synthetic Ctrl+Alt shortcut being swallowed by the browser.
            if(altGr) events.Add(Native.Scan(0x38,false,true));
            if(shift) events.Add(Native.Scan(0x2A,false,false));
            events.Add(Native.Scan(scan,false,extended)); events.Add(Native.Scan(scan,true,extended));
            if(shift) events.Add(Native.Scan(0x2A,true,false));
            if(altGr) events.Add(Native.Scan(0x38,true,true));
            return events.ToArray();
        }
        private static char Produced(ushort vk,ushort scan,bool shift,bool altGr,bool caps,IntPtr layout)
        {
            byte[] state=new byte[256]; if(shift) state[0x10]=128;
            if(altGr) { state[0x11]=128; state[0x12]=128; }
            if(caps) state[0x14]=1;
            char[] chars=new char[8]; int n=Native.ToUnicodeEx(vk,scan,state,chars,chars.Length,4,layout);
            return n==1?chars[0]:'\0';
        }
        internal static List<Stroke> Plan(string text,TargetProfile profile,IntPtr layout,bool caps,CancellationToken token)
        {
            List<Stroke> plan=new List<Stroke>();
            for(int i=0;i<text.Length;i++) {
                token.ThrowIfCancellationRequested();
                char c=text[i]; Native.Input[] events=null; bool unicode=false;
                if(c=='\n'||c=='\t') events=KeyStroke((ushort)(c=='\n'?13:9),layout,false,false);
                else if(char.IsControl(c)) throw new InvalidOperationException("第 "+(i+1)+" 个字符为不支持的控制字符 U+"+((int)c).ToString("X4")+"，未开始输入。");
                else {
                    short mapped=Native.VkKeyScanEx(c,layout);
                    if(profile.IsConsole && mapped!=-1 && !char.IsSurrogate(c)) {
                        ushort vk=(ushort)(mapped&255); int modifiers=(mapped>>8)&255;
                        bool shift=(modifiers&1)!=0, altGr=(modifiers&6)==6;
                        ushort scan=(ushort)(Native.MapVirtualKeyEx(vk,4,layout)&255);
                        if(scan!=0 && (modifiers&~7)==0 && ((modifiers&6)==0||altGr)) {
                            if(Produced(vk,scan,shift,altGr,caps,layout)!=c) shift=!shift;
                            if(Produced(vk,scan,shift,altGr,caps,layout)==c) events=KeyStroke(vk,layout,shift,altGr);
                        }
                    }
                    if(events==null) {
                        unicode=true;
                        if(char.IsHighSurrogate(c)) {
                            if(i+1>=text.Length||!char.IsLowSurrogate(text[i+1])) throw new InvalidOperationException("无效的 Unicode 代理对。");
                            char low=text[++i]; events=new[]{Native.Unicode(c,false),Native.Unicode(c,true),Native.Unicode(low,false),Native.Unicode(low,true)};
                        } else {
                            if(char.IsLowSurrogate(c)) throw new InvalidOperationException("无效的 Unicode 代理对。");
                            events=new[]{Native.Unicode(c,false),Native.Unicode(c,true)};
                        }
                    }
                }
                plan.Add(new Stroke { Events=events,Newline=c=='\n',Unicode=unicode });
            }
            return plan;
        }
        private static async Task SendStroke(Stroke stroke,TargetProfile profile,IntPtr target,CancellationToken token)
        {
            int holdMs=profile.KeyHoldMs;
            IntPtr eventWindow=IntPtr.Zero,layout=IntPtr.Zero;
            if(profile.BrowserConsole) {
                uint pid; uint thread=Native.GetWindowThreadProcessId(target,out pid);
                var info=new Native.GuiThreadInfo { size=(uint)System.Runtime.InteropServices.Marshal.SizeOf(typeof(Native.GuiThreadInfo)) };
                if(Native.GetGUIThreadInfo(thread,ref info)) eventWindow=info.focus;
                layout=Native.GetKeyboardLayout(thread);
            }
            // BMP Unicode key-down/up also needs spacing in browser consoles.
            // Keep surrogate pairs together so a local text receiver can join them.
            if(holdMs<=0 || (stroke.Unicode && stroke.Events.Length>2)) { Native.Send(stroke.Events); return; }
            int split=0;
            while(split<stroke.Events.Length && (stroke.Events[split].data.key.flags&2)==0) split++;
            if(split==0||split==stroke.Events.Length) throw new InvalidOperationException("键盘事件序列无效，已停止。");
            Native.Input[] down=new Native.Input[split],up=new Native.Input[stroke.Events.Length-split];
            Array.Copy(stroke.Events,0,down,0,down.Length); Array.Copy(stroke.Events,split,up,0,up.Length);
            try { Native.Send(down); await Wait(holdMs,target,token).ConfigureAwait(false); }
            finally {
                // Key-up must also be sent after focus changes or cancellation,
                // so neither the letter nor a modifier stays logically held.
                Native.Send(up);
                // Some browsers lose the packet release for fullwidth symbols.
                // Explicitly release the logical VK_PACKET key as well.
                bool lostFocus=Native.GetForegroundWindow()!=target;
                if(profile.BrowserConsole && (stroke.Unicode||lostFocus)) {
                    foreach(var release in up) {
                        bool unicode=(release.data.key.flags&4)!=0;
                        bool extended=(release.data.key.flags&1)!=0;
                        uint scan=unicode?0u:release.data.key.scan;
                        uint vk=unicode?0xE7u:Native.MapVirtualKeyEx(scan|(extended?0xE000u:0u),3,layout);
                        if(vk==0xA0||vk==0xA1) vk=0x10;
                        if(vk==0xA2||vk==0xA3) vk=0x11;
                        if(vk==0xA4||vk==0xA5) vk=0x12;
                        uint param=0xC0000001u|(scan<<16)|(extended?0x01000000u:0);
                        if(eventWindow==IntPtr.Zero||vk==0||!Native.PostMessage(eventWindow,vk==0x12?0x105u:0x101u,new IntPtr(vk),new IntPtr(unchecked((int)param))))
                            throw new InvalidOperationException("浏览器按键松开消息失败，已停止。");
                    }
                    if(lostFocus) Native.PostMessage(eventWindow,8,Native.GetForegroundWindow(),IntPtr.Zero);
                }
            }
        }
        public async Task<SendReport> SendAsync(string text,IntPtr target,TypingOptions options,CancellationToken token,Action<int,int> progress)
        {
            SendReport result=new SendReport(); Stopwatch clock=Stopwatch.StartNew(); bool sentAny=false; ImeScope ime=null;
            try {
                if(options.KeyDelayMs<0||options.KeyDelayMs>1000||options.LineDelayMs<0||options.LineDelayMs>60000) throw new ArgumentOutOfRangeException("输入间隔超出范围。");
                CheckTarget(target);
                TargetProfile profile=TargetProfile.Inspect(target); result.TargetKind=profile.Name;
                Stopwatch release=Stopwatch.StartNew();
                while(TriggerHeld()) {
                    if(release.ElapsedMilliseconds>5000) throw new InvalidOperationException("启动快捷键或修饰键一直未松开，已停止。");
                    await Wait(20,target,token).ConfigureAwait(false);
                }
                uint pid; uint thread=Native.GetWindowThreadProcessId(target,out pid); IntPtr layout=Native.GetKeyboardLayout(thread);
                bool caps=(Native.GetKeyState(0x14)&1)!=0;
                string normalized=Normalize(text,options);
                if(normalized.Length==0) throw new InvalidOperationException("没有可输入的文字。");
                List<Stroke> plan=Plan(normalized,profile,layout,caps,token); result.Total=plan.Count;
                foreach(Stroke item in plan) { if(item.Unicode) result.UnicodeCharacters++; else result.PhysicalCharacters++; }
                if(profile.IsConsole && result.UnicodeCharacters>0)
                    result.Warning="已自动尝试中文/Unicode 文字输入，远端接收结果尚未核实。";
                if(profile.IsConsole) ime=ImeScope.Prepare(target);
                foreach(Stroke stroke in plan) {
                    token.ThrowIfCancellationRequested(); Guard(target);
                    if(Native.GetKeyboardLayout(thread)!=layout||((Native.GetKeyState(0x14)&1)!=0)!=caps) throw new InvalidOperationException("键盘布局或 CapsLock 状态发生变化，已停止。");
                    if(IsDown(0x10)||IsDown(0x11)||IsDown(0x12)||IsDown(0x5B)||IsDown(0x5C)) throw new InvalidOperationException("检测到外部修饰键，已停止。");
                    sentAny=true;
                    try { await SendStroke(stroke,profile,target,token).ConfigureAwait(false); }
                    catch { result.PartialStroke=true; throw; }
                    result.Submitted++;
                    if(progress!=null && (result.Submitted%8==0 || result.Submitted==result.Total)) progress(result.Submitted,result.Total);
                    int delay=Math.Max(options.KeyDelayMs,profile.MinimumDelayMs)+(stroke.Newline&&result.Submitted<result.Total?options.LineDelayMs:0);
                    // Even at zero configured delay, yield to the input queue and
                    // cancellation hook. Do not monopolize the UI or flood it.
                    await Wait(Math.Max(1,delay),target,token).ConfigureAwait(false);
                }
                result.Outcome="submitted";
            } catch(OperationCanceledException) { result.Outcome="cancelled"; }
            catch(Exception ex) { result.Outcome="failed"; result.Error=ex.Message; }
            finally {
                if(sentAny) Native.ReleaseModifiers();
                if(ime!=null) {
                    ime.Dispose();
                    if(!String.IsNullOrEmpty(ime.RestoreWarning)) result.Warning=(result.Warning??"")+" "+ime.RestoreWarning;
                }
                result.ElapsedMs=clock.ElapsedMilliseconds;
            }
            return result;
        }
    }
}
