namespace LibertyPatrol.Setup;

static class Program
{
    [STAThread]
    static int Main() => Ui.Platform.Start().Run(new SetupWindow());
}
