import os

from ament_index_python.packages import get_package_share_directory
from launch import LaunchDescription
from launch_ros.actions import Node


def generate_launch_description():
    pkg = get_package_share_directory('colmibot_model')
    urdf_file = os.path.join(pkg, 'urdf', 'CLM-EnsambleColmibot.urdf')
    rviz_file = os.path.join(pkg, 'rviz', 'urdf.rviz')

    with open(urdf_file, 'r') as f:
        robot_description = f.read()

    return LaunchDescription([
        # Sliders para mover las ruedas y el brazo
        Node(package='joint_state_publisher_gui',
             executable='joint_state_publisher_gui'),
        # Publica el URDF y el TF de los eslabones
        Node(package='robot_state_publisher',
             executable='robot_state_publisher', output='screen',
             parameters=[{'robot_description': robot_description}]),
        Node(package='rviz2', executable='rviz2', output='screen',
             arguments=['-d', rviz_file]),
    ])