[app]
title = GLORIFY
package.name = glorify
package.domain = com.eliyasande
source.dir = .
source.include_exts = py,png,jpg,jpeg,kv,atlas,json
source.exclude_dirs = .git,.github,dist,build,__pycache__
version = 1.0.0
requirements = python3,kivy==2.3.0,numpy,trimesh,pillow
orientation = portrait
fullscreen = 0
android.api = 33
android.minapi = 24
android.ndk = 25b
android.archs = arm64-v8a, armeabi-v7a
android.accept_sdk_license = True
android.enable_androidx = True

[buildozer]
log_level = 2
warn_on_root = 1