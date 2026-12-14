using System.Windows;
using System.Windows.Controls;

namespace LibertyPatrol.Setup.Ui;

/// <summary>Column lists: the last column takes the width the others leave, so no empty header cell shows.</summary>
public static class Lists
{
    public static readonly DependencyProperty FillLastColumnProperty = DependencyProperty.RegisterAttached(
        "FillLastColumn", typeof(bool), typeof(Lists), new PropertyMetadata(false, Attach));

    public static bool GetFillLastColumn(DependencyObject target) => (bool)target.GetValue(FillLastColumnProperty);
    public static void SetFillLastColumn(DependencyObject target, bool value) => target.SetValue(FillLastColumnProperty, value);

    static void Attach(DependencyObject target, DependencyPropertyChangedEventArgs e)
    {
        if (target is not ListView list || e.NewValue is not true) return;
        list.SizeChanged += (_, _) => Fill(list);
        list.Loaded += (_, _) => Fill(list);
        list.LayoutUpdated += (_, _) => Fill(list);
    }

    static void Fill(ListView list)
    {
        if (list.View is not GridView view || view.Columns.Count == 0) return;
        var used = view.Columns.Take(view.Columns.Count - 1).Sum(column => column.ActualWidth);
        // Frame, row padding and a vertical scroll bar when one shows.
        var width = list.ActualWidth - used - 14 - (HasScrollBar(list) ? 12 : 0);
        var last = view.Columns[^1];
        width = Math.Max(width, 80);
        if (Math.Abs(last.Width - width) > 0.5) last.Width = width;
    }

    static bool HasScrollBar(ListView list) => FindScroll(list) is { ComputedVerticalScrollBarVisibility: Visibility.Visible };

    static ScrollViewer? FindScroll(DependencyObject node)
    {
        for (var i = 0; i < System.Windows.Media.VisualTreeHelper.GetChildrenCount(node); ++i)
        {
            var child = System.Windows.Media.VisualTreeHelper.GetChild(node, i);
            if (child is ScrollViewer scroll) return scroll;
            if (FindScroll(child) is { } found) return found;
        }
        return null;
    }
}
