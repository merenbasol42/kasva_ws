"""
Gazebo'yu, robotu, ROS köprüsünü ve RViz'i başlatır. Robotu süren düğüm içermez.

    ros2 launch kasva_bringup sim.launch.py world:=obstacles
    ros2 run teleop_twist_keyboard teleop_twist_keyboard
"""

from launch import LaunchDescription
from launch.actions import (
    DeclareLaunchArgument, IncludeLaunchDescription, SetEnvironmentVariable)
from launch.conditions import IfCondition
from launch.launch_description_sources import PythonLaunchDescriptionSource
from launch.substitutions import (
    Command, EnvironmentVariable, EqualsSubstitution, IfElseSubstitution,
    LaunchConfiguration, NotEqualsSubstitution, PathJoinSubstitution)
from launch_ros.actions import Node
from launch_ros.parameter_descriptions import ParameterValue
from launch_ros.substitutions import FindPackageShare


# Çizimi NVIDIA kartına yönlendiren ortam değişkenleri
NVIDIA_ENV = {
    '__NV_PRIME_RENDER_OFFLOAD': '1',
    '__GLX_VENDOR_LIBRARY_NAME': 'nvidia',    # pencereler: Gazebo arayüzü, RViz
    # Kamera ve lidar EGL ile çizilir; bu olmadan tümleşik kartta kalabilirler
    '__EGL_VENDOR_LIBRARY_FILENAMES': '/usr/share/glvnd/egl_vendor.d/10_nvidia.json',
}


def generate_launch_description():
    gazebo_share = FindPackageShare('kasva_gazebo')
    track = LaunchConfiguration('track')

    world_file = PathJoinSubstitution(
        [gazebo_share, 'worlds', [LaunchConfiguration('world'), '.sdf']])
    track_file = PathJoinSubstitution(
        [gazebo_share, 'models', ['track_', track], 'model.sdf'])
    urdf_file = PathJoinSubstitution(
        [FindPackageShare('kasva_description'), 'urdf', 'kasva.urdf.xacro'])
    headless_args = IfElseSubstitution(
        EqualsSubstitution(LaunchConfiguration('headless'), 'true'),
        '-s --headless-rendering ', '')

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
            'world', default_value='line', choices=['line', 'obstacles', 'warehouse'],
            description='Gazebo dünyası'),
        DeclareLaunchArgument(
            'track', default_value='none', choices=['none', 'oval', 'curvy', 'eight'],
            description='Zemine çizilecek pist'),
        DeclareLaunchArgument(
            'headless', default_value='false', choices=['true', 'false'],
            description='Gazebo penceresini açma'),
        DeclareLaunchArgument(
            'rviz', default_value='true', choices=['true', 'false'],
            description="RViz'i aç"),
        DeclareLaunchArgument(
            'rviz_config', default_value='sim.rviz',
            description='rviz klasöründeki düzen dosyası'),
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
            name='spawn_track',
            arguments=['-file', track_file, '-name', 'track'],
            condition=IfCondition(NotEqualsSubstitution(track, 'none')),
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
                'config_file': PathJoinSubstitution(
                    [gazebo_share, 'config', 'bridge.yaml']),
                'use_sim_time': True,
            }],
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
            arguments=['-d', PathJoinSubstitution(
                [FindPackageShare('kasva_bringup'), 'rviz',
                 LaunchConfiguration('rviz_config')])],
            parameters=[{'use_sim_time': True}],
            condition=IfCondition(LaunchConfiguration('rviz')),
        ),
    ])
