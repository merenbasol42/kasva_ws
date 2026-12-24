"""Simülasyonu engelli alanla açar ve hedefler arası devriyeyi başlatır."""

from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument, IncludeLaunchDescription
from launch.launch_description_sources import PythonLaunchDescriptionSource
from launch.substitutions import LaunchConfiguration, PathJoinSubstitution
from launch_ros.actions import Node
from launch_ros.substitutions import FindPackageShare


def generate_launch_description():
    share = FindPackageShare('kasva_bringup')

    return LaunchDescription([
        DeclareLaunchArgument('headless', default_value='false'),
        DeclareLaunchArgument('rviz', default_value='true'),
        IncludeLaunchDescription(
            PythonLaunchDescriptionSource(
                PathJoinSubstitution([share, 'launch', 'sim.launch.py'])),
            launch_arguments={
                'world': 'obstacles',
                'track': 'none',
                'headless': LaunchConfiguration('headless'),
                'rviz': LaunchConfiguration('rviz'),
            }.items(),
        ),
        Node(
            package='kasva_control',
            executable='obstacle_avoider',
            output='screen',
            parameters=[
                PathJoinSubstitution([share, 'config', 'obstacle_avoider.yaml']),
                {'use_sim_time': True},
            ],
        ),
    ])
