using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.Text;
using System.Threading;
using System.Web.Script.Serialization;

namespace TypeBridge
{
    // Compare console-creation flags from a GUI parent without touching focus.
    internal static class ProbeVmwareSpawn
    {
        private static byte[] Read(string path)
        {
            using(var f=new FileStream(path,FileMode.Open,FileAccess.Read,FileShare.ReadWrite)) {
                var bytes=new byte[f.Length];f.Read(bytes,0,bytes.Length);return bytes;
            }
        }
        [STAThread] private static void Main()
        {
            string output=Path.Combine(AppDomain.CurrentDomain.BaseDirectory,"real-vmware");
            string vmx=Path.Combine(output,"keyboard-test.vmx"),log=Path.Combine(output,"guest-input.log");
            var rows=new List<object>();
            foreach(bool noWindow in new[]{true,false}) {
                byte[] before=Read(log);
                string sample=noWindow?"hidden123":"console123";
                var start=new ProcessStartInfo(@"D:\VMware\vmcli.exe",VmwareCliKeyboard.Quote(vmx)+" MKS sendKeySequence "+VmwareCliKeyboard.Quote(sample)) {
                    UseShellExecute=false,CreateNoWindow=noWindow,WindowStyle=ProcessWindowStyle.Hidden,
                    RedirectStandardOutput=true,RedirectStandardError=true,StandardOutputEncoding=Encoding.UTF8,StandardErrorEncoding=Encoding.UTF8
                };
                using(var process=Process.Start(start)) {
                    string stdout=process.StandardOutput.ReadToEnd(),stderr=process.StandardError.ReadToEnd();
                    process.WaitForExit();Thread.Sleep(300);byte[] after=Read(log);
                    rows.Add(new {createNoWindow=noWindow,sample,actual=Encoding.ASCII.GetString(after,before.Length,after.Length-before.Length),code=process.ExitCode,stdout,stderr});
                }
            }
            File.WriteAllText(Path.Combine(output,"csharp-spawn-report.json"),new JavaScriptSerializer().Serialize(rows));
        }
    }
}
