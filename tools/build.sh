#!/bin/bash
# SPDX-License-Identifier: GPL-3.0-only
set -euo pipefail
out=$(realpath -m "$2")
mkdir -p "$out"
cd "$(dirname "$0")/../components"
arch=$(gcc -print-multiarch)
inc=${FCITX_INCLUDE:-/usr/include/Fcitx5}
qt=${QT_INCLUDE:-/usr/include/$arch/qt6}
screen=${KSCREEN_INCLUDE:-/usr/include/KF6/KScreen}
ei=${EI_INCLUDE:-/usr/include/libei-1.0}
flags=(-O2 -Wall -fstack-protector-strong -D_FORTIFY_SOURCE=3 -Wl,-z,relro,-z,now)
case "$1" in
keyboard)
    g++ "${flags[@]}" -std=c++20 -fPIC -shared -Wl,-z,defs \
        -I"$inc/Core" -I"$inc/Utils" -I"$inc/Config" keyboard/focus.cpp \
        -l:libFcitx5Core.so.7 -l:libFcitx5Utils.so.2 -o "$out/liby700focus.so" ;;
sidebar)
    g++ "${flags[@]}" -std=c++20 -fPIC -I"$screen" -I"$qt" -I"$qt/QtCore" -I"$qt/QtGui" \
        sidebar/rotation.cpp -l:libKF6Screen.so.8 -l:libQt6Gui.so.6 -l:libQt6Core.so.6 -o "$out/rotation"
    cc "${flags[@]}" -Wextra -I"$ei" sidebar/wheel-ei.c -l:libei.so.1 -o "$out/wheel-ei" ;;
contact)
    cc "${flags[@]}" -std=c17 -Wextra -Werror keyboard/contact.c -o "$out/my-y700-contact" ;;
*) exit 2 ;;
esac
