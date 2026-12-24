"""Düğümleri çalıştırır ve kapanırken robotu durdurur."""

import signal

import rclpy
from rclpy.executors import SingleThreadedExecutor
from rclpy.signals import SignalHandlerOptions


def run(node_class):
    """
    Düğümü Ctrl+C gelene kadar çalıştırır, sonra node.stop() çağırır.

    rclpy kendi sinyal işleyicisinde bağlantıyı hemen kapatır ve son dur komutu
    yayınlanamaz. Bu yüzden sinyalleri Python'a bırakıyoruz.
    """
    rclpy.init(signal_handler_options=SignalHandlerOptions.NO)
    signal.signal(signal.SIGTERM, signal.default_int_handler)
    node = node_class()
    executor = SingleThreadedExecutor()
    executor.add_node(node)
    try:
        while rclpy.ok():
            executor.spin_once(timeout_sec=0.2)
    except KeyboardInterrupt:
        pass
    finally:
        # ros2 launch, Ctrl+C'yi ikinci kez iletir; temizlik yarıda kalmasın
        signal.signal(signal.SIGINT, signal.SIG_IGN)
        signal.signal(signal.SIGTERM, signal.SIG_IGN)
        node.stop()
        executor.shutdown()
        node.destroy_node()
        rclpy.try_shutdown()
