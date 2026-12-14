using System.Globalization;

namespace LibertyPatrol.Setup;

public sealed record Component(string Id, string Label, string[] Required, bool Additional);

/// <summary>Setup's component choice: ticking a component ticks what it needs, unticking one unticks what needs it.</summary>
public sealed class Selection(IReadOnlyList<Component> catalog)
{
    readonly SortedSet<string> selected = new(StringComparer.Ordinal);
    bool authorized;

    Component Find(string id) => catalog.FirstOrDefault(c => c.Id == id) ?? throw new ArgumentException("Unknown component");

    void Enable(string id)
    {
        var component = Find(id);
        if (!selected.Add(id)) return;
        foreach (var dependency in component.Required) Enable(dependency);
    }

    public bool Has(string id) => selected.Contains(id);
    public void Authorize(bool value) => authorized = value;
    public IReadOnlyCollection<string> Selected => selected;

    public void Set(string id, bool value)
    {
        Find(id);
        if (value) { Enable(id); return; }
        selected.Remove(id);
        bool changed;
        do
        {
            changed = false;
            foreach (var component in catalog)
                if (Has(component.Id) && component.Required.Any(dependency => !Has(dependency)))
                {
                    selected.Remove(component.Id);
                    changed = true;
                    break;
                }
        } while (changed);
    }

    public bool NeedsKey => catalog.Any(c => c.Additional && Has(c.Id));
    public bool InstallAllowed => !NeedsKey || authorized;
}

/// <summary>One row of the worker's settings preview: a setting Setup adds, or a player value that differs from the shipped one.</summary>
public sealed record SettingRow(bool Added, string File, string Section, string Key, string Yours, string Shipped);

public sealed record SettingsPreview(IReadOnlyList<SettingRow> Rows, ulong Omitted)
{
    public bool Any => Rows.Count > 0 || Omitted > 0;
    public static readonly SettingsPreview Empty = new([], 0);

    /// <summary>Rows are "+|~ TAB file TAB section TAB key TAB yours TAB shipped"; "! TAB n" counts rows past the reply limit.</summary>
    public static SettingsPreview Parse(string text)
    {
        var rows = new List<SettingRow>();
        ulong omitted = 0;
        foreach (var line in text.Split('\n'))
        {
            var fields = line.Split('\t');
            if (fields.Length == 2 && fields[0] == "!")
            {
                var digits = new string(fields[1].TrimStart().TakeWhile(char.IsAsciiDigit).ToArray());
                omitted = ulong.TryParse(digits, NumberStyles.None, CultureInfo.InvariantCulture, out var count) ? count : 0;
            }
            else if (fields.Length == 6 && fields[0] is "+" or "~")
                rows.Add(new(fields[0] == "+", fields[1], fields[2], fields[3], fields[4], fields[5]));
        }
        return new(rows, omitted);
    }

    /// <summary>"2 new settings, 1 of your values differs from the new default."</summary>
    public string Counts()
    {
        var added = Rows.Count(row => row.Added);
        var differ = Rows.Count - added;
        var counts = added + (added == 1 ? " new setting, " : " new settings, ") + differ +
            (differ == 1 ? " of your values differs from the new default" : " of your values differ from the new defaults");
        if (Omitted > 0) counts += ", " + Omitted + " more not shown";
        return counts + ".";
    }
}
