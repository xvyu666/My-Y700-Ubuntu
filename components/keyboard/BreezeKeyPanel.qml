// SPDX-FileCopyrightText: 2025 Devin Lin <devin@kde.org>
// SPDX-License-Identifier: LGPL-3.0-only
// Adapted from Plasma Keyboard 6.6.4 BreezeKeyPanel.qml for a Fcitx5 touch delegate.
import QtQuick
import QtQuick.Controls as QQC2
import org.kde.kirigami as Kirigami
Item {
    id: root
    default property alias contentItem: holder.data
    property real padding: 3
    property real radius: 9
    property real backgroundOpacity: 1
    property color color: "white"
    QQC2.Control {
        id: visualContainer
        contentItem: Item { id: holder }
        anchors.fill: parent
        anchors.margins: root.padding
        padding: 0
        background: Kirigami.ShadowedRectangle {
            opacity: root.backgroundOpacity
            color: root.color
            radius: root.radius
            shadow.color: Qt.rgba(0.10,0.19,0.30,0.20)
            shadow.size: 2
            shadow.yOffset: 1
        }
    }
}
