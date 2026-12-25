# Androlator

Windows পিসিতে একসাথে একাধিক Android ফোন চালানোর অ্যাপ, গেমের key mapping সহ। Google-এর অফিসিয়াল Android Emulator-এর ওপর বানানো।

*Run several Android phones on Windows, with key mapping, macros and root. Built on Google's Android Emulator.*

![Androlator](docs/screen.png)

## ফিচার

- **একাধিক ফোন:** Android 14 বা 15, Play Store সহ; live স্ক্রিন, এক ক্লিকে উইন্ডো সাজানো
- **Key mapping:** tap, rapid fire, swipe, WASD joystick, mouse aim, gamepad
- **Macro আর sync:** touch রেকর্ড করে বারবার চালানো, এক ফোনের touch বাকিগুলোতেও
- **Root আর ফোনের model:** Magisk দিয়ে, প্রতি ফোনে আলাদা
- **টুলস:** APK/XAPK install, screenshot, video, ফাইল আদান-প্রদান, location, rotate, shake

## ইনস্টল

1. [Releases](https://github.com/CodeWithRoni/Androlator/releases) থেকে `Androlator-Setup.exe` নামান। Release না থাকলে নিচের "GitHub-এ build" দেখুন।
2. চালান। Windows "unknown publisher" দেখালে **More info > Run anyway** চাপুন, কারণ ফাইলে code signing certificate নেই।
3. কোন Android চান বাছুন আর Google-এর শর্ত মেনে নিন। Java, emulator, Android আর Magisk সব তখনই ডাউনলোড হবে।
4. কম্পিউটার restart করে Androlator খুলুন, **Start** চাপুন।

**যা লাগবে:** 64-bit Windows 10 (1803+) বা 11, ৮ GB RAM (একাধিক ফোনে ১৬ GB), ১৫ GB খালি জায়গা, BIOS-এ Intel VT-x বা AMD SVM চালু।

## GitHub-এ build

`main`-এ push করলেই build হয়। হাতে চালাতে:

1. **Actions > Build > Run workflow** চাপুন।
2. শেষ হলে run-এর পাতায় **Artifacts** থেকে `Androlator-Setup` বা `Androlator-Portable` নামান।

নতুন Release বানাতে `androlator/__init__.py`-এ version বদলে push করুন, তারপর একই নম্বরের tag দিন:

```
git tag v1.0.0
git push origin v1.0.0
```

**Real Android** workflow আসল Android চালিয়ে touch, root আর model পরীক্ষা করে।

## নিজের পিসিতে

```
pip install -r requirements.txt
python -m androlator
```

Installer বানাতে [Inno Setup 6](https://jrsoftware.org/isdl.php) ইনস্টল করে `powershell -ExecutionPolicy Bypass -File build.ps1` চালান।

## Control বসানো

ফোনে গেমটা খুলে **Controls > Edit controls** চাপুন। Type বাছুন, ছবিতে জায়গাটায় ক্লিক করুন, তারপর key চাপুন।

![Controls](docs/controls.png)

- খেলার আগে **Open window** চেপে ফোনের নিজের উইন্ডোতে ক্লিক করুন।
- `F12`: key mapping বন্ধ বা চালু
- `Ctrl+Alt+B`: সব ফোন লুকানো বা দেখানো

## সমস্যা হলে

- **ফোন চলে না:** BIOS-এর virtualization দেখুন, তারপর **Settings > Turn on Windows Hypervisor Platform**, তারপর restart।
- **কালো স্ক্রিন:** Settings-এ Graphics `software` করে **Fresh start** টিক দিন।
- **Root-এর পর চালু হয় না:** Stop, **Remove root**, Start। অ্যাপ আর ফাইল থাকবে।
- **Log:** `%LOCALAPPDATA%\Androlator\emulator-droid1.log`

Rooted ফোনে, বা macro আর key mapping ব্যবহার করলে কিছু গেম account ban করে, আর ব্যাংকিং অ্যাপ চলে না। আগে গেমের নিয়ম দেখে নিন।

## যা যা ব্যবহার হয়েছে

[Android Emulator](https://developer.android.com/studio/run/emulator), [Magisk](https://github.com/topjohnwu/Magisk) আর [Eclipse Temurin](https://adoptium.net) ইনস্টলের সময় তাদের নিজেদের সাইট থেকে নামে। অ্যাপে আছে [Qt for Python](https://doc.qt.io/qtforpython-6/) (LGPL), [gRPC](https://grpc.io) (Apache 2.0), [Lucide](https://lucide.dev) আইকন (ISC) আর Figtree ও Bricolage Grotesque ফন্ট (OFL)।
