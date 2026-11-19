using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Drawing;
using System.IO;
using System.Linq;
using System.Text;
using System.Threading.Tasks;
using System.Windows.Forms;

namespace IgnitionLauncher
{
    internal sealed class Settings
    {
        internal static readonly string[] Actions = { "Up", "Down", "Left", "Right", "Cross", "Circle", "Square", "Triangle", "L1", "R1", "L2", "R2", "Start", "Select" };
        internal static readonly string[] Labels = { "向上 / 左摇杆上", "向下 / 左摇杆下", "向左 / 左摇杆左", "向右 / 左摇杆右", "确认 / Cross", "返回 / Circle", "技能 / Square", "技能 / Triangle", "L1", "R1", "L2", "R2", "暂停 / Start", "Select" };
        internal readonly Dictionary<string, int> Keys = new Dictionary<string, int>();
        internal int Scale = 1, Fps = 60, Sensitivity = 60;
        internal string WindowMode = "windowed", InputMode = "auto", Profile = "trace";
        internal bool Mouse;
        internal Settings() { Preset(false); }
        internal void Preset(bool classic)
        {
            int[] values = classic ? new[] { 38,40,37,39,90,88,65,83,81,87,49,50,13,9 }
                                   : new[] { 87,83,65,68,32,27,69,82,81,70,90,67,13,9 };
            for (int i = 0; i < Actions.Length; i++) Keys[Actions[i]] = values[i];
        }
        internal static Settings Load(string path)
        {
            var s = new Settings();
            if (!File.Exists(path)) return s;
            foreach (string line in File.ReadAllLines(path, Encoding.UTF8))
            {
                int split = line.IndexOf('='); if (split < 1) continue;
                string k = line.Substring(0, split).Trim(), v = line.Substring(split + 1).Trim(); int n;
                if (s.Keys.ContainsKey(k) && int.TryParse(v, out n) && n >= 0 && n <= 255) s.Keys[k] = n;
                else if (k == "RenderScale" && int.TryParse(v, out n) && n >= 1 && n <= 3) s.Scale = n;
                else if (k == "MaxFps" && int.TryParse(v, out n) && (n == 30 || n == 60)) s.Fps = n;
                else if (k == "MouseSensitivity" && int.TryParse(v, out n) && n >= 1 && n <= 200) s.Sensitivity = n;
                else if (k == "MouseStick") s.Mouse = v == "1";
                else if (k == "WindowMode" && (v == "windowed" || v == "borderless" || v == "exclusive")) s.WindowMode = v;
                else if (k == "InputMode" && new[] { "auto", "keyboard", "gamepad" }.Contains(v)) s.InputMode = v;
                else if (k == "Profile" && new[] { "trace", "personal", "lighting", "hostage" }.Contains(v)) s.Profile = v;
            }
            return s;
        }
        internal string Validate()
        {
            var assigned = new Dictionary<int, string>();
            for (int i = 0; i < Actions.Length; i++)
            {
                int key = Keys[Actions[i]];
                if (key == 0) continue;
                if (key == (int)System.Windows.Forms.Keys.F6 || key == (int)System.Windows.Forms.Keys.F7)
                    return "F6 / F7 用于游戏倍速，请换一个按键。";
                if (assigned.ContainsKey(key)) return "按键重复：" + assigned[key] + " 与 " + Labels[i] + "。";
                assigned[key] = Labels[i];
            }
            return null;
        }
        internal void Save(string path)
        {
            string error = Validate(); if (error != null) throw new InvalidDataException(error);
            var lines = new List<string> { "Version=1", "RenderScale=" + Scale, "MaxFps=" + Fps,
                "WindowMode=" + WindowMode, "InputMode=" + InputMode, "Profile=" + Profile,
                "MouseStick=" + (Mouse ? 1 : 0), "MouseSensitivity=" + Sensitivity };
            lines.AddRange(Actions.Select(k => k + "=" + Keys[k]));
            Directory.CreateDirectory(Path.GetDirectoryName(path));
            string temporary = path + ".new";
            File.WriteAllLines(temporary, lines, new UTF8Encoding(false));
            if (File.Exists(path)) File.Replace(temporary, path, path + ".bak"); else File.Move(temporary, path);
        }
    }

