using System;
using System.Collections.Generic;
using System.IO;
using System.Threading;
using System.Web.Script.Serialization;
using TypeBridge;

// Diagnostic only. Do not replace the production console rejection with a
// blind Unicode retry based on SendInput's return value.
internal static class UnicodeTransportProbe
{
    [STAThread] private static void Main(string[] args)
    {
        var report=new Dictionary<string,object>();
        try {
            IntPtr target=new IntPtr(Int64.Parse(args[0]));
            string text="\u7b7e\u9000\u4e8c\u7ef4\u7801";
            Thread.Sleep(300);
            if(Native.GetForegroundWindow()!=target) throw new Exception("Target is not focused");
            using(var ime=ImeScope.Prepare(target)) {
                foreach(char c in text) {
                    if(Native.GetForegroundWindow()!=target) throw new Exception("Focus changed");
                    Native.Send(new[]{Native.Unicode(c,false),Native.Unicode(c,true)});
                    Thread.Sleep(80);
                }
            }
            report["unicode_events_submitted"]=true; report["requested_text"]=text;
            report["receiver_verified"]=false;
        } catch(Exception ex) { report["error"]=ex.Message; }
        File.WriteAllText(args[1],new JavaScriptSerializer().Serialize(report));
    }
}
