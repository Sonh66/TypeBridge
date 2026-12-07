using System;
using System.Collections.Generic;
using System.IO;
using System.Runtime.InteropServices;
using System.Threading;
using System.Web.Script.Serialization;
using Windows.UI.Input.Preview.Injection;

namespace TypeBridge
{
    // A fixed harmless sample, sent only while the specified test window is
    // foreground. No driver, package, registry or security-setting changes.
    internal static class KeyboardInjectionProbe
    {
        [DllImport("user32.dll")] private static extern void keybd_event(byte vk,byte scan,uint flags,UIntPtr extra);
        [STAThread] private static int Main(string[] args)
        {
            if(args.Length!=3)throw new ArgumentException("Expected backend, test window handle, report path");
            string backend=args[0],sample="probe123",error=null;
            int submitted=0;IntPtr target=new IntPtr(Int64.Parse(args[1]));
            ImeScope ime=null;
            try {
                InputInjector injector=null;
                if(backend.StartsWith("winrt")) { injector=InputInjector.TryCreate();if(injector==null)throw new InvalidOperationException("InputInjector unavailable"); }
                Thread.Sleep(700);
                TypingEngine.Guard(target);ime=ImeScope.Prepare(target);
                uint pid;uint thread=Native.GetWindowThreadProcessId(target,out pid);IntPtr layout=Native.GetKeyboardLayout(thread);
                foreach(char c in sample) {
                    TypingEngine.Guard(target);
                    ushort vk=(ushort)(Native.VkKeyScanEx(c,layout)&255),scan=(ushort)Native.MapVirtualKeyEx(vk,0,layout);
                    bool down=false;
                    try {
                        if(backend=="sendinput_vk"||backend=="sendinput_scan") {
                            var input=backend=="sendinput_scan"?Native.Scan(scan,false,false):new Native.Input {type=1,data=new Native.InputUnion {key=new Native.KeyInput {vk=vk,scan=scan}}};
                            down=true;Native.Send(new[]{input});Thread.Sleep(35);input.data.key.flags|=2;Native.Send(new[]{input});down=false;
                        } else if(backend=="keybd_event") {
                            down=true;keybd_event((byte)vk,(byte)scan,0,UIntPtr.Zero);Thread.Sleep(35);keybd_event((byte)vk,(byte)scan,2,UIntPtr.Zero);down=false;
                        } else if(backend.StartsWith("winrt")) {
                            var options=backend=="winrt_scan"?InjectedInputKeyOptions.ScanCode:backend=="winrt_unicode"?InjectedInputKeyOptions.Unicode:InjectedInputKeyOptions.None;
                            ushort virtualKey=backend=="winrt_vk"?vk:(ushort)0;
                            ushort scanCode=backend=="winrt_unicode"?(ushort)c:scan;
                            down=true;injector.InjectKeyboardInput(new[]{new InjectedInputKeyboardInfo {VirtualKey=virtualKey,ScanCode=scanCode,KeyOptions=options}});
                            Thread.Sleep(35);injector.InjectKeyboardInput(new[]{new InjectedInputKeyboardInfo {VirtualKey=virtualKey,ScanCode=scanCode,KeyOptions=options|InjectedInputKeyOptions.KeyUp}});down=false;
                        } else throw new ArgumentException("Unknown backend");
                    } finally {
                        // The probe only uses unmodified ASCII keys; never
                        // leave a partially sent key down on a failed call.
                        if(down) {
                            if(injector!=null) {
                                var options=backend=="winrt_scan"?InjectedInputKeyOptions.ScanCode:backend=="winrt_unicode"?InjectedInputKeyOptions.Unicode:InjectedInputKeyOptions.None;
                                injector.InjectKeyboardInput(new[]{new InjectedInputKeyboardInfo {VirtualKey=backend=="winrt_vk"?vk:(ushort)0,ScanCode=backend=="winrt_unicode"?(ushort)c:scan,KeyOptions=options|InjectedInputKeyOptions.KeyUp}});
                            } else keybd_event((byte)vk,(byte)scan,2,UIntPtr.Zero);
                        }
                    }
                    submitted++;Thread.Sleep(60);
                }
            } catch(Exception ex) {error=ex.ToString();}
            finally {if(ime!=null)ime.Dispose();}
            var result=new {backend=backend,sample=sample,submitted=submitted,error=error,receiverVerified=false};
            string json=new JavaScriptSerializer().Serialize(result);File.WriteAllText(args[2],json);Console.WriteLine(json);
            return error==null?0:1;
        }
    }
}
