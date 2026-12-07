using System;
using System.Collections.Generic;
using System.IO;
using System.Runtime.InteropServices;
using System.Text;
using System.Web.Script.Serialization;
using System.Windows.Forms;

// Independent receiver for hardware-path experiments. It observes text,
// WM_INPUT and the injected flag separately; none implies either of the others.
internal sealed class RawKeyboardReceiver : Form
{
    [StructLayout(LayoutKind.Sequential)] private struct RawDevice { public ushort page,usage; public uint flags; public IntPtr target; }
    [StructLayout(LayoutKind.Sequential)] private struct HookKey { public uint vk,scan,flags,time; public IntPtr extra; }
    private delegate IntPtr HookProc(int code,IntPtr message,IntPtr data);
    [DllImport("user32.dll",SetLastError=true)] private static extern bool RegisterRawInputDevices(RawDevice[] devices,uint count,uint size);
    [DllImport("user32.dll",SetLastError=true)] private static extern uint GetRawInputData(IntPtr raw,uint command,IntPtr data,ref uint size,uint headerSize);
    [DllImport("user32.dll",SetLastError=true)] private static extern IntPtr SetWindowsHookEx(int id,HookProc callback,IntPtr module,uint thread);
    [DllImport("user32.dll")] private static extern IntPtr CallNextHookEx(IntPtr hook,int code,IntPtr message,IntPtr data);
    [DllImport("user32.dll")] private static extern bool UnhookWindowsHookEx(IntPtr hook);
    [DllImport("kernel32.dll",CharSet=CharSet.Unicode)] private static extern IntPtr GetModuleHandle(string name);
    private readonly TextBox edit=new TextBox { Multiline=true,AcceptsReturn=true,AcceptsTab=true,Dock=DockStyle.Fill };
    private readonly List<object> raw=new List<object>(),hooks=new List<object>();
    private readonly string output;
    private HookProc hookProc;
    private IntPtr hook;
    private bool registered;
    private int rawError;
    private int hookError;
    private void Save()
    {
        var report=new { text=edit.Text,raw_input_registered=registered,raw_input_registration_error=rawError,hook_installed=hook!=IntPtr.Zero,hook_error=hookError,raw_keyboard_events=raw,low_level_hook_events=hooks };
        File.WriteAllText(output,new JavaScriptSerializer().Serialize(report),new UTF8Encoding(false));
    }
    internal RawKeyboardReceiver(string path)
    {
        output=path;Text="TypeBridge Raw Keyboard Receiver";Width=680;Height=380;
        var clear=new Button {Text="Clear raw keyboard observations",Dock=DockStyle.Top,Height=36};
        clear.Click+=delegate { raw.Clear();hooks.Clear();edit.Clear();Save(); };
        Controls.Add(edit);Controls.Add(clear);edit.TextChanged+=delegate {Save();};
        Shown+=delegate {
            registered=RegisterRawInputDevices(new[]{new RawDevice {page=1,usage=6,flags=0x100,target=Handle}},1,(uint)Marshal.SizeOf(typeof(RawDevice)));
            rawError=registered?0:Marshal.GetLastWin32Error();
            hookProc=Observe;hook=SetWindowsHookEx(13,hookProc,GetModuleHandle(null),0);
            hookError=hook==IntPtr.Zero?Marshal.GetLastWin32Error():0;
            Save();File.WriteAllText(output+".handles",Handle.ToInt64()+","+edit.Handle.ToInt64());edit.Focus();
        };
        FormClosed+=delegate {if(hook!=IntPtr.Zero)UnhookWindowsHookEx(hook);};
    }
    private IntPtr Observe(int code,IntPtr message,IntPtr data)
    {
        if(code>=0) {
            var key=(HookKey)Marshal.PtrToStructure(data,typeof(HookKey));
            hooks.Add(new {vk=key.vk,scan=key.scan,flags=key.flags,injected=(key.flags&16)!=0,up=(key.flags&128)!=0});Save();
        }
        return CallNextHookEx(hook,code,message,data);
    }
    protected override void WndProc(ref Message m)
    {
        if(m.Msg==0xff) {
            uint header=(uint)(8+2*IntPtr.Size),size=0;
            if(GetRawInputData(m.LParam,0x10000003,IntPtr.Zero,ref size,header)==0 && size>=header+16) {
                IntPtr buffer=Marshal.AllocHGlobal((int)size);
                try {
                    if(GetRawInputData(m.LParam,0x10000003,buffer,ref size,header)==size && Marshal.ReadInt32(buffer)==1) {
                        int offset=(int)header;
                        raw.Add(new {device=Marshal.ReadIntPtr(buffer,8).ToInt64(),scan=(ushort)Marshal.ReadInt16(buffer,offset),flags=(ushort)Marshal.ReadInt16(buffer,offset+2),vk=(ushort)Marshal.ReadInt16(buffer,offset+6),message=Marshal.ReadInt32(buffer,offset+8)});Save();
                    }
                } finally {Marshal.FreeHGlobal(buffer);}
            }
        }
        base.WndProc(ref m);
    }
    [STAThread] private static void Main(string[] args)
    {
        if(args.Length!=1)throw new ArgumentException("Expected a local output file");
        Application.EnableVisualStyles();Application.Run(new RawKeyboardReceiver(args[0]));
    }
}
