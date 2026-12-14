using System.Text;
using System.Windows;
using System.Windows.Controls;
using LibertyPatrol.Setup.Ui;

namespace LibertyPatrol.Setup;

public partial class SetupWindow : Shell
{
    enum Page { Folder, Modules, Settings, Review, Installing, Complete }

    static readonly string[] Headings = ["Select game folder", "Select components", "Your settings", "Ready to install", "Installing Liberty Patrol", "Installation complete"];
    static readonly double[] Heights = [280, 600, 580, 500, 300, 380];

    sealed record SettingLine(string File, string Setting, string Yours, string Shipped, string After);

    readonly string folder = Platform.BaseFolder;
    readonly Selection selection = new(Generated.Catalog);
    readonly Dictionary<string, CheckBox> checks = [];
    List<string> installations = [];
    string game = "", token = "", status = "";
    bool statusError, resetSettings, validKey, rendering;
    SettingsPreview settings = SettingsPreview.Empty;
    Page page = Page.Folder;
    Page? sized;

    public SetupWindow()
    {
        InitializeComponent();
        BusyMessage = "Wait for setup to finish.";
        foreach (var component in Generated.Catalog)
        {
            var check = new CheckBox { Content = component.Label, Margin = new Thickness(0, 0, 0, component.Additional ? 6 : 2) };
            check.Click += (_, _) => { selection.Set(component.Id, check.IsChecked == true); UpdateChecks(); SetStatus(""); };
            checks[component.Id] = check;
            (component.Additional ? AdditionalChecks : CoreChecks).Children.Add(check);
            if (!component.Additional) selection.Set(component.Id, true);
        }
        Render();
        Loaded += (_, _) => Start("discover");
    }

    void SetStatus(string text, bool error = false)
    {
        status = text;
        statusError = error;
        Status.Text = text;
        Status.SetResourceReference(TextBlock.ForegroundProperty, error ? "Error" : "Ink");
        StatusScroll.Visibility = text.Length == 0 ? Visibility.Collapsed : Visibility.Visible;
    }

    void UpdateChecks()
    {
        foreach (var component in Generated.Catalog) checks[component.Id].IsChecked = selection.Has(component.Id);
        FullCheck.IsChecked = Generated.Catalog.Where(c => !c.Additional).All(c => selection.Has(c.Id));
        KeyPanel.Visibility = selection.NeedsKey ? Visibility.Visible : Visibility.Collapsed;
        NextButton.IsEnabled = !Busy && selection.InstallAllowed;
    }

    void Render()
    {
        rendering = true;
        Heading.Text = Headings[(int)page];
        if (sized != page)
        {
            sized = page;
            Height = Heights[(int)page];
            Width = page == Page.Settings ? 800 : 720;
        }
        ShowPage(FolderPage, page == Page.Folder);
        ShowPage(ModulesPage, page == Page.Modules);
        ShowPage(SettingsPage, page == Page.Settings);
        ShowPage(ReviewPage, page == Page.Review);
        ShowPage(InstallingPage, page == Page.Installing);
        ShowPage(CompletePage, page == Page.Complete);
        switch (page)
        {
            case Page.Folder:
                GameBox.ItemsSource = installations;
                GameBox.Text = game;
                break;
            case Page.Modules:
                KeyBox.Text = token;
                ValidateButton.Content = validKey ? "Validated" : "_Validate";
                UpdateChecks();
                break;
            case Page.Settings:
                (resetSettings ? ResetRadio : KeepRadio).IsChecked = true;
                Counts.Text = settings.Counts();
                FillSettings();
                break;
            case Page.Review:
                ReviewGame.Text = game;
                Summary.Text = ReviewSummary();
                break;
            case Page.Complete:
                token = "";
                break;
        }
        Pages.IsEnabled = !Busy;
        BackButton.IsEnabled = !Busy && page is Page.Modules or Page.Settings or Page.Review;
        CancelButton.IsEnabled = !Busy && page != Page.Complete;
        NextButton.Content = page == Page.Review ? "_Install" : page == Page.Complete ? "_Finish" : "_Next >";
        NextButton.IsEnabled = !Busy && page != Page.Installing && (page != Page.Modules || selection.InstallAllowed);
        NextButton.Visibility = page == Page.Installing ? Visibility.Collapsed : Visibility.Visible;
        BackButton.Visibility = CancelButton.Visibility = page == Page.Complete ? Visibility.Collapsed : Visibility.Visible;
        SetStatus(status, statusError);
        rendering = false;
        if (!Busy) RestoreFocus(page, FocusPage);
    }

    /// <summary>Keyboard focus starts on the page's first field, so Tab order begins there.</summary>
    void FocusPage()
    {
        Control? first = page switch
        {
            Page.Folder => GameBox,
            Page.Modules => FullCheck,
            Page.Settings => resetSettings ? ResetRadio : KeepRadio,
            Page.Complete or Page.Review => NextButton,
            _ => null,
        };
        first?.Focus();
    }

    string ReviewSummary()
    {
        var summary = new StringBuilder("Runtime\r\n");
        foreach (var component in Generated.Catalog)
            if (selection.Has(component.Id)) summary.Append(component.Label).Append("\r\n");
        if (settings.Any)
            summary.Append(resetSettings ? "\r\nSettings: new default values\r\n"
                : settings.Rows.Any(row => row.Added) ? "\r\nSettings: your values kept, new settings added\r\n"
                : "\r\nSettings: your values kept\r\n");
        return summary.ToString();
    }

