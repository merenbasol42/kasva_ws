"""Simülasyonu bir pistle açar ve çizgi takibini başlatır."""

from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument, IncludeLaunchDescription
from launch.launch_description_sources import PythonLaunchDescriptionSource
from launch.substitutions import LaunchConfiguration, PathJoinSubstitution
from launch_ros.actions import Node
from launch_ros.substitutions import FindPackageShare


def generate_launch_description():
    share = FindPackageShare('kasva_bringup')

    return LaunchDescription([
        DeclareLaunchArgument(
            'track', default_value='oval', choices=['oval', 'curvy', 'eight'],
            description='Takip edilecek pist'),
        DeclareLaunchArgument('headless', default_value='false'),
        DeclareLaunchArgument('rviz', default_value='true'),
        IncludeLaunchDescription(
            PythonLaunchDescriptionSource(
                PathJoinSubstitution([share, 'launch', 'sim.launch.py'])),
            launch_arguments={
                'world': 'line',
                'track': LaunchConfiguration('track'),
                'headless': LaunchConfiguration('headless'),
                'rviz': LaunchConfiguration('rviz'),
            }.items(),
        ),
        Node(
            package='kasva_control',
            executable='line_follower',
            output='screen',
            parameters=[
                PathJoinSubstitution([share, 'config', 'line_follower.yaml']),
                {'use_sim_time': True},
            ],
        ),
    ])
