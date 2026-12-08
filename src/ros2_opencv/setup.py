import os
from glob import glob

from setuptools import find_packages, setup

package_name = 'ros2_opencv'

setup(
    name=package_name,
    version='0.0.0',
    packages=find_packages(exclude=['test']),
    data_files=[
        ('share/ament_index/resource_index/packages',
            ['resource/' + package_name]),
        ('share/' + package_name, ['package.xml']),
                (os.path.join('share', package_name, 'launch'), glob('launch/*.py')),
    ],
    install_requires=['setuptools'],
    zip_safe=True,
    maintainer='daniel',
    maintainer_email='danielsjohn2016@gmail.com',
    description='TODO: Package description',
    license='TODO: License declaration',
    extras_require={
        'test': [
            'pytest',
        ],
    },
    entry_points={
        'console_scripts': ['publisher_node=ros2_opencv.cameraPublisher:main',
        'subscriber_node=ros2_opencv.subscriberImage:main',
        'subscriber_node_line_detector=ros2_opencv.line_detector:main',
        'supervisor = ros2_opencv.supervisor:main',
        'selector_cmd_vel = ros2_opencv.selector_cmd_vel:main',
        'supervisor_gui = ros2_opencv.supervisor_gui:main',
        ],
    },
)
