"""Gateway düğümünü çalıştırır."""

import asyncio
import os
from pathlib import Path
import secrets
import signal
import socket
import sys

from ament_index_python.packages import get_package_share_directory
import rclpy
from rclpy.signals import SignalHandlerOptions
from tornado.httpserver import HTTPServer
from tornado.ioloop import PeriodicCallback

from .library import Library
from .ros_link import RosLink
from .server import Gateway


def saved_pin():
    """Bu robotun PIN'i. İlk açılışta üretilir, sonra değişmez."""
    path = Path(os.environ.get('ROS_HOME', Path.home() / '.ros'), 'kasva_gateway_pin')
    if path.is_file() and (pin := path.read_text().strip()):
        return pin
    pin = f'{secrets.randbelow(10 ** 6):06}'
    path.parent.mkdir(parents=True, exist_ok=True)
    path.touch(mode=0o600)
    path.write_text(pin + '\n')
    return pin


def own_address():
    """Robotun ağdaki adresi. Bağlantı kurulmaz, yalnızca çıkış yolu sorulur."""
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
        try:
            probe.connect(('192.0.2.1', 9))
            return probe.getsockname()[0]
        except OSError:
            return 'localhost'


async def serve(link):
    stopping = asyncio.Event()
    for number in (signal.SIGINT, signal.SIGTERM):
        asyncio.get_running_loop().add_signal_handler(number, stopping.set)

    pin = link.pin or saved_pin()
    web = Path(get_package_share_directory('kasva_gateway'), 'web')
    gateway = Gateway(Library(link.sites_dir), link, pin, link.site, web)
    server = HTTPServer(gateway.application(), max_body_size=64 * 1024 * 1024)
    try:
        server.listen(link.port)
    except OSError as error:
        sys.exit(f'{link.port} portu açılamadı: {error.strerror}')
    link.get_logger().info(f'Arayüz: http://{own_address()}:{link.port}  PIN: {pin}')

    link.listen(gateway.on_status, gateway.on_path, gateway.on_map, gateway.on_scan,
                gateway.on_camera)
    timer = PeriodicCallback(gateway.poll, 100)
    timer.start()
    await stopping.wait()
    timer.stop()
    server.stop()
    await server.close_all_connections()


async def run():
    link = RosLink()
    try:
        await serve(link)
    finally:
        link.close()    # döngü kapanmadan: ROS iş parçacığı ona olay aktarıyor


def main():
    # Sinyalleri asyncio alır: bağlantılar düzgünce kapansın
    rclpy.init(signal_handler_options=SignalHandlerOptions.NO)
    try:
        asyncio.run(run())
    finally:
        rclpy.try_shutdown()


if __name__ == '__main__':
    main()
