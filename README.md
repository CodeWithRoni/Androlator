# Androlator 0.3 • Windows x64 draft

Qt 6 / C++23 desktop, Rust supervisor, SQLite profiles and a Kotlin Home app. The developer web setup fetches Android runtime packages on first use. It is separate from the source-built offline edition. Standard setup does not redistribute the Android SDK or include a newly built Android OS.

## Try it

1. Download the setup artifact from a successful **Build Windows Installer (EXE)** run for the draft branch. Extract the ZIP. Run Androlator-Setup-x64.exe. This is an unsigned preview.
2. Open **Runtime setup**. For Android development, review Google's terms. If you accept, choose **Download and install**. The app downloads the Windows emulator, platform tools and default Android 13 x86_64 image from dl.google.com. Keep it open during the download. No Java or Android Studio installation is needed. The setup is per-user. Existing linked devices still need their original files.
3. Enable hardware virtualization and Windows Hypervisor Platform on compatible machines. If an existing SDK or a local runtime already supplies a compatible image, the first-run screen is skipped. See [offline build process](docs/architecture/standalone.md).
4. Choose **New instance** → **Managed Android 13**, configure RAM and cores, and save. Alternatively link an existing test AVD, or save a profile without a device and edit it later. Linking an existing AVD uses its real guest data.
5. Start a device. Wait for **Running**. Use **APK** to select a trusted local package. Use **Controls** for Android navigation with keyboard or XInput. Open the optional Androlator Home debug APK in a test guest and select it as Home in Android Settings if desired.
6. Stop active phones before exiting. Removing a profile preserves the disk files. Stop all requests shutdown of sessions in this manager.

## Build and verify

Use Visual Studio 2022 Desktop C++, Windows SDK, CMake 3.24+, Qt 6.8 MSVC x64 with Quick Controls, Rust stable MSVC and Node 20+. With Qt on PATH and CMAKE_PREFIX_PATH set:

```powershell
node --test tests/dashboard.cjs
cargo test --workspace
cmake --preset windows-x64
cmake --build --preset release
node tests/contract/sessions.mjs build/Release/androlatord.exe
windeployqt --release --qmldir apps/desktop build/Release/Androlator.exe
.\build\Release\Androlator.exe
```

For a local web build, run Python 3.12 with `python engine/build/catalog.py build/runtime-catalog.json build/packages` after CMake configuration and before building. Without this catalog the setup dialog uses local runtime discovery only.

The Windows workflow packages both executables, runs startup tests and tests a silent installation. The separate Linux KVM workflow builds a debug APK and tests boot and data persistence. Neither test certifies GPU performance or WHPX on a physical Windows host. Runtime input support is navigation only, not gaming keymaps. Update checks are manual and installer execution requires a trusted publisher pin.
