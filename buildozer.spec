[app]
title = GLORIFY
package.name = glorify
package.domain = com.eliyasande
source.dir = .
source.include_exts = py,png,jpg,jpeg,kv,atlas,json
source.include_patterns = assets/*
source.exclude_dirs = .git,.github,dist,build,bin,.buildozer,__pycache__
version = 2.1.0
requirements = python3,kivy==2.3.0,pyjnius,android
orientation = portrait
fullscreen = 0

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
