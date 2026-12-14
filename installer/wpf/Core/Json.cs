using System.Text;

namespace LibertyPatrol.Setup;

/// <summary>The request text both programs send to their worker.</summary>
public static class Json
{
    /// <summary>A JSON string: quotes and backslashes escaped, control characters as \u00XX.</summary>
    public static string Quote(string value)
    {
        var output = new StringBuilder(value.Length + 2).Append('"');
        foreach (var c in value)
        {
            if (c is '\\' or '"') output.Append('\\').Append(c);
            else if (c < ' ') output.Append("\\u").Append(((int)c).ToString("x4"));
            else output.Append(c);
        }
        return output.Append('"').ToString();
    }

    public static string List(IEnumerable<string> values) => "[" + string.Join(",", values.Select(Quote)) + "]";

    /// <summary>One worker request: <c>{"mode":…,"game":…&lt;extra&gt;}</c>, where extra starts with a comma.</summary>
    public static string Request(string mode, string game, string extra = "") =>
        "{\"mode\":\"" + mode + "\",\"game\":" + Quote(game) + extra + "}";
}
