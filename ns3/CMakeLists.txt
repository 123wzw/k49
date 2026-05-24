cmake_minimum_required(VERSION 3.10)
project(v2x-nr-sim)

set(CMAKE_CXX_STANDARD 17)
set(CMAKE_CXX_STANDARD_REQUIRED ON)

if(NOT DEFINED NS3_INSTALL_PATH)
    set(NS3_INSTALL_PATH "$ENV{HOME}/ns-allinone-3.40/ns-3.40")
endif()

include_directories(
    ${NS3_INSTALL_PATH}/build
    ${NS3_INSTALL_PATH}/src
    ${NS3_INSTALL_PATH}/contrib
)

link_directories(${NS3_INSTALL_PATH}/build/lib)

add_executable(v2x-lte-sim v2x-lte-sim.cc)

target_link_libraries(v2x-lte-sim
    ns3-core
    ns3-network
    ns3-internet
    ns3-applications
    ns3-point-to-point
    ns3-wifi
    ns3-mobility
    ns3-lte
    ns3-config-store
    ns3-flow-monitor
    ns3-internet-apps
    ns3-buildings
    ns3-propagation
    ns3-spectrum
)

add_executable(v2x-nr-sim v2x-nr-sim.cc)

target_link_libraries(v2x-nr-sim
    ns3-core
    ns3-network
    ns3-internet
    ns3-applications
    ns3-point-to-point
    ns3-wifi
    ns3-mobility
    ns3-lte
    ns3-config-store
    ns3-flow-monitor
    ns3-internet-apps
    ns3-buildings
    ns3-propagation
    ns3-spectrum
    ns3-nr
)
