# Gazebo eklentilerimiz: her klasör bir eklentidir, sonunda adı buraya yazılır.
#
#   <ad>/src/*.cpp        eklentinin kendisi
#   <ad>/include/*.hpp    başlıklar; Gazebo'suz mantık buraya yazılırsa hızlıca denenebilir
#   <ad>/test/*.cpp       o mantığın gtest testleri (isteğe bağlı)
#
# SDF'te kullanımı: <plugin filename="kasva_<ad>" name="kasva::Sinif">

find_package(gz_plugin_vendor REQUIRED)
find_package(gz_sim_vendor REQUIRED)
find_package(gz-plugin REQUIRED COMPONENTS register)
find_package(gz-sim REQUIRED)

if(BUILD_TESTING)
  find_package(ament_cmake_gtest REQUIRED)
endif()

# add_gazebo_plugin(<ad> [eklentiye bağlanacak başka kütüphaneler...])
function(add_gazebo_plugin name)
  file(GLOB sources CONFIGURE_DEPENDS ${name}/src/*.cpp)
  add_library(kasva_${name} SHARED ${sources})
  target_include_directories(kasva_${name} PRIVATE ${name}/include)
  target_link_libraries(kasva_${name} PRIVATE gz-plugin::register gz-sim::gz-sim ${ARGN})
  # gazebo.launch.py bu klasörü package.xml'deki gazebo_ros satırından bulur
  install(TARGETS kasva_${name} DESTINATION lib/${PROJECT_NAME}/plugins)

  file(GLOB tests CONFIGURE_DEPENDS ${name}/test/*.cpp)
  if(BUILD_TESTING AND tests)
    ament_add_gtest(test_${name} ${tests})
    target_include_directories(test_${name} PRIVATE ${name}/include)
  endif()
endfunction()

add_gazebo_plugin(patrol)
