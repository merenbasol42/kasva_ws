import QtQuick
import QtQuick.Shapes
import "."

// Noktanın ölçekli çizimi: raf kadar bir dikdörtgen ve robotun giriş yönü.
// Seçiliyken robotun yanaşacağı yol da kesik çizgiyle görünür.
Item {
    id: shape
    required property real zoom
    required property real yaw
    property bool active: false
    readonly property real length: Math.max(18, Theme.rackLength * zoom)
    readonly property real breadth: Math.max(24, Theme.rackWidth * zoom)

    rotation: -yaw * 180 / Math.PI

    Shape {
        visible: shape.active
        ShapePath {
            strokeColor: Theme.accent
            strokeWidth: 2
            strokeStyle: ShapePath.DashLine
            dashPattern: [3, 3]
            startX: -Theme.approach * shape.zoom; startY: 0
            PathLine { x: -shape.length / 2; y: 0 }
        }
    }
    Rectangle {
        anchors.centerIn: parent
        width: shape.length; height: shape.breadth
        radius: 3
        color: Qt.alpha(Theme.accent, shape.active ? 0.28 : 0.13)
        border { color: Theme.accent; width: shape.active ? 2 : 1 }
    }
    Shape {
        ShapePath {
            strokeColor: Theme.accent
            strokeWidth: 2.5
            fillColor: "transparent"
            capStyle: ShapePath.RoundCap
            joinStyle: ShapePath.RoundJoin
            startX: -shape.length * 0.12; startY: -shape.length * 0.24
            PathLine { x: shape.length * 0.14; y: 0 }
            PathLine { x: -shape.length * 0.12; y: shape.length * 0.24 }
        }
    }
}
