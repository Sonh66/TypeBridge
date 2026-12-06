using System;
using System.Drawing;
using System.IO;
using System.Text;
using System.Windows.Forms;

internal static class Receiver
{
    [STAThread] private static void Main(string[] args)
    {
        Application.EnableVisualStyles();
        var original=new DataObject();
        bool canRestore=false;
        try {
            var current=Clipboard.GetDataObject();
            if(current!=null) foreach(string format in current.GetFormats(false)) {
                try { original.SetData(format,false,current.GetData(format,false)); } catch { }
            }
            canRestore=true;
        } catch { }
        var form=new Form { Text="TypeBridge Test Receiver",ClientSize=new Size(650,380),StartPosition=FormStartPosition.Manual,Location=new Point(20,30) };
        var title=new Label { Text="Independent Windows receiver — actual TextChanged content is written to disk",Dock=DockStyle.Top,Height=45 };
        var edit=new TextBox { Name="ReceiverText",Multiline=true,AcceptsReturn=true,AcceptsTab=true,Dock=DockStyle.Fill,Font=new Font("Consolas",14),ScrollBars=ScrollBars.Both,WordWrap=false };
        form.Controls.Add(edit); form.Controls.Add(title);
        string path=args[0];
        var clear=new Button { Text="Clear test receiver",Dock=DockStyle.Top,Height=30 };
        clear.Click+=delegate { edit.Clear(); File.WriteAllText(path,edit.Text,new UTF8Encoding(false)); edit.Focus(); };
        form.Controls.Add(clear); clear.BringToFront();
        File.WriteAllText(path,"",new UTF8Encoding(false));
        edit.TextChanged+=delegate { File.WriteAllText(path,edit.Text,new UTF8Encoding(false)); };
        form.Shown+=delegate { File.WriteAllText(path+".handles",form.Handle.ToInt64()+","+edit.Handle.ToInt64()); edit.Focus(); };
        form.FormClosing+=delegate {
            try { if(canRestore && Clipboard.ContainsText() && Clipboard.GetText().StartsWith("TBTEST:")) Clipboard.SetDataObject(original,true); }
            catch(Exception ex) { File.WriteAllText(path+".clipboard-restore-error",ex.Message); }
        };
        Application.Run(form);
    }
}
