using System;
using System.Collections.Generic;
using System.Drawing;
using System.IO;
using System.Text;
using System.Threading;
using System.Web.Script.Serialization;
using System.Windows.Forms;
using TypeBridge;

// Executable tests of production classification and event planning. No call
// to SendInput: this report explicitly does NOT stand in for guest acceptance.
internal static class AutoRoutingTests
{
    private static readonly List<object> results=new List<object>();
    private static int failures;
    private static void Test(string name,Action body)
    {
        try { body(); results.Add(new {name=name,passed=true}); Console.WriteLine("PASS "+name); }
        catch(Exception ex) { failures++; results.Add(new {name=name,passed=false,error=ex.Message}); Console.WriteLine("FAIL "+name+": "+ex.Message); }
    }
    private static void Assert(bool value,string message) { if(!value) throw new Exception(message); }
    private static string Decode(List<TypingEngine.Stroke> plan,IntPtr layout,bool caps)
    {
        byte[] state=new byte[256]; if(caps) state[0x14]=1;
        StringBuilder text=new StringBuilder();
        foreach(var stroke in plan) foreach(var e in stroke.Events) {
            Assert(e.type==1,"Not a keyboard event");
            bool up=(e.data.key.flags&2)!=0;
            if((e.data.key.flags&4)!=0) { if(!up) text.Append((char)e.data.key.scan); continue; }
            Assert((e.data.key.flags&8)!=0 && e.data.key.vk==0,"Physical key must use KEYEVENTF_SCANCODE and no virtual key");
            uint scan=e.data.key.scan;
            if((e.data.key.flags&1)!=0) scan|=0xe000;
            uint vk=Native.MapVirtualKeyEx(scan,3,layout);
            Assert(vk!=0,"Scan code does not map back to a key");
            if(vk==0xa0||vk==0xa1) { state[0x10]=(byte)(up?0:128); continue; }
            if(vk==0xa2||vk==0xa3) { state[0x11]=(byte)(up?0:128); continue; }
            if(vk==0xa4||vk==0xa5) { state[0x12]=(byte)(up?0:128); state[0x11]=state[0x12]; continue; }
            if(up) continue;
            if(vk==13) { text.Append('\n'); continue; }
            if(vk==9) { text.Append('\t'); continue; }
            char[] buf=new char[8]; int n=Native.ToUnicodeEx(vk,e.data.key.scan,state,buf,buf.Length,4,layout);
            Assert(n>0,"Key did not produce text"); text.Append(buf,0,n);
        }
        return text.ToString();
    }
    private static List<Control> All(Control parent)
    {
        var all=new List<Control>();
        foreach(Control c in parent.Controls) { all.Add(c); all.AddRange(All(c)); }
        return all;
    }
    [STAThread] private static int Main(string[] args)
    {
        Native.SetProcessDPIAware(); Application.EnableVisualStyles();
        string output=Path.GetFullPath(args[0]); Directory.CreateDirectory(output);
        IntPtr layout=Native.GetKeyboardLayout(0);
        string[] processes={"vmware","vmplayer","vmrc","VirtualBoxVM","vmconnect","vncviewer","tvnviewer","vncviewer64","remote-viewer","qemu-system-x86_64"};
        string sample="Abc XYZ 019 @#$%^&*()_+-=[]{};:'\",.<>/?\\|`~\n\t";
        foreach(string process in processes) {
            string signature=process;
            Test("route_and_scancode_plan_"+signature,delegate {
                var profile=TargetProfile.Detect(signature,"Guest window","");
                Assert(profile.IsConsole,"Console not detected"); Assert(profile.KeyHoldMs>=10 && profile.MinimumDelayMs>=30,"Console timing protection missing");
                var plan=TypingEngine.Plan(sample,profile,layout,false,CancellationToken.None);
                Assert(Decode(plan,layout,false)==sample,"Decoded event stream differs from input");
            });
        }
        foreach(string browser in new[]{"msedge","chrome","firefox"}) {
            string process=browser;
            Test("novnc_browser_detection_"+browser,delegate {
                var profile=TargetProfile.Detect(process,"QEMU 100 - noVNC",""); Assert(profile.IsConsole,"noVNC missed");
                Assert(Decode(TypingEngine.Plan(sample,profile,layout,false,CancellationToken.None),layout,false)==sample,"noVNC plan mismatch");
            });
        }
        Test("vnc_conservative_timing_without_inner_vm_detection",delegate {
            foreach(string process in new[]{"vncviewer","tvnviewer","vncviewer64"}) {
                var p=TargetProfile.Detect(process,"remote Windows","");
                Assert(p.IsConsole && p.KeyHoldMs>=20 && p.MinimumDelayMs>=50,"Outer VNC lacks multi-hop timing");
                Assert(Decode(TypingEngine.Plan(sample,p,layout,false,CancellationToken.None),layout,false)==sample,"Outer VNC key plan changes text");
            }
        });
        Test("novnc_conservative_timing_without_inner_vm_detection",delegate {
            var p=TargetProfile.Detect("msedge","remote Windows - noVNC","Chrome_WidgetWin_1");
            Assert(p.IsConsole && p.KeyHoldMs>=20 && p.MinimumDelayMs>=50,"Outer noVNC lacks multi-hop timing");
        });
        Test("local_mixed_unicode_auto",delegate {
            var p=TargetProfile.Detect("notepad","notes",""); string text="Hello 中文，Ω 😀";
            var plan=TypingEngine.Plan(text,p,layout,false,CancellationToken.None);
            Assert(Decode(plan,layout,false)==text,"Mixed text mismatch");
            Assert(plan.TrueForAll(x=>x.Unicode),"Local text should bypass host IME key conversion");
        });
        Test("local_title_is_not_misclassified_as_console",delegate {
            Assert(!TargetProfile.Detect("notepad","noVNC notes.txt","").IsConsole,"False positive from filename");
        });
        Test("ordinary_browser_preserves_unicode_route",delegate {
            Assert(!TargetProfile.Detect("msedge","Editor - Microsoft Edge","Chrome_WidgetWin_1").IsConsole,"Ordinary browser misclassified");
        });
        Test("rdp_unicode_route",delegate {
            var p=TargetProfile.Detect("mstsc","Remote","");
            Assert(p.IsRemoteDesktop && !p.IsConsole,"RDP incorrectly uses the console policy");
            Assert(Decode(TypingEngine.Plan("远程 Hello",p,layout,false,CancellationToken.None),layout,false)=="远程 Hello","RDP plan mismatch");
        });
        Test("console_chinese_automatically_uses_unicode_events",delegate {
            foreach(string name in new[]{"vmware","VirtualBoxVM","vmconnect","vncviewer"}) {
                string text="TBTEST: 签退二维码";
                var plan=TypingEngine.Plan(text,TargetProfile.Detect(name,"Guest",""),layout,false,CancellationToken.None);
                Assert(Decode(plan,layout,false)==text,"Mixed scan/Unicode events changed Chinese text");
                Assert(plan.Exists(x=>x.Unicode) && plan.Exists(x=>!x.Unicode),"Console must automatically mix key and text events");
            }
        });
        Test("capslock_scan_roundtrip",delegate {
            var plan=TypingEngine.Plan("aAbBzZ019!?",TargetProfile.Detect("vmconnect","Guest",""),layout,true,CancellationToken.None);
            Assert(Decode(plan,layout,true)=="aAbBzZ019!?","CapsLock changes output");
        });
        Test("cancellation_during_preflight",delegate {
            var c=new CancellationTokenSource(); c.Cancel();
            try { TypingEngine.Plan(sample,TargetProfile.Detect("vmware","Guest",""),layout,false,c.Token); throw new Exception("Cancellation ignored"); }
            catch(OperationCanceledException) { }
        });
        Test("no_mode_selector_in_actual_form",delegate {
            using(var form=new MainForm()) {
                var controls=All(form); int selectors=0;
                foreach(var c in controls) if(c is ComboBox) { selectors++; Assert(c.Name!="Mode","Mode selector still present"); }
                Assert(selectors==2,"Expected source and hotkey selectors only");
                Assert(controls.Exists(c=>c.Text=="自动识别目标"),"Automatic routing label missing");
                form.Show(); Application.DoEvents(); form.PerformLayout();
                using(var bitmap=new Bitmap(form.Width,form.Height)) { form.DrawToBitmap(bitmap,new Rectangle(0,0,bitmap.Width,bitmap.Height)); bitmap.Save(Path.Combine(output,"auto-ui.png")); }
            }
        });
        var report=new { timestamp=DateTime.UtcNow.ToString("o"),scope="production target classifier and keyboard event planner; independent scan-code decode",sendInputTested=false,realVirtualMachinesTested=false,tests=results };
        File.WriteAllText(Path.Combine(output,"auto-routing.json"),new JavaScriptSerializer().Serialize(report),new UTF8Encoding(false));
        return failures==0?0:1;
    }
}
