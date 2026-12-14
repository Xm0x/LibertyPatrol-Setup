// Setup logic: component choice, worker replies, settings preview, JSON and the host check. Run with: dotnet run --project installer/wpf/Tests
using System.Text.Json;
using LibertyPatrol.Setup;

var failures = 0;
void Check(bool condition, string what)
{
    if (condition) return;
    ++failures;
    Console.Error.WriteLine("FAIL " + what);
}
// Every request must stay valid JSON for the worker's json.loads.
JsonElement Parse(string request) => JsonDocument.Parse(request).RootElement;

// Dependency closure, dependant removal and session authorization.
Component[] catalog =
[
    new("runtime", "Runtime", [], false), new("patrol", "Patrol", [], false), new("records", "Records", [], false),
    new("encounters", "Encounters", ["patrol", "records"], false), new("dispatch", "Dispatch", ["encounters"], false),
    new("compatibility", "Compatibility module", ["patrol"], true),
];
var selection = new Selection(catalog);
selection.Set("dispatch", true);
Check(selection.Has("patrol") && selection.Has("records") && selection.Has("encounters"), "ticking a module ticks what it needs");
selection.Set("records", false);
Check(!selection.Has("dispatch") && !selection.Has("encounters") && selection.Has("patrol"), "unticking a module unticks what needs it");
selection.Set("compatibility", true);
Check(selection.NeedsKey && !selection.InstallAllowed, "an additional module needs a validated key");
selection.Authorize(true);
Check(selection.InstallAllowed, "a validated key allows the install");
selection.Authorize(false);
Check(!selection.InstallAllowed, "an edited key withdraws the authorization");
selection.Set("compatibility", false);
Check(selection.InstallAllowed, "Core installs without a key");
try { selection.Set("missing", true); Check(false, "unknown component refused"); } catch (ArgumentException) { }
selection.Set("records", true);
Check(selection.Selected.SequenceEqual(["patrol", "records"]), "selected ids are sent in ordinal order");

// Worker replies: CRLF output still advances; the last marker wins; no marker is a failure.
foreach (var bytes in new[] { "\nLPSETUP OK\nReady\n", "\r\nLPSETUP OK\r\nReady\r\n" })
{
    var reply = Worker.Reply(bytes);
    Check(reply.Ok && reply.Message == "Ready\n", "OK reply " + JsonSerializer.Serialize(bytes));
}
var refused = Worker.Reply("\r\nLPSETUP ERROR\r\nClose GTA.\r\n");
Check(!refused.Ok && refused.Message == "Close GTA.\n", "ERROR reply");
Check(!Worker.Reply("worker exited").Ok && Worker.Reply("worker exited").Message == Worker.StoppedWithoutResult, "missing marker");
Check(Worker.Reply("\nLPSETUP ERROR\nold\n\nLPSETUP OK\nnew").Message == "new", "OK marker wins");
var rows = Worker.Rows("V\tPack\tlp_a\n\nC\tlp_a\tA\n");
Check(rows.Count == 2 && rows[0].Length == 3 && rows[1][2] == "A", "reply rows skip empty lines and split tabs");

// Settings preview: '+' adds a setting, '~' reports a differing value, '!' counts rows past the reply limit.
var preview = SettingsPreview.Parse("+\tLibertyPatrol.ini\tRadio\tVolume\t\t80\n~\tBehaviour.ini\tPursuit\tSpeed\t40 ; mine\t32\n!\t12\nbroken row\n");
Check(preview.Rows.Count == 2 && preview.Omitted == 12, "preview rows and omitted count");
Check(preview.Rows[0].Added && preview.Rows[0].File == "LibertyPatrol.ini" && preview.Rows[0].Yours == "" && preview.Rows[0].Shipped == "80", "added row");
Check(!preview.Rows[1].Added && preview.Rows[1].Key == "Speed" && preview.Rows[1].Yours == "40 ; mine", "differing row");
Check(!SettingsPreview.Parse("").Any, "empty preview");
Check(preview.Counts() == "1 new setting, 1 of your values differs from the new default, 12 more not shown.", "counts line " + preview.Counts());
Check(SettingsPreview.Parse("~\ta\tb\tc\td\te\n~\ta\tb\tf\tg\th\n").Counts() == "0 new settings, 2 of your values differ from the new defaults.", "plural counts");

// JSON strings: quotes, backslashes and control characters escaped; other text kept.
Check(Json.Quote("C:\\Spiele\\\"GTA\" Ünïcode\u0001") == "\"C:\\\\Spiele\\\\\\\"GTA\\\" Ünïcode\\u0001\"", "quote");
Check(Parse("{\"x\":" + Json.Quote("a\nb\u001f\"\\") + "}").GetProperty("x").GetString() == "a\nb\u001f\"\\", "quote round trip");

// Host check: a changed or missing file stops the program.
var folder = Directory.CreateTempSubdirectory("lp-setup-host-");
try
{
    File.WriteAllText(Path.Combine(folder.FullName, "w.pyd"), "worker");
    var good = new HostFile("w.pyd", Worker.FileHash(Path.Combine(folder.FullName, "w.pyd")));
    Worker.VerifyHost(folder.FullName, [good]);
    File.WriteAllText(Path.Combine(folder.FullName, "w.pyd"), "changed");
    try { Worker.VerifyHost(folder.FullName, [good]); Check(false, "changed file refused"); }
    catch (SetupException error) { Check(error.Message.StartsWith("Installer integrity check failed."), "integrity message"); }
    try { Worker.VerifyHost(folder.FullName, [new("gone.pyd", good.Hash)]); Check(false, "missing file refused"); }
    catch (SetupException error) { Check(error.Message == "Installer file is missing. Extract the complete archive.", "missing message"); }
    var noRuntime = Worker.Run(folder.FullName, "backend", [1, 2], TimeSpan.FromSeconds(5));
    Check(!noRuntime.Ok && noRuntime.Message == "Cannot start the bundled runtime. Extract the complete installer archive.", "missing runtime");
}
finally { folder.Delete(true); }

Console.WriteLine(failures == 0 ? "PASS setup logic: components, worker replies, settings preview, JSON, host check" : failures + " checks failed");
return failures == 0 ? 0 : 1;
