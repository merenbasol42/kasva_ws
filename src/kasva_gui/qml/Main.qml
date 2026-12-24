import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Dialogs
import QtQuick.Layouts
import "."

ApplicationWindow {
    id: window
    required property var backend
    width: 1280; height: 800
    minimumWidth: 900; minimumHeight: 620
    visible: true
    title: backend.siteName ? backend.siteName + " - Kasva görevleri" : "Kasva görevleri"
    color: Theme.surface
    // Sistem koyu temadaysa hazır parçalar da açık renkte kalsın
    palette {
        window: Theme.surface; windowText: Theme.ink
        base: Theme.surface; text: Theme.ink
        button: Theme.surface; buttonText: Theme.ink
        toolTipBase: Theme.ink; toolTipText: "white"
        highlight: Theme.accent; highlightedText: "white"
        light: Theme.hover; midlight: Theme.line; mid: Theme.muted; dark: Theme.ink
    }

    Connections {
        target: window.backend
        function onNotice(message) { toast.show(message) }
        function onSiteChanged() { mapView.selected = ""; mapView.adding = false }
        function onPointsChanged() {
            if (!window.backend.points.some(p => p.name === mapView.selected))
                mapView.selected = ""
        }
    }
    Shortcut { sequence: "Escape"; onActivated: { mapView.adding = false; mapView.selected = "" } }

    header: Rectangle {
        height: 52
        color: Theme.surface
        Rectangle { anchors.bottom: parent.bottom; width: parent.width; height: 1; color: Theme.line }
        RowLayout {
            anchors { fill: parent; leftMargin: 16; rightMargin: 16 }
            spacing: 8
            Text { text: "Depo"; color: Theme.muted; font.pixelSize: 13 }
            Picker {
                Layout.preferredWidth: 200
                placeholder: "Depo yok"
                model: window.backend.sites
                currentIndex: model.indexOf(window.backend.siteName)
                onActivated: window.backend.openSite(currentText)
            }
            Btn { text: "Yeni depo"; onClicked: siteDialog.open() }
            Item { Layout.fillWidth: true }
            Text {
                visible: window.backend.status.connected
                text: window.backend.status.loaded ? "Robot yüklü" : "Robot boş"
                color: Theme.ink; font.pixelSize: 13
            }
            Rectangle {
                Layout.leftMargin: 10
                width: 9; height: 9; radius: 5
                color: window.backend.status.connected ? Theme.good : Theme.bad
            }
            Text {
                text: window.backend.status.connected ? "Bağlı" : "Bağlı değil"
                color: Theme.ink; font.pixelSize: 13
            }
        }
    }

    RowLayout {
        anchors.fill: parent
        spacing: 0
        MapView {
            id: mapView
            objectName: "map"
            backend: window.backend
            Layout.fillWidth: true; Layout.fillHeight: true

            Row {
                anchors { left: parent.left; top: parent.top; margins: 12 }
                spacing: 8
                Btn {
                    objectName: "addPoint"
                    text: "Nokta ekle"
                    checkable: true
                    checked: mapView.adding
                    enabled: mapView.hasMap
                    onToggled: { mapView.adding = checked; checked = Qt.binding(() => mapView.adding) }
                }
                Btn {
                    text: "Robotun yerini ekle"
                    hint: "Robotun şu an durduğu yeri ve yönü nokta yapar"
                    enabled: window.backend.robot.known && window.backend.siteName === window.backend.status.site
                    onClicked: mapView.selected = window.backend.addRobotPoint() || ""
                }
            }
            Row {
                anchors { right: parent.right; top: parent.top; margins: 12 }
                spacing: 4
                Btn { text: "−"; hint: "Uzaklaştır"; implicitWidth: 32; onClicked: mapView.zoomAt(mapView.width / 2, mapView.height / 2, 0.8) }
                Btn { text: "+"; hint: "Yakınlaştır"; implicitWidth: 32; onClicked: mapView.zoomAt(mapView.width / 2, mapView.height / 2, 1.25) }
                Btn { text: "Sığdır"; onClicked: mapView.fit() }
            }
            Rectangle {
                visible: mapView.adding
                anchors { horizontalCenter: parent.horizontalCenter; top: parent.top; topMargin: 56 }
                width: tip.width + 24; height: tip.height + 14
                radius: 6
                color: Theme.ink
                Text {
                    id: tip
                    anchors.centerIn: parent
                    text: "Yere basın, robotun gireceği yöne sürükleyip bırakın"
                    color: "white"; font.pixelSize: 13
                }
            }
            // Her nokta için ayrı kart: yazılan ad, seçim değişse de doğru noktaya gider
            Repeater {
                model: mapView.selected ? [mapView.selected] : []
                delegate: PointCard {
                    required property string modelData
                    x: 12; y: mapView.height - height - 12
                    backend: window.backend
                    name: modelData
                    onRenamed: name => mapView.selected = name
                }
            }
        }
        Rectangle { Layout.fillHeight: true; Layout.preferredWidth: 1; color: Theme.line }
        MissionPanel {
            Layout.preferredWidth: 410; Layout.fillHeight: true
            backend: window.backend
            selectedPoint: mapView.selected
            onDeleteRequested: deleteDialog.open()
        }
    }

    Rectangle {
        id: toast
        function show(message) { toastText.text = message; visible = true; toastTimer.restart() }
        visible: false
        z: 10
        x: (mapView.width - width) / 2
        y: mapView.height - height - 24
        width: toastText.width + 32; height: toastText.height + 22
        radius: 6
        color: Theme.bad
        Text {
            id: toastText
            objectName: "toast"
            anchors.centerIn: parent
            width: Math.min(implicitWidth, mapView.width - 80)
            color: "white"; font.pixelSize: 13; wrapMode: Text.WordWrap
        }
        MouseArea { anchors.fill: parent; onClicked: toast.visible = false }
        Timer { id: toastTimer; interval: 6000; onTriggered: toast.visible = false }
    }

    component Box: Dialog {
        id: box
        anchors.centerIn: Overlay.overlay
        modal: true
        padding: 20
        width: 420
        property string acceptText: "Tamam"
        property string acceptKind: "primary"
        property bool acceptEnabled: true
        signal confirmed()
        background: Rectangle { radius: 8; color: Theme.surface; border.color: Theme.line }
        footer: RowLayout {
            spacing: 8
            Item { Layout.fillWidth: true }
            Btn { text: "Vazgeç"; Layout.bottomMargin: 16; onClicked: box.close() }
            Btn {
                text: box.acceptText; kind: box.acceptKind; enabled: box.acceptEnabled
                Layout.bottomMargin: 16; Layout.rightMargin: 20
                onClicked: box.confirmed()
            }
        }
    }

    Box {
        id: deleteDialog
        acceptText: "Görevi sil"
        acceptKind: "danger"
        onConfirmed: { window.backend.deleteMission(); close() }
        contentItem: Text {
            text: "“" + window.backend.mission.name + "” görevi silinsin mi? Bu geri alınamaz."
            color: Theme.ink; font.pixelSize: 14; wrapMode: Text.WordWrap
        }
    }
    Box {
        id: siteDialog
        property url mapFile: ""
        acceptText: "Depoyu oluştur"
        acceptEnabled: siteName.text.trim() !== "" && mapFile.toString() !== ""
        onOpened: { siteName.text = ""; mapFile = ""; siteName.forceActiveFocus() }
        onConfirmed: if (window.backend.createSite(siteName.text, mapFile)) close()
        contentItem: ColumnLayout {
            spacing: 10
            Text { text: "Yeni depo"; color: Theme.ink; font { pixelSize: 16; weight: Font.DemiBold } }
            Field { id: siteName; Layout.fillWidth: true; placeholderText: "Deponun adı" }
            RowLayout {
                spacing: 8
                Btn { text: "Harita seç"; onClicked: fileDialog.open() }
                Text {
                    Layout.fillWidth: true
                    text: siteDialog.mapFile.toString() === "" ? "map_saver'ın yazdığı .yaml dosyası"
                        : decodeURIComponent(siteDialog.mapFile.toString().split("/").pop())
                    color: Theme.muted; font.pixelSize: 13; elide: Text.ElideMiddle
                }
            }
            Text {
                Layout.fillWidth: true
                text: "Harita deponun klasörüne kopyalanır."
                color: Theme.muted; font.pixelSize: 12
            }
        }
    }
    FileDialog {
        id: fileDialog
        title: "Harita seç"
        nameFilters: ["Harita (*.yaml *.yml)"]
        onAccepted: siteDialog.mapFile = selectedFile
    }
}
