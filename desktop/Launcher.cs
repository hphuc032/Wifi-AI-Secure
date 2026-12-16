using System;
using System.Diagnostics;
using System.Drawing;
using System.IO;
using System.Threading;
using System.Windows.Forms;
using System.Reflection;

[assembly: AssemblyTitle("WiFi-AI Secure P2D")]
[assembly: AssemblyProduct("WiFi-AI Secure P2D")]
[assembly: AssemblyVersion("0.1.2.0")]

class Launcher : Form {
    const string Product = "WiFi-AI Secure P2D";
    readonly string root = AppDomain.CurrentDomain.BaseDirectory;
    readonly Color ink = Color.FromArgb(18,43,66);
    readonly Color teal = Color.FromArgb(0,108,100);
    readonly ComboBox profile = new ComboBox();
    readonly Button start = new Button(), open = new Button();
    readonly Label status = new Label(), note = new Label();
    readonly bool smoke;
    Process service;
    string url;
    string archive;
    bool closing, switching;
    int next;
    public int Result = 1;

    [STAThread]
    static int Main(string[] args) {
        bool test = args.Length > 0 && args[0] == "--check";
        int mode = 0;
        if (test && args.Length > 1) {
            mode = Array.IndexOf(new[]{"web", "binary", "multiclass"}, args[1]);
            if (mode < 0 || (mode > 0 && !File.Exists(Environment.GetEnvironmentVariable("P2D_ARCHIVE"))))
                return 3;
        }
        bool owner;
        using (var mutex = new Mutex(true, @"Local\WiFiAISecureP2D" + (test ? ".Check" : ""), out owner)) {
            if (!owner) {
                if (test) return 2;
                MessageBox.Show("Ứng dụng đang chạy. Hãy mở cửa sổ P2D trên thanh tác vụ.", Product);
                return 2;
            }
            Application.EnableVisualStyles();
            Application.SetCompatibleTextRenderingDefault(false);
            var form = new Launcher(test);
            if (test) {
                form.next = mode;
                form.profile.SelectedIndex = mode;
                form.archive = Environment.GetEnvironmentVariable("P2D_ARCHIVE");
                form.ShowInTaskbar = false;
                form.Opacity = 0;
            }
            Application.Run(form);
            return form.Result;
        }
    }

    void TextAt(Label l, string text, int y, int height, float size, bool bold, Color color) {
        l.SetBounds(26,y,490,height);
        l.Text = text;
        l.ForeColor = color;
        l.Font = new Font("Segoe UI",size,bold ? FontStyle.Bold : FontStyle.Regular);
        Controls.Add(l);
    }
    void Style(Button b, string text, int x, int w, Color color) {
        b.SetBounds(x,305,w,44);
        b.Text = text;
        b.BackColor = color;
        b.ForeColor = Color.White;
        b.FlatStyle = FlatStyle.Flat;
        b.FlatAppearance.BorderSize = 0;
        b.Cursor = Cursors.Hand;
        Controls.Add(b);
    }

