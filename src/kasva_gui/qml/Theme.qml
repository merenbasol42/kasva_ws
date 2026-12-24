pragma Singleton
import QtQuick

QtObject {
    readonly property color ink: "#1b2430"
    readonly property color muted: "#5f6b78"
    readonly property color line: "#d5dce3"
    readonly property color surface: "#ffffff"
    readonly property color canvas: "#e6eaee"
    readonly property color hover: "#eff3f6"
    readonly property color accent: "#1f5fa8"
    readonly property color robot: "#d9531e"
    readonly property color drop: "#6a4c9c"
    readonly property color good: "#27734a"
    readonly property color warn: "#8a5a00"
    readonly property color bad: "#b3261e"

    // Raf ve robotun gerçek ölçüleri (m), haritada ölçekli çizilir
    readonly property real rackLength: 0.60
    readonly property real rackWidth: 0.84
    readonly property real robotLength: 0.74
    readonly property real robotWidth: 0.55
    readonly property real approach: 1.5

    function actionName(action) {
        return { go: "Git", pick: "Yük al", drop: "Yük bırak", wait: "Bekle" }[action] ?? action
    }
    function actionColor(action) {
        return { go: accent, pick: good, drop: drop }[action] ?? muted
    }
}
