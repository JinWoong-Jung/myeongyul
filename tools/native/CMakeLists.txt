cmake_minimum_required(VERSION 3.26)
project(myeongyul_native LANGUAGES CXX)

if(NOT NATIVE_SOURCE OR NOT EXISTS "${NATIVE_SOURCE}")
  message(FATAL_ERROR "Set NATIVE_SOURCE to the generated native bridge source.")
endif()
if(NOT MUJOCO_INCLUDE_DIR OR NOT EXISTS "${MUJOCO_INCLUDE_DIR}/mujoco/mujoco.h")
  message(FATAL_ERROR "Set MUJOCO_INCLUDE_DIR to the MuJoCo Python package include directory.")
endif()
if(NOT NATIVE_NAME OR NOT OUTPUT_DIR)
  message(FATAL_ERROR "Set NATIVE_NAME and OUTPUT_DIR.")
endif()

add_library(myeongyul_native SHARED "${NATIVE_SOURCE}")
target_compile_features(myeongyul_native PRIVATE cxx_std_17)
target_include_directories(myeongyul_native PRIVATE "${MUJOCO_INCLUDE_DIR}")
if(OPENMP_INCLUDE_DIR)
  target_include_directories(myeongyul_native PRIVATE "${OPENMP_INCLUDE_DIR}")
endif()
if(OPENMP_RUNTIME_LIBRARY)
  if(CMAKE_CXX_COMPILER_ID STREQUAL "AppleClang")
    target_compile_options(myeongyul_native PRIVATE -Xpreprocessor -fopenmp)
  else()
    target_compile_options(myeongyul_native PRIVATE -fopenmp)
  endif()
  target_link_libraries(myeongyul_native PRIVATE "${OPENMP_RUNTIME_LIBRARY}")
  if(OPENMP_RUNTIME_DIR)
    set_property(TARGET myeongyul_native APPEND PROPERTY BUILD_RPATH "${OPENMP_RUNTIME_DIR}")
  endif()
else()
  find_package(OpenMP REQUIRED COMPONENTS CXX)
  target_link_libraries(myeongyul_native PRIVATE OpenMP::OpenMP_CXX)
endif()
target_link_libraries(myeongyul_native PRIVATE ${CMAKE_DL_LIBS})
target_compile_options(myeongyul_native PRIVATE $<$<CONFIG:Release>:-O3>)
set_target_properties(myeongyul_native PROPERTIES
  PREFIX ""
  OUTPUT_NAME "${NATIVE_NAME}"
  SUFFIX "${NATIVE_SUFFIX}"
  LIBRARY_OUTPUT_DIRECTORY "${OUTPUT_DIR}"
  RUNTIME_OUTPUT_DIRECTORY "${OUTPUT_DIR}"
  ARCHIVE_OUTPUT_DIRECTORY "${OUTPUT_DIR}"
)
