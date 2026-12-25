# Runtime and distribution boundaries

## Desktop

Qt Quick and C++ run without elevation. The desktop launches a Rust child service with a private stdin/stdout channel. UTF-8 JSON records use protocol version 1. The server commits profile and configuration changes together in SQLite. QLockFile prevents two windows from managing the same profile database. A session worker owns the child process, a bounded control queue, boot timeout, serial and state. Ports are checked before spawn and are unique within the manager. An unrelated process could still acquire a port before the emulator binds. ADB actions check the AVD name first. The supervisor does not adopt existing processes after a crash.

## Runtime inputs

The executable directory's runtime folder has first priority. Next come ANDROLATOR_RUNTIME, ANDROID_HOME, ANDROID_SDK_ROOT, and the standard Windows SDK location. The first complete emulator and platform-tools pair wins. A private phone needs the default API 33 x86_64 system image there as well. The default SDK path and a custom build are different deployment modes. Never redistribute vendor binaries without verifying your rights.

1. On a dedicated Windows builder with a synced Android emu-dev checkout, compatible Bazel toolchain and sufficient disk, run engine/build/windows.ps1 with -Source and -Output. It builds the upstream Android emulator target, not a modified CPU or GPU implementation. Validate the resulting engine manually. See [Android QEMU build notes](https://android.googlesource.com/platform/external/qemu/+/emu-dev/README.MD).
2. On a separate Linux builder, provide a fresh synced Android 13 checkout. Run bash guest/aosp/build.sh /path/to/tree. This changes the dedicated checkout, adds the AndrolatorHome Soong module to the product and requests emu_img_zip. Use a clean worktree for each build. The guest is a developer image. The user selects the Home app. See [AOSP system image builds](https://source.android.com/docs/setup/test/avd).
3. Extract and verify the engine and image. Supply the directory containing emulator.exe, the directory containing system.img and a compatible platform-tools directory to engine/build/assemble.ps1 via -EmulatorDir, -ImageDir, -PlatformTools and -Destination. The output includes an inventory of SHA256 hashes, not a signature. Test with ANDROLATOR_RUNTIME pointing to the new output. A normal Windows artifact does not include these files.
4. For a private offline test package, put the verified assembled folder at dist/runtime before running ISCC packaging/windows/setup.iss. Test a clean Windows machine with no SDK in PATH. Validate Intel and AMD boot, audio, input, GPU rendering and two simultaneous phones with separate files before distribution. The Linux SDK CI job is a separate compatibility check.

## Release safety

The update check targets a stable GitHub Release in CodeWithRoni/Androlator. The installer must have a release asset digest and a valid Windows Authenticode signature. Pin the publisher certificate DER SHA-256 with ANDROLATOR_SIGNER_SHA256 during compilation. No signing key is included. Without a pin or published release, no installer runs. Setup is interactive. Background scheduling and rollback are not implemented.

## Data retention

The app keeps profiles.db and instances under Qt AppLocalDataLocation. Removing a profile keeps its files. Record the ID before removal for manual recovery. An Android SDK AVD uses its original writable data. Use disposable test devices. Do not treat a profile copy as a backup.
