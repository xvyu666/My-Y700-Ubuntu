// SPDX-License-Identifier: GPL-3.0-only
// KDE Plasma shell scripting API. Default behavior is inspect-only.
(function (apply) {
    const spec = [
        ["top", 30, "fill", "none", false, [
            "org.kde.plasma.kickoff", "org.y700.statusbar.hud", "org.kde.plasma.panelspacer",
            "org.kde.plasma.digitalclock", "org.kde.plasma.panelspacer", "org.kde.plasma.systemtray"]],
        ["bottom", 54, "fit", "dodgewindows", true, ["org.kde.plasma.icontasks"]],
        ["right", 46, "fit", "none", true, ["org.y700.assistive.ball"]]
    ]
    const existing = panels()
    for (const [edge, size, length, hiding, floating, widgets] of spec) {
        if (existing.some(p => p.location === edge)) {
            print(edge + " · 已有面板，跳过\n")
            continue
        }
        if (!apply) {
            print(edge + " · 可添加 " + size + " px · " + widgets.join(" / ") + "\n")
            continue
        }
        const panel = new Panel()
        panel.location = edge
        panel.alignment = "center"
        panel.height = size
        panel.lengthMode = length
        panel.hiding = hiding
        panel.floating = floating
        for (const id of widgets) {
            if (!panel.addWidget(id)) {
                print(edge + " · 缺少 " + id + "，请在编辑模式检查\n")
            }
        }
        print(edge + " · 新面板 ID " + panel.id + "\n")
    }
})(false /* APPLY */)
