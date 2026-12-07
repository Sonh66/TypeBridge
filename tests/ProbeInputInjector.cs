using System;
using System.IO;
using System.Web.Script.Serialization;
using Windows.UI.Input.Preview.Injection;

// Probe only. Does not install a package, grant capabilities or send input.
internal static class ProbeInputInjector
{
    [STAThread] private static int Main(string[] args)
    {
        object result;
        try {
            var injector=InputInjector.TryCreate();
            result=new { backend="Windows InputInjector.TryCreate",available=injector!=null,installedPackage=false,sentInput=false };
        } catch(Exception ex) {
            result=new { backend="Windows InputInjector.TryCreate",available=false,error=ex.Message,hresult=ex.HResult.ToString("X8"),installedPackage=false,sentInput=false };
        }
        string json=new JavaScriptSerializer().Serialize(result);
        if(args.Length>0) File.WriteAllText(args[0],json);
        Console.WriteLine(json);
        return 0;
    }
}
