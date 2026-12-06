using System;
using System.Drawing;
using System.Threading;
using System.Windows.Forms;

namespace TypeBridge
{
    internal sealed class VmwareConnectionDialog : Form
    {
        internal RfbEndpoint Endpoint;
        private readonly TextBox host=new TextBox(),password=new TextBox();
        private readonly NumericUpDown port=new NumericUpDown();
        private readonly Label status=new Label();
        internal VmwareConnectionDialog(RfbEndpoint current)
        {
            Text="VMware 直连设置"; ClientSize=new Size(620,330); FormBorderStyle=FormBorderStyle.FixedDialog;
            MaximizeBox=false;MinimizeBox=false;StartPosition=FormStartPosition.CenterParent;Font=new Font("Microsoft YaHei UI",10F);
            var grid=new TableLayoutPanel { Dock=DockStyle.Fill,Padding=new Padding(16),ColumnCount=2,RowCount=6 };
            grid.ColumnStyles.Add(new ColumnStyle(SizeType.Absolute,130));grid.ColumnStyles.Add(new ColumnStyle(SizeType.Percent,100));
            foreach(int height in new[]{76,38,38,38,46,60})grid.RowStyles.Add(new RowStyle(SizeType.Absolute,height));Controls.Add(grid);
            var info=new Label { Text="连接 VMware 宿主机提供的虚拟机内置 VNC 接口，无需在来宾内安装程序。请在虚拟机设置中启用对应接口。不要填来宾 IP。密码只保留在本次进程内。",Dock=DockStyle.Fill };
            grid.Controls.Add(info,0,0);grid.SetColumnSpan(info,2);
            grid.Controls.Add(new Label{Text="宿主机地址",AutoSize=true},0,1);host.Name="VmwareHost";host.Dock=DockStyle.Fill;host.Text=current==null?"127.0.0.1":current.Host;grid.Controls.Add(host,1,1);
            grid.Controls.Add(new Label{Text="VNC 端口",AutoSize=true},0,2);port.Name="VmwarePort";port.Minimum=1;port.Maximum=65535;port.Value=current==null?5900:current.Port;port.Width=120;grid.Controls.Add(port,1,2);
            grid.Controls.Add(new Label{Text="VNC 密码",AutoSize=true},0,3);password.Name="VmwarePassword";password.UseSystemPasswordChar=true;password.Dock=DockStyle.Fill;password.Text=current==null?"":current.Password;password.MaxLength=8;grid.Controls.Add(password,1,3);
            var row=new FlowLayoutPanel { Dock=DockStyle.Fill };
            var save=new Button {Text="测试并保存连接",AutoSize=true,Height=34};var clear=new Button {Text="清除连接",AutoSize=true,Height=34};var cancel=new Button {Text="取消",AutoSize=true,Height=34};
            row.Controls.Add(save);row.Controls.Add(clear);row.Controls.Add(cancel);grid.Controls.Add(row,0,4);grid.SetColumnSpan(row,2);
            status.Dock=DockStyle.Fill;grid.Controls.Add(status,0,5);grid.SetColumnSpan(status,2);
            save.Click+=async delegate {
                save.Enabled=false;status.Text="正在验证连接和虚拟机名称…";
                try {
                    var candidate=new RfbEndpoint {Host=host.Text.Trim(),Port=(int)port.Value,Password=password.Text};
                    using(var client=new RfbKeyboardClient()) { await client.ConnectAsync(candidate,CancellationToken.None); candidate.ServerName=client.ServerName; }
                    Endpoint=candidate;DialogResult=DialogResult.OK;Close();
                } catch(Exception ex) { status.Text=ex.Message;status.ForeColor=Color.DarkRed;save.Enabled=true; }
            };
            clear.Click+=delegate{DialogResult=DialogResult.Abort;Close();};cancel.Click+=delegate{DialogResult=DialogResult.Cancel;Close();};
        }
    }
}
