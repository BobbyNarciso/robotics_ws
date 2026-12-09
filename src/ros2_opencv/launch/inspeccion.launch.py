from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument
from launch.substitutions import LaunchConfiguration
from launch_ros.actions import Node
from launch_ros.parameter_descriptions import ParameterValue

def generate_launch_description():
    use_sim_time = LaunchConfiguration('use_sim_time')
    camera_topic = LaunchConfiguration('camera_topic')
    sim_time = ParameterValue(use_sim_time, value_type=bool)
    
    return LaunchDescription([

        #GAzego: use sim_time true y la camara simulada
        #Robot real: use_sim_time:=false camera_topic:=topic_camera_image
        DeclareLaunchArgument('use_sim_time', default_value='true', description='Use simulation time'),
        DeclareLaunchArgument('camera_topic', default_value='/camera/image_raw'),


        Node(
            package='ros2_opencv',
            executable='selector_cmd_vel',
            name='selector_cmd_vel',
            parameters=[{'use_sim_time': sim_time}],
            output='screen'
        ),

        Node(
            package='ros2_opencv',
            executable='subscriber_node_line_detector',
            name='line_detector',
            parameters=[{'use_sim_time': sim_time}],
            remappings=[('topic_camera_image', camera_topic)],
            output='screen'
        ),

        #Node(
        #    package='ros2_opencv',
        #    executable='supervisor_gui',
        #    name='supervisor_gui',
        #    remappings=[('topic_camera_image', camera_topic)],
        #    parameters=[{'use_sim_time': use_sim_time}],
        #),

       #Nodo de supervicion para pruebas antes del GUI
        # Node(
        #     package='ros2_opencv',
        #     executable='supervisor',
        #     name='supervisor',
        #     prefix='xterm -e', #Abre otra terminal para el supervisor
        #     output='screen'
        # )

        Node(
            package='ros2_opencv',
            executable='publisher_node',
            name='publisher_node',
            parameters=[{'use_sim_time': sim_time}],
            output='screen'
        )

    ])