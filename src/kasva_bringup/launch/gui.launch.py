"""
Görev arayüzünü tek başına açar; robot çalışırken pencere kapandıysa yeniden bağlanır.

    ros2 launch kasva_bringup gui.launch.py
"""

from pathlib import Path

from ament_index_python.packages import get_package_share_directory
from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument
from launch.substitutions import LaunchConfiguration
from launch_ros.actions import Node


def generate_launch_description():
    # Kısayolun gösterdiği asıl klasör: --symlink-install ile bu src/ içindedir ve
    # arayüzde yapılan kayıtlar repoda kalır
    example = Path(get_package_share_directory('kasva_bringup'), 'sites', 'depo', 'site.yaml')

    return LaunchDescription([
        DeclareLaunchArgument(
            'sites_dir', default_value=str(example.resolve().parents[1]),
            description='Depoların klasörü'),
        DeclareLaunchArgument(
            'site', default_value='', description='Açılacak depo; boşsa robotun bulunduğu'),
        Node(
            package='kasva_gui',
            executable='mission_gui',
            output='screen',
            parameters=[{
                'sites_dir': LaunchConfiguration('sites_dir'),
                'site': LaunchConfiguration('site'),
            }],
        ),
    ])
