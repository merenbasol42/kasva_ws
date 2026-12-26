"""
Ana simülasyon launch dosyası: Gazebo, Nav2, görev yürütücü ve web arayüzünü açar.
Görevler, gateway'in sunduğu web arayüzünde hazırlanıp oynatılır. Arayüzün adresi ve PIN'i
çıktıya yazılır.

    ros2 launch kasva_bringup simulate.launch.py
    ros2 launch kasva_bringup simulate.launch.py mission:="Git gel"
    ros2 launch kasva_bringup simulate.launch.py logs:=mission_runner,amcl

Yeni harita taramaya arayüzden geçilir. Kayıtlı depo olmadan doğrudan taramayla açmak için:

    ros2 launch kasva_bringup simulate.launch.py scan:=true
"""

from pathlib import Path
import re

from ament_index_python.packages import get_package_share_directory
from kasva_control.missions import list_sites, Site, SiteError
from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument, IncludeLaunchDescription, OpaqueFunction
from launch.conditions import IfCondition
from launch.launch_description_sources import PythonLaunchDescriptionSource
from launch.logging import launch_config
from launch.substitutions import LaunchConfiguration
from launch_ros.actions import Node
from launch_ros.parameter_descriptions import ParameterValue

SHARE = Path(get_package_share_directory('kasva_bringup'))


def show_only(names):
    """Terminalde yalnızca adı verilen programların loglarını ve bütün hataları bırakır."""
    def visible(record):
        # Kaydın adı: amcl-6, amcl-6-stderr. Launch'ın kendi iletilerinde numara yoktur
        program = re.fullmatch(r'(.+)-\d+(-stdout|-stderr)?', record.name)
        text = record.getMessage()
        if '[rcl]' in text and 'localhost_only' in text.lower():
            return False    # ROS_LOCALHOST_ONLY ayarlıysa her düğüm aynı uyarıyı basar
        return (program is None or program[1] in names or record.levelname == 'ERROR'
                or any(level in text for level in ('[ERROR]', '[FATAL]', '[Err]')))

    launch_config.get_screen_handler().addFilter(visible)


def start(context):
    def argument(name):
        return LaunchConfiguration(name).perform(context)

    if argument('logs') != 'all':
        show_only([name.strip() for name in argument('logs').split(',')])

    sites_dir = Path(argument('sites_dir')).expanduser().resolve()
    scanning = argument('scan') == 'true'
    if scanning:
        if argument('mission'):
            raise RuntimeError('Harita taranırken görev başlatılamaz: mission verilmemeli')
        # Harita SLAM ile çıkar. Raf konmaz, yoksa haritaya engel olarak işlenirdi
        name, map_file, simulation = '', '', {}
    else:
        try:
            site = Site(sites_dir, argument('site'))
        except SiteError as error:
            raise RuntimeError(
                f'Depo açılamadı: {error}. '
                f"Klasördeki depolar: {', '.join(list_sites(sites_dir))}") from error
        name, map_file, simulation = site.name, str(site.map_file), site.simulation
    world = argument('world') or simulation.get('world', 'warehouse')
    rack_model = Path(
        get_package_share_directory('kasva_simulate'), 'models', 'load_rack', 'model.sdf')

    racks = [
        Node(
            package='ros_gz_sim',
            executable='create',
            name=f'spawn_rack_{index}',
            arguments=['-file', str(rack_model), '-name', f'load_rack_{index}',
                       '-x', str(x), '-y', str(y), '-z', '0.005', '-Y', str(yaw)],
        ) for index, (x, y, yaw) in enumerate(simulation.get('racks', []), 1)]

    return [
        IncludeLaunchDescription(
            PythonLaunchDescriptionSource(str(SHARE / 'launch' / 'navigate.launch.py')),
            launch_arguments={
                'world': world,
                'map': map_file,
                'switchable': 'true',
                'headless': argument('headless'),
                'rviz': argument('rviz'),
                'nvidia': argument('nvidia'),
            }.items(),
        ),
        *racks,
        Node(
            package='kasva_control',
            executable='mission_runner',
            output='screen',
            parameters=[str(SHARE / 'config' / 'mission_runner.yaml'), {
                'use_sim_time': True,
                'sites_dir': str(sites_dir),
                # Yalnızca rakamdan oluşan ad da metin kalsın
                'site': ParameterValue(name, value_type=str),
                'scanning': scanning,
                'mission': ParameterValue(argument('mission'), value_type=str),
                'loop': argument('loop') == 'true',
            }],
        ),
        Node(
            package='kasva_gateway',
            executable='gateway',
            output='screen',
            parameters=[{
                'sites_dir': str(sites_dir),
                'site': ParameterValue(name, value_type=str),
                'world': world,
                'port': int(argument('port')),
                'pin': ParameterValue(argument('pin'), value_type=str),
            }],
            condition=IfCondition(LaunchConfiguration('gateway')),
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
            'scan', default_value='false', choices=['true', 'false'],
            description='Depo açmak yerine yeni bir harita tara'),
        DeclareLaunchArgument(
            'world', default_value='',
            description='Gazebo dünyası; boşsa deponun site.yaml dosyasındaki, taramada '
                        'warehouse'),
        DeclareLaunchArgument(
            'mission', default_value='', description='Açılınca hemen başlatılacak görev'),
        DeclareLaunchArgument(
            'loop', default_value='false', choices=['true', 'false'],
            description='mission ile verilen görevi döngüde çalıştır'),
        DeclareLaunchArgument(
            'gateway', default_value='true', choices=['true', 'false'],
            description='Web arayüzünü ağa aç'),
        DeclareLaunchArgument('port', default_value='8080', description='Gateway portu'),
        DeclareLaunchArgument(
            'pin', default_value='',
            description='Cihazların gireceği PIN; boşsa robotun kendi ürettiği'),
        DeclareLaunchArgument(
            'logs', default_value='mission_runner,gateway',
            description='Terminalde logu görünecek programlar, virgülle; hepsi için all'),
        DeclareLaunchArgument('headless', default_value='false'),
        DeclareLaunchArgument('rviz', default_value='false'),
        DeclareLaunchArgument('nvidia', default_value='false'),
        OpaqueFunction(function=start),
    ])
