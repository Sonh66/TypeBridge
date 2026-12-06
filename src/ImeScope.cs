using System;
using System.Runtime.InteropServices;

namespace TypeBridge
{
    // Change only the host input context for a recognized console, never the
    // guest's language settings. Restore the original open state afterwards.
    internal sealed class ImeScope : IDisposable
    {
        private IntPtr window;
        private bool restore;
        internal string RestoreWarning;
        private static IntPtr Command(IntPtr window,int command,int value)
        {
            IntPtr result;
            if(Native.SendMessageTimeout(window,0x283,new IntPtr(command),new IntPtr(value),2,250,out result)==IntPtr.Zero)
                throw new InvalidOperationException("无法检查或设置宿主机输入法状态，未继续向控制台输入。");
            return result;
        }
        internal static ImeScope Prepare(IntPtr target)
        {
            var scope=new ImeScope(); uint pid; uint thread=Native.GetWindowThreadProcessId(target,out pid);
            var info=new Native.GuiThreadInfo { size=(uint)Marshal.SizeOf(typeof(Native.GuiThreadInfo)) };
            IntPtr input=target;
            if(Native.GetGUIThreadInfo(thread,ref info)&&info.focus!=IntPtr.Zero) input=info.focus;
            scope.window=Native.ImmGetDefaultIMEWnd(input);
            if(scope.window!=IntPtr.Zero && Command(scope.window,5,0)!=IntPtr.Zero) {
                scope.restore=true;
                try {
                    Command(scope.window,6,0);
                    if(Command(scope.window,5,0)!=IntPtr.Zero) throw new InvalidOperationException("宿主机输入法未关闭，可能改写标点，已停止输入。");
                } catch { scope.Dispose(); throw; }
            }
            return scope;
        }
        public void Dispose()
        {
            if(!restore) return;
            restore=false;
            try { Command(window,6,1); if(Command(window,5,0)==IntPtr.Zero) RestoreWarning="输入法原状态未能恢复，请手动检查。"; }
            catch { RestoreWarning="输入法原状态未能恢复，请手动检查。"; }
        }
    }
}
