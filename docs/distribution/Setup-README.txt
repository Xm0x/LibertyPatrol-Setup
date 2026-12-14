LIBERTY PATROL SETUP
Core 0.6.4 | Runtime 0.6 | Official feature modules 0.1

Use setup to install Liberty Patrol or change which Core features are enabled.
Core needs no key. Additional-module downloads need an internet connection and
a valid Liberty Patrol key.

Before you start
Use GTA IV Complete Edition 1.2.0.59, base GTA IV. Install FusionFix and a
working ASI loader first. Close GTA and back up your modded game folder.

Extract the complete setup ZIP to a writable folder before running it. Keep the
executable with its runtime, defaults and payloads folders. You do not
need to install Python or .NET. Setup needs 64-bit Windows 10 or later, or
a 64-bit Wine prefix on Linux.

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

When you update and the new version adds settings, or some of your values
differ from the new defaults, Next shows Your settings. It lists each of them
with your value, the new default and the value after the update side by side.
Keep my values and add new settings is selected. Use the new default values
replaces your values with the new defaults, except in Sites and Zones, and
keeps settings you added yourself. Your old files go to the backup either way.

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
edited Lua scripts, Sites and saved Data, and keeps your settings unless you
choose Use the new default values. Stock callout scripts you have not edited
are updated after a backup, whichever earlier version they came from. Missing
settings receive defaults. Fresh HUD settings use illustrated plates; an
existing explicit PlatePhotographs=1 is kept unless you choose the new
default values.

Setup edits update/common/data/gta.dat and WeaponInfo.xml only when a Liberty
Patrol entry there is missing or differs, and by default adds to your INI
files only the settings they lack, so an update can leave these files
unchanged. To see what
an install changed, open the newest folder in plugins/LibertyPatrol/Backups/:
deployment.json lists every file it added or replaced.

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

Vehicles
Setup contains no vehicles. Add vehicle mods and emergency lights with the
Liberty Patrol Addon Vehicle Manager, a separate download.

Liberty Patrol's IMG files are in update/1LibertyPatrol, so they take priority
over most other mods' copies. Setup moves them from the old update/LibertyPatrol
folder and leaves other mods' files there.

The LCP compatibility addon requires LibertyCityPlates from its author's
download. When you install that addon, Setup extracts matching plate artwork
from your installed libertycityplates.wtd. It adds missing images only and keeps
yours.

Read CHANGELOG.txt for changes and LibertyPatrol-LICENSE.txt for Core's terms.
Third-party components retain the licences included in their own folders.
The Barlow font licence is runtime/Barlow-OFL.txt.
