using System;
using System.ComponentModel;
using System.Diagnostics;
using System.Runtime.InteropServices;
using System.Text;

namespace TypeBridge
{
    internal static class Native
    {
        [StructLayout(LayoutKind.Sequential)] internal struct MouseInput { public int x,y; public uint data,flags,time; public IntPtr extra; }
        [StructLayout(LayoutKind.Sequential)] internal struct KeyInput { public ushort vk,scan; public uint flags,time; public IntPtr extra; }
        [StructLayout(LayoutKind.Explicit)] internal struct InputUnion { [FieldOffset(0)] public MouseInput mouse; [FieldOffset(0)] public KeyInput key; }
        [StructLayout(LayoutKind.Sequential)] internal struct Input { public uint type; public InputUnion data; }
        [StructLayout(LayoutKind.Sequential)] internal struct Point { public int X,Y; }
        [StructLayout(LayoutKind.Sequential)] internal struct MouseHookData { public Point point; public uint mouseData,flags,time; public IntPtr extra; }
        [StructLayout(LayoutKind.Sequential)] internal struct KeyboardHookData { public uint vk,scan,flags,time; public IntPtr extra; }
        [StructLayout(LayoutKind.Sequential)] internal struct GuiThreadInfo { public uint size,flags; public IntPtr active,focus,capture,menuOwner,moveSize,caret; public int left,top,right,bottom; }
        internal delegate IntPtr HookProc(int code, IntPtr wParam, IntPtr lParam);
        [DllImport("user32.dll", SetLastError=true)] internal static extern uint SendInput(uint count, Input[] inputs, int size);
        [DllImport("user32.dll")] internal static extern IntPtr GetForegroundWindow();
        [DllImport("user32.dll")] internal static extern IntPtr GetAncestor(IntPtr window,uint flags);
        [DllImport("user32.dll")] internal static extern IntPtr WindowFromPoint(Point point);
        [DllImport("user32.dll")] internal static extern IntPtr WindowFromPhysicalPoint(Point point);
        [DllImport("user32.dll")] internal static extern uint GetWindowThreadProcessId(IntPtr window,out uint pid);
        [DllImport("user32.dll")] internal static extern IntPtr GetKeyboardLayout(uint thread);
        [DllImport("user32.dll",CharSet=CharSet.Unicode)] internal static extern short VkKeyScanEx(char c,IntPtr layout);
        [DllImport("user32.dll")] internal static extern uint MapVirtualKeyEx(uint key,uint type,IntPtr layout);
        [DllImport("user32.dll",CharSet=CharSet.Unicode)] internal static extern int ToUnicodeEx(uint key,uint scan,byte[] state,[Out] char[] output,int size,uint flags,IntPtr layout);
        [DllImport("user32.dll")] internal static extern short GetAsyncKeyState(int key);
        [DllImport("user32.dll")] internal static extern short GetKeyState(int key);
        [DllImport("user32.dll",SetLastError=true)] internal static extern bool RegisterHotKey(IntPtr window,int id,uint modifiers,uint key);
        [DllImport("user32.dll")] internal static extern bool UnregisterHotKey(IntPtr window,int id);
        [DllImport("user32.dll",SetLastError=true)] internal static extern IntPtr SetWindowsHookEx(int kind,HookProc proc,IntPtr module,uint thread);
        [DllImport("user32.dll")] internal static extern bool UnhookWindowsHookEx(IntPtr hook);
        [DllImport("user32.dll")] internal static extern IntPtr CallNextHookEx(IntPtr hook,int code,IntPtr wParam,IntPtr lParam);
        [DllImport("kernel32.dll",CharSet=CharSet.Unicode)] internal static extern IntPtr GetModuleHandle(string name);
        [DllImport("user32.dll")] internal static extern bool SetProcessDPIAware();
        [DllImport("user32.dll",CharSet=CharSet.Unicode)] internal static extern int GetWindowText(IntPtr window,StringBuilder title,int size);
        [DllImport("user32.dll",CharSet=CharSet.Unicode)] internal static extern int GetClassName(IntPtr window,StringBuilder name,int size);
        [DllImport("user32.dll",SetLastError=true)] internal static extern IntPtr OpenInputDesktop(uint flags,bool inherit,uint access);
        [DllImport("user32.dll")] internal static extern bool CloseDesktop(IntPtr desktop);
        [DllImport("user32.dll",SetLastError=true)] internal static extern bool GetGUIThreadInfo(uint thread,ref GuiThreadInfo info);
        [DllImport("imm32.dll")] internal static extern IntPtr ImmGetDefaultIMEWnd(IntPtr window);
        [DllImport("user32.dll",SetLastError=true)] internal static extern IntPtr SendMessageTimeout(IntPtr window,uint message,IntPtr wParam,IntPtr lParam,uint flags,uint timeout,out IntPtr result);
        [DllImport("user32.dll",SetLastError=true)] internal static extern bool PostMessage(IntPtr window,uint message,IntPtr wParam,IntPtr lParam);
        [DllImport("kernel32.dll",SetLastError=true)] internal static extern IntPtr OpenProcess(uint access,bool inherit,uint pid);
        [DllImport("kernel32.dll")] internal static extern bool CloseHandle(IntPtr handle);
        [DllImport("advapi32.dll",SetLastError=true)] internal static extern bool OpenProcessToken(IntPtr process,uint access,out IntPtr token);
        [DllImport("advapi32.dll",SetLastError=true)] internal static extern bool GetTokenInformation(IntPtr token,int kind,IntPtr buffer,int size,out int needed);
        [DllImport("advapi32.dll")] internal static extern IntPtr GetSidSubAuthorityCount(IntPtr sid);
        [DllImport("advapi32.dll")] internal static extern IntPtr GetSidSubAuthority(IntPtr sid,uint index);

