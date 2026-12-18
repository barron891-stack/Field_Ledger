"""Save a screenshot of the game window next to a recorded fact."""

from __future__ import annotations

import json
import subprocess
from datetime import datetime
from pathlib import Path

from grabber.store import auto_screenshot_kinds


def capture(dest: Path) -> Path:
    """Capture the game window at full resolution.

    A non-DPI-aware capture only sees the scaled desktop (for example 1707x1067
    on a 2560x1600 screen) and cuts off the rest of the window.
    """
    dest.parent.mkdir(parents=True, exist_ok=True)
    script = r"""
Add-Type @"
using System;
using System.Runtime.InteropServices;
using System.Text;
public class GrabCapture {
  [DllImport("shcore.dll")] static extern int SetProcessDpiAwareness(int awareness);
  [DllImport("user32.dll")] static extern bool SetProcessDPIAware();
  public delegate bool EnumProc(IntPtr hWnd, IntPtr lParam);
  [DllImport("user32.dll")] public static extern bool EnumWindows(EnumProc lpEnumFunc, IntPtr lParam);
  [DllImport("user32.dll")] public static extern bool IsWindowVisible(IntPtr hWnd);
  [DllImport("user32.dll")] public static extern bool IsIconic(IntPtr hWnd);
  [DllImport("user32.dll", CharSet=CharSet.Unicode)] public static extern int GetWindowText(IntPtr hWnd, StringBuilder lpString, int nMaxCount);
  [DllImport("user32.dll")] public static extern bool GetWindowRect(IntPtr hWnd, out RECT rect);
  [StructLayout(LayoutKind.Sequential)]
  public struct RECT { public int Left; public int Top; public int Right; public int Bottom; }
  public static IntPtr GameWindow;
  public static void EnableDpi() {
    try { SetProcessDpiAwareness(2); }
    catch { SetProcessDPIAware(); }
  }
  public static bool Find(IntPtr hWnd, IntPtr lParam) {
    if (!IsWindowVisible(hWnd) || IsIconic(hWnd)) return true;
    var sb = new StringBuilder(512);
    GetWindowText(hWnd, sb, sb.Capacity);
    var title = sb.ToString();
    if (title.IndexOf("game-client", StringComparison.OrdinalIgnoreCase) >= 0) {
      GameWindow = hWnd;
      return false;
    }
    return true;
  }
}
"@
[GrabCapture]::EnableDpi()
Add-Type -AssemblyName System.Windows.Forms
Add-Type -AssemblyName System.Drawing
$callback = [GrabCapture+EnumProc] { param($hwnd, $lparam) [GrabCapture]::Find($hwnd, $lparam) }
[void][GrabCapture]::EnumWindows($callback, [IntPtr]::Zero)
$left = 0
$top = 0
$width = 0
$height = 0
if ([GrabCapture]::GameWindow -ne [IntPtr]::Zero) {
  $rect = New-Object GrabCapture+RECT
  [void][GrabCapture]::GetWindowRect([GrabCapture]::GameWindow, [ref]$rect)
  $left = $rect.Left
  $top = $rect.Top
  $width = $rect.Right - $rect.Left
  $height = $rect.Bottom - $rect.Top
}
if ($width -lt 50 -or $height -lt 50) {
  $bounds = [System.Windows.Forms.SystemInformation]::VirtualScreen
  $left = $bounds.X
  $top = $bounds.Y
  $width = $bounds.Width
  $height = $bounds.Height
}
$bmp = New-Object System.Drawing.Bitmap $width, $height
$graphics = [System.Drawing.Graphics]::FromImage($bmp)
$graphics.CopyFromScreen($left, $top, 0, 0, (New-Object System.Drawing.Size $width, $height))
$bmp.Save($env:GRAB_OUT, [System.Drawing.Imaging.ImageFormat]::Png)
$graphics.Dispose()
$bmp.Dispose()
"""
    completed = subprocess.run(
        ["powershell", "-NoProfile", "-WindowStyle", "Hidden", "-Command", script],
        capture_output=True,
        text=True,
        env={**dict(**__import__("os").environ), "GRAB_OUT": str(dest)},
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        check=False,
    )
    if completed.returncode != 0 or not dest.is_file():
        message = (completed.stderr or completed.stdout or "screenshot failed").strip()
        raise RuntimeError(message)
    return dest


def capture_for_events(conn, event_ids: list[int], folder: Path) -> tuple[int, str | None]:
    """Screenshot the game window for new facts whose kind is enabled.

    The picture is stored on the row. A log citation already in evidence is left as it is.
    """
    enabled = auto_screenshot_kinds(conn)
    taken = 0
    error = None
    for event_id in event_ids:
        row = conn.execute(
            "SELECT kind, evidence, fields_json FROM events WHERE id = ?",
            (event_id,),
        ).fetchone()
        if row is None or row["kind"] not in enabled:
            continue
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S-%f")
        dest = folder / f"{stamp}-{row['kind']}-{event_id}.png"
        try:
            capture(dest)
        except RuntimeError as exc:
            error = str(exc)
            continue
        try:
            fields = json.loads(row["fields_json"] or "{}")
        except json.JSONDecodeError:
            fields = {}
        if not isinstance(fields, dict):
            fields = {}
        fields["screenshot"] = str(dest)
        evidence = row["evidence"] or str(dest)
        conn.execute(
            "UPDATE events SET fields_json = ?, evidence = ? WHERE id = ?",
            (json.dumps(fields, ensure_ascii=False), evidence, event_id),
        )
        taken += 1
    if taken:
        conn.commit()
    return taken, error
