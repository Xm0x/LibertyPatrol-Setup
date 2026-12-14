using System.Windows;
using System.Windows.Controls;
using System.Windows.Input;

namespace LibertyPatrol.Setup.Ui;

public enum Answer { Ok, Yes, No, Cancel }
public enum Buttons { Ok, YesNo, YesNoCancel }
public enum Tone { Plain, Warning }

/// <summary>The themed replacement for MessageBox: a title band, the message and its buttons.</summary>
public sealed class Dialog : Window
{
    Answer answer;

    Dialog(Window? owner, string message, string title, Buttons buttons, Tone tone)
    {
        Style = (Style)FindResource("LpWindow");
        Title = title;
        Owner = owner;
        WindowStartupLocation = owner is null ? WindowStartupLocation.CenterScreen : WindowStartupLocation.CenterOwner;
        ResizeMode = ResizeMode.NoResize;
        ShowInTaskbar = owner is null;
        SizeToContent = SizeToContent.WidthAndHeight;
        MinWidth = 380;
        MaxWidth = 620;
        SourceInitialized += (_, _) => Platform.DarkCaption(this);

        var band = new Border { Style = (Style)FindResource("TitleBand"), Height = 44 };
        band.Child = new TextBlock { Text = title, Style = (Style)FindResource("TitleText"), FontSize = 16 };
        var text = new TextBox
        {
            Text = message.TrimEnd('\n', '\r'),
            TextWrapping = TextWrapping.Wrap,
            IsReadOnly = true,
            IsTabStop = false,
            BorderThickness = new Thickness(0),
            Background = System.Windows.Media.Brushes.Transparent,
            Foreground = (System.Windows.Media.Brush)FindResource(tone == Tone.Warning ? "Error" : "Ink"),
            Padding = new Thickness(0),
            MaxHeight = 420,
            VerticalScrollBarVisibility = ScrollBarVisibility.Auto,
            Margin = new Thickness(28, 20, 28, 20),
            Cursor = Cursors.Arrow,
        };
        // The message stays selectable, so a player can copy an error into a report.
        text.Template = (ControlTemplate)System.Windows.Markup.XamlReader.Parse(
            "<ControlTemplate TargetType='TextBox' xmlns='http://schemas.microsoft.com/winfx/2006/xaml/presentation'><ScrollViewer x:Name='PART_ContentHost' xmlns:x='http://schemas.microsoft.com/winfx/2006/xaml'/></ControlTemplate>");
        var row = new StackPanel { Orientation = Orientation.Horizontal, HorizontalAlignment = HorizontalAlignment.Right };
        Button? first = null;
        void Add(string label, Answer value, bool isDefault, bool isCancel)
        {
            var button = new Button { Content = label, IsDefault = isDefault, IsCancel = isCancel, Margin = new Thickness(8, 0, 0, 0) };
            if (isDefault) button.Style = (Style)FindResource("Primary");
            button.Click += (_, _) => { answer = value; DialogResult = true; };
            row.Children.Add(button);
            first ??= button;
        }
        switch (buttons)
        {
            case Buttons.Ok: Add("OK", Answer.Ok, true, true); answer = Answer.Ok; break;
            case Buttons.YesNo: Add("_Yes", Answer.Yes, true, false); Add("_No", Answer.No, false, true); answer = Answer.No; break;
            case Buttons.YesNoCancel: Add("_Yes", Answer.Yes, true, false); Add("_No", Answer.No, false, false); Add("Cancel", Answer.Cancel, false, true); answer = Answer.Cancel; break;
        }
        var footer = new Border { Style = (Style)FindResource("Footer"), Child = row };
        var layout = new DockPanel();
        DockPanel.SetDock(band, Dock.Top);
        DockPanel.SetDock(footer, Dock.Bottom);
        layout.Children.Add(band);
        layout.Children.Add(footer);
        layout.Children.Add(text);
        Content = layout;
        Loaded += (_, _) => first?.Focus();
    }

    public static Answer Show(Window? owner, string message, string title, Buttons buttons = Buttons.Ok, Tone tone = Tone.Plain)
    {
        var dialog = new Dialog(owner, message, title, buttons, tone);
        dialog.ShowDialog();
        return dialog.answer;
    }
}
