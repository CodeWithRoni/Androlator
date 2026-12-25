# Androlator distribution

## Web setup for Android development

When engine/build/verified-run.txt is present, the Windows job requires a successful same-repository engine build. It downloads only that build artifact, checks its original SHA-256, normalizes the launcher name and pins the packaged engine digest in the app. The revision inventory stays in the engine directory. Only Google platform tools and the API 33 system image are fetched by the user in this variant. GitHub run artifacts expire. Replace the pinned run ID after a fresh engine build or select a valid source_run when dispatching the workflow. A missing pinned artifact fails the job instead of silently replacing the engine. For the separate SDK-only developer variant, omit the pin and source_run.

The CI catalog job reads official Google repository metadata, selects stable Windows x64 packages and checks archive lengths, checksums and paths. It pins a SHA-256 for each ZIP in the Rust binary. No vendor ZIP is uploaded as an artifact. Setup prompts for the package terms before the first download. A saved copy of the package manifest is stored in the private runtime directory. There is no PATH change or system-level SDK setup.

The supervisor uses a temporary directory next to profiles.db, verifies downloads, rejects traversal and links, and promotes a complete runtime to android-33 by rename. Existing data is never overlaid. Check host disk space before setup. A later upstream URL change may require rebuilding the catalog. Remove stale unused staging directories only while all devices and the desktop app are closed.

## Source-built offline edition

This path is for internally built and cleared binaries. Do not package SDK downloads from the CI cache. Record applicable notices and source obligations before external distribution.

1. Run the Windows engine workflow or use engine/build/windows.ps1 from an emu-dev workspace. The sync script fetches shallow manifest project revisions and writes revisions.json. The release target builds upstream QEMU and Android plugins. The runtime customization is the Androlator supervisor and private AVD configuration. No independent CPU emulator implementation is claimed.
2. Run guest/aosp/build.sh from a dedicated Linux host with an Android 13 checkout. The build adds the Kotlin Home module and ro.androlator.version, then checks the product output. The standard hosted runner does not fit this checkout. This step is required for an Androlator system image. Android boot tests on a stock SDK image do not satisfy it.
3. Extract your engine, x86_64 guest and separately cleared Windows platform tools. Use the folder containing emulator.exe as EmulatorDir, and the directory containing system.img as ImageDir. From the project root with PowerShell 7 and Inno Setup 6 installed:

```powershell
./engine/build/assemble.ps1 -EmulatorDir D:/engine -PlatformTools D:/adb -ImageDir D:/guest/x86_64 -Destination D:/assembled
./packaging/windows/offline.ps1 -Runtime D:/assembled -CheckOnly
# Populate dist with the Windows portable desktop files, or unwrap the matching portable artifact.
./packaging/windows/offline.ps1 -Runtime D:/assembled
```

The script validates required files, inventory hashes and version commands before compiling installer/Androlator-Offline-x64.exe. Hashes only detect changes relative to the supplied inventory. They do not authenticate the producer. Check your build provenance separately.

4. On an isolated Windows machine, disconnect networking and remove SDK variables for that test process. Install the offline EXE, open a managed phone, check ro.androlator.version, dev.androlator.home, an APK install and persistence across shutdown. Require this test before describing an offline release as verified. Do not enable unattended deployment on the draft.
