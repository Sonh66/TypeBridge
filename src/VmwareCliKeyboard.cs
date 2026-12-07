using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.Text;
using System.Text.RegularExpressions;
using System.Threading;
using System.Threading.Tasks;

namespace TypeBridge
{
    internal sealed class VmwareCliTarget
    {
        internal string Cli,Vmx,Name;
        internal bool Matches(string title) { return String.Equals(title,Name,StringComparison.OrdinalIgnoreCase)||title.StartsWith(Name+" - VMware",StringComparison.OrdinalIgnoreCase); }
        internal void Guard(IntPtr window)
        {
            TypingEngine.Guard(window);
            var title=new StringBuilder(1024);Native.GetWindowText(window,title,title.Capacity);
            if(!Matches(title.ToString()))throw new InvalidOperationException("VMware 当前虚拟机已改变，已停止。");
        }
    }
    // Uses the installed Workstation's own virtual-keyboard interface. No
    // guest program, VNC configuration, driver install or OS key injection.
    internal static class VmwareCliKeyboard
    {
        private sealed class CommandResult { internal int Code;internal string Output,Error; }
        internal static string Quote(string value)
        {
            var result=new StringBuilder("\"");int slashes=0;
            foreach(char c in value) {
                if(c=='\\') {slashes++;continue;}
                if(c=='\"') {result.Append('\\',slashes*2+1);result.Append(c);}
                else {result.Append('\\',slashes);result.Append(c);}
                slashes=0;
            }
            result.Append('\\',slashes*2);return result.Append('"').ToString();
        }
        private static async Task<CommandResult> Run(string executable,string arguments,CancellationToken token,Action guard)
        {
            var start=new ProcessStartInfo(executable,arguments) {UseShellExecute=false,CreateNoWindow=true,RedirectStandardOutput=true,RedirectStandardError=true,StandardOutputEncoding=Encoding.UTF8,StandardErrorEncoding=Encoding.UTF8};
            using(var process=new Process {StartInfo=start}) {
                if(guard!=null)guard();token.ThrowIfCancellationRequested();
                if(!process.Start())throw new InvalidOperationException("无法启动 VMware 自带输入接口。");
                Task<string> output=process.StandardOutput.ReadToEndAsync(),error=process.StandardError.ReadToEndAsync();
                var clock=Stopwatch.StartNew();
                try {
                    while(!process.HasExited) {
                        token.ThrowIfCancellationRequested();if(guard!=null)guard();
                        if(clock.ElapsedMilliseconds>5000)throw new IOException("VMware 输入接口超时，已停止。");
                        await Task.Delay(15,token).ConfigureAwait(false);
                    }
                    return new CommandResult {Code=process.ExitCode,Output=await output.ConfigureAwait(false),Error=await error.ConfigureAwait(false)};
                } finally {if(!process.HasExited)try {process.Kill();}catch(InvalidOperationException) { }}
            }
        }
        private static void Check(CommandResult result)
        {
            // Some VMware commands return exit 0 after writing an error.
            if(result.Code!=0||!String.IsNullOrWhiteSpace(result.Error)||Regex.IsMatch(result.Output??"",@"(?i)error|insufficient|denied|not permitted|权限不足|拒绝"))
                throw new InvalidOperationException("VMware 输入接口拒绝操作："+((result.Error??"")+" "+(result.Output??"")).Trim());
        }
        internal static async Task<VmwareCliTarget> ResolveAsync(IntPtr window,CancellationToken token)
        {
            uint pid;Native.GetWindowThreadProcessId(window,out pid);string folder;
            try {using(var process=Process.GetProcessById((int)pid))folder=Path.GetDirectoryName(process.MainModule.FileName);}
            catch(Exception ex) {throw new InvalidOperationException("无法定位当前 VMware 安装目录："+ex.Message);}
            string cli=Path.Combine(folder,"vmcli.exe"),vmrun=Path.Combine(folder,"vmrun.exe");
            if(!File.Exists(cli)||!File.Exists(vmrun))throw new InvalidOperationException("当前 VMware 客户端没有可用的本机 Workstation 键盘接口。");
            var title=new StringBuilder(1024);Native.GetWindowText(window,title,title.Capacity);
            CommandResult list=await Run(vmrun,"-T ws list",token,delegate {TypingEngine.Guard(window);}).ConfigureAwait(false);Check(list);
            var matches=new List<VmwareCliTarget>();
            foreach(string line in list.Output.Split(new[]{'\r','\n'},StringSplitOptions.RemoveEmptyEntries)) {
                string path=line.Trim();if(!path.EndsWith(".vmx",StringComparison.OrdinalIgnoreCase)||!File.Exists(path))continue;
                byte[] bytes=File.ReadAllBytes(path);if(bytes.Length>4*1024*1024)continue;
                string config=Encoding.UTF8.GetString(bytes);
                Match encoding=Regex.Match(config,@"(?im)^\s*\.encoding\s*=\s*""([^""\r\n]+)""");
                if(encoding.Success)try {config=Encoding.GetEncoding(encoding.Groups[1].Value).GetString(bytes);}catch(ArgumentException) {continue;}
                Match name=Regex.Match(config,@"(?im)^\s*displayName\s*=\s*""([^""\r\n]*)""");
                if(!name.Success)continue;
                var candidate=new VmwareCliTarget {Cli=cli,Vmx=path,Name=name.Groups[1].Value};
                if(candidate.Matches(title.ToString()))matches.Add(candidate);
            }
            if(matches.Count!=1)throw new InvalidOperationException(matches.Count==0?"未能自动匹配当前运行中的虚拟机，请点入该虚拟机的控制台窗口。":"有多个同名虚拟机，无法确定目标，当前未发送。");
            matches[0].Guard(window);return matches[0];
        }
        internal static void Validate(string text)
        {
            for(int n=0;n<text.Length;n++)if((text[n]<32&&text[n]!='\n'&&text[n]!='\t')||text[n]>126)
                throw new InvalidOperationException("VMware 免驱接口尚不能直接输入此段中文或非 ASCII 字符，整段未发送。当前已验证英文、数字及 ASCII 标点。");
        }
        internal static async Task<SendReport> SendAsync(string original,VmwareCliTarget target,IntPtr window,TypingOptions options,CancellationToken token,Action<int,int> progress)
        {
            string text=TypingEngine.Normalize(original,options);Validate(text);
            var report=new SendReport {Total=text.Length,TargetKind="VMware 免驱虚拟键盘接口"};
            try {
                for(int n=0;n<text.Length;n++) {
                    token.ThrowIfCancellationRequested();target.Guard(window);
                    report.PartialStroke=true;
                    CommandResult result=await Run(target.Cli,Quote(target.Vmx)+" MKS sendKeySequence "+Quote(text[n].ToString()),token,delegate {target.Guard(window);}).ConfigureAwait(false);
                    Check(result);report.PartialStroke=false;report.Submitted++;
                    if(progress!=null)progress(report.Submitted,report.Total);
                    int delay=options.KeyDelayMs+(text[n]=='\n'&&n<text.Length-1?options.LineDelayMs:0);
                    while(delay>0) {token.ThrowIfCancellationRequested();target.Guard(window);int slice=Math.Min(delay,20);await Task.Delay(slice,token).ConfigureAwait(false);delay-=slice;}
                }
                report.Outcome="submitted";
            } catch(OperationCanceledException) {report.Outcome="cancelled";}
            catch(Exception ex) {report.Outcome="failed";report.Error=ex.Message;}
            return report;
        }
    }
}
