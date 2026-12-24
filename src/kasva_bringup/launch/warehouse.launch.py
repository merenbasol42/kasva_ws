"""
Depoyu açar; robot yük rafını alır, haritada yolunu bulup bırakma yerine götürür.

    ros2 launch kasva_bringup warehouse.launch.py
    ros2 launch kasva_bringup warehouse.launch.py loop:=true
"""

from pathlib import Path

from ament_index_python.packages import get_package_share_directory
from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument, IncludeLaunchDescription
from launch.launch_description_sources import PythonLaunchDescriptionSource
from launch.substitutions import LaunchConfiguration
from launch_ros.actions import Node
from launch_ros.parameter_descriptions import ParameterValue
import yaml


def generate_launch_description():
    share = Path(get_package_share_directory('kasva_bringup'))
    gazebo_share = Path(get_package_share_directory('kasva_gazebo'))
    config = share / 'config' / 'warehouse.yaml'
    x, y, yaw = yaml.safe_load(
        config.read_text())['load_carrier']['ros__parameters']['pickup']

    return LaunchDescription([
        DeclareLaunchArgument(
            'map', default_value=str(share / 'maps' / 'depo.yaml'),
            description='Deponun haritası (.yaml)'),
        DeclareLaunchArgument(
            'loop', default_value='false', choices=['true', 'false'],
            description='Rafı iki yer arasında sürekli taşı'),
        DeclareLaunchArgument('headless', default_value='false'),
        DeclareLaunchArgument('rviz', default_value='true'),
        IncludeLaunchDescription(
            PythonLaunchDescriptionSource(str(share / 'launch' / 'navigate.launch.py')),
            launch_arguments={
                'world': 'warehouse',
                'map': LaunchConfiguration('map'),
                'headless': LaunchConfiguration('headless'),
                'rviz': LaunchConfiguration('rviz'),
            }.items(),
        ),
        Node(
            package='ros_gz_sim',
            executable='create',
            name='spawn_rack',
            arguments=['-file', str(gazebo_share / 'models' / 'load_rack' / 'model.sdf'),
                       '-name', 'load_rack',
                       '-x', str(x), '-y', str(y), '-z', '0.005', '-Y', str(yaw)],
        ),
        Node(
            package='kasva_control',
            executable='load_carrier',
            output='screen',
            parameters=[str(config), {
                'use_sim_time': True,
                'loop': ParameterValue(LaunchConfiguration('loop'), value_type=bool),
            }],
        ),
    ])
