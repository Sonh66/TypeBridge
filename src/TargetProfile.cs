using System;
using System.Diagnostics;
using System.Text;

namespace TypeBridge
{
    // A routing hint from the host window, not a claim about the guest's OS or
    // keyboard layout. Known consoles mix scan-code keys and Unicode text;
    // ordinary windows use direct Unicode text events.
    internal sealed class TargetProfile
    {
        internal string Name;
        internal bool IsConsole;
        internal bool IsRemoteDesktop;
        internal int MinimumDelayMs;
        internal int KeyHoldMs;
        internal bool BrowserConsole;
        internal bool IsVmware, IsVnc;

        internal static TargetProfile Detect(string processName,string title,string windowClass)
        {
            string p=(processName??"").ToLowerInvariant();
            if(p.EndsWith(".exe")) p=p.Substring(0,p.Length-4);
            string t=(title??"").ToLowerInvariant(), c=(windowClass??"").ToLowerInvariant();
            string name=null;
            if(p=="vmware"||p=="vmplayer"||p=="vmrc"||p=="vmware-remotemks"||c=="vmuiframe") name="VMware";
            else if(p=="virtualboxvm"||p=="virtualbox") name="VirtualBox";
            else if(p=="vmconnect") name="Hyper-V";
            else if(p=="vncviewer"||p=="tvnviewer"||p=="vncviewer64"||p=="uvnc"||p=="ultravnc"||p=="turbovnc")
                return new TargetProfile { Name="VNC（逐层按键转发）",IsConsole=true,IsVnc=true,MinimumDelayMs=50,KeyHoldMs=20 };
            else if(p.StartsWith("qemu-system-")||p=="remote-viewer"||p=="virt-viewer") name="QEMU / SPICE";
            else if(p=="prl_client_app") name="Parallels";
            if(name!=null) return new TargetProfile { Name=name,IsVmware=name=="VMware",IsConsole=true,MinimumDelayMs=30,KeyHoldMs=10 };
            if(p=="mstsc"||p=="msrdc"||c=="tscshellcontainerclass") return new TargetProfile { Name="远程桌面",IsRemoteDesktop=true,MinimumDelayMs=20 };
            bool browser=p=="msedge"||p=="chrome"||p=="firefox"||p=="brave"||p=="opera"||p=="vivaldi"||c.StartsWith("chrome_widgetwin_");
            if(browser && (t.Contains("novnc")||t.Contains("vnc")||t.Contains("proxmox")||t.Contains("vsphere")||t.Contains("vmware")||t.Contains("virtual machine console")||t.Contains("kvm console")))
                return new TargetProfile { Name="网页虚拟机控制台（逐层按键转发）",IsConsole=true,BrowserConsole=true,IsVnc=t.Contains("vnc"),MinimumDelayMs=50,KeyHoldMs=20 };
            return new TargetProfile { Name=browser?"浏览器":"应用窗口" };
        }

        internal static TargetProfile Inspect(IntPtr target)
        {
            uint pid; Native.GetWindowThreadProcessId(target,out pid);
            string processName="";
            try { using(Process process=Process.GetProcessById((int)pid)) processName=process.ProcessName; }
            catch(ArgumentException) { throw new InvalidOperationException("目标进程已退出。"); }
            catch(System.ComponentModel.Win32Exception) { /* Fall back to class and title. */ }
            StringBuilder title=new StringBuilder(1024),className=new StringBuilder(256);
            Native.GetWindowText(target,title,title.Capacity); Native.GetClassName(target,className,className.Capacity);
            return Detect(processName,title.ToString(),className.ToString());
        }
    }
}
