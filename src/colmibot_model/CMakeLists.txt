cmake_minimum_required(VERSION 3.8)
project(colmibot_model)

find_package(ament_cmake REQUIRED)

install(DIRECTORY urdf meshes launch config rviz DESTINATION share/${PROJECT_NAME})
install(FILES colmibot_world.sdf DESTINATION share/${PROJECT_NAME})

ament_package()