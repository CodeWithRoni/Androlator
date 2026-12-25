# Androlator • Windows x64 developer preview

Independent implementation of the Professional Hybrid dashboard. No legacy source or assets.
No emulator engine, system image, Google apps or Android SDK is distributed here.

## Development

For the installer, open Actions → Build Windows Installer (EXE) → Run workflow → main.
Open the completed run and download the Androlator-Setup-x64 artifact.
Extract the ZIP and run Androlator-Setup-x64.exe. This unsigned per-user installer
includes the Qt desktop and Rust service. It does not install an Android SDK or an OS image.

Use Visual Studio 2022 or newer with Desktop C++, Windows SDK, CMake 3.24+, Qt 6.8 MSVC x64 with Quick Controls, Rust stable MSVC and Node 20+. From the repository root in PowerShell with Qt on PATH and Qt6_DIR or CMAKE_PREFIX_PATH set:

```powershell
node --test tests/dashboard.cjs
cargo test --workspace
cmake -S . -B build -A x64
cmake --build build --config Release --parallel
windeployqt --release --qmldir apps/desktop build/Release/Androlator.exe
.\build\Release\Androlator.exe
```

The manual Windows preview workflow packages both executables and Qt in one artifact. Extract the complete directory. The --smoke option uses an in-memory database and exits after a profile list response. No Android boot is tested. Review and commit the generated Cargo.lock after the first dependency resolution.

## Try the preview

1. Start with an empty profile list. Create a Phone or Tablet profile, switch views, search, then reopen to check persistence. Local profiles use profiles.db under Qt AppLocalDataLocation. Removing a profile leaves the external AVD untouched.
2. For optional Android launch, install your own Android SDK and create a disposable x86_64 AVD. Use ANDROID_HOME or ANDROID_SDK_ROOT or the default user SDK path. Restart the dashboard and select that AVD when creating a new profile. A profile saved without a device cannot launch. To change the link, remove and recreate the profile.
3. Launch starts the SDK emulator in its own window with the selected cores and memory. Use that window to close it. This uses the AVD's actual disk. A launch request is not proof of a successful boot. Avoid launching the same device twice.

## Boundaries

The Rust child owns SQLite and uses private standard input/output with newline JSON v1. The Qt bridge reads Windows CPU and memory counters, discovers AVDs and requests external launches. Device kind is a grouping label. No simulated running states or prefilled metrics. Next stages include managed boot, stop, session locking, resource checks, custom groups, profile editing, GPU counters, key mapping and a separate QEMU/AOSP build. This preview has no installer, updater or signing credentials.