    void FillSettings() =>
        SettingsList.ItemsSource = settings.Rows.Select(row => new SettingLine(row.File, "[" + row.Section + "] " + row.Key,
            row.Added ? "(not set)" : row.Yours, row.Shipped, row.Added || resetSettings ? row.Shipped : row.Yours)).ToList();

    async void Start(string mode)
    {
        if (Busy) return;
        if (page == Page.Folder) game = GameBox.Text;
        if (page == Page.Modules) token = KeyBox.Text;
        if (mode == "install") { page = Page.Installing; Render(); }
        var request = "{\"mode\":\"" + mode + "\",\"game\":" + Json.Quote(game) + ",\"token\":" + Json.Quote(token) +
            ",\"reset\":" + (resetSettings ? "true" : "false") + ",\"selected\":" + Json.List(selection.Selected) + "}";
        var input = Encoding.UTF8.GetBytes(request);
        RememberFocus();
        Busy = true;
        Pages.IsEnabled = BackButton.IsEnabled = NextButton.IsEnabled = CancelButton.IsEnabled = false;
        SetStatus(mode switch
        {
            "discover" => "Finding game folders...",
            "validate" => "Checking key...",
            "preview" => "Comparing settings...",
            _ => "",
        });
        var timeout = TimeSpan.FromMilliseconds(mode == "install" ? 600000 : 60000);
        var reply = await Task.Run(() =>
        {
            try
            {
                Worker.VerifyHost(folder, Generated.HostFiles);
                return Worker.Run(folder, "backend", input, timeout);
            }
            catch (SetupException error)
            {
                Array.Clear(input);
                return new WorkerReply(false, error.Message);
            }
        });
        Busy = false;
        Finished(mode, reply);
    }

    void Finished(string mode, WorkerReply reply)
    {
        if (mode == "discover")
        {
            installations = reply.Ok ? reply.Message.Split('\n').Where(line => line.Length > 0).ToList() : [];
            if (game.Length == 0 && installations.Count == 1) game = installations[0];
            SetStatus(!reply.Ok ? "Browse to your GTA IV folder." : installations.Count > 1 && game.Length == 0 ? "Choose a game folder." : "");
        }
        else if (mode == "validate")
        {
            validKey = reply.Ok;
            selection.Authorize(validKey);
            SetStatus(reply.Ok ? "" : reply.Message, !reply.Ok);
        }
        else if (mode == "preview" && reply.Ok)
        {
            settings = SettingsPreview.Parse(reply.Message);
            if (!settings.Any) resetSettings = false;
            page = settings.Any ? Page.Settings : Page.Review;
            SetStatus("");
        }
        else if (reply.Ok)
        {
            page = mode == "check" ? Page.Modules : Page.Complete;
            // The install result names the backup and anything Setup left alone.
            SetStatus(mode == "install" ? reply.Message.TrimEnd('\n') : "");
        }
        else
        {
            if (mode == "install") page = Page.Review;
            SetStatus(reply.Message.TrimEnd('\n'), true);
            Render();
            Dialog.Show(this, reply.Message, Title, Buttons.Ok, Tone.Warning);
            return;
        }
        Render();
    }

    void Back(object sender, RoutedEventArgs e)
    {
        if (page == Page.Modules) { token = KeyBox.Text; page = Page.Folder; }
        else if (page == Page.Settings) page = Page.Modules;
        else if (page == Page.Review) page = settings.Any ? Page.Settings : Page.Modules;
        SetStatus("");
        Render();
    }

    void Next(object sender, RoutedEventArgs e)
    {
        if (Busy || !NextButton.IsEnabled) return;
        switch (page)
        {
            case Page.Folder: Start("check"); break;
            case Page.Modules:
                token = KeyBox.Text;
                if (selection.InstallAllowed) Start("preview");
                break;
            case Page.Settings: page = Page.Review; SetStatus(""); Render(); break;
            case Page.Review: Start("install"); break;
            case Page.Complete: Close(); break;
        }
    }

    void CloseWindow(object sender, RoutedEventArgs e) => Close();

    void Browse(object sender, RoutedEventArgs e)
    {
        var path = Platform.PickFolder(this, "Select the GTA IV folder containing GTAIV.exe");
        if (path is null) return;
        game = path;
        GameBox.Text = game;
    }

    void GameChosen(object sender, SelectionChangedEventArgs e)
    {
        if (!rendering && GameBox.SelectedIndex >= 0 && GameBox.SelectedIndex < installations.Count) game = installations[GameBox.SelectedIndex];
    }

    void FullClicked(object sender, RoutedEventArgs e)
    {
        var full = FullCheck.IsChecked == true;
        foreach (var component in Generated.Catalog)
            if (!component.Additional) selection.Set(component.Id, full);
        UpdateChecks();
        SetStatus("");
    }

    void KeyChanged(object sender, TextChangedEventArgs e)
    {
        if (rendering) return;
        token = KeyBox.Text;
        validKey = false;
        selection.Authorize(false);
        ValidateButton.Content = "_Validate";
        UpdateChecks();
    }

    void GetKey(object sender, RoutedEventArgs e)
    {
        if (!Platform.Open(Generated.KeyUrl)) SetStatus("No browser opened. Visit " + Generated.KeyUrl, true);
    }

    void Validate(object sender, RoutedEventArgs e) => Start("validate");

    void SettingsChoice(object sender, RoutedEventArgs e)
    {
        resetSettings = ResetRadio.IsChecked == true;
        FillSettings();
    }
}
