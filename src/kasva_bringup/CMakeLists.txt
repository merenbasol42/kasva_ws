cmake_minimum_required(VERSION 3.8)
project(kasva_bringup)

find_package(ament_cmake REQUIRED)

install(
  DIRECTORY config launch rviz sites
  DESTINATION share/${PROJECT_NAME}
)

ament_package()
