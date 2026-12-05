import os

from ament_index_python.packages import get_package_share_directory
from launch import LaunchDescription
from launch.actions import (DeclareLaunchArgument, IncludeLaunchDescription,
                            SetEnvironmentVariable)
from launch.conditions import IfCondition
from launch.launch_description_sources import PythonLaunchDescriptionSource
from launch.substitutions import LaunchConfiguration
from launch_ros.actions import Node


def generate_launch_description():
    pkg = get_package_share_directory('robot_description')
    ros_gz_sim = get_package_share_directory('ros_gz_sim')

    urdf_file = os.path.join(pkg, 'urdf', 'CLM-EnsambleColmibot.urdf')
    world_file = os.path.join(pkg, 'worlds', 'colmibot_world.sdf')
    rviz_file = os.path.join(pkg, 'rviz', 'gazebo.rviz')

    with open(urdf_file, 'r') as f:
        robot_description = f.read()

    rviz_arg = DeclareLaunchArgument(
        'rviz', default_value='true',
        description='Abrir RViz junto con Gazebo')

    # Para que Gazebo encuentre package://robot_description/meshes/...
    resource_path = SetEnvironmentVariable(
        'GZ_SIM_RESOURCE_PATH',
        os.path.dirname(pkg) + os.pathsep + os.environ.get('GZ_SIM_RESOURCE_PATH', ''))

    # 1) Gazebo con nuestro mundo (-r: arranca la simulacion sin pausa)
    gz_sim = IncludeLaunchDescription(
        PythonLaunchDescriptionSource(
            os.path.join(ros_gz_sim, 'launch', 'gz_sim.launch.py')),
        launch_arguments={'gz_args': '-r ' + world_file}.items())

    # 2) Publica el URDF y el TF de los eslabones
    robot_state_publisher = Node(
        package='robot_state_publisher', executable='robot_state_publisher',
        output='screen',
        parameters=[{'robot_description': robot_description,
                     'use_sim_time': True}])

    # 3) Mete el robot en Gazebo
    spawn = Node(
        package='ros_gz_sim', executable='create', output='screen',
        arguments=['-world', 'colmibot_world',
                   '-topic', 'robot_description',
                   '-name', 'CLM-EnsambleColmibot',
                   '-x', '0', '-y', '0', '-z', '0.03'])

    # 4) Puente ROS 2 <-> Gazebo
    #    ]  ROS 2 -> Gazebo      [  Gazebo -> ROS 2
    bridge = Node(
        package='ros_gz_bridge', executable='parameter_bridge', output='screen',
        arguments=[
            '/clock@rosgraph_msgs/msg/Clock[gz.msgs.Clock',
            '/cmd_vel@geometry_msgs/msg/Twist]gz.msgs.Twist',
            '/odom@nav_msgs/msg/Odometry[gz.msgs.Odometry',
            '/tf@tf2_msgs/msg/TFMessage[gz.msgs.Pose_V',
            '/joint_states@sensor_msgs/msg/JointState[gz.msgs.Model',
            # Brazo
            '/brazo/cmd_pos@std_msgs/msg/Float64]gz.msgs.Double',
            # Sensores
            '/imu@sensor_msgs/msg/Imu[gz.msgs.IMU',
            '/camera/image_raw@sensor_msgs/msg/Image[gz.msgs.Image',
            '/camera/camera_info@sensor_msgs/msg/CameraInfo[gz.msgs.CameraInfo',
            '/ir_medio/scan@sensor_msgs/msg/LaserScan[gz.msgs.LaserScan',
            '/ir_der/scan@sensor_msgs/msg/LaserScan[gz.msgs.LaserScan',
            '/ir_izq/scan@sensor_msgs/msg/LaserScan[gz.msgs.LaserScan',
        ])

    # 5) RViz (opcional)
    rviz = Node(
        package='rviz2', executable='rviz2', output='screen',
        arguments=['-d', rviz_file],
        parameters=[{'use_sim_time': True}],
        condition=IfCondition(LaunchConfiguration('rviz')))

    return LaunchDescription([
        rviz_arg, resource_path, gz_sim, robot_state_publisher,
        spawn, bridge, rviz])