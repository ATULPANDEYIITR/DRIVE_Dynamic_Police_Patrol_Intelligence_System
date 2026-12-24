cmake_minimum_required(VERSION 3.20)
project(DRIVE_National_Patrol_Intelligence_Simulator VERSION 1.0.0 LANGUAGES CXX)

add_executable(drive_core_check main.cpp)
target_compile_features(drive_core_check PRIVATE cxx_std_17)
set_target_properties(drive_core_check PROPERTIES CXX_EXTENSIONS OFF)
if(MSVC)
    target_compile_options(drive_core_check PRIVATE /W4 /permissive-)
else()
    target_compile_options(drive_core_check PRIVATE -Wall -Wextra -Wpedantic -Wconversion)
endif()

enable_testing()
add_test(NAME drive_cpp_core_validation COMMAND drive_core_check)
