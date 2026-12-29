cmake_minimum_required(VERSION 3.20)
project(C3D VERSION 0.9.0 LANGUAGES CXX)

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
    add_executable(c3d_controls tests/controls.cpp)
    target_link_libraries(c3d_controls PRIVATE C3D::c3d)
    add_dependencies(c3d_controls orbit_assets)
    add_test(NAME controls COMMAND c3d_controls "${assets}/models.bin")
    add_executable(c3d_shaders tests/shaders.cpp)
    target_link_libraries(c3d_shaders PRIVATE C3D::c3d)
    add_dependencies(c3d_shaders orbit_assets)
    add_test(NAME shaders COMMAND c3d_shaders "${assets}/models.bin")
    add_executable(c3d_water tests/water.cpp)
    target_link_libraries(c3d_water PRIVATE C3D::c3d)
    add_dependencies(c3d_water orbit_assets)
    add_test(NAME water COMMAND c3d_water "${assets}/models.bin")
    add_test(NAME assets COMMAND "${Python3_EXECUTABLE}" "${CMAKE_CURRENT_SOURCE_DIR}/tests/assets.py")
    add_test(NAME godot COMMAND "${Python3_EXECUTABLE}" "${CMAKE_CURRENT_SOURCE_DIR}/tests/godot.py")
    add_executable(c3d_textures tests/textures.cpp)
    target_link_libraries(c3d_textures PRIVATE C3D::c3d)
    add_test(NAME textures COMMAND "${Python3_EXECUTABLE}" "${CMAKE_CURRENT_SOURCE_DIR}/tests/textures.py"
             "$<TARGET_FILE:c3d_textures>")
    set(compact "${CMAKE_CURRENT_BINARY_DIR}/orbit-s31")
    add_custom_command(OUTPUT "${compact}/models.bin" "${compact}/models.js"
        COMMAND "${Python3_EXECUTABLE}" "${CMAKE_CURRENT_SOURCE_DIR}/examples/orbit/models.py" "${compact}" --compact
        DEPENDS examples/orbit/models.py modelkit.py VERBATIM)
    add_custom_target(compact_assets DEPENDS "${compact}/models.bin" "${compact}/models.js")
    add_executable(c3d_fullscreen tests/fullscreen.cpp)
    target_link_libraries(c3d_fullscreen PRIVATE C3D::c3d)
    add_dependencies(c3d_fullscreen compact_assets)
    add_test(NAME fullscreen COMMAND c3d_fullscreen "${compact}/models.bin")
    add_test(NAME bindings COMMAND "${NODE_EXECUTABLE}" "${CMAKE_CURRENT_SOURCE_DIR}/tests/bindings.js"
             "${compact}" "${PROJECT_VERSION}")
    add_executable(c3d_ordered tests/ordered.cpp)
    target_link_libraries(c3d_ordered PRIVATE C3D::c3d)
    add_test(NAME ordered COMMAND c3d_ordered)
    add_executable(c3d_accelerated tests/accelerated.cpp)
    target_link_libraries(c3d_accelerated PRIVATE C3D::c3d)
    add_test(NAME accelerated COMMAND c3d_accelerated)
    add_executable(c3d_room tests/room.cpp)
    target_link_libraries(c3d_room PRIVATE C3D::c3d)
    add_test(NAME room COMMAND "${Python3_EXECUTABLE}" "${CMAKE_CURRENT_SOURCE_DIR}/tests/room.py"
             "$<TARGET_FILE:c3d_room>" "${assets}/models.bin")
endif()
