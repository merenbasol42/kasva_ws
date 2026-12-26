"""
Gazebo'yu worlds/ içindeki bir dünyayla açar; robotu, ROS köprüsünü ve RViz'i başlatır.
Robotu süren düğüm içermez.

    ros2 launch kasva_simulate gazebo.launch.py world:=warehouse
    ros2 run teleop_twist_keyboard teleop_twist_keyboard
"""

from pathlib import Path

from ament_index_python.packages import get_package_share_directory
from launch import LaunchDescription
from launch.actions import (
    DeclareLaunchArgument, IncludeLaunchDescription, SetEnvironmentVariable)
from launch.conditions import IfCondition
from launch.launch_description_sources import PythonLaunchDescriptionSource
from launch.substitutions import (
    Command, EnvironmentVariable, EqualsSubstitution, IfElseSubstitution,
    LaunchConfiguration, PathJoinSubstitution)
from launch_ros.actions import Node
from launch_ros.parameter_descriptions import ParameterValue
from launch_ros.substitutions import FindPackageShare

SHARE = Path(get_package_share_directory('kasva_simulate'))

# Çizimi NVIDIA kartına yönlendiren ortam değişkenleri
NVIDIA_ENV = {
    '__NV_PRIME_RENDER_OFFLOAD': '1',
    '__GLX_VENDOR_LIBRARY_NAME': 'nvidia',    # pencereler: Gazebo arayüzü, RViz
    # Kamera ve lidar EGL ile çizilir; bu olmadan tümleşik kartta kalabilirler
    '__EGL_VENDOR_LIBRARY_FILENAMES': '/usr/share/glvnd/egl_vendor.d/10_nvidia.json',
}


def generate_launch_description():
    # Listede olmayan ad verilirse launch, bu adları sayan bir hatayla durur
    worlds = sorted(file.stem for file in (SHARE / 'worlds').glob('*.sdf') if file.exists())

    world_file = PathJoinSubstitution(
        [str(SHARE), 'worlds', [LaunchConfiguration('world'), '.sdf']])
    urdf_file = PathJoinSubstitution(
        [FindPackageShare('kasva_description'), 'urdf', 'kasva.urdf.xacro'])
    headless_args = IfElseSubstitution(
        EqualsSubstitution(LaunchConfiguration('headless'), 'true'),
        '-s --headless-rendering ', '')

    # Modellerin (model://) ve eklentilerin yolunu gz_sim.launch.py, package.xml'deki
    # gazebo_ros satırından okur
    gazebo = IncludeLaunchDescription(
        PythonLaunchDescriptionSource(PathJoinSubstitution(
            [FindPackageShare('ros_gz_sim'), 'launch', 'gz_sim.launch.py'])),
        launch_arguments={
            # -r: Play'e basmayı beklemeden başlat
            'gz_args': ['-r -v 2 ', headless_args, world_file],
            'on_exit_shutdown': 'true',
        }.items(),
    )

    return LaunchDescription([
        DeclareLaunchArgument(
            'world', default_value='warehouse', choices=worlds,
            description='Gazebo dünyası: worlds klasöründeki dosyanın uzantısız adı'),
        DeclareLaunchArgument(
            'headless', default_value='false', choices=['true', 'false'],
            description='Gazebo penceresini açma'),
        DeclareLaunchArgument(
            'rviz', default_value='true', choices=['true', 'false'],
            description="RViz'i aç"),
        DeclareLaunchArgument(
            'rviz_config', default_value=str(SHARE / 'rviz' / 'sim.rviz'),
            description='RViz düzen dosyasının yolu'),
        DeclareLaunchArgument(
            'nvidia', default_value='false', choices=['true', 'false'],
            description="Gazebo ve RViz'i NVIDIA ekran kartında çalıştır"),
        *[SetEnvironmentVariable(
            name, value, condition=IfCondition(LaunchConfiguration('nvidia')))
          for name, value in NVIDIA_ENV.items()],
        # Çok ağ arayüzü olan makinelerde (Docker, VPN...) Gazebo'nun iç bağlantıları
        # ara sıra eksik kuruluyor ve robot cmd_vel'e uymuyor. Yalnız yereli kullan.
        SetEnvironmentVariable(
            'GZ_IP', EnvironmentVariable('GZ_IP', default_value='127.0.0.1')),
        gazebo,
        Node(
            package='robot_state_publisher',
            executable='robot_state_publisher',
            parameters=[{
                'robot_description': ParameterValue(
                    Command(['xacro ', urdf_file]), value_type=str),
                'use_sim_time': True,
            }],
        ),
        Node(
            package='ros_gz_sim',
            executable='create',
            name='spawn_robot',
            arguments=['-topic', 'robot_description', '-name', 'kasva', '-z', '0.01'],
        ),
        Node(
            package='ros_gz_bridge',
            executable='parameter_bridge',
            name='gz_bridge',
            parameters=[{
                'config_file': str(SHARE / 'config' / 'bridge.yaml'),
                'use_sim_time': True,
            }],
        ),
        # /scan_raw -> /scan: robotun kendi gövdesine ve taşıdığı rafa çarpan ışınları atar
        Node(
            package='kasva_control',
            executable='scan_filter',
            output='screen',
            parameters=[{'use_sim_time': True}],
        ),
        # Kamera: /camera/image_raw ve onun JPEG hali /camera/image_raw/compressed
        Node(
            package='ros_gz_image',
            executable='image_bridge',
            arguments=['/camera/image_raw'],
            parameters=[{
                'camera.image_raw.compressed.jpeg_quality': 85,
                'use_sim_time': True,
            }],
        ),
        Node(
            package='rviz2',
            executable='rviz2',
            arguments=['-d', LaunchConfiguration('rviz_config')],
            parameters=[{'use_sim_time': True}],
            condition=IfCondition(LaunchConfiguration('rviz')),
        ),
    ])