    Launcher(bool test) {
        smoke = test;
        Text = Product + " v0.1.2";
        Font = new Font("Segoe UI",10);
        AutoScaleMode = AutoScaleMode.Dpi;
        ClientSize = new Size(544,416);
        BackColor = Color.White;
        FormBorderStyle = FormBorderStyle.FixedSingle;
        MaximizeBox = false;
        StartPosition = FormStartPosition.CenterScreen;
        Icon = Icon.ExtractAssociatedIcon(Application.ExecutablePath);
        TextAt(new Label(),"LOCALHOST    /    EXPERIMENTAL",22,24,9,true,teal);
        TextAt(new Label(),Product,49,51,21,true,ink);
        TextAt(status,"Đang khởi động…",108,53,11,true,teal);
        profile.DropDownStyle = ComboBoxStyle.DropDownList;
        profile.Items.AddRange(new object[]{"Dashboard  ·  Dữ liệu đã lưu và MOCK / DEMO",
            "XGBoost Binary  ·  AWID3 Validation Replay",
            "XGBoost Multiclass  ·  AWID3 Validation Replay"});
        profile.SetBounds(28,170,485,38);
        Controls.Add(profile);
        profile.SelectedIndexChanged += delegate {
            note.Text = profile.SelectedIndex == 0 ?
                "Chọn MOCK / DEMO trong Tổng quan để xem dữ liệu mẫu. CSV Offline chỉ kiểm tra định dạng." :
                "Cần ZIP riêng đã được cấp quyền. Phiên thử chạy cả Raw và Prepared. Đổi chế độ sẽ kết thúc phiên hiện tại.";
        };
        TextAt(note,"",216,78,10,false,ink);
        profile.SelectedIndex = 0;
        Style(start,"Khởi động lại",28,223,ink);
        Style(open,"Mở Dashboard",263,250,teal);
        TextAt(new Label(),"Đóng cửa sổ này để dừng dịch vụ. Không thu WiFi trực tiếp.",368,42,9,false,ink);
        start.Click += delegate {
            next = profile.SelectedIndex;
            if (next > 0) {
                using (var dlg = new OpenFileDialog()) {
                    dlg.Title = "Chọn awid3-xgb-app-private.zip đã được cấp quyền";
                    dlg.Filter = "ZIP (*.zip)|*.zip";
                    if (dlg.ShowDialog() != DialogResult.OK) return;
                    archive = dlg.FileName;
                }
            }
            if (service == null) RunProfile();
            else { switching = true; StopService(); }
        };
        open.Click += delegate { Browse(); };
        profile.SelectedIndexChanged += delegate { start.Text = "Chạy chế độ đã chọn"; };
        Shown += delegate { RunProfile(); };
        FormClosing += delegate(object sender, FormClosingEventArgs e) {
            if (service != null) { e.Cancel = true; closing = true; StopService(); }
            else if (!smoke) Result = 0;
        };
    }

    void Browse() {
        try { Process.Start(new ProcessStartInfo(url){UseShellExecute=true}); }
        catch { status.Text = "Mở trình duyệt tại " + url; }
    }

    void StopService() {
        start.Enabled = open.Enabled = profile.Enabled = false;
        status.Text = "Đang dừng dịch vụ và đóng dữ liệu…";
        try { service.StandardInput.Close(); } catch (Exception) {}
    }

    void RunProfile() {
        switching = false;
        open.Enabled = start.Enabled = profile.Enabled = false;
        start.Text = "Khởi động lại";
        status.Text = "Đang khởi động…";
        string mode = new[]{"web","binary","multiclass"}[next];
        var info = new ProcessStartInfo(Path.Combine(root,@"runtime\python.exe"),"-B -u -m p2d " + mode) {
            WorkingDirectory=root, UseShellExecute=false, CreateNoWindow=true,
            RedirectStandardInput=true, RedirectStandardOutput=true, RedirectStandardError=true
        };
        if (next > 0) info.EnvironmentVariables["P2D_ARCHIVE"] = archive;
        var child = new Process { StartInfo=info, EnableRaisingEvents=true };
        child.OutputDataReceived += (s,e) => {
            if (e.Data == null || !e.Data.StartsWith("P2D ")) return;
            BeginInvoke((Action)delegate {
                if (child != service || closing || switching) return;
                if (e.Data.StartsWith("P2D READY http://127.0.0.1:")) {
                    url = e.Data.Substring(10);
                    status.Text = "Đang chạy  ·  " + mode + "    " + url;
                    open.Enabled = start.Enabled = profile.Enabled = true;
                    if (smoke) { Result = 0; Close(); } else Browse();
                } else if (e.Data == "P2D VERIFY") status.Text = "Đang xác minh gói AWID3…";
                else if (e.Data == "P2D RAW" || e.Data == "P2D PREPARED")
                    status.Text = "Đang chạy Validation Replay  ·  " + e.Data.Substring(4);
            });
        };
        child.ErrorDataReceived += (s,e) => {};
        child.Exited += delegate {
            BeginInvoke((Action)delegate {
                service = null;
                if (child.ExitCode != 0) Result = 1;
                child.Dispose();
                if (closing || smoke) { Close(); return; }
                if (switching) { RunProfile(); return; }
                status.Text = next == 0 ? "Không thể chạy dịch vụ. Kiểm tra thư mục cài đặt và thử lại." :
                    "Phiên đã dừng. Kiểm tra ZIP AWID3 và quyền sử dụng. Có thể chọn lại Dashboard.";
                profile.Enabled = start.Enabled = true;
                open.Enabled = false;
            });
        };
        try {
            service = child;
            child.Start();
            child.BeginOutputReadLine();
            child.BeginErrorReadLine();
        } catch {
            service = null;
            status.Text = "Không thể mở runtime. Hãy cài đặt lại ứng dụng.";
            if (smoke) Close();
        }
    }
}
