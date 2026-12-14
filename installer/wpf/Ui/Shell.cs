using System.ComponentModel;
using System.Windows;
using System.Windows.Input;

namespace LibertyPatrol.Setup.Ui;

/// <summary>
/// Window behaviour both programs share: the theme, Escape closes the window, and the window
/// stays open while a worker runs.
/// </summary>
public class Shell : Window
{
    /// <summary>True while a worker runs: the page is disabled and closing is refused.</summary>
    public bool Busy { get; protected set; }

    /// <summary>Shown when the player tries to close the window while a worker runs.</summary>
    protected string BusyMessage { get; init; } = "";

    public Shell()
    {
        SetResourceReference(StyleProperty, "LpWindow");
        SourceInitialized += (_, _) => Platform.DarkCaption(this);
    }

    /// <summary>
    /// Shows one page of the window. Hidden pages are also disabled, so their access keys
    /// (several pages share letters) never reach controls the player cannot see.
    /// </summary>
    protected static void ShowPage(UIElement page, bool shown)
    {
        page.Visibility = shown ? Visibility.Visible : Visibility.Collapsed;
        page.IsEnabled = shown;
    }

    object? focusedPage;
    IInputElement? lastFocus;

    /// <summary>Called before a worker run disables the page.</summary>
    protected void RememberFocus() => lastFocus = Keyboard.FocusedElement;

    /// <summary>
    /// A new page puts focus on its first control; the same page gets focus back where it was
    /// before a worker run disabled it.
    /// </summary>
    protected void RestoreFocus(object page, Action focusPage) =>
        Dispatcher.BeginInvoke(() =>
        {
            if (Busy) return;
            if (!Equals(page, focusedPage)) { focusedPage = page; focusPage(); }
            else if (lastFocus is UIElement { IsVisible: true, IsEnabled: true } element) element.Focus();
        }, System.Windows.Threading.DispatcherPriority.Input);

    protected override void OnKeyDown(KeyEventArgs e)
    {
        base.OnKeyDown(e);
        if (e.Handled || e.Key != Key.Escape) return;
        e.Handled = true;
        Close();
    }

    protected override void OnClosing(CancelEventArgs e)
    {
        base.OnClosing(e);
        if (!Busy) return;
        e.Cancel = true;
        Dialog.Show(this, BusyMessage, Title);
    }
}
