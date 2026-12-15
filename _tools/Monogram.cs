using System;
using System.Drawing;
using System.Drawing.Drawing2D;
using System.Drawing.Text;
using System.IO;
using System.Runtime.InteropServices;

// Keep the same Segoe UI letter, rounded corners and accent as the WPF badge.
public static class RichyMonogram {
    [DllImport("user32.dll")] static extern bool DestroyIcon(IntPtr icon);

    public static Icon Create(string initial) {
        using (var image = new Bitmap(64, 64))
        using (var canvas = Graphics.FromImage(image))
        using (var outline = new GraphicsPath())
        using (var ink = new SolidBrush(Color.FromArgb(3, 103, 94)))
        using (var font = new Font("Segoe UI", 39, FontStyle.Bold, GraphicsUnit.Pixel))
        using (var center = new StringFormat()) {
            canvas.SmoothingMode = SmoothingMode.AntiAlias;
            canvas.TextRenderingHint = TextRenderingHint.AntiAliasGridFit;
            outline.AddArc(0, 0, 32, 32, 180, 90);
            outline.AddArc(32, 0, 32, 32, 270, 90);
            outline.AddArc(32, 32, 32, 32, 0, 90);
            outline.AddArc(0, 32, 32, 32, 90, 90);
            outline.CloseFigure();
            canvas.FillPath(ink, outline);
            center.Alignment = center.LineAlignment = StringAlignment.Center;
            canvas.DrawString(initial, font, Brushes.White, new RectangleF(0, -1, 64, 64), center);
            IntPtr handle = image.GetHicon();
            try { return (Icon)Icon.FromHandle(handle).Clone(); }
            finally { DestroyIcon(handle); }
        }
    }

    public static void Write(Icon icon, string path) {
        if (File.Exists(path)) return;
        Directory.CreateDirectory(Path.GetDirectoryName(path));
        using (var file = File.Create(path)) icon.Save(file);
    }
}
