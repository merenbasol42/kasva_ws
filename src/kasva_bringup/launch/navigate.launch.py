"""
Simülasyonu açar, Nav2 ile hedefe gider. Görev yürütme ve web arayüzü içermez.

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
    IfElseSubstitution, LaunchConfiguration, NotEqualsSubstitution, NotSubstitution,
    OrSubstitution, PathJoinSubstitution)
from launch_ros.actions import Node
from launch_ros.parameter_descriptions import ParameterValue
from launch_ros.substitutions import FindPackageShare


def generate_launch_description():
    share = FindPackageShare('kasva_bringup')
    map_file = LaunchConfiguration('map')
    has_map = NotEqualsSubstitution(map_file, '')
    switchable = LaunchConfiguration('switchable')
    params = [PathJoinSubstitution([share, 'config', 'nav2.yaml']), {'use_sim_time': True}]

    def nav2_node(package, executable, **kwargs):
        return Node(package=package, executable=executable, name=executable,
                    output='screen', **{'parameters': params, **kwargs})

    def lifecycle_manager(name, node_names, autostart=True):
        """Düğümleri sırayla etkinleştirir, biri çökerse hepsini durdurur."""
        return Node(package='nav2_lifecycle_manager', executable='lifecycle_manager',
                    name=name, output='screen',
                    parameters=[{'use_sim_time': True,
                                 'autostart': ParameterValue(autostart, value_type=bool),
                                 'node_names': node_names}])

    return LaunchDescription([
        DeclareLaunchArgument(
            'world', default_value='warehouse',
            description='Gazebo dünyası: kasva_simulate/worlds içindeki dosyanın uzantısız adı'),
        DeclareLaunchArgument(
            'map', default_value='',
            description='Kayıtlı haritanın .yaml dosyası; boşsa SLAM ile harita çıkarılır'),
        DeclareLaunchArgument(
            'switchable', default_value='false', choices=['true', 'false'],
            description='Kayıtlı haritayla SLAM arasında çalışırken geçilebilsin: ikisinin de '
                        'düğümleri açılır, kullanılmayan boşta bekler'),
        DeclareLaunchArgument('headless', default_value='false'),
        DeclareLaunchArgument('rviz', default_value='true'),
        DeclareLaunchArgument('nvidia', default_value='false'),
        IncludeLaunchDescription(
            PythonLaunchDescriptionSource(
                PathJoinSubstitution(
                    [FindPackageShare('kasva_simulate'), 'launch', 'gazebo.launch.py'])),
            launch_arguments={
                'world': LaunchConfiguration('world'),
                'headless': LaunchConfiguration('headless'),
                'rviz': LaunchConfiguration('rviz'),
                'nvidia': LaunchConfiguration('nvidia'),
                'rviz_config': PathJoinSubstitution([share, 'rviz', 'navigate.rviz']),
            }.items(),
        ),

        # Konum: map -> odom dönüşümünü AMCL ya da SLAM Toolbox yayınlar, ikisi birden değil
        GroupAction(
            condition=IfCondition(OrSubstitution(has_map, switchable)),
            actions=[
                nav2_node('nav2_map_server', 'map_server',
                          parameters=params + [{'yaml_filename': map_file}]),
                nav2_node('nav2_amcl', 'amcl'),
                lifecycle_manager(
                    'lifecycle_manager_localization', ['map_server', 'amcl'], has_map),
            ],
        ),
        GroupAction(
            condition=IfCondition(OrSubstitution(NotSubstitution(has_map), switchable)),
            actions=[
                Node(package='slam_toolbox', executable='async_slam_toolbox_node',
                     name='slam_toolbox', output='screen',
                     parameters=[PathJoinSubstitution([share, 'config', 'slam.yaml']),
                                 {'use_sim_time': True, 'use_lifecycle_manager': True,
                                  # scan_odom -> odom: kasva_control/localization.py
                                  'odom_frame': IfElseSubstitution(
                                      switchable, 'scan_odom', 'odom')}]),
                lifecycle_manager(
                    'lifecycle_manager_slam', ['slam_toolbox'], NotSubstitution(has_map)),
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
