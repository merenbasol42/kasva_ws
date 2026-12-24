import QtQuick
import QtQuick.Layouts
import "."

// Seçili noktanın adı, yeri ve yönü
Rectangle {
    id: card
    required property var backend
    required property string name
    signal renamed(string name)
    readonly property var point: backend.points.find(p => p.name === name)
                                 ?? { x: 0, y: 0, yaw: 0 }

    function save() {
        if ([xField, yField, yawField].every(f => f.numberIsValid()))
            backend.setPoint(name, xField.number(), yField.number(), yawField.number() * Math.PI / 180)
        else
            fill()
    }
    function fill() {
        xField.text = point.x.toFixed(2)
        yField.text = point.y.toFixed(2)
        yawField.text = (point.yaw * 180 / Math.PI).toFixed(0)
    }
    onPointChanged: fill()
    Component.onCompleted: fill()

    width: 330; height: content.implicitHeight + 24
    radius: 8
    color: Theme.surface
    border.color: Theme.line

    MouseArea { anchors.fill: parent }  // tıklama haritaya geçmesin

    ColumnLayout {
        id: content
        anchors { left: parent.left; right: parent.right; top: parent.top; margins: 12 }
        spacing: 8
        RowLayout {
            spacing: 8
            Field {
                id: nameField
                Layout.fillWidth: true
                text: card.name
                Accessible.name: "Noktanın adı"
                onEditingFinished: {
                    if (text === card.name)
                        return
                    const name = card.backend.renamePoint(card.name, text)
                    if (name)
                        card.renamed(name)
                    else
                        text = card.name
                }
            }
            Btn { text: "Sil"; onClicked: card.backend.deletePoint(card.name) }
        }
        RowLayout {
            spacing: 6
            component Unit: Text { color: Theme.muted; font.pixelSize: 12 }
            Unit { text: "x" }
            Field { id: xField; Layout.fillWidth: true; Accessible.name: "x, metre"
                    onEditingFinished: if (text !== card.point.x.toFixed(2)) card.save() }
            Unit { text: "y" }
            Field { id: yField; Layout.fillWidth: true; Accessible.name: "y, metre"
                    onEditingFinished: if (text !== card.point.y.toFixed(2)) card.save() }
            Unit { text: "yön" }
            Field { id: yawField; Layout.fillWidth: true; Accessible.name: "yön, derece"
                    onEditingFinished: if (text !== (card.point.yaw * 180 / Math.PI).toFixed(0)) card.save() }
            Unit { text: "°" }
        }
        Text {
            Layout.fillWidth: true
            text: "Ok, robotun rafın altına giriş yönüdür. Kesik çizgi boyunca yol boş olmalı."
            color: Theme.muted; font.pixelSize: 12; wrapMode: Text.WordWrap
        }
    }
}
