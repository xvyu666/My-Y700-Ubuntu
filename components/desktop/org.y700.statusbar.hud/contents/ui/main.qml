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
        watchedService: "org.y700.HideTop"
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


    DB.DBusServiceWatcher {
        id: saving
        busType: DB.BusType.Session
        watchedService: "org.y700.PowerSave"
    }
    property string hudText: "CPU --% · GPU --% · -- W"
    property string hudDetail: "Reading sensors…"

    switchWidth: 0
    switchHeight: 0
    preferredRepresentation: fullRepresentation
    Plasmoid.backgroundHints: PlasmaCore.Types.NoBackground
    toolTipMainText: "Y700"
    toolTipSubText: root.hudDetail

    Plasma5Support.DataSource {
        id: execSource
        engine: "executable"
        connectedSources: hideRequest.registered ? [] : ["@Y700_BIN@/metrics"]
        interval: saving.registered ? 12000 : 5000

        onNewData: function(sourceName, data) {
            if (sourceName === "@Y700_BIN@/metrics") {
                var out = (data["stdout"] || "").trim();
                var parts = out.split("|");
                if (parts.length >= 5) {
                    const watts = parts[3].replace(/W$/, " W")
                    root.hudText = "CPU " + parts[0] + "% · GPU " + parts[1] + "% · " + watts
                    const clock = parts[4].match(/([0-9]+) MHz/)
                    const charge = parts[4].match(/([0-9]+)%$/)
                    root.hudDetail = "CPU " + parts[0] + "% · GPU clock " + parts[1] + "% of limit"
                        + (clock ? " (" + clock[1] + " MHz)" : "")
                        + "\n" + parts[2] + " Hz · Battery " + watts
                        + (charge ? " · " + charge[1] + "%" : "")
                        + "\nClick to open System Monitor"
                }
            }
        }
    }

    Plasma5Support.DataSource {
        id: launchSource
        engine: "executable"
        connectedSources: []
        onNewData: function(sourceName, data) {
            disconnectSource(sourceName);
        }
    }

    fullRepresentation: Item {
        id: fullRoot
        Component.onCompleted: root.attachPanel(Window.window)
        Window.onWindowChanged: root.attachPanel(Window.window)

        TextMetrics {
            id: maxReading
            font: label.font
            text: "CPU 100% · GPU 100% · -99.9 W"
        }
        Layout.minimumWidth: Math.ceil(maxReading.advanceWidth) + 14
        Layout.preferredWidth: Layout.minimumWidth
        Layout.maximumWidth: Layout.minimumWidth
        Layout.fillHeight: true
        implicitWidth: Layout.minimumWidth
        implicitHeight: label.implicitHeight

        PlasmaComponents3.Label {
            id: label
            anchors.left: parent.left
            anchors.leftMargin: 7
            anchors.verticalCenter: parent.verticalCenter
            text: root.hudText
            font.pixelSize: 12
            font.family: "monospace"
            font.weight: Font.Medium
            color: Kirigami.Theme.textColor
            verticalAlignment: Text.AlignVCenter
            horizontalAlignment: Text.AlignLeft
        }

        MouseArea {
            anchors.fill: parent
            cursorShape: Qt.PointingHandCursor
            onClicked: {
                launchSource.connectSource("plasma-systemmonitor &");
            }
        }
    }
}
