"""
Simülasyonu engelli alanla (ya da world:=warehouse ile depoyla) açar, Nav2 ile hedefe gider.

Harita verilmezse SLAM Toolbox haritayı sürüş sırasında çıkarır:

    ros2 launch kasva_bringup navigate.launch.py

Kayıtlı harita verilirse robot AMCL ile o haritada konumlanır:

    ros2 launch kasva_bringup navigate.launch.py map:=harita.yaml
"""

from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument, GroupAction, IncludeLaunchDescription
from launch.conditions import IfCondition
from launch.launch_description_sources import PythonLaunchDescriptionSource
from launch.substitutions import (
    EqualsSubstitution, LaunchConfiguration, NotEqualsSubstitution, PathJoinSubstitution)
from launch_ros.actions import Node
from launch_ros.substitutions import FindPackageShare


def generate_launch_description():
    share = FindPackageShare('kasva_bringup')
    map_file = LaunchConfiguration('map')
    params = [PathJoinSubstitution([share, 'config', 'nav2.yaml']), {'use_sim_time': True}]

    def nav2_node(package, executable, **kwargs):
        return Node(package=package, executable=executable, name=executable,
                    output='screen', **{'parameters': params, **kwargs})

    def lifecycle_manager(name, node_names):
        """Düğümleri sırayla etkinleştirir, biri çökerse hepsini durdurur."""
        return Node(package='nav2_lifecycle_manager', executable='lifecycle_manager',
                    name=name, output='screen',
                    parameters=[{'use_sim_time': True, 'autostart': True,
                                 'node_names': node_names}])

    return LaunchDescription([
        DeclareLaunchArgument(
            'world', default_value='obstacles', choices=['obstacles', 'warehouse'],
            description='Gazebo dünyası'),
        DeclareLaunchArgument(
            'map', default_value='',
            description='Kayıtlı haritanın .yaml dosyası; boşsa SLAM ile harita çıkarılır'),
        DeclareLaunchArgument('headless', default_value='false'),
        DeclareLaunchArgument('rviz', default_value='true'),
        IncludeLaunchDescription(
            PythonLaunchDescriptionSource(
                PathJoinSubstitution([share, 'launch', 'sim.launch.py'])),
            launch_arguments={
                'world': LaunchConfiguration('world'),
                'track': 'none',
                'headless': LaunchConfiguration('headless'),
                'rviz': LaunchConfiguration('rviz'),
                'rviz_config': 'navigate.rviz',
            }.items(),
        ),

        # Konum: map -> odom dönüşümünü SLAM Toolbox ya da AMCL yayınlar
        IncludeLaunchDescription(
            PythonLaunchDescriptionSource(PathJoinSubstitution(
                [FindPackageShare('slam_toolbox'), 'launch', 'online_async_launch.py'])),
            launch_arguments={
                'slam_params_file': PathJoinSubstitution([share, 'config', 'slam.yaml']),
                'use_sim_time': 'true',
            }.items(),
            condition=IfCondition(EqualsSubstitution(map_file, '')),
        ),
        GroupAction(
            condition=IfCondition(NotEqualsSubstitution(map_file, '')),
            actions=[
                nav2_node('nav2_map_server', 'map_server',
                          parameters=params + [{'yaml_filename': map_file}]),
                nav2_node('nav2_amcl', 'amcl'),
                lifecycle_manager('lifecycle_manager_localization', ['map_server', 'amcl']),
            ],
        ),

        # Navigasyon
        nav2_node('nav2_planner', 'planner_server'),
        nav2_node('nav2_controller', 'controller_server'),
        nav2_node('nav2_behaviors', 'behavior_server'),
        nav2_node('nav2_bt_navigator', 'bt_navigator'),
        lifecycle_manager(
            'lifecycle_manager_navigation',
            ['planner_server', 'controller_server', 'behavior_server', 'bt_navigator']),
    ])
