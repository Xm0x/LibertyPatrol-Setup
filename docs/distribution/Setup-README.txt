LIBERTY PATROL SETUP
Core 0.6.2 | Runtime 0.6 | Official feature modules 0.1

Use setup to install Liberty Patrol or change which Core features are enabled.
It includes the Core files. The Fleet vehicle pack is a separate manual download.
Core needs no key. Additional-module downloads need an internet connection and a
valid Liberty Patrol key.

Before you start
Use GTA IV Complete Edition 1.2.0.59, base GTA IV. Install FusionFix and a working
ASI loader first. Close GTA and back up your modded game folder.

Extract the complete setup ZIP to a writable folder before running it. Keep the
executable with its runtime, defaults and payloads folders. You do not
need to install Python or .NET.

Install on Windows
Run LibertyPatrol-Setup.exe from the extracted folder. Choose your game folder,
or select Browse and locate the folder containing GTAIV.exe. If setup finds
several copies, select the one you want to modify.

Select Next to choose your Core features. Full Modules selects all eleven
official features; required modules are selected together. Enable online
features is separate and unchecked by default. Setup does not install an
updater, AI service or background update checker.

For an Additional Module, choose Get key. It opens
https://muhendislikofisi.com/key
where you sign in with Steam and follow the instructions to get a key. The key
works for 12 hours.
Paste it into setup and select Validate. If validation or downloading fails,
untick the additional module to install the bundled Core files without it.

Review your choices, select Install, then Finish. Start GTA, load free roam,
stand on foot outside a mission and press F9. F3 opens the handbook; Shift+F3
opens Module Manager. See CUSTOMISATION.txt for controls and common settings.

Run setup on Linux through Wine
Use the existing Wine prefix and runner for your game. From the extracted setup
folder, run the launcher through Bash, which also works if ZIP extraction did
not preserve executable permissions:
  bash install-linux.sh /path/to/existing/prefix /path/to/wine
Use the paths for your own installation. A Wine prefix contains drive_c and
system.reg; it is not the GTA game folder. The launcher does not create a prefix
or install Wine. The Windows wizard opens through your chosen runner.

Update or change features
Setup replaces the main ASI and selected module binaries. It preserves
settings, edited Lua scripts, Sites and saved Data. It updates unedited
0.6 copies of the stock Shots fired and Robbery scripts after backing them
up. Missing settings receive defaults. Fresh HUD settings use illustrated
plates; an existing explicit PlatePhotographs=1 is preserved.

Unticking an official Core feature disables it without deleting its files.
Selecting it again enables it on the next install. Unticking an already
installed Additional Module does not disable or uninstall it. Use Module
Manager to disable that addon, or close GTA and remove only its module folder.
Keep Data and custom files when removing or reinstalling a module.

If installation fails
Setup checks the game version and refuses to install while GTA is running.
It creates an affected-file backup under plugins/LibertyPatrol/Backups/.
If installation fails, keep that backup and the error message. Never restore
old Data as part of a binary rollback.

Windows can show an unknown-publisher or SmartScreen warning. Check that the
archive came from a source you trust before continuing.

Additional vehicle profiles do not install vehicle models. Install Fleet or
separately obtained addon vehicles using their own instructions. The LCP
compatibility addon also requires LibertyCityPlates from its author's download.
When you install that addon, Setup extracts matching plate artwork from your
installed libertycityplates.wtd. It adds missing images only and keeps yours.

Read CHANGELOG.txt for changes and LibertyPatrol-LICENSE.txt for Core's terms.
Third-party components retain the licences included in their own folders.
