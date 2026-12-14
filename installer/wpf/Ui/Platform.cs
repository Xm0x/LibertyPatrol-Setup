using System.Diagnostics;
using System.Runtime.InteropServices;
using System.Windows;
using System.Windows.Input;
using System.Windows.Interop;
using System.Windows.Media;

namespace LibertyPatrol.Setup.Ui;

public static partial class Platform
{
    [LibraryImport("kernel32.dll", EntryPoint = "GetModuleHandleW", StringMarshalling = StringMarshalling.Utf16)]
    private static partial nint GetModuleHandle(string name);

    [LibraryImport("kernel32.dll", StringMarshalling = StringMarshalling.Utf8)]
    private static partial nint GetProcAddress(nint module, string name);

    [LibraryImport("dwmapi.dll")]
    private static partial int DwmSetWindowAttribute(nint window, int attribute, ref int value, int size);

    /// <summary>Wine's ntdll exports wine_get_version; Windows' does not.</summary>
    public static bool UnderWine
    {
        get
        {
            var ntdll = GetModuleHandle("ntdll.dll");
            return ntdll != 0 && GetProcAddress(ntdll, "wine_get_version") != 0;
        }
    }

    /// <summary>
    /// Starts a program with the shared theme. Under Wine, WPF draws in software: Wine maps its
    /// Direct3D 9 output through wined3d or DXVK, which has shown artefacts on some GPUs, and
    /// these windows are static enough that software drawing costs nothing visible.
    /// </summary>
    public static Application Start()
    {
        if (UnderWine) RenderOptions.ProcessRenderMode = System.Windows.Interop.RenderMode.SoftwareOnly;
        var application = new Application { ShutdownMode = ShutdownMode.OnMainWindowClose };
        // As in Windows dialogs, moving through a radio group with the arrow keys also chooses the option.
        EventManager.RegisterClassHandler(typeof(System.Windows.Controls.RadioButton), UIElement.GotKeyboardFocusEvent, new KeyboardFocusChangedEventHandler((sender, _) =>
        {
            if (sender is not System.Windows.Controls.RadioButton { IsChecked: false } radio) return;
            if (!(Keyboard.IsKeyDown(Key.Up) || Keyboard.IsKeyDown(Key.Down) || Keyboard.IsKeyDown(Key.Left) || Keyboard.IsKeyDown(Key.Right))) return;
            radio.IsChecked = true;
            radio.RaiseEvent(new RoutedEventArgs(System.Windows.Controls.Primitives.ButtonBase.ClickEvent, radio));
        }));
        application.Resources.MergedDictionaries.Add(new ResourceDictionary
        {
            Source = new Uri("pack://application:,,,/LibertyPatrol.Setup.Ui;component/Theme.xaml"),
        });
        return application;
    }

    /// <summary>Windows 10 and 11 draw the caption dark to match; Wine ignores the request.</summary>
    public static void DarkCaption(Window window)
    {
        var handle = new WindowInteropHelper(window).Handle;
        var on = 1;
        if (DwmSetWindowAttribute(handle, 20, ref on, sizeof(int)) != 0) DwmSetWindowAttribute(handle, 19, ref on, sizeof(int));
    }

    /// <summary>Opens a web page in the player's browser; false when no browser is registered.</summary>
    public static bool Open(string url)
    {
        try
        {
            Process.Start(new ProcessStartInfo(url) { UseShellExecute = true })?.Dispose();
            return true;
        }
        catch (System.ComponentModel.Win32Exception) { return false; }
    }

    /// <summary>The folder holding the running program, its runtime and its workers.</summary>
    public static string BaseFolder => AppContext.BaseDirectory.TrimEnd('\\', '/');

    /// <summary>A command-line argument quoted the way CommandLineToArgvW reads it.</summary>
    public static string CommandQuote(string value)
    {
        var output = new System.Text.StringBuilder("\"");
        var slashes = 0;
        foreach (var c in value)
        {
            if (c == '\\') { ++slashes; continue; }
            output.Append('\\', slashes * (c == '"' ? 2 : 1));
            slashes = 0;
            if (c == '"') output.Append('\\');
            output.Append(c);
        }
        return output.Append('\\', slashes * 2).Append('"').ToString();
    }

    /// <summary>initial: the folder the dialog opens in, when it still exists.</summary>
    public static string? PickFolder(Window owner, string title, string? initial = null)
    {
        var dialog = new Microsoft.Win32.OpenFolderDialog { Title = title };
        if (System.IO.Directory.Exists(initial)) dialog.InitialDirectory = initial;
        return dialog.ShowDialog(owner) == true ? dialog.FolderName : null;
    }

    public static string? PickFile(Window owner, string filter, string? initial = null)
    {
        var dialog = new Microsoft.Win32.OpenFileDialog { Filter = filter, CheckFileExists = true, CheckPathExists = true };
        if (System.IO.Directory.Exists(initial)) dialog.InitialDirectory = initial;
        return dialog.ShowDialog(owner) == true ? dialog.FileName : null;
    }

    public static void Wait(bool on) => Mouse.OverrideCursor = on ? Cursors.Wait : null;
}
