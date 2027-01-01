import org.kde.plasma.workspace.dbus as DB
import QtQuick.Window
import QtQuick
import QtQuick.Layouts
import org.kde.plasma.core as PlasmaCore
import org.kde.plasma.plasmoid
import org.kde.plasma.components as PlasmaComponents3
import org.kde.plasma.plasma5support as Plasma5Support
import org.kde.kirigami as Kirigami

PlasmoidItem {
    id: root

    DB.DBusServiceWatcher {
        id: hideRequest
        busType: DB.BusType.Session
        watchedService: "org.y700.Side"
        onRegisteredChanged: reconcile.restart()
    }
    property var hostPanel: null
    property bool hiddenBySide: false
    function attachPanel(win) {
        if (!win) return
        root.hostPanel = win
        reconcile.restart()
    }
    Timer {
        id: reconcile
        interval: 35
        onTriggered: {
            if (!root.hostPanel) return
            if (hideRequest.registered) {
                root.hiddenBySide=true
                root.hostPanel.hide()
            } else if (root.hiddenBySide) {
                root.hiddenBySide=false
                root.hostPanel.show()
            }
        }
    }
    Connections {
        target: root.hostPanel
        function onVisibleChanged() {
            if (root.hostPanel && root.hostPanel.visible && hideRequest.registered) reconcile.restart()
        }
    }


    property bool kbActive: false
    property bool voiceActive: false
    property bool topbarVisible: true
    property bool showingDesktop: false

    preferredRepresentation: compactRepresentation
    hideOnWindowDeactivate: true
    Plasmoid.backgroundHints: PlasmaCore.Types.NoBackground
    toolTipMainText: "Y700 快捷悬浮球"
    toolTipSubText: "点击打开快捷菜单：屏幕键盘 · 微信语音 · 顶栏显隐 · 回到桌面"

    Plasma5Support.DataSource {
        id: statusSource
        engine: "executable"
        connectedSources: hideRequest.registered ? [] : ["@Y700_BIN@/y700-assist status"]
        interval: 2000

        onNewData: function(sourceName, data) {
            var out = (data["stdout"] || "").trim();
            var p = out.split("|");
            if (p.length >= 4) {
                root.kbActive = (p[0] === "1");
                root.voiceActive = (p[1] === "1");
                root.topbarVisible = (p[2] === "1");
                root.showingDesktop = (p[3] === "1");
            }
        }
    }

    Plasma5Support.DataSource {
        id: actionSource
        engine: "executable"
        connectedSources: []
        onNewData: function(sourceName, data) {
            disconnectSource(sourceName);
            refreshTimer.restart();
        }
    }

    Timer {
        id: refreshTimer
        interval: 350
        repeat: false
        onTriggered: {
            statusSource.disconnectSource("@Y700_BIN@/y700-assist status");
            statusSource.connectSource("@Y700_BIN@/y700-assist status");
        }
    }

    function runAction(cmd, closeAfter) {
        actionSource.connectSource("@Y700_BIN@/y700-assist " + cmd);
        if (closeAfter) {
            root.expanded = false;
        }
    }

    // ===== Floating AssistiveTouch Ball (compact button) =====
    compactRepresentation: Item {
        id: ballBox
        Component.onCompleted: root.attachPanel(Window.window)
        Window.onWindowChanged: root.attachPanel(Window.window)

        Layout.minimumWidth: 40
        Layout.minimumHeight: 40
        Layout.preferredWidth: 42
        Layout.preferredHeight: 42

        // Outer translucent circle (iPhone AssistiveTouch style)
        Rectangle {
            id: outerRing
            anchors.centerIn: parent
            width: Math.min(parent.width, parent.height) - 4
            height: width
            radius: width / 2
            color: root.voiceActive ? "#D9E53935" : (root.kbActive ? "#D91E88E5" : "#B822262E")
            border.color: root.voiceActive ? "#FF8A80" : (root.kbActive ? "#90CAF9" : "#CCFFFFFF")
            border.width: 1.5
            opacity: ballMouse.containsMouse || root.expanded || root.voiceActive || root.kbActive ? 0.96 : 0.72

            Behavior on opacity { NumberAnimation { duration: 150 } }
            Behavior on color { ColorAnimation { duration: 180 } }

            // Inner soft white core circle
            Rectangle {
                anchors.centerIn: parent
                width: parent.width * 0.50
                height: width
                radius: width / 2
                color: "#F0FFFFFF"
                border.color: "#55000000"
                border.width: 1
            }
        }

        MouseArea {
            id: ballMouse
            anchors.fill: parent
            hoverEnabled: true
            cursorShape: Qt.PointingHandCursor
            onClicked: {
                refreshTimer.restart();
                root.expanded = !root.expanded;
            }
        }
    }

    // ===== 2x2 Frosted Quick Control Popup =====
    fullRepresentation: Item {
        id: popupRoot
        Layout.minimumWidth: 268
        Layout.minimumHeight: 196
        Layout.preferredWidth: 268
        Layout.preferredHeight: 196
        implicitWidth: 268
        implicitHeight: 196

        ColumnLayout {
            anchors.fill: parent
            anchors.margins: 10
            spacing: 8

            PlasmaComponents3.Label {
                text: "Y700 快捷浮窗"
                font.weight: Font.DemiBold
                font.pixelSize: 13
                Layout.alignment: Qt.AlignHCenter
                opacity: 0.85
            }

            GridLayout {
                columns: 2
                rowSpacing: 8
                columnSpacing: 8
                Layout.fillWidth: true
                Layout.fillHeight: true

                // 1. On-screen Keyboard
                Rectangle {
                    Layout.fillWidth: true
                    Layout.fillHeight: true
                    radius: 12
                    color: root.kbActive ? "#D91E88E5" : (m1.containsMouse ? "#38FFFFFF" : "#1EFFFFFF")
                    border.color: root.kbActive ? "#90CAF9" : "#30FFFFFF"
                    border.width: 1
                    ColumnLayout {
                        anchors.centerIn: parent
                        spacing: 3
                        Kirigami.Icon {
                            source: "input-keyboard"
                            Layout.preferredWidth: 24
                            Layout.preferredHeight: 24
                            Layout.alignment: Qt.AlignHCenter
                        }
                        PlasmaComponents3.Label {
                            text: root.kbActive ? "关闭屏幕键盘" : "屏幕键盘"
                            font.pixelSize: 12
                            font.weight: Font.Medium
                            Layout.alignment: Qt.AlignHCenter
                        }
                    }
                    MouseArea {
                        id: m1
                        anchors.fill: parent
                        hoverEnabled: true
                        cursorShape: Qt.PointingHandCursor
                        onClicked: root.runAction("toggle-kb", true)
                    }
                }

                // 2. WeTypeX Voice Input
                Rectangle {
                    Layout.fillWidth: true
                    Layout.fillHeight: true
                    radius: 12
                    color: root.voiceActive ? "#D9E53935" : (m2.containsMouse ? "#38FFFFFF" : "#1EFFFFFF")
                    border.color: root.voiceActive ? "#FF8A80" : "#30FFFFFF"
                    border.width: 1
                    ColumnLayout {
                        anchors.centerIn: parent
                        spacing: 3
                        Kirigami.Icon {
                            source: "audio-input-microphone"
                            Layout.preferredWidth: 24
                            Layout.preferredHeight: 24
                            Layout.alignment: Qt.AlignHCenter
                        }
                        PlasmaComponents3.Label {
                            text: root.voiceActive ? "停止语音识别" : "微信语音"
                            font.pixelSize: 12
                            font.weight: Font.Medium
                            Layout.alignment: Qt.AlignHCenter
                        }
                    }
                    MouseArea {
                        id: m2
                        anchors.fill: parent
                        hoverEnabled: true
                        cursorShape: Qt.PointingHandCursor
                        onClicked: root.runAction("toggle-voice", true)
                    }
                }

                // 3. Toggle Top Status Bar
                Rectangle {
                    Layout.fillWidth: true
                    Layout.fillHeight: true
                    radius: 12
                    color: !root.topbarVisible ? "#D95C6BC0" : (m3.containsMouse ? "#38FFFFFF" : "#1EFFFFFF")
                    border.color: !root.topbarVisible ? "#9FA8DA" : "#30FFFFFF"
                    border.width: 1
                    ColumnLayout {
                        anchors.centerIn: parent
                        spacing: 3
                        Kirigami.Icon {
                            source: root.topbarVisible ? "visibility" : "hint"
                            Layout.preferredWidth: 24
                            Layout.preferredHeight: 24
                            Layout.alignment: Qt.AlignHCenter
                        }
                        PlasmaComponents3.Label {
                            text: root.topbarVisible ? "隐藏顶栏" : "显示顶栏"
                            font.pixelSize: 12
                            font.weight: Font.Medium
                            Layout.alignment: Qt.AlignHCenter
                        }
                    }
                    MouseArea {
                        id: m3
                        anchors.fill: parent
                        hoverEnabled: true
                        cursorShape: Qt.PointingHandCursor
                        onClicked: root.runAction("toggle-topbar", true)
                    }
                }

                // 4. Force Show Desktop
                Rectangle {
                    Layout.fillWidth: true
                    Layout.fillHeight: true
                    radius: 12
                    color: root.showingDesktop ? "#D92E7D32" : (m4.containsMouse ? "#38FFFFFF" : "#1EFFFFFF")
                    border.color: root.showingDesktop ? "#A5D6A7" : "#30FFFFFF"
                    border.width: 1
                    ColumnLayout {
                        anchors.centerIn: parent
                        spacing: 3
                        Kirigami.Icon {
                            source: "user-desktop"
                            Layout.preferredWidth: 24
                            Layout.preferredHeight: 24
                            Layout.alignment: Qt.AlignHCenter
                        }
                        PlasmaComponents3.Label {
                            text: root.showingDesktop ? "恢复窗口" : "回到桌面"
                            font.pixelSize: 12
                            font.weight: Font.Medium
                            Layout.alignment: Qt.AlignHCenter
                        }
                    }
                    MouseArea {
                        id: m4
                        anchors.fill: parent
                        hoverEnabled: true
                        cursorShape: Qt.PointingHandCursor
                        onClicked: root.runAction("show-desktop", true)
                    }
                }
            }
        }
    }
}
