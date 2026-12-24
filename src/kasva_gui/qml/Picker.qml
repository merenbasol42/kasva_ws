import QtQuick
import QtQuick.Controls.Basic
import "."

ComboBox {
    id: control
    property string placeholder: ""
    implicitHeight: 32
    font.pixelSize: 13

    contentItem: Text {
        leftPadding: 9; rightPadding: 22
        text: control.currentIndex < 0 ? control.placeholder : control.displayText
        font: control.font
        color: control.currentIndex < 0 ? Theme.bad : Theme.ink
        elide: Text.ElideRight
        verticalAlignment: Text.AlignVCenter
    }
    indicator: Text {
        x: control.width - width - 9
        anchors.verticalCenter: parent.verticalCenter
        text: "▾"; color: Theme.muted; font.pixelSize: 12
    }
    background: Rectangle {
        radius: 5
        color: control.hovered ? Theme.hover : Theme.surface
        border.color: control.visualFocus ? Theme.accent : Theme.line
    }
    delegate: ItemDelegate {
        required property string modelData
        required property int index
        width: control.width
        height: 32
        text: modelData
        font.pixelSize: 13
        highlighted: control.highlightedIndex === index
    }
}
