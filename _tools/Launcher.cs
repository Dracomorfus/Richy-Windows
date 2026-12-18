using System;
using System.Runtime.InteropServices;
using System.Text;
using System.Windows.Forms;

public sealed class RichyKeys : NativeWindow, IDisposable {
    [DllImport("user32.dll")] static extern bool RegisterHotKey(IntPtr h, int id, uint mods, uint key);
    [DllImport("user32.dll")] static extern bool UnregisterHotKey(IntPtr h, int id);
    [DllImport("user32.dll", CharSet=CharSet.Unicode)] static extern int GetWindowText(IntPtr h, StringBuilder buf, int n);
    [DllImport("user32.dll", CharSet=CharSet.Unicode)] static extern int GetClassName(IntPtr h, StringBuilder buf, int n);
    [DllImport("user32.dll")] static extern uint GetWindowThreadProcessId(IntPtr h, out int process);
    private delegate bool Visitor(IntPtr h, IntPtr unused);
    [DllImport("user32.dll")] static extern bool EnumWindows(Visitor visit, IntPtr unused);
    [DllImport("user32.dll")] public static extern IntPtr GetForegroundWindow();
    [DllImport("user32.dll")] public static extern bool SetForegroundWindow(IntPtr h);
    [DllImport("user32.dll")] public static extern bool IsIconic(IntPtr h);
    [DllImport("user32.dll")] public static extern bool ShowWindowAsync(IntPtr h, int state);
    [DllImport("user32.dll")] public static extern bool SetWindowPos(IntPtr h, IntPtr after, int x, int y, int w, int height, uint flags);

    private readonly int command;
    public Action<int> Dispatch;
    public RichyKeys(string id, int message) {
        command=message;
        CreateHandle(new CreateParams { Caption=id });
    }
    public bool Bind(int id,uint mods,uint key) {
        return RegisterHotKey(Handle,id,mods|0x4000,key);
    }
    protected override void WndProc(ref Message msg) {
        int id=unchecked((int)msg.WParam.ToInt64());
        if ((msg.Msg==0x312 || msg.Msg==command) && id>=1 && id<=5 && Dispatch!=null) {
            Dispatch(id);
            return;
        }
        base.WndProc(ref msg);
    }
    public void Dispose() {
        for(int i=1;i<=3;i++) UnregisterHotKey(Handle,i);
        DestroyHandle();
    }
    static bool IsTerminal(IntPtr h) {
        var name = new StringBuilder(128);
        GetClassName(h, name, name.Capacity);
        return name.ToString() == "CASCADIA_HOSTING_WINDOW_CLASS";
    }

    // A tab title can change. Check the HWND's owner before touching a remembered window.
    public static string TerminalOwner(IntPtr h) {
        if (!IsTerminal(h)) return null;
        int pid;
        uint thread = GetWindowThreadProcessId(h, out pid);
        if (thread == 0) return null;
        try {
            using (var process = System.Diagnostics.Process.GetProcessById(pid)) {
                return pid + ":" + thread + ":" + process.StartTime.ToUniversalTime().Ticks;
            }
        } catch (ArgumentException) { return null; }
          catch (InvalidOperationException) { return null; }
          catch (System.ComponentModel.Win32Exception) { return null; }
    }

    public static IntPtr Terminal(string title) {
        IntPtr found=IntPtr.Zero;
        EnumWindows(delegate(IntPtr h, IntPtr _){
            if (!IsTerminal(h)) return true;
            var text=new StringBuilder(512);
            GetWindowText(h,text,512);
            if (text.ToString()!=title) return true;
            found=h;
            return false;
        },IntPtr.Zero);
        return found;
    }
}
