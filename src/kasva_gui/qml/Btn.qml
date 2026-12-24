import QtQuick
import QtQuick.Controls.Basic
import "."

Button {
    id: control
    // "plain", "primary", "danger" ya da "flat"
    property string kind: "plain"
    property string hint: ""
    readonly property bool solid: kind === "primary" || kind === "danger"

    implicitHeight: 32
    leftPadding: 12; rightPadding: 12
    font.pixelSize: 13
    opacity: enabled ? 1 : 0.4

    ToolTip.visible: hint !== "" && hovered
    ToolTip.text: hint
    ToolTip.delay: 500
    Accessible.name: hint || text

    contentItem: Text {
        text: control.text
        font: control.font
        color: control.solid ? "white" : Theme.ink
        horizontalAlignment: Text.AlignHCenter
        verticalAlignment: Text.AlignVCenter
    }
    background: Rectangle {
        radius: 5
        color: {
            const base = control.kind === "primary" ? Theme.accent
                       : control.kind === "danger" ? Theme.bad : Theme.surface
            if (control.solid)
                return control.down ? Qt.darker(base, 1.25) : control.hovered ? Qt.darker(base, 1.1) : base
            return control.checked || control.down ? Theme.line : control.hovered ? Theme.hover
                 : control.kind === "flat" ? "transparent" : base
        }
        border.width: control.kind === "plain" || control.visualFocus ? 1 : 0
        border.color: control.visualFocus ? Theme.accent : Theme.line
    }
}
