"""Görev yürütücünün harita tararken neyi kabul ettiği. Düğüm gerçek, robot yoktur."""

import json
import os

os.environ['ROS_DOMAIN_ID'] = '95'    # açık bir simülasyona bağlanmasın

from geometry_msgs.msg import Twist  # noqa: E402
from kasva_control.mission_runner import MissionRunner  # noqa: E402
from kasva_interfaces.srv import StartMission  # noqa: E402
import pytest  # noqa: E402
import rclpy  # noqa: E402
from std_srvs.srv import SetBool  # noqa: E402


@pytest.fixture
def scanner():
    rclpy.init(args=['--ros-args', '-p', 'scanning:=true'])
    node = MissionRunner()
    yield node
    node.destroy_node()
    rclpy.shutdown()


def test_missions_are_refused_while_scanning(scanner):
    assert scanner.status.scanning is True
    assert json.loads(scanner.status.message)['code'] == 'runner.scanning'
    for site in ('', 'depo'):
        response = scanner.on_start(
            StartMission.Request(site=site, mission='Taşı'), StartMission.Response())
        assert response.success is False
        assert json.loads(response.message)['code'] == 'error.scanning'
    # Tarama çalışırken biterse ret de biter; bu görev yalnızca bulunamaz
    scanner.status.scanning = False
    response = scanner.on_start(StartMission.Request(mission='Taşı'), StartMission.Response())
    assert json.loads(response.message)['code'] != 'error.scanning'


def test_robot_is_driven_and_lifted_while_scanning(scanner):
    sent = []
    scanner.drive = lambda speed, turn: sent.append((speed, turn))
    command = Twist()
    command.linear.x, command.angular.z = 0.3, -0.5
    scanner.on_manual_drive(command)
    assert sent == [(0.3, -0.5)]
    scanner.lift = 0.0
    assert scanner.on_manual_lift(SetBool.Request(data=True), SetBool.Response()).success
