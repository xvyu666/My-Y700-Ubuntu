// SPDX-License-Identifier: GPL-3.0-only
// Send only the category. No window title, path or text is transferred.
function report() {
    const w=workspace.activeWindow;
    const s=w?String(w.resourceClass).toLowerCase():"";
    let role=0;
    if(/firefox|chromium|brave|chrome|vivaldi|falkon|msedge/.test(s))role=1;
    else if(/konsole|kitty|alacritty|wezterm|foot|terminal|ghostty/.test(s))role=3;
    else if(/code|kate|kdevelop|jetbrains|cursor|sublime|geany/.test(s))role=2;
    else if(/dolphin|thunar|nautilus/.test(s))role=4;
    callDBus("org.y700.Side","/Side","org.y700.Side","Category",String(role));
}
workspace.windowActivated.connect(report);
report();
