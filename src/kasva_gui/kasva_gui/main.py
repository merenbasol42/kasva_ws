"""Görev arayüzünü açar."""

from pathlib import Path
import signal
import sys

from ament_index_python.packages import get_package_share_directory
from PySide6.QtGui import QGuiApplication
from PySide6.QtQml import QQmlApplicationEngine
from PySide6.QtQuickControls2 import QQuickStyle
import rclpy
from rclpy.signals import SignalHandlerOptions

from .backend import Backend


def main():
    # Sinyalleri Qt'ye bırak: Ctrl+C pencereyi düzgünce kapatsın
    rclpy.init(signal_handler_options=SignalHandlerOptions.NO)
    app = QGuiApplication(sys.argv[:1])
    app.setApplicationName('Kasva')
    QQuickStyle.setStyle('Basic')
    for number in (signal.SIGINT, signal.SIGTERM):
        signal.signal(number, lambda *_: app.quit())

    backend = Backend()
    engine = QQmlApplicationEngine()
    engine.setInitialProperties({'backend': backend})
    engine.load(Path(get_package_share_directory('kasva_gui'), 'qml', 'Main.qml'))
    if not engine.rootObjects():
        sys.exit('Arayüz yüklenemedi')
    backend.start()
    code = app.exec()

    # Pencere backend'den önce silinsin, yoksa QML kapanırken boş nesne okuyor
    del engine
    backend.close()
    rclpy.try_shutdown()
    sys.exit(code)


if __name__ == '__main__':
    main()
