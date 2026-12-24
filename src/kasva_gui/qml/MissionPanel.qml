import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts
import "."

// Görev listesi, seçili görevin adımları ve oynatma
Rectangle {
    id: panel
    required property var backend
    required property string selectedPoint
    signal deleteRequested()
    readonly property var mission: backend.mission
    readonly property var status: backend.status
    readonly property bool running: status.state === "running"
    readonly property bool here: status.site === backend.siteName
    // Çalışan görevin adımları değişirse gösterilen adım kayar
    readonly property bool locked: running && here && status.mission === mission.name
    readonly property bool canStart: status.connected && here && !running

    color: Theme.surface

    component Heading: Text {
        color: Theme.ink; font { pixelSize: 15; weight: Font.DemiBold }
    }

    ColumnLayout {
        anchors.fill: parent
        spacing: 0

        // Görevler
        RowLayout {
            Layout.margins: 16; Layout.bottomMargin: 8
            Heading { text: "Görevler"; Layout.fillWidth: true }
            Btn {
                objectName: "newMission"
                text: "Yeni görev"
                enabled: panel.backend.siteName !== ""
                onClicked: panel.backend.createMission()
            }
        }
        ListView {
            id: missionList
            Layout.fillWidth: true
            Layout.preferredHeight: Math.min(contentHeight, 208)
            Layout.leftMargin: 8; Layout.rightMargin: 8
            clip: true
            boundsBehavior: Flickable.StopAtBounds
            model: panel.backend.missions
            ScrollBar.vertical: ScrollBar {}
            delegate: Rectangle {
                id: row
                required property var modelData
                readonly property bool open: modelData.name === panel.mission.name
                width: ListView.view.width; height: 52
                radius: 6
                color: open ? Qt.alpha(Theme.accent, 0.10) : hover.containsMouse ? Theme.hover : "transparent"
                MouseArea {
                    id: hover
                    anchors.fill: parent
                    hoverEnabled: true
                    onClicked: { panel.forceActiveFocus(); panel.backend.openMission(row.modelData.name) }
                }
                RowLayout {
                    anchors { fill: parent; leftMargin: 10; rightMargin: 8 }
                    ColumnLayout {
                        spacing: 2
                        Text {
                            Layout.fillWidth: true
                            text: row.modelData.name; elide: Text.ElideRight
                            color: Theme.ink; font { pixelSize: 14; weight: row.open ? Font.DemiBold : Font.Normal }
                        }
                        Text {
                            Layout.fillWidth: true
                            text: row.modelData.error || row.modelData.count + " adım" + (row.modelData.loop ? ", döngüde" : "")
                            color: row.modelData.error ? Theme.bad : Theme.muted
                            elide: Text.ElideRight; font.pixelSize: 12
                        }
                    }
                    Btn {
                        objectName: "play_" + row.modelData.name
                        text: "▶"
                        hint: "Bu görevi başlat"
                        implicitWidth: 40
                        enabled: panel.canStart && !row.modelData.error
                        onClicked: { panel.backend.openMission(row.modelData.name); panel.backend.startMission(row.modelData.name) }
                    }
                }
            }
        }
        Text {
            visible: panel.backend.siteName !== "" && missionList.count === 0
            Layout.fillWidth: true; Layout.margins: 16; Layout.topMargin: 4
            text: "Bu depoda görev yok. “Yeni görev” ile başlayın."
            color: Theme.muted; font.pixelSize: 13; wrapMode: Text.WordWrap
        }
        Rectangle { Layout.fillWidth: true; Layout.topMargin: 8; height: 1; color: Theme.line }

        // Adımlar
        ColumnLayout {
            visible: panel.mission.name !== ""
            Layout.fillWidth: true; Layout.fillHeight: true
            Layout.margins: 16
            spacing: 10
            RowLayout {
                spacing: 6
                Field {
                    id: nameField
                    objectName: "missionName"
                    Layout.fillWidth: true
                    enabled: !panel.locked
                    text: panel.mission.name
                    font { pixelSize: 14; weight: Font.DemiBold }
                    Accessible.name: "Görevin adı"
                    onEditingFinished: if (text !== panel.mission.name) panel.backend.renameMission(text)
                    Connections {
                        target: panel.backend
                        function onMissionChanged() { nameField.text = panel.backend.mission.name }
                    }
                }
                Btn { text: "Kopyala"; onClicked: panel.backend.copyMission() }
                Btn { text: "Sil"; enabled: !panel.locked; onClicked: panel.deleteRequested() }
            }
            Flickable {
                id: stepArea
                Layout.fillWidth: true; Layout.fillHeight: true
                contentHeight: stepColumn.height
                clip: true
                boundsBehavior: Flickable.StopAtBounds
                ScrollBar.vertical: ScrollBar {}
                Column {
                    id: stepColumn
                    width: stepArea.width
                    spacing: 4
                    Repeater {
                        model: panel.mission.steps
                        delegate: Rectangle {
                            id: stepRow
                            required property var modelData
                            required property int index
                            readonly property bool current: panel.locked && panel.status.step === index
                            width: stepColumn.width; height: stepContent.implicitHeight + 12
                            radius: 6
                            color: current ? Qt.alpha(Theme.robot, 0.13) : Theme.hover
                            ColumnLayout {
                                id: stepContent
                                anchors { left: parent.left; right: parent.right; verticalCenter: parent.verticalCenter; leftMargin: 10; rightMargin: 6 }
                                spacing: 4
                                RowLayout {
                                    spacing: 6
                                    Text {
                                        Layout.preferredWidth: 18
                                        text: stepRow.index + 1
                                        color: stepRow.current ? Theme.robot : Theme.muted
                                        font { pixelSize: 13; bold: stepRow.current }
                                    }
                                    Text {
                                        Layout.preferredWidth: 68
                                        text: Theme.actionName(stepRow.modelData.action)
                                        color: Theme.actionColor(stepRow.modelData.action)
                                        font { pixelSize: 13; weight: Font.DemiBold }
                                    }
                                    Picker {
                                        objectName: "stepPoint_" + stepRow.index
                                        visible: stepRow.modelData.action !== "wait"
                                        Layout.fillWidth: true
                                        enabled: !panel.locked
                                        placeholder: stepRow.modelData.point || "Nokta seçin"
                                        model: panel.backend.points.map(p => p.name)
                                        currentIndex: model.indexOf(stepRow.modelData.point)
                                        onActivated: panel.backend.setStepPoint(stepRow.index, currentText)
                                    }
                                    Field {
                                        objectName: "stepSeconds_" + stepRow.index
                                        visible: stepRow.modelData.action === "wait"
                                        Layout.preferredWidth: 64
                                        enabled: !panel.locked
                                        text: stepRow.modelData.seconds
                                        Accessible.name: "Süre, saniye"
                                        onEditingFinished: {
                                            if (numberIsValid() && number() !== stepRow.modelData.seconds)
                                                panel.backend.setStepSeconds(stepRow.index, number())
                                            else if (!numberIsValid())
                                                text = stepRow.modelData.seconds
                                        }
                                    }
                                    Text {
                                        visible: stepRow.modelData.action === "wait"
                                        Layout.fillWidth: true
                                        text: "saniye"; color: Theme.muted; font.pixelSize: 13
                                    }
                                    component Tool: Btn { kind: "flat"; implicitWidth: 26; leftPadding: 0; rightPadding: 0; enabled: !panel.locked }
                                    Tool { text: "↑"; hint: "Yukarı taşı"; enabled: !panel.locked && stepRow.index > 0
                                           onClicked: panel.backend.moveStep(stepRow.index, -1) }
                                    Tool { text: "↓"; hint: "Aşağı taşı"; enabled: !panel.locked && stepRow.index < panel.mission.steps.length - 1
                                           onClicked: panel.backend.moveStep(stepRow.index, 1) }
                                    Tool { objectName: "removeStep_" + stepRow.index; text: "✕"; hint: "Adımı sil"
                                           onClicked: panel.backend.removeStep(stepRow.index) }
                                }
                                Text {
                                    visible: text !== ""
                                    Layout.fillWidth: true; Layout.leftMargin: 24
                                    text: stepRow.modelData.issue
                                    color: stepRow.modelData.blocking ? Theme.bad : Theme.warn
                                    font.pixelSize: 12; wrapMode: Text.WordWrap
                                }
                            }
                        }
                    }
                    Text {
                        visible: panel.mission.steps.length === 0
                        width: parent.width
                        text: "Aşağıdan adım ekleyin. “Yük al” ve “Yük bırak” noktaya kendisi gider; önlerine “Git” koymak gerekmez."
                        color: Theme.muted; font.pixelSize: 13; wrapMode: Text.WordWrap
                    }
                }
            }
            RowLayout {
                spacing: 6
                enabled: !panel.locked
                Repeater {
                    model: ["pick", "drop", "go", "wait"]
                    delegate: Btn {
                        required property string modelData
                        objectName: "add_" + modelData
                        Layout.fillWidth: true
                        leftPadding: 4; rightPadding: 4
                        text: "+ " + Theme.actionName(modelData)
                        hint: panel.selectedPoint && modelData !== "wait" ? "Seçili nokta: " + panel.selectedPoint : ""
                        onClicked: {
                            panel.backend.addStep(modelData, panel.selectedPoint)
                            scrollDown.restart()
                        }
                    }
                }
                Timer {
                    id: scrollDown
                    interval: 60
                    onTriggered: stepArea.contentY = Math.max(0, stepArea.contentHeight - stepArea.height)
                }
            }
            CheckBox {
                id: loopBox
                objectName: "loop"
                enabled: !panel.locked
                text: "Bitince baştan başla"
                font.pixelSize: 13
                checked: panel.mission.loop
                onToggled: panel.backend.setLoop(checked)
                Connections {
                    target: panel.backend
                    function onMissionChanged() { loopBox.checked = panel.backend.mission.loop }
                }
            }
        }
        Item { visible: panel.mission.name === ""; Layout.fillHeight: true }

        // Oynatma
        Rectangle { Layout.fillWidth: true; height: 1; color: Theme.line }
        ColumnLayout {
            Layout.fillWidth: true; Layout.margins: 16
            spacing: 10
            Text {
                Layout.fillWidth: true
                visible: text !== ""
                text: {
                    const s = panel.status
                    if (!s.connected || s.mission === "")
                        return ""
                    const parts = [s.mission]
                    if (s.step >= 0)
                        parts.push((s.step + 1) + ". adım")
                    if (s.round > 1)
                        parts.push(s.round + ". tur")
                    return parts.join(", ")
                }
                color: Theme.muted; font.pixelSize: 12; elide: Text.ElideRight
            }
            Text {
                objectName: "statusText"
                Layout.fillWidth: true
                text: {
                    if (!panel.status.connected)
                        return "Robota bağlı değil. Görevleri yine de düzenleyebilirsiniz."
                    if (!panel.here)
                        return "Robot “" + panel.status.site + "” deposunda. Oynatmak için o depoyu açın."
                    return panel.status.message
                }
                color: ({ failed: Theme.bad, succeeded: Theme.good })[panel.status.state] ?? Theme.ink
                font { pixelSize: 14; weight: Font.DemiBold }
                wrapMode: Text.WordWrap
            }
            RowLayout {
                spacing: 8
                Btn {
                    objectName: "start"
                    visible: !panel.running
                    Layout.fillWidth: true
                    implicitHeight: 40
                    kind: panel.status.resumeStep >= 0 ? "plain" : "primary"
                    text: "Başlat"
                    enabled: panel.canStart && panel.mission.ready
                    onClicked: panel.backend.startMission(panel.mission.name)
                }
                Btn {
                    objectName: "resume"
                    visible: !panel.running && panel.status.resumeStep >= 0
                    Layout.fillWidth: true
                    implicitHeight: 40
                    kind: "primary"
                    text: (panel.status.resumeStep + 1) + ". adımdan devam et"
                    hint: "Yarıda kalan görev: " + panel.status.mission
                    enabled: panel.canStart
                    onClicked: panel.backend.resumeMission()
                }
                Btn {
                    objectName: "stop"
                    visible: panel.running
                    Layout.fillWidth: true
                    implicitHeight: 40
                    kind: "danger"
                    text: "Durdur"
                    onClicked: panel.backend.stopMission()
                }
            }
        }
    }
}