    internal sealed class BindingDialog : Form
    {
        internal int Binding;
        internal BindingDialog(string action)
        {
            Text = action; ClientSize = new Size(360, 140); FormBorderStyle = FormBorderStyle.FixedDialog;
            StartPosition = FormStartPosition.CenterParent; MaximizeBox = MinimizeBox = false; KeyPreview = true;
            BackColor = Color.FromArgb(15, 25, 34); ForeColor = Color.White;
            Controls.Add(new Label { Text = "按下要绑定的按键\nBackspace：取消此项绑定", AutoSize = true,
                Font = new Font("Microsoft YaHei UI", 11), Location = new Point(28, 32) });
        }
        protected override bool ProcessCmdKey(ref Message msg, System.Windows.Forms.Keys keyData)
        {
            var code = keyData & System.Windows.Forms.Keys.KeyCode;
            Binding = code == System.Windows.Forms.Keys.Back ? 0 : (int)code;
            DialogResult = DialogResult.OK; Close(); return true;
        }
    }

    internal sealed class ChoiceControl : Control
    {
        internal readonly List<string> Items = new List<string>();
        int selected;
        internal int SelectedIndex {get{return selected;}set{selected=value;Text=value>=0&&value<Items.Count?Items[value]:"请选择";Invalidate();}}
        internal ChoiceControl()
        {
            SetStyle(ControlStyles.UserPaint|ControlStyles.AllPaintingInWmPaint|ControlStyles.OptimizedDoubleBuffer|ControlStyles.Selectable,true);
            TabStop=true;Cursor=Cursors.Hand;AccessibleRole=AccessibleRole.ComboBox;
        }
        protected override void OnPaint(PaintEventArgs e)
        {
            e.Graphics.Clear(BackColor);
            using(var pen=new Pen(Focused?Color.FromArgb(92,217,225):Color.FromArgb(47,73,86)))e.Graphics.DrawRectangle(pen,0,0,Width-1,Height-1);
            string text=selected>=0&&selected<Items.Count?Items[selected]:"请选择";
            TextRenderer.DrawText(e.Graphics,text,Font,new Rectangle(11,0,Width-40,Height),ForeColor,TextFormatFlags.Left|TextFormatFlags.VerticalCenter|TextFormatFlags.EndEllipsis);
            using(var brush=new SolidBrush(ForeColor))e.Graphics.FillPolygon(brush,new[]{new Point(Width-24,Height/2-2),new Point(Width-14,Height/2-2),new Point(Width-19,Height/2+3)});
        }
        protected override void OnGotFocus(EventArgs e){base.OnGotFocus(e);Invalidate();}
        protected override void OnLostFocus(EventArgs e){base.OnLostFocus(e);Invalidate();}
        protected override void OnClick(EventArgs e)
        {
            base.OnClick(e);Focus();var menu=new ContextMenuStrip {BackColor=BackColor,ForeColor=ForeColor,Font=Font,ShowImageMargin=false};
            for(int i=0;i<Items.Count;i++){int index=i;var item=new ToolStripMenuItem(Items[i]){Checked=i==selected,BackColor=BackColor,ForeColor=ForeColor};item.Click+=(o,a)=>{SelectedIndex=index;};menu.Items.Add(item);}
            // Do not dispose from Closed: WinForms may still be walking the
            // ToolStripDropDown handle during the close notification. That
            // race made merely opening a launcher selector throw
            // ObjectDisposedException(ContextMenuStrip). The short-lived
            // menu is reclaimed with the form; explicit disposal is not
            // needed here.
            menu.Show(this,new Point(0,Height));
        }
        protected override bool IsInputKey(System.Windows.Forms.Keys keyData)
        {return (keyData&System.Windows.Forms.Keys.KeyCode)==System.Windows.Forms.Keys.Up||(keyData&System.Windows.Forms.Keys.KeyCode)==System.Windows.Forms.Keys.Down||base.IsInputKey(keyData);}
        protected override void OnKeyDown(KeyEventArgs e)
        {
            if(e.KeyCode==System.Windows.Forms.Keys.Up)SelectedIndex=Math.Max(0,selected-1);
            else if(e.KeyCode==System.Windows.Forms.Keys.Down)SelectedIndex=Math.Min(Items.Count-1,selected+1);
            else if(e.KeyCode==System.Windows.Forms.Keys.Space||e.KeyCode==System.Windows.Forms.Keys.Enter)OnClick(EventArgs.Empty);
            else{base.OnKeyDown(e);return;}e.Handled=true;
        }
    }

