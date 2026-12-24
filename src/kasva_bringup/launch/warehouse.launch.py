"""
Depoyu ve görev arayüzünü açar. Görevler arayüzde hazırlanıp oynatılır.

    ros2 launch kasva_bringup warehouse.launch.py
    ros2 launch kasva_bringup warehouse.launch.py gui:=false mission:="Git gel"
"""

from pathlib import Path

from ament_index_python.packages import get_package_share_directory
from kasva_control.missions import list_sites, Site, SiteError
from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument, IncludeLaunchDescription, OpaqueFunction
from launch.conditions import IfCondition
from launch.launch_description_sources import PythonLaunchDescriptionSource
from launch.substitutions import LaunchConfiguration
from launch_ros.actions import Node
from launch_ros.parameter_descriptions import ParameterValue

SHARE = Path(get_package_share_directory('kasva_bringup'))


def start(context):
    def argument(name):
        return LaunchConfiguration(name).perform(context)

    sites_dir = Path(argument('sites_dir')).expanduser().resolve()
    try:
        site = Site(sites_dir, argument('site'))
    except SiteError as error:
        raise RuntimeError(
            f"Depo açılamadı: {error}. Klasördeki depolar: {', '.join(list_sites(sites_dir))}"
        ) from error
    rack_model = Path(
        get_package_share_directory('kasva_gazebo'), 'models', 'load_rack', 'model.sdf')

    racks = [
        Node(
            package='ros_gz_sim',
            executable='create',
            name=f'spawn_rack_{index}',
            arguments=['-file', str(rack_model), '-name', f'load_rack_{index}',
                       '-x', str(x), '-y', str(y), '-z', '0.005', '-Y', str(yaw)],
        ) for index, (x, y, yaw) in enumerate(site.simulation.get('racks', []), 1)]

    return [
        IncludeLaunchDescription(
            PythonLaunchDescriptionSource(str(SHARE / 'launch' / 'navigate.launch.py')),
            launch_arguments={
                'world': argument('world') or site.simulation.get('world', 'warehouse'),
                'map': str(site.map_file),
                'headless': argument('headless'),
                'rviz': argument('rviz'),
            }.items(),
        ),
        *racks,
        Node(
            package='kasva_control',
            executable='mission_runner',
            output='screen',
            parameters=[str(SHARE / 'config' / 'warehouse.yaml'), {
                'use_sim_time': True,
                'sites_dir': str(sites_dir),
                'site': site.name,
                # Yalnızca rakamdan oluşan ad da metin kalsın
                'mission': ParameterValue(argument('mission'), value_type=str),
                'loop': argument('loop') == 'true',
            }],
        ),
        IncludeLaunchDescription(
            PythonLaunchDescriptionSource(str(SHARE / 'launch' / 'gui.launch.py')),
            launch_arguments={'sites_dir': str(sites_dir), 'site': site.name}.items(),
            condition=IfCondition(LaunchConfiguration('gui')),
        ),
    ]


def generate_launch_description():
    # --symlink-install ile kısayolun aslı src/ içindedir: kayıtlar repoda kalır
    example = (SHARE / 'sites' / 'depo' / 'site.yaml').resolve()

    return LaunchDescription([
        DeclareLaunchArgument(
            'sites_dir', default_value=str(example.parents[1]),
            description='Depoların klasörü'),
        DeclareLaunchArgument('site', default_value='depo', description='Açılacak depo'),
        DeclareLaunchArgument(
            'world', default_value='',
            description='Gazebo dünyası; boşsa deponun site.yaml dosyasındaki'),
        DeclareLaunchArgument(
            'mission', default_value='', description='Açılınca hemen başlatılacak görev'),
        DeclareLaunchArgument(
            'loop', default_value='false', choices=['true', 'false'],
            description='mission ile verilen görevi döngüde çalıştır'),
        DeclareLaunchArgument(
            'gui', default_value='true', choices=['true', 'false'],
            description='Görev arayüzünü aç'),
        DeclareLaunchArgument('headless', default_value='false'),
        DeclareLaunchArgument('rviz', default_value='false'),
        OpaqueFunction(function=start),
    ])
