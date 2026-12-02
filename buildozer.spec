[app]
title = PURPLE HAZE
package.name = purplehaze
package.domain = org.voidforge
source.dir = .
source.include_exts = py,md,txt
version = 0.1.0
# Pygame's SDL2 extension still accesses CPython thread-state fields removed in 3.12.
requirements = python3==3.11.8,hostpython3==3.11.8,pygame
orientation = landscape
fullscreen = 1
android.accept_sdk_license = True
android.api = 35
android.minapi = 23
android.ndk = 25b
android.arch = arm64-v8a
p4a.branch = master

[buildozer]
log_level = 2
warn_on_root = 1
