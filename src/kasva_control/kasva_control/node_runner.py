"""Düğümleri çalıştırır ve kapanırken robotu durdurur."""

import signal
import threading

import rclpy
from rclpy.executors import SingleThreadedExecutor
from rclpy.signals import SignalHandlerOptions


def run(node_class):
    """
    Düğümü Ctrl+C gelene kadar çalıştırır, sonra node.stop() çağırır.

    rclpy kendi sinyal işleyicisinde bağlantıyı hemen kapatır ve son dur komutu
    yayınlanamaz. Bu yüzden sinyalde yalnızca not alıp döngüden çıkıyoruz.
    """
    rclpy.init(signal_handler_options=SignalHandlerOptions.NO)
    stopping = threading.Event()
    for number in (signal.SIGINT, signal.SIGTERM):
        signal.signal(number, lambda *_: stopping.set())
    node = node_class()
    executor = SingleThreadedExecutor()
    executor.add_node(node)
    try:
        while rclpy.ok() and not stopping.is_set():
            executor.spin_once(timeout_sec=0.2)
    finally:
        node.stop()
        executor.shutdown()
        node.destroy_node()
        rclpy.try_shutdown()