    internal sealed class LauncherForm : Form
    {
        static readonly Color Shell = Color.FromArgb(8, 14, 20), Surface = Color.FromArgb(18, 31, 41),
            Ink = Color.FromArgb(225, 235, 240), Muted = Color.FromArgb(143, 164, 176), Accent = Color.FromArgb(92, 217, 225);
        readonly string root, settingsPath;
        readonly bool performancePreview;
        Settings settings;
        readonly List<Panel> pages = new List<Panel>();
        readonly List<Button> navigation = new List<Button>();
        readonly Dictionary<string, Button> bindings = new Dictionary<string, Button>();
        readonly Label status = new Label();
        readonly Button start = new Button();
        ChoiceControl resolution, mode, cap, input, profile;
        CheckBox mouse;
        TrackBar sensitivity;
        Label sensitivityValue;
        internal LauncherForm(string projectRoot, bool preview=false)
        {
            root = projectRoot; performancePreview = preview;
            settingsPath = Path.Combine(root, "artifacts", "user-settings", "IgnitionLauncher.ini");
            settings = Settings.Load(settingsPath);
            Text = preview ? "Dead Space Ignition · 性能预览启动器" : "Dead Space Ignition · 启动器";
            ClientSize = new Size(1040, 760);
            MinimumSize = MaximumSize = Size; MaximizeBox = false; StartPosition = FormStartPosition.CenterScreen;
            AutoScaleMode = AutoScaleMode.Dpi; Font = new Font("Microsoft YaHei UI", 10);
            BackColor = Shell; ForeColor = Ink; Build(); Apply(); SelectPage(0);
        }
        Label LabelAt(Control parent, string text, int x, int y, int width, int height, float size, Color color)
        {
            var label = new Label { Text = text, Location = new Point(x,y), Size = new Size(width,height), ForeColor = color,
                Font = new Font("Microsoft YaHei UI", size), BackColor = Color.Transparent };
            parent.Controls.Add(label); return label;
        }
        Button ButtonAt(Control parent, string text, int x, int y, int w, int h)
        {
            var b = new Button { Text=text, Location=new Point(x,y), Size=new Size(w,h), BackColor=Surface, ForeColor=Ink,
                FlatStyle=FlatStyle.Flat, Cursor=Cursors.Hand, UseVisualStyleBackColor=false, TabStop=true };
            b.FlatAppearance.BorderColor = Color.FromArgb(47, 73, 86); b.FlatAppearance.MouseOverBackColor = Color.FromArgb(28, 51, 63);
            parent.Controls.Add(b); return b;
        }
        ChoiceControl ComboAt(Control parent, string[] items, int x, int y, int w)
        {
            var c = new ChoiceControl { Location=new Point(x,y), Size=new Size(w,35), BackColor=Surface, ForeColor=Ink,Font=Font };
            c.Items.AddRange(items); parent.Controls.Add(c); return c;
        }
        Panel Page()
        {
            var p = new Panel { Location=new Point(238,146), Size=new Size(770,466), BackColor=Shell, Visible=false };
            Controls.Add(p); pages.Add(p); return p;
        }
        void Build()
        {
            var side = new Panel { Dock=DockStyle.Left, Width=208, BackColor=Color.FromArgb(7,12,17) }; Controls.Add(side);
            LabelAt(side, "DEAD\nSPACE", 26,29,160,94,26,Ink);
            LabelAt(side, "IGNITION / PC", 29,128,170,30,10,Accent);
            LabelAt(side, "死亡空间：燃烧", 29,164,170,26,10,Muted);
            string[] names = { "01   开始游戏", "02   画面与显示", "03   键鼠与手柄", "04   按键映射" };
            for (int i=0;i<names.Length;i++) { int index=i; var b=ButtonAt(side,names[i],22,226+i*62,164,48); b.Click+=(o,e)=>SelectPage(index); navigation.Add(b); }
            LabelAt(side,"NATIVE WINDOWS\n独立存档 · 自动备份",27,651,174,64,9,Muted);
            LabelAt(this,"DEAD SPACE  /  IGNITION",238,31,750,28,11,Accent);
            LabelAt(this,"死亡空间：燃烧",234,68,770,47,27,Ink);
            LabelAt(this,"选择画面、操作和进度，然后继续游戏。",239,120,750,24,10,Muted);

            var home=Page();
            var hero=new Panel { Location=new Point(0,0),Size=new Size(770,138),BackColor=Surface }; home.Controls.Add(hero);
            LabelAt(hero,"点亮信号，接入下一条线路。",24,23,700,40,20,Ink);
            LabelAt(hero,"原生 Windows 移植  ·  中文资源  ·  原生高分辨率渲染",26,84,710,28,11,Accent);
            LabelAt(home,"从哪里继续",0,170,730,30,14,Ink);
            profile=ComboAt(home,new[]{"TraceRoute · 追踪路线（hack_1_4 测试存档）","Personal · 主线进度（不保证直达小游戏）","HardwareCrack · 硬件破解（hack_1_5 测试存档）","SystemOverride · 系统覆写（hack_1_2.tur 测试存档）"},0,211,740);
            LabelAt(home,"三个测试存档对应三款小游戏的压力测试入口；游戏可能先显示加载或剧情，存档不是内存快照。\nPersonal 是主线进度存档，启动后按游戏内进度继续。",0,265,740,72,11,Muted);
            var folder=ButtonAt(home,"打开存档备份目录",0,359,245,44); folder.Click+=(o,e)=>OpenFolder("artifacts/save-checkpoints");
            var performance=ButtonAt(home,"打开性能记录",262,359,230,44); performance.Click+=(o,e)=>OpenFolder("docs/performance");

            var display=Page();
            LabelAt(display,"画面与显示",0,0,700,35,19,Ink);
            LabelAt(display,"渲染分辨率",0,69,220,26,11,Muted);
            resolution=ComboAt(display,new[]{"1280 × 720  /  原始分辨率","2560 × 1440  /  原生 2×","3840 × 2160  /  原生 4K"},245,65,495);
            LabelAt(display,"窗口模式",0,135,220,26,11,Muted);
            mode=ComboAt(display,new[]{"窗口","无边框全屏","独占全屏"},245,131,495);
            LabelAt(display,"帧率上限",0,201,220,26,11,Muted);
            cap=ComboAt(display,new[]{"30 FPS","60 FPS"},245,197,495);
            LabelAt(display,"高分辨率会重新绘制场景几何。原有图片、文字贴图和剧情视频仍受素材清晰度限制。\n窗口大小与内部渲染分辨率分别处理；Alt + Enter 可切换无边框全屏。",0,269,740,85,11,Muted);
            LabelAt(display,"游戏节奏保持 1×。F7 恢复原速，F6 是实验倍速。",0,383,740,45,10,Accent);

            var controls=Page();
            LabelAt(controls,"键鼠与手柄",0,0,700,35,19,Ink);
            LabelAt(controls,"输入来源",0,69,220,26,11,Muted);
            input=ComboAt(controls,new[]{"优先键鼠（连接手柄时也使用键鼠）","自动选择（手柄优先）","仅手柄"},245,65,495);
            mouse=new CheckBox { Text="启用鼠标虚拟左摇杆（实验）",Location=new Point(0,133),Size=new Size(740,35),ForeColor=Ink }; controls.Controls.Add(mouse);
            LabelAt(controls,"按住右键，移动鼠标调整左摇杆；松开右键立即回中。\n左键对应确认。鼠标不会直接瞬移到棋盘格，键盘方向仍可使用。",0,185,740,65,11,Muted);
            LabelAt(controls,"鼠标灵敏度",0,273,220,26,11,Muted);
            sensitivity=new TrackBar { Minimum=1,Maximum=200,TickFrequency=20,Location=new Point(239,265),Size=new Size(408,48),BackColor=Shell }; controls.Controls.Add(sensitivity);
            sensitivityValue=LabelAt(controls,"",660,274,80,30,11,Accent);
            sensitivity.ValueChanged+=(o,e)=>sensitivityValue.Text=(sensitivity.Value/100.0).ToString("0.00");
            LabelAt(controls,"只有游戏获得焦点时才读取键鼠。切换到其他窗口会释放按键和摇杆。",0,356,740,60,11,Muted);

            var keys=Page();
            LabelAt(keys,"按键映射",0,0,380,35,19,Ink);
            var modern=ButtonAt(keys,"WASD 预设",430,0,145,35); modern.Click+=(o,e)=>{ settings.Preset(false); RefreshBindings(); };
            var classic=ButtonAt(keys,"经典预设",591,0,149,35); classic.Click+=(o,e)=>{ settings.Preset(true); RefreshBindings(); };
            for(int i=0;i<Settings.Actions.Length;i++)
            {
                int column=i/7,row=i%7,x=column*390,y=61+row*49; string action=Settings.Actions[i];
                LabelAt(keys,Settings.Labels[i],x,y+8,220,28,10,Muted);
                var b=ButtonAt(keys,"",x+228,y,120,36); bindings[action]=b;
                b.Click+=(o,e)=>{ using(var dialog=new BindingDialog(action)) if(dialog.ShowDialog(this)==DialogResult.OK) { settings.Keys[action]=dialog.Binding; RefreshBindings(); } };
            }
            LabelAt(keys,"点击按键后重新绑定；重复绑定会在保存时提示。F6 / F7 保留给倍速控制。",0,418,740,40,9,Muted);

            var line=new Panel { Location=new Point(238,633),Size=new Size(770,1),BackColor=Color.FromArgb(34,58,70) }; Controls.Add(line);
            status.Location=new Point(238,648);status.Size=new Size(770,29);status.ForeColor=Muted;Controls.Add(status);
            var save=ButtonAt(this,"保存设置",238,689,196,48);save.Click+=(o,e)=>Save();
            start.Text="启动游戏";start.Location=new Point(450,689);start.Size=new Size(558,48);start.FlatStyle=FlatStyle.Flat;
            start.BackColor=Accent;start.ForeColor=Shell;start.Font=new Font(Font.FontFamily,14,FontStyle.Bold);start.Cursor=Cursors.Hand;
            start.FlatAppearance.BorderSize=0;Controls.Add(start);start.Click+=async(o,e)=>await StartGame();
            status.Text="设置在下次启动时生效。";
        }
        void SelectPage(int index)
        {
            for(int i=0;i<pages.Count;i++) {pages[i].Visible=i==index;navigation[i].BackColor=i==index?Color.FromArgb(28,54,65):Surface;navigation[i].ForeColor=i==index?Accent:Ink;}
        }
        void Apply()
        {
            resolution.SelectedIndex=settings.Scale-1;
            mode.SelectedIndex=Array.IndexOf(new[]{"windowed","borderless","exclusive"},settings.WindowMode);
            if(mode.SelectedIndex<0)mode.SelectedIndex=1;
            cap.SelectedIndex=settings.Fps==60?1:0;
            input.SelectedIndex=Array.IndexOf(new[]{"keyboard","auto","gamepad"},settings.InputMode);
            profile.SelectedIndex=Array.IndexOf(new[]{"trace","personal","lighting","hostage"},settings.Profile);
            mouse.Checked=settings.Mouse;sensitivity.Value=settings.Sensitivity;sensitivityValue.Text=(settings.Sensitivity/100.0).ToString("0.00");RefreshBindings();
        }
        void RefreshBindings() {foreach(var item in bindings)item.Value.Text=settings.Keys[item.Key]==0?"未绑定":((System.Windows.Forms.Keys)settings.Keys[item.Key]).ToString();}
        bool Save()
        {
            settings.Scale=resolution.SelectedIndex+1;
            settings.WindowMode=new[]{"windowed","borderless","exclusive"}[mode.SelectedIndex];
            settings.Fps=cap.SelectedIndex==1?60:30;
            settings.InputMode=new[]{"keyboard","auto","gamepad"}[input.SelectedIndex];settings.Profile=new[]{"trace","personal","lighting","hostage"}[profile.SelectedIndex];
            settings.Mouse=mouse.Checked;settings.Sensitivity=sensitivity.Value;
            try{settings.Save(settingsPath);status.Text="设置已保存。";return true;}catch(Exception e){status.Text=e.Message;return false;}
        }
        void OpenFolder(string relative) {string p=Path.Combine(root,relative);if(Directory.Exists(p))Process.Start(new ProcessStartInfo(p){UseShellExecute=true});}
        async Task StartGame()
        {
            if(!Save())return;start.Enabled=false;status.Text="正在校验程序、资源与独立存档…";
            try
            {
                string shell=Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.System),"WindowsPowerShell/v1.0/powershell.exe");
                string script=performancePreview?"start-preview-from-settings.ps1":"launch-from-settings.ps1";
                var psi=new ProcessStartInfo(shell,"-NoProfile -ExecutionPolicy Bypass -File \""+Path.Combine(root,"scripts",script)+"\" -SettingsFile \""+settingsPath+"\"")
                    {UseShellExecute=false,CreateNoWindow=true,WorkingDirectory=root,RedirectStandardOutput=true,RedirectStandardError=true,StandardOutputEncoding=Encoding.UTF8,StandardErrorEncoding=Encoding.UTF8};
                string result=await Task.Run(()=>{using(var p=Process.Start(psi)){var output=p.StandardOutput.ReadToEndAsync();var error=p.StandardError.ReadToEndAsync();p.WaitForExit();Task.WaitAll(output,error);if(p.ExitCode!=0)throw new InvalidOperationException(error.Result.Length>0?error.Result:output.Result);return output.Result;}});
                status.Text=result.Trim().Split('\n').LastOrDefault()??(performancePreview?"预览已启动。":"已启动。");
            }
            catch(Exception e){status.Text="启动未完成："+e.Message;}
            finally{start.Enabled=true;}
        }
        internal void RenderPages(string folder)
        {
            Directory.CreateDirectory(folder);Show();Application.DoEvents();
            for(int i=0;i<pages.Count;i++){SelectPage(i);Application.DoEvents();using(var image=new Bitmap(Width,Height)){DrawToBitmap(image,new Rectangle(Point.Empty,Size));image.Save(Path.Combine(folder,"launcher-"+i+".png"));}}
            Close();
        }
    }
    internal static class Program
    {
        [STAThread] static int Main(string[] args)
        {
            try
            {
                Application.EnableVisualStyles();Application.SetCompatibleTextRenderingDefault(false);
                string root=Path.GetFullPath(Path.Combine(AppDomain.CurrentDomain.BaseDirectory,"../.."));
                if(args.Length>1&&args[0]=="--root") {root=Path.GetFullPath(args[1]);args=args.Skip(2).ToArray();}
                if(args.Length>0&&args[0]=="--self-test")
                {
                    string folder=Path.Combine(Path.GetTempPath(),"ignition-launcher-"+Guid.NewGuid().ToString("N"));Directory.CreateDirectory(folder);
                    string path=Path.Combine(folder,"settings.ini");var s=new Settings();s.Scale=2;s.Mouse=true;s.Save(path);var roundtrip=Settings.Load(path);
                    if(roundtrip.Scale!=2||!roundtrip.Mouse||roundtrip.Keys["Cross"]!=32)throw new Exception("Settings roundtrip failed");
                    roundtrip.Keys["Circle"]=32;if(roundtrip.Validate()==null)throw new Exception("Duplicate binding accepted");
                    File.Delete(path);Directory.Delete(folder);Console.WriteLine("PASS settings roundtrip and duplicate-binding rejection");return 0;
                }
                bool preview=args.Contains("--preview") ||
                    AppDomain.CurrentDomain.BaseDirectory.IndexOf("launcher-preview",StringComparison.OrdinalIgnoreCase)>=0;
                args=args.Where(a=>a!="--preview").ToArray();
                using(var form=new LauncherForm(root,preview))
                {if(args.Length>1&&args[0]=="--render"){form.Location=new Point(-20000,-20000);form.StartPosition=FormStartPosition.Manual;form.RenderPages(args[1]);}else Application.Run(form);}
                return 0;
            }
            catch(Exception e){Console.Error.WriteLine(e);return 1;}
        }
    }
}
