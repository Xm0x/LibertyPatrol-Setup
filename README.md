<p align="center">
  <img src="./assets/readme/hero.svg" width="100%" alt="LibertyPatrol Setup for GTA IV: The Complete Edition. The Setup window starts a Python worker that finds GTA IV, backs up files and then writes plugins and update files.">
</p>

If your antivirus warned you about `LibertyPatrol-Setup.exe`, this is the code it was looking at. Setup installs LibertyPatrol, a police mod for GTA IV: The Complete Edition. The mod itself isn't in this repository, only the installer that copies it into your game folder.

Setup isn't signed with a certificate that Windows trusts, and it starts a bundled Python interpreter in the background. Both make some antivirus programs suspicious. Here you can read every step it takes, run its tests and build it yourself.

## Download

You don't need to build anything to play. Download `LibertyPatrol-Setup-0.6.4.zip` from the [LibertyPatrol page](https://muhendislikofisi.com/mods/libertypatrol), extract it and run `LibertyPatrol-Setup.exe`. The same page has a separate **LibertyPatrol Manual Files** ZIP. Each download shows its SHA256 and a VirusTotal link.

This repository has no releases. Setup is only published on that page.

## What Setup does

`LibertyPatrol-Setup.exe` ([`installer/wpf/Setup/`](installer/wpf/Setup/)) is a small C# WPF window. Before it does anything, it hashes its own runtime and worker files and stops if any of them changed. Each step you confirm in the window becomes one JSON request to [`installer/backend.py`](installer/backend.py), which runs in the bundled Python with no console window and sends its result back to the window.

To find the game, [`installer/discovery.py`](installer/discovery.py) reads Steam's library files and the registry entries that Steam, Rockstar and Windows keep for installed programs. It only reads; it never searches your drives. You can also pick the folder by hand.

When you choose Install, the worker plans every file first and refuses paths outside `plugins/` and `update/`, links, and names Windows can't store. Then [`tools/deployment_transaction.py`](tools/deployment_transaction.py) copies every file it is about to replace into a new `plugins/LibertyPatrol/Backups/setup-<time>/` folder and writes the new ones. If a write fails, it puts the originals back. Setup never overwrites anything in `plugins/LibertyPatrol/Data`, `Logs` or `Backups`. Game data files such as `gta.dat` and `vehicles.ide` get LibertyPatrol's lines added; your other lines stay byte-for-byte as they were.

Setup only touches the internet in two ways. The Get key button opens the key page in your browser. Validate, and installing an additional module such as LibertyCityPlates, send your key to `muhendislikofisi.com` over HTTPS; the module that comes back must match the SHA256 in Setup's manifest, or Setup refuses it.

Setup runs without administrator rights. It doesn't install services, scheduled tasks or an updater, doesn't write to the registry, and doesn't change Windows' trusted certificates.

## Build it yourself

The build runs on Windows or Linux and needs Python 3.11 or newer, the 64-bit MinGW-w64 C compiler, [Cython](https://cython.org) 3.2 and the .NET SDK 10.0.405 pinned in [`installer/wpf/global.json`](installer/wpf/global.json) (pass its `dotnet` with `--dotnet`). The window runs on Microsoft's .NET runtime 10.0.16, which the build downloads, checks against the SHA-512 in `tools/package_installer.py` and ships once in `runtime/dotnet/`. It downloads the official Windows Python 3.14.10 embeddable package and the Python 3.14.0 headers from python.org and NuGet, and checks both against the SHA256 in [`tools/package_installer.py`](tools/package_installer.py).

On Windows:

1. Install Python from [python.org](https://www.python.org/downloads/windows/) and tick "Add python.exe to PATH".
2. Install [MSYS2](https://www.msys2.org), open its "MSYS2 UCRT64" terminal and run `pacman -S --needed mingw-w64-ucrt-x86_64-gcc`.
3. Add `C:\msys64\ucrt64\bin` to your `Path` environment variable, then open a new Command Prompt.
4. Run `py -m pip install "cython>=3.2,<3.3"`.
5. Install the .NET SDK 10.0.405 with Microsoft's [dotnet-install.ps1](https://dot.net/v1/dotnet-install.ps1): `powershell -ExecutionPolicy Bypass -File dotnet-install.ps1 -Version 10.0.405 -InstallDir %USERPROFILE%\.cache\lp-dotnet`.

On Linux, install your distribution's MinGW-w64 cross-compiler (`x86_64-w64-mingw32-gcc`; on Debian and Ubuntu the package is `mingw-w64`), then `pip install "cython>=3.2,<3.3"`. Install the .NET SDK 10.0.405 with Microsoft's [dotnet-install.sh](https://dot.net/v1/dotnet-install.sh): `bash dotnet-install.sh --version 10.0.405 --install-dir ~/.cache/lp-dotnet`. Distribution SDK packages may lack the Windows Desktop SDK that the window needs.

The build uses the SDK in `~/.cache/lp-dotnet` (`%USERPROFILE%\.cache\lp-dotnet` on Windows); pass `--dotnet` with another `dotnet` executable of version 10.0.405.

Setup bundles the LibertyPatrol release files. Download **LibertyPatrol Manual Files** from the [LibertyPatrol page](https://muhendislikofisi.com/mods/libertypatrol) and extract it into `build/releases/0.6.4/` inside this repository. Leave the Core, Runtime and eleven module ZIPs inside it intact.

LibertyCityPlates isn't needed. Setup downloads it after a key check, so the build only records its SHA256, which is pinned in `tools/package_installer.py`.

Then run, from the repository folder:

```sh
python tools/package_installer.py --output build/releases/0.6.4/my-setup
```

The result is `build/releases/0.6.4/my-setup/LibertyPatrol-Setup-0.6.4.zip`. Its `INSTALLER-INVENTORY.json` lists the SHA256 of every file inside. Your `LibertyPatrol-Setup.exe` and `.pyd` files won't match the released ones byte-for-byte, because each compiler version produces slightly different code. The other files come straight from the archives and the pinned Python package.

## Run the tests

```sh
python -m unittest tests/InstallerBackend.py tests/InstallerDiscovery.py
```

They cover file merging, module settings, path checks, backups and game discovery, using temporary folders instead of a real game.

The window's own logic (component choices, worker replies and settings preview) has its tests in `installer/wpf/Tests`:

```sh
dotnet run --project installer/wpf/Tests
```

To check your compilers before downloading the release files, run `python -m unittest tests/SetupBuild.py`; set `LP_DOTNET` to the `dotnet` to build with when it is not in `~/.cache/lp-dotnet`. It builds Setup from small placeholder archives and checks the result. GitHub runs these tests, together with SetupWorkers.py and InstallerLcpArtwork.py, on Windows and Linux for every push.

## Licence

The code in this repository is under the [MIT licence](LICENSE). LibertyPatrol and the files Setup installs have their own licence, which Setup includes as `LibertyPatrol-LICENSE.txt`.
