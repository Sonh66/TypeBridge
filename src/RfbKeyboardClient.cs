using System;
using System.Collections.Generic;
using System.IO;
using System.Net.Sockets;
using System.Security.Cryptography;
using System.Text;
using System.Threading;
using System.Threading.Tasks;

namespace TypeBridge
{
    internal sealed class RfbEndpoint
    {
        internal string Host,Password,ServerName;
        internal int Port;
    }

    // Keyboard-only RFB 3.3/3.7/3.8 client. It never requests framebuffer
    // updates, sends clipboard data, or executes a program in the guest.
    internal sealed class RfbKeyboardClient : IDisposable
    {
        private TcpClient tcp;
        private NetworkStream stream;
        internal string ServerName { get; private set; }
        private readonly HashSet<uint> held=new HashSet<uint>();

        private async Task<byte[]> Read(int size,CancellationToken token)
        {
            byte[] buffer=new byte[size]; int at=0;
            while(at<size) { int n=await stream.ReadAsync(buffer,at,size-at,token).ConfigureAwait(false); if(n==0) throw new IOException("VNC 连接已关闭。"); at+=n; }
            return buffer;
        }
        private static uint U32(byte[] value,int offset) { return ((uint)value[offset]<<24)|((uint)value[offset+1]<<16)|((uint)value[offset+2]<<8)|value[offset+3]; }
        private async Task Write(byte[] bytes,CancellationToken token)
        {
            Task pending=stream.WriteAsync(bytes,0,bytes.Length,token);
            if(await Task.WhenAny(pending,Task.Delay(3000,token)).ConfigureAwait(false)!=pending) {
                tcp.Close(); token.ThrowIfCancellationRequested(); throw new IOException("VNC 按键发送超时，连接已关闭。");
            }
            await pending.ConfigureAwait(false);
        }
        private async Task<string> Reason(CancellationToken token)
        {
            uint size=U32(await Read(4,token).ConfigureAwait(false),0);
            if(size>4096) throw new IOException("VNC 错误消息过长。");
            return Encoding.UTF8.GetString(await Read((int)size,token).ConfigureAwait(false));
        }
        private static byte Reverse(byte b) { byte result=0; for(int n=0;n<8;n++) { result=(byte)((result<<1)|(b&1)); b>>=1; } return result; }

