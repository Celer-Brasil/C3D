cmake_minimum_required(VERSION 3.20)
project(C3D VERSION 0.1.0 LANGUAGES CXX)

# Configure C3D_BG_WIDTH/HEIGHT, C3D_VERTEX_RGB etc. on the consuming target.
# Each program includes engine.cpp (or host.h) in exactly one translation unit.
add_library(c3d INTERFACE)
add_library(C3D::c3d ALIAS c3d)
target_include_directories(c3d INTERFACE "${CMAKE_CURRENT_SOURCE_DIR}")
target_compile_features(c3d INTERFACE cxx_std_17)

if(NOT CMAKE_SOURCE_DIR STREQUAL CMAKE_CURRENT_SOURCE_DIR)
    return()
endif()

find_package(Python3 REQUIRED COMPONENTS Interpreter)
set(assets "${CMAKE_CURRENT_BINARY_DIR}/orbit")
add_custom_command(OUTPUT "${assets}/models.bin" "${assets}/models.js"
    COMMAND "${Python3_EXECUTABLE}" "${CMAKE_CURRENT_SOURCE_DIR}/examples/orbit/models.py" "${assets}"
    DEPENDS examples/orbit/models.py modelkit.py VERBATIM)
add_custom_target(orbit_assets DEPENDS "${assets}/models.bin" "${assets}/models.js")

add_executable(c3d_orbit test_livre.cpp)
target_link_libraries(c3d_orbit PRIVATE C3D::c3d)
add_dependencies(c3d_orbit orbit_assets)

include(CTest)
if(BUILD_TESTING)
    find_program(NODE_EXECUTABLE node)
    if(NOT NODE_EXECUTABLE)
        message(FATAL_ERROR "Node.js is required for the binding tests (or set BUILD_TESTING=OFF)")
    endif()
    add_test(NAME orbit COMMAND c3d_orbit "${assets}")
    add_test(NAME assets COMMAND "${Python3_EXECUTABLE}" "${CMAKE_CURRENT_SOURCE_DIR}/tests/assets.py")
    add_test(NAME bindings COMMAND "${NODE_EXECUTABLE}" "${CMAKE_CURRENT_SOURCE_DIR}/tests/bindings.js"
             "${assets}" "${PROJECT_VERSION}")
    add_executable(c3d_room tests/room.cpp)
    target_link_libraries(c3d_room PRIVATE C3D::c3d)
    add_test(NAME room COMMAND "${Python3_EXECUTABLE}" "${CMAKE_CURRENT_SOURCE_DIR}/tests/room.py"
             "$<TARGET_FILE:c3d_room>" "${assets}/models.bin")
endif()