        internal static int Integrity(uint pid)
        {
            IntPtr process=OpenProcess(0x1000,false,pid), token=IntPtr.Zero, buffer=IntPtr.Zero;
            if(process==IntPtr.Zero) throw new InvalidOperationException("无法检查目标进程权限，请选择普通应用窗口。");
            try {
                if(!OpenProcessToken(process,8,out token)) throw new Win32Exception(Marshal.GetLastWin32Error());
                int needed; GetTokenInformation(token,25,IntPtr.Zero,0,out needed);
                if(needed<=0) throw new InvalidOperationException("无法读取进程权限。");
                buffer=Marshal.AllocHGlobal(needed);
                if(!GetTokenInformation(token,25,buffer,needed,out needed)) throw new Win32Exception(Marshal.GetLastWin32Error());
                IntPtr sid=Marshal.ReadIntPtr(buffer); int count=Marshal.ReadByte(GetSidSubAuthorityCount(sid));
                if(count<1) throw new InvalidOperationException("进程权限信息无效。");
                return Marshal.ReadInt32(GetSidSubAuthority(sid,(uint)(count-1)));
            } finally { if(buffer!=IntPtr.Zero) Marshal.FreeHGlobal(buffer); if(token!=IntPtr.Zero) CloseHandle(token); CloseHandle(process); }
        }

        internal static Input Key(ushort vk,ushort scan,bool up,bool extended)
        {
            Input i=new Input(); i.type=1; i.data.key.vk=vk; i.data.key.scan=scan;
            i.data.key.flags=(up?2u:0u)|(extended?1u:0u); return i;
        }
        internal static Input Unicode(char c,bool up) { Input i=Key(0,c,up,false); i.data.key.flags|=4; return i; }
        internal static Input Scan(ushort scan,bool up,bool extended)
        {
            Input i=Key(0,scan,up,extended); i.data.key.flags|=8; return i;
        }
        internal static void Send(Input[] events)
        {
            uint sent=SendInput((uint)events.Length,events,Marshal.SizeOf(typeof(Input)));
            if(sent!=events.Length) {
                ReleaseModifiers();
                throw new InvalidOperationException("Windows 未接收全部按键事件（"+sent+"/"+events.Length+"），已停止。目标权限或桌面可能不允许输入。");
            }
        }
        internal static void ReleaseModifiers()
        {
            Input[] events={Scan(0x2A,true,false),Scan(0x1D,true,false),Scan(0x38,true,true)};
            SendInput((uint)events.Length,events,Marshal.SizeOf(typeof(Input)));
        }
    }
}