        internal async Task ConnectAsync(RfbEndpoint endpoint,CancellationToken token)
        {
            if(endpoint==null||String.IsNullOrWhiteSpace(endpoint.Host)||endpoint.Port<1||endpoint.Port>65535) throw new InvalidOperationException("VNC 地址或端口无效。");
            tcp=new TcpClient(); tcp.NoDelay=true;
            using(var timeout=CancellationTokenSource.CreateLinkedTokenSource(token)) {
                timeout.CancelAfter(5000);
                using(timeout.Token.Register(delegate { if(tcp!=null) tcp.Close(); })) {
                    try {
                        await tcp.ConnectAsync(endpoint.Host,endpoint.Port).ConfigureAwait(false); stream=tcp.GetStream();
                        string version=Encoding.ASCII.GetString(await Read(12,timeout.Token).ConfigureAwait(false));
                        int minor;
                        if(!version.StartsWith("RFB 003.")||!Int32.TryParse(version.Substring(8,3),out minor)) throw new IOException("目标不是支持的 RFB 3.x 服务。");
                        bool modern=minor>=7;
                        await Write(Encoding.ASCII.GetBytes(minor>=8?"RFB 003.008\n":modern?"RFB 003.007\n":"RFB 003.003\n"),timeout.Token).ConfigureAwait(false);
                        int security;
                        if(modern) {
                            int count=(await Read(1,timeout.Token).ConfigureAwait(false))[0];
                            if(count==0) throw new IOException("VNC 拒绝连接："+await Reason(timeout.Token).ConfigureAwait(false));
                            byte[] types=await Read(count,timeout.Token).ConfigureAwait(false);
                            security=Array.IndexOf(types,(byte)2)>=0?2:Array.IndexOf(types,(byte)1)>=0?1:0;
                            if(security==0) throw new IOException("目标只提供当前未支持的 VNC 认证方式。");
                            await Write(new[]{(byte)security},timeout.Token).ConfigureAwait(false);
                        } else security=(int)U32(await Read(4,timeout.Token).ConfigureAwait(false),0);
                        if(security==2) {
                            string password=endpoint.Password??"";
                            if(password.Length==0||password.Length>8) throw new InvalidOperationException("传统 VNC 认证需要 1–8 个 ASCII 字符的密码。");
                            byte[] key=new byte[8];
                            for(int n=0;n<password.Length;n++) { if(password[n]>127) throw new InvalidOperationException("此 VNC 密码需要使用 ASCII 字符。"); key[n]=Reverse((byte)password[n]); }
                            byte[] challenge=await Read(16,timeout.Token).ConfigureAwait(false),response;
                            using(var des=DES.Create()) { des.Mode=CipherMode.ECB; des.Padding=PaddingMode.None; des.Key=key; using(var encrypt=des.CreateEncryptor()) response=encrypt.TransformFinalBlock(challenge,0,16); }
                            Array.Clear(key,0,key.Length);
                            await Write(response,timeout.Token).ConfigureAwait(false);
                            byte[] authentication;
                            try { authentication=await Read(4,timeout.Token).ConfigureAwait(false); }
                            catch(IOException) { throw new IOException("VNC 认证被拒绝，或服务端在认证阶段关闭连接。请检查密码。"); }
                            if(U32(authentication,0)!=0) throw new IOException("VNC 密码验证失败。");
                        } else if(security==1) {
                            if(minor>=8 && U32(await Read(4,timeout.Token).ConfigureAwait(false),0)!=0) throw new IOException("VNC 安全握手失败。");
                        } else throw new IOException("不支持此 VNC 安全类型。");
                        await Write(new byte[]{1},timeout.Token).ConfigureAwait(false);
                        byte[] init=await Read(24,timeout.Token).ConfigureAwait(false);
                        uint nameLength=U32(init,20); if(nameLength>4096) throw new IOException("VNC 桌面名称过长。");
                        ServerName=Encoding.UTF8.GetString(await Read((int)nameLength,timeout.Token).ConfigureAwait(false));
                    } catch(Exception) {
                        if(token.IsCancellationRequested) throw new OperationCanceledException(token);
                        if(timeout.IsCancellationRequested) throw new IOException("VNC 连接或握手超时，请检查宿主机地址、端口及防火墙。");
                        throw;
                    }
                }
            }
        }
        private async Task Key(uint keysym,bool down,CancellationToken token)
        {
            byte[] bytes={4,(byte)(down?1:0),0,0,(byte)(keysym>>24),(byte)(keysym>>16),(byte)(keysym>>8),(byte)keysym};
            if(down) held.Add(keysym);
            await Write(bytes,token).ConfigureAwait(false);
            if(!down) held.Remove(keysym);
        }
        internal static bool NeedsShift(char c) { return (c>='A'&&c<='Z') || "~!@#$%^&*()_+{}|:\"<>?".IndexOf(c)>=0; }
        internal static void GuardTarget(IntPtr target,string expectedName,bool verifyTitle)
        {
            TypingEngine.Guard(target);
            if(verifyTitle) {
                var title=new StringBuilder(1024); Native.GetWindowText(target,title,title.Capacity);
                if(String.IsNullOrEmpty(expectedName)||title.ToString().IndexOf(expectedName,StringComparison.OrdinalIgnoreCase)<0)
                    throw new InvalidOperationException("当前 VMware 窗口与配置的虚拟机名称不匹配，已停止。请重新设置正确连接。");
            }
        }
        internal static void ValidateText(string text)
        {
            for(int i=0;i<text.Length;i++) if((text[i]<32 && text[i]!='\n'&&text[i]!='\t')||text[i]>126)
                throw new InvalidOperationException("VMware 内置 VNC 直连当前只验证了英文、数字和 ASCII 标点。第 "+(i+1)+" 个字符无法通过该硬件按键通道直接输入，整段未发送。中文尚需来宾文字输入支持。");
        }
        internal async Task<SendReport> SendTextAsync(string original,TypingOptions options,CancellationToken token,Action<int,int> progress,Action guard)
        {
            var result=new SendReport { TargetKind="VMware 内置 VNC 直连" };
            string text=TypingEngine.Normalize(original,options); ValidateText(text); result.Total=text.Length;
            try {
                for(int n=0;n<text.Length;n++) {
                    token.ThrowIfCancellationRequested(); if(guard!=null) guard();
                    char c=text[n]; uint symbol=c=='\n'?0xff0du:c=='\t'?0xff09u:c;
                    bool shift=NeedsShift(c); bool downStarted=false;
                    try {
                        if(shift) await Key(0xffe1,true,token).ConfigureAwait(false);
                        downStarted=true; await Key(symbol,true,token).ConfigureAwait(false);
                        await Task.Delay(20,token).ConfigureAwait(false);
                        await Key(symbol,false,CancellationToken.None).ConfigureAwait(false);
                        if(shift) await Key(0xffe1,false,CancellationToken.None).ConfigureAwait(false);
                    } catch { result.PartialStroke=downStarted; throw; }
                    result.Submitted++;
                    if(progress!=null) progress(result.Submitted,result.Total);
                    int delay=Math.Max(30,options.KeyDelayMs)+(c=='\n'&&n<text.Length-1?options.LineDelayMs:0);
                    int remaining=delay;
                    while(remaining>0) { token.ThrowIfCancellationRequested(); if(guard!=null) guard(); int slice=Math.Min(20,remaining); await Task.Delay(slice,token).ConfigureAwait(false); remaining-=slice; }
                }
                result.Outcome="submitted";
            } catch(OperationCanceledException) { result.Outcome="cancelled"; }
            catch(Exception ex) { result.Outcome="failed"; result.Error=ex.Message; }
            // C# 5 cannot await in a finally block. Both handled outcomes flow
            // through this release step before returning the report.
            foreach(uint key in new List<uint>(held)) try { await Key(key,false,CancellationToken.None).ConfigureAwait(false); } catch { result.Warning="连接中断，未能确认已按下的键是否全部释放。"; }
            return result;
        }
        public void Dispose() { if(tcp!=null) { tcp.Close(); tcp=null; } }
    }
}
