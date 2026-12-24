import QtQuick
import QtQuick.Shapes
import "."

// Harita, noktalar, robot ve rota. Metre ile ekran arasındaki çeviri sx/sy ve wx/wy'dedir.
Rectangle {
    id: view
    required property var backend
    property string selected: ""
    property bool adding: false
    readonly property var map: backend.map
    readonly property bool hasMap: map.width !== undefined

    property real zoom: 60      // piksel / metre
    property real originX: 0    // haritanın (0, 0) noktasının ekrandaki yeri
    property real originY: 0
    property bool fitted: true  // kullanıcı kaydırana kadar pencereyle birlikte sığdırılır

    color: Theme.canvas
    clip: true

    function sx(x) { return originX + x * zoom }
    function sy(y) { return originY - y * zoom }
    function wx(x) { return (x - originX) / zoom }
    function wy(y) { return (originY - y) / zoom }

    function fit() {
        if (map.width === undefined || width <= 0 || height <= 0)
            return
        const w = map.width * map.resolution, h = map.height * map.resolution
        zoom = Math.min((width - 40) / w, (height - 110) / h)
        originX = width / 2 - (map.x + w / 2) * zoom
        originY = height / 2 + (map.y + h / 2) * zoom
        fitted = true
    }
    function zoomAt(x, y, factor) {
        const mx = wx(x), my = wy(y)
        zoom = Math.max(8, Math.min(400, zoom * factor))
        originX = x - mx * zoom
        originY = y + my * zoom
        fitted = false
    }
    // Noktanın görevde kaçıncı adımlarda geçtiği: "1 · 4"
    function stepsAt(name) {
        return backend.mission.steps
            .map((step, i) => step.point === name && step.action !== "wait" ? i + 1 : 0)
            .filter(n => n > 0).join(" · ")
    }

    onMapChanged: fit()
    onWidthChanged: if (fitted) fit()
    onHeightChanged: if (fitted) fit()

    Image {
        visible: view.hasMap
        source: view.map.source ?? ""
        x: view.sx(view.map.x ?? 0)
        y: view.sy((view.map.y ?? 0) + (view.map.height ?? 0) * (view.map.resolution ?? 0))
        width: (view.map.width ?? 0) * (view.map.resolution ?? 0) * view.zoom
        height: (view.map.height ?? 0) * (view.map.resolution ?? 0) * view.zoom
        smooth: false
        cache: false
        opacity: 0.78
    }

    MouseArea {
        id: ground
        anchors.fill: parent
        cursorShape: view.adding ? Qt.CrossCursor : pressed ? Qt.ClosedHandCursor : Qt.ArrowCursor
        property real lastX
        property real lastY
        property real startX
        property real startY
        property bool moved: false
        property real ghostYaw: 0

        onPressed: mouse => {
            view.forceActiveFocus()
            lastX = startX = mouse.x
            lastY = startY = mouse.y
            moved = false
            ghostYaw = 0
        }
        onPositionChanged: mouse => {
            if (Math.hypot(mouse.x - startX, mouse.y - startY) > 6)
                moved = true
            if (view.adding) {
                if (moved)
                    ghostYaw = Math.atan2(startY - mouse.y, mouse.x - startX)
            } else if (moved) {
                view.originX += mouse.x - lastX
                view.originY += mouse.y - lastY
                view.fitted = false
            }
            lastX = mouse.x
            lastY = mouse.y
        }
        onReleased: {
            if (view.adding) {
                view.adding = false
                view.selected = view.backend.addPoint(view.wx(startX), view.wy(startY), ghostYaw) || ""
            } else if (!moved) {
                view.selected = ""
            }
        }
        onWheel: wheel => view.zoomAt(wheel.x, wheel.y, Math.pow(1.0015, wheel.angleDelta.y))
    }

    Shape {
        visible: view.backend.path.length > 1
        ShapePath {
            strokeColor: Theme.robot
            strokeWidth: 2.5
            fillColor: "transparent"
            joinStyle: ShapePath.RoundJoin
            PathPolyline {
                path: view.backend.path.map(p => Qt.point(view.sx(p.x), view.sy(p.y)))
            }
        }
    }

    // Eklenmekte olan nokta
    PointShape {
        visible: view.adding && ground.pressed
        x: ground.startX; y: ground.startY
        zoom: view.zoom; yaw: ground.ghostYaw
        active: true
    }

    Repeater {
        model: view.backend.points
        delegate: Item {
            id: point
            required property var modelData
            readonly property string name: modelData.name
            readonly property bool active: view.selected === name
            // Sürüklerken geçici değerler; bırakınca kaydedilir
            property real px: modelData.x
            property real py: modelData.y
            property real yaw: modelData.yaw
            x: view.sx(px); y: view.sy(py)
            z: active ? 1 : 0

            function save() { view.backend.setPoint(name, px, py, yaw) }

            PointShape {
                zoom: view.zoom; yaw: point.yaw; active: point.active
            }
            MouseArea {
                readonly property real size: Math.max(30, Theme.rackLength * view.zoom)
                x: -size / 2; y: -size / 2; width: size; height: size
                enabled: !view.adding
                cursorShape: Qt.PointingHandCursor
                preventStealing: true
                property point grab
                property bool moved: false
                onPressed: mouse => {
                    view.forceActiveFocus()
                    view.selected = point.name
                    const at = mapToItem(view, mouse.x, mouse.y)
                    grab = Qt.point(at.x - point.x, at.y - point.y)
                    moved = false
                }
                onPositionChanged: mouse => {
                    const at = mapToItem(view, mouse.x, mouse.y)
                    const nx = at.x - grab.x, ny = at.y - grab.y
                    // Tıklarken eli titreyenin noktası kaymasın
                    if (!moved && Math.hypot(nx - point.x, ny - point.y) < 6)
                        return
                    moved = true
                    point.px = view.wx(nx)
                    point.py = view.wy(ny)
                }
                onReleased: if (moved) point.save()
            }
            // Yön tutamacı
            Rectangle {
                readonly property real reach: Math.max(44, 0.75 * view.zoom)
                visible: point.active
                width: 16; height: 16; radius: 8
                x: Math.cos(point.yaw) * reach - 8
                y: -Math.sin(point.yaw) * reach - 8
                color: Theme.surface
                border { color: Theme.accent; width: 3 }
                MouseArea {
                    anchors { fill: parent; margins: -6 }
                    cursorShape: Qt.SizeAllCursor
                    preventStealing: true
                    onPositionChanged: mouse => {
                        const at = mapToItem(view, mouse.x, mouse.y)
                        point.yaw = Math.atan2(point.y - at.y, at.x - point.x)
                    }
                    onReleased: point.save()
                }
            }
            Rectangle {
                readonly property string steps: view.stepsAt(point.name)
                anchors.horizontalCenter: parent.left
                y: Math.max(Theme.rackWidth * view.zoom / 2, 14) + 5
                width: label.width + 14; height: label.height + 6
                radius: 4
                color: point.active ? Theme.accent : Theme.surface
                border.color: point.active ? Theme.accent : Theme.line
                Row {
                    id: label
                    anchors.centerIn: parent
                    spacing: 6
                    Text {
                        text: point.name; font.pixelSize: 12
                        color: point.active ? "white" : Theme.ink
                    }
                    Text {
                        visible: text !== ""
                        text: parent.parent.steps
                        font { pixelSize: 12; bold: true }
                        color: point.active ? "white" : Theme.accent
                    }
                }
            }
        }
    }

    // Robot
    Item {
        visible: view.backend.robot.known && view.backend.siteName === view.backend.status.site
        x: view.sx(view.backend.robot.x); y: view.sy(view.backend.robot.y)
        rotation: -view.backend.robot.yaw * 180 / Math.PI
        Rectangle {
            visible: view.backend.status.loaded
            anchors.centerIn: parent
            width: Theme.rackLength * view.zoom; height: Theme.rackWidth * view.zoom
            color: "transparent"
            border { color: Theme.robot; width: 2 }
        }
        Rectangle {
            anchors.centerIn: parent
            width: Math.max(14, Theme.robotLength * view.zoom)
            height: Math.max(11, Theme.robotWidth * view.zoom)
            radius: width * 0.14
            color: Theme.robot
            Rectangle {
                anchors { right: parent.right; rightMargin: parent.width * 0.12; verticalCenter: parent.verticalCenter }
                width: Math.max(2, parent.width * 0.09); height: parent.height * 0.6
                radius: 2
                color: "white"
            }
        }
    }
}
