cmake_minimum_required(VERSION 3.24)
project(Androlator VERSION 0.3.0 LANGUAGES CXX)
set(CMAKE_CXX_STANDARD 23)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
find_package(Qt6 6.8 REQUIRED COMPONENTS Quick QuickControls2)
qt_standard_project_setup(REQUIRES 6.8)
qt_add_executable(Androlator WIN32 apps/desktop/main.cpp)
qt_add_resources(Androlator ui PREFIX "/" BASE apps/desktop
    FILES apps/desktop/Main.qml apps/desktop/Logic.js)
target_link_libraries(Androlator PRIVATE Qt6::Quick Qt6::QuickControls2 Xinput9_1_0)
find_program(CARGO cargo REQUIRED)
add_custom_target(backend ALL
  COMMAND ${CARGO} build --release -p androlatord --target-dir "${CMAKE_BINARY_DIR}/rust"
  WORKING_DIRECTORY "${CMAKE_SOURCE_DIR}" VERBATIM)
add_dependencies(Androlator backend)
add_custom_target(runtime ALL
  COMMAND ${CMAKE_COMMAND} -E copy_if_different
    "${CMAKE_BINARY_DIR}/rust/release/androlatord.exe" "$<TARGET_FILE_DIR:Androlator>"
  DEPENDS Androlator VERBATIM)
