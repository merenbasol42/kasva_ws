import QtQuick
import QtQuick.Controls.Basic
import "."

TextField {
    id: control
    implicitHeight: 32
    leftPadding: 9; rightPadding: 9
    font.pixelSize: 13
    color: Theme.ink
    selectByMouse: true
    onAccepted: focus = false
    background: Rectangle {
        radius: 5
        color: control.enabled ? Theme.surface : Theme.hover
        border.color: control.activeFocus ? Theme.accent : Theme.line
    }

    // Türkçe klavyede ondalık virgülle yazılır
    function number() { return Number(text.trim().replace(",", ".")) }
    function numberIsValid() { return text.trim() !== "" && isFinite(number()) }
}
