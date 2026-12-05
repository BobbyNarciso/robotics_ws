import os

from ament_index_python.packages import get_package_share_directory
from launch import LaunchDescription
from launch_ros.actions import Node


def generate_launch_description():
    pkg = get_package_share_directory('kalman')
    ekf_config = os.path.join(pkg, 'config', 'ekf.yaml')

    return LaunchDescription([
        # Le pone covarianzas a /odom y publica /odom_cov
        Node(
            package='kalman',
            executable='odom_covarianza',
            name='odom_covarianza',
            parameters=[{'use_sim_time': True}],
            output='screen'),

        # Filtro de Kalman extendido (robot_localization)
        Node(
            package='robot_localization',
            executable='ekf_node',
            name='ekf_filter_node',
            parameters=[ekf_config, {'use_sim_time': True}],
            output='screen'),
    ])