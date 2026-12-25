# Androlator 0.2 • Windows x64 draft

Qt 6 / C++23 desktop, Rust supervisor, SQLite profiles and a Kotlin Home app. This development installer needs a compatible Android runtime. It includes neither an Android OS image nor a custom-built QEMU binary.

## Try it

1. Download the setup artifact from a successful **Build Windows Installer (EXE)** run for the draft branch. Extract the ZIP. Run Androlator-Setup-x64.exe. This is an unsigned preview.
2. Open **Runtime setup**. Enable hardware virtualization and Windows Hypervisor Platform on compatible systems. Use your Android SDK, or point ANDROLATOR_RUNTIME to an assembled runtime before starting the app. See [runtime inputs and build process](docs/architecture/runtime.md).
3. To use a private device, install the default Android 13 x86_64 image with the SDK command-line tools and Java 17. Review the SDK licenses. Use the command shown in Runtime setup and select **Rescan**.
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

The Windows workflow packages both executables, runs startup tests and tests a silent installation. The separate Linux KVM workflow builds a debug APK and tests boot and data persistence. Neither test certifies GPU performance or WHPX on a physical Windows host. Runtime input support is navigation only, not gaming keymaps. Update checks are manual and installer execution requires a trusted publisher pin.
