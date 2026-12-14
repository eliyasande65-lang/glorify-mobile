"""Export a GLORIFY scene as a standalone game project (zip) that GitHub Actions can build into an APK."""
import io, os, re, zipfile

SPEC = """[app]
title = @@TITLE@@
package.name = @@PKG@@
package.domain = com.glorify.games
source.dir = .
source.include_exts = py,png,jpg,jpeg,kv,atlas,json
source.include_patterns = assets/*
source.exclude_dirs = .git,.github,dist,build,bin,.buildozer,__pycache__
version = 1.0.0
requirements = python3,kivy==2.3.0,pyjnius,android
orientation = portrait
fullscreen = 1
icon.filename = %(source.dir)s/assets/icon.png
icon.adaptive_foreground.filename = %(source.dir)s/assets/icon_fg.png
icon.adaptive_background.filename = %(source.dir)s/assets/icon_bg.png
presplash.filename = %(source.dir)s/assets/presplash.png
android.presplash_color = #1a1535
android.api = 33
android.minapi = 24
android.ndk = 25b
android.archs = arm64-v8a, armeabi-v7a
android.accept_sdk_license = True
p4a.branch = v2024.01.21

[buildozer]
log_level = 2
warn_on_root = 1
"""

WORKFLOW = """name: Build Game APK
on:
  workflow_dispatch:
  push:
    branches: [main]

jobs:
  build-apk:
    runs-on: ubuntu-22.04
    timeout-minutes: 90
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with:
          python-version: '3.10'
      - uses: actions/setup-java@v4
        with:
          distribution: temurin
          java-version: '17'
      - name: Install build dependencies
        run: |
          sudo apt-get update
          sudo apt-get install -y git zip unzip autoconf automake libtool pkg-config zlib1g-dev libncurses5-dev libncursesw5-dev libtinfo6 cmake libffi-dev libssl-dev build-essential
          python -m pip install --upgrade pip
          pip install buildozer==1.5.0 cython==0.29.37 virtualenv
      - name: Build debug APK
        run: buildozer -v android debug 2>&1 | tee build.log
      - name: Show errors
        if: failure()
        run: grep -n -i -E "error|failed|exception" build.log | tail -60 || true
      - uses: actions/upload-artifact@v4
        with:
          name: Game-APK
          path: bin/*.apk
          if-no-files-found: error
"""

MAIN = """from mobile_main import GlorifyApp

if __name__ == '__main__':
    GlorifyApp(play_file='game.json').run()
"""

README = """# @@TITLE@@

Game exported from GLORIFY Mobile.

- `game.json` holds the scene (objects, simulation settings, keyframes). Replace it with a newer export to update the game.
- `model.glb` is the same scene as a standard 3D model.

## Build the APK
1. Upload this whole folder to a GitHub repository (branch `main`).
2. Open Actions and run **Build Game APK**.
3. Download the `Game-APK` artifact.

## Run on a computer
    pip install kivy==2.3.0
    python main.py
"""

def package_name(title):
    s = re.sub(r'[^a-z0-9]', '', title.lower()) or 'game'
    return ('g' + s if not s[0].isalpha() else s)[:24]

def build_game_zip(scene_json, glb_bytes, title, here):
    """Return zip bytes. `here` is the folder holding engine.py, mobile_main.py, exporter.py and assets/."""
    buf = io.BytesIO(); root = 'game_' + package_name(title) + '/'
    with zipfile.ZipFile(buf, 'w', zipfile.ZIP_DEFLATED) as z:
        z.writestr(root + 'main.py', MAIN)
        z.writestr(root + 'game.json', scene_json)
        z.writestr(root + 'model.glb', glb_bytes)
        z.writestr(root + 'buildozer.spec', SPEC.replace('@@TITLE@@', title).replace('@@PKG@@', package_name(title)))
        z.writestr(root + '.github/workflows/build-android.yml', WORKFLOW)
        z.writestr(root + 'README.md', README.replace('@@TITLE@@', title))
        z.writestr(root + 'requirements.txt', 'kivy==2.3.0\n')
        for name in ('engine.py', 'mobile_main.py', 'exporter.py'):
            with open(os.path.join(here, name), 'rb') as f: z.writestr(root + name, f.read())
        adir = os.path.join(here, 'assets')
        for name in sorted(os.listdir(adir)):
            with open(os.path.join(adir, name), 'rb') as f: z.writestr(root + 'assets/' + name, f.read())
    return buf.getvalue()
