using System.Reflection;
using System.Runtime.InteropServices;
using System.Security.Cryptography;
using System.Security.Principal;
using System.Text;
using System.Text.Json;
using HIDMaestro;

namespace TypeBridge;

// Research harness, separate from TypeBridge. Default and "preflight" only
// inspect assembly resources. In particular they MUST NOT new HMContext:
// the upstream constructor stages payloads in Program Files in the background.
internal static class PhysicalKeyboardProbe
{
    private const string Sample="probe123";
    private static void Emit(object value)=>Console.WriteLine(JsonSerializer.Serialize(value));
    private static bool Elevated()
    {
        using var identity=WindowsIdentity.GetCurrent();
        return new WindowsPrincipal(identity).IsInRole(WindowsBuiltInRole.Administrator);
    }
    private static void GuardTestTarget(IntPtr window)
    {
        if(window==IntPtr.Zero||Native.GetForegroundWindow()!=window)
            throw new InvalidOperationException("Test target lost foreground; stopped.");
        var title=new StringBuilder(1024);Native.GetWindowText(window,title,title.Capacity);
        if(title.ToString()!="TypeBridge Raw Keyboard Receiver" &&
           !title.ToString().StartsWith("TypeBridge isolated keyboard test - VMware",StringComparison.Ordinal))
            throw new InvalidOperationException("This probe can only type into its independent receiver or the isolated test VM.");
    }
    private static HMKey Key(char c)=>c>='a'&&c<='z'?(HMKey)((int)HMKey.A+c-'a'):
        c>='1'&&c<='9'?(HMKey)((int)HMKey.D1+c-'1'):
        throw new ArgumentException("Fixed probe sample contains an unsupported key");

    [STAThread] private static int Main(string[] args)
    {
        try {
            string command=args.Length==0?"preflight":args[0];
            var assembly=typeof(HMContext).Assembly;
            if(command=="preflight") {
                Emit(new {command,elevated=Elevated(),sdk_version=assembly.GetName().Version?.ToString(),
                    sdk_sha256=Convert.ToHexString(SHA256.HashData(File.ReadAllBytes(assembly.Location))).ToLowerInvariant(),
                    resources=assembly.GetManifestResourceNames(),created_context=false,installed_driver=false,sent_input=false});
                return 0;
            }
            if(command=="extract-for-review") {
                // Resource names are flattened to filenames inside this fixed
                // workspace-local output, never interpreted as OS paths.
                string output=Path.GetFullPath(Path.Combine(AppContext.BaseDirectory,"review-payload"));
                Directory.CreateDirectory(output);
                var files=new List<object>();
                foreach(string name in assembly.GetManifestResourceNames()) {
                    string lower=name.ToLowerInvariant();
                    if(!lower.Contains("x64")||!new[]{".dll",".sys",".inf",".cat"}.Any(lower.EndsWith))continue;
                    string destination=Path.Combine(output,name);
                    using(var source=assembly.GetManifestResourceStream(name)!)
                    using(var target=File.Create(destination))source.CopyTo(target);
                    files.Add(new {resource=name,file=Path.GetFileName(destination),sha256=Convert.ToHexString(SHA256.HashData(File.ReadAllBytes(destination))).ToLowerInvariant()});
                }
                Emit(new {command,files,created_context=false,installed_driver=false,sent_input=false});
                return 0;
            }
            if(command!="install-and-test-umdf2"&&command!="install-and-test-usbip")
                throw new ArgumentException("Use preflight, extract-for-review, install-and-test-umdf2 or install-and-test-usbip");
            if(!Elevated()) {
                Emit(new {command,requires_administrator=true,installed_driver=false,sent_input=false,
                    reason="Driver installation changes the host. Obtain explicit authorization and run an elevated test process first."});
                return 5;
            }
            if(args.Length!=2)throw new ArgumentException("An explicitly authorized test target window handle is required");
            IntPtr window=new(long.Parse(args[1]));GuardTestTarget(window);
            HMBackend backend=command.EndsWith("umdf2",StringComparison.Ordinal)?HMBackend.Umdf2:HMBackend.Usbip;
            using var context=new HMContext(backend);
            context.LoadDefaultProfiles();
            var profile=context.GetProfile("microsoft-wired-keyboard-600")??throw new InvalidOperationException("Keyboard profile missing from the verified SDK");
            context.InstallDriver();
            using var keyboard=context.CreateController(profile,"typebridge-isolated-keyboard-probe",backend);
            Emit(new {stage="device_ready",backend=keyboard.Backend.ToString(),sample=Sample,receiverVerified=false});
            Thread.Sleep(1500);
            int submitted=0;
            using(var ime=ImeScope.Prepare(window)) {
                try {
                    foreach(char c in Sample) {
                        GuardTestTarget(window);
                        keyboard.SubmitKeyboard(HMKeyModifiers.None,new[]{Key(c)});
                        Thread.Sleep(40);
                        keyboard.SubmitKeyboard(HMKeyModifiers.None,Array.Empty<HMKey>());
                        submitted++;Thread.Sleep(70);
                    }
                } finally {keyboard.SubmitKeyboard(HMKeyModifiers.None,Array.Empty<HMKey>());}
            }
            Emit(new {stage="submitted",backend=keyboard.Backend.ToString(),submitted,receiverVerified=false});
            return 0;
        } catch(Exception ex) {
            Emit(new {error=ex.ToString(),receiverVerified=false});return 1;
        }
    }
}
