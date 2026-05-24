#include "ns3/core-module.h"
#include "ns3/network-module.h"
#include "ns3/internet-module.h"
#include "ns3/mobility-module.h"
#include "ns3/lte-module.h"
#include "ns3/applications-module.h"
#include "ns3/point-to-point-module.h"
#include "ns3/config-store-module.h"
#include "ns3/flow-monitor-module.h"
#include "ns3/buildings-module.h"

#include <iomanip>
#include <string>
#include <fstream>
#include <vector>
#include <map>
#include <algorithm>

using namespace ns3;

NS_LOG_COMPONENT_DEFINE ("V2xLteOptimized");

struct SimulationParams {
    uint32_t numUes;
    double simTime;
    double bandwidth;
    bool enableOptimizations;
    bool enableDualConnectivity;
    double ueSpeedMin;
    double ueSpeedMax;
    std::string handoverAlgorithm;
};

struct SliceConfig {
    uint8_t qci;
    std::string name;
    DataRate dataRate;
    double packetInterval;
    uint32_t packetSize;
    uint16_t port;
};

struct HandoverStats {
    uint32_t totalHandovers;
    uint32_t successfulHandovers;
    uint32_t failedHandovers;
    uint32_t pingPongHandovers;
    double handoverDelaySum;
    std::vector<double> handoverTimes;
    std::map<uint32_t, uint32_t> ueHandoverCount;
};

class V2xOptimizedSimulation {
public:
    V2xOptimizedSimulation (SimulationParams params);
    ~V2xOptimizedSimulation ();
    void Run ();
    void ConfigureSlices ();
    void SetupTopology ();
    void SetupMobility ();
    void SetupLteNetwork ();
    void ConfigureHandoverParameters ();
    void SetupApplications ();
    void SetupFlowMonitor ();
    void ConnectHandoverTraces ();
    void ProcessResults ();
    void PrintHandoverStats ();

private:
    void HandoverStart (std::string context, uint64_t imsi, uint16_t cellId, uint16_t rnti);
    void HandoverEndOk (std::string context, uint64_t imsi, uint16_t cellId, uint16_t rnti);
    void HandoverEndError (std::string context, uint64_t imsi, uint16_t cellId, uint16_t rnti);

    SimulationParams m_params;
    NodeContainer m_ueNodes;
    NodeContainer m_enbNodes;
    NodeContainer m_remoteHost;
    NetDeviceContainer m_ueNetDevices;
    NetDeviceContainer m_enbNetDevices;
    Ipv4InterfaceContainer m_ueIpIfaces;
    
    Ptr<LteHelper> m_lteHelper;
    Ptr<PointToPointEpcHelper> m_epcHelper;
    
    std::vector<SliceConfig> m_slices;
    FlowMonitorHelper m_flowmon;
    Ptr<FlowMonitor> m_monitor;
    
    HandoverStats m_handoverStats;
    std::map<uint64_t, double> m_handoverStartTime;
    std::map<uint64_t, uint16_t> m_lastCellId;
    std::map<uint64_t, double> m_lastHandoverTime;
};

V2xOptimizedSimulation::V2xOptimizedSimulation (SimulationParams params)
    : m_params (params) {
    m_slices.clear ();
    m_handoverStats.totalHandovers = 0;
    m_handoverStats.successfulHandovers = 0;
    m_handoverStats.failedHandovers = 0;
    m_handoverStats.pingPongHandovers = 0;
    m_handoverStats.handoverDelaySum = 0;
}

V2xOptimizedSimulation::~V2xOptimizedSimulation () {}

void V2xOptimizedSimulation::ConfigureSlices () {
    SliceConfig embbSlice;
    embbSlice.name = "eMBB";
    embbSlice.qci = 9;
    embbSlice.dataRate = DataRate ("50Mbps");
    embbSlice.packetInterval = 0.02;
    embbSlice.packetSize = 1200;
    embbSlice.port = 8080;
    m_slices.push_back (embbSlice);

    SliceConfig urllcSlice;
    urllcSlice.name = "URLLC";
    urllcSlice.qci = 1;
    urllcSlice.dataRate = DataRate ("1Mbps");
    urllcSlice.packetInterval = 0.001;
    urllcSlice.packetSize = 100;
    urllcSlice.port = 8081;
    m_slices.push_back (urllcSlice);

    NS_LOG_INFO ("Configured " << m_slices.size () << " network slices:");
    for (auto &slice : m_slices) {
        NS_LOG_INFO ("  - " << slice.name << " (QCI: " << (uint32_t)slice.qci 
                      << ", Rate: " << slice.dataRate.GetBitRate () / 1e6 << " Mbps)");
    }
}

void V2xOptimizedSimulation::SetupTopology () {
    NS_LOG_INFO ("Creating nodes...");
    
    m_ueNodes.Create (m_params.numUes);
    m_enbNodes.Create (7);
    m_remoteHost.Create (1);
    
    NS_LOG_INFO ("Created " << m_params.numUes << " UEs, " << m_enbNodes.GetN () << " eNBs, 1 Remote Host");
}

void V2xOptimizedSimulation::SetupMobility () {
    NS_LOG_INFO ("Setting up high-speed mobility...");
    NS_LOG_INFO ("UE Speed Range: " << m_params.ueSpeedMin << " - " << m_params.ueSpeedMax << " m/s");
    NS_LOG_INFO ("(" << m_params.ueSpeedMin * 3.6 << " - " << m_params.ueSpeedMax * 3.6 << " km/h)");
    
    MobilityHelper mobility;
    Ptr<ListPositionAllocator> positionAlloc = CreateObject<ListPositionAllocator> ();
    
    positionAlloc->Add (Vector (500.0, 100.0, 30.0));
    positionAlloc->Add (Vector (850.0, 250.0, 30.0));
    positionAlloc->Add (Vector (500.0, 500.0, 30.0));
    positionAlloc->Add (Vector (150.0, 250.0, 30.0));
    positionAlloc->Add (Vector (150.0, 750.0, 30.0));
    positionAlloc->Add (Vector (500.0, 900.0, 30.0));
    positionAlloc->Add (Vector (850.0, 750.0, 30.0));
    
    mobility.SetPositionAllocator (positionAlloc);
    mobility.SetMobilityModel ("ns3::ConstantPositionMobilityModel");
    mobility.Install (m_enbNodes);
    
    std::vector<Vector> startPositions;
    for (uint32_t i = 0; i < m_params.numUes; ++i) {
        double x = 50.0 + (i * 25.0) % 900.0;
        double y = 50.0 + ((i / 30) * 100.0) % 900.0;
        startPositions.push_back (Vector (x, y, 1.5));
    }
    
    Ptr<ListPositionAllocator> uePositionAlloc = CreateObject<ListPositionAllocator> ();
    for (auto &pos : startPositions) {
        uePositionAlloc->Add (pos);
    }
    
    mobility.SetPositionAllocator (uePositionAlloc);
    
    std::ostringstream speedVar;
    speedVar << "ns3::UniformRandomVariable[Min=" << m_params.ueSpeedMin 
             << "|Max=" << m_params.ueSpeedMax << "]";
    
    mobility.SetMobilityModel ("ns3::RandomWalk2dMobilityModel",
                               "Bounds", RectangleValue (Rectangle (0, 1000, 0, 1000)),
                               "Speed", StringValue (speedVar.str ()),
                               "Direction", StringValue ("ns3::UniformRandomVariable[Min=0.0|Max=6.283185307]"),
                               "Time", StringValue ("ns3::ConstantRandomVariable[Constant=0.5]"));
    mobility.Install (m_ueNodes);
    
    Ptr<ListPositionAllocator> rhPositionAlloc = CreateObject<ListPositionAllocator> ();
    rhPositionAlloc->Add (Vector (500.0, 500.0, 100.0));
    mobility.SetPositionAllocator (rhPositionAlloc);
    mobility.SetMobilityModel ("ns3::ConstantPositionMobilityModel");
    mobility.Install (m_remoteHost);
}

void V2xOptimizedSimulation::ConfigureHandoverParameters () {
    NS_LOG_INFO ("Configuring handover parameters...");
    
    if (m_params.enableOptimizations) {
        NS_LOG_INFO ("  [OPTIMIZED] A3 Event parameters for high-speed scenario");
        
        Config::SetDefault ("ns3::LteEnbRrc::SrsPeriodicity", UintegerValue (40));
        
        Config::SetDefault ("ns3::A3RsrpHandoverAlgorithm::Hysteresis", DoubleValue (1.0));
        Config::SetDefault ("ns3::A3RsrpHandoverAlgorithm::TimeToTrigger", TimeValue (MilliSeconds (128)));
        
        Config::SetDefault ("ns3::LteEnbRrc::HandoverJoiningTimeout", TimeValue (MilliSeconds (500)));
        Config::SetDefault ("ns3::LteEnbRrc::HandoverLeavingTimeout", TimeValue (MilliSeconds (500)));
        
        Config::SetDefault ("ns3::LteEnbPhy::DlSpectrumPhyErrorModelType", 
                           StringValue ("ns3::LteMiErrorModel"));
        Config::SetDefault ("ns3::LteUePhy::RsrpFilterCoefficient", DoubleValue (4));
        
        NS_LOG_INFO ("    Hysteresis: 1.0 dB");
        NS_LOG_INFO ("    TimeToTrigger: 128 ms");
        NS_LOG_INFO ("    SRS Periodicity: 40 ms");
        NS_LOG_INFO ("    RSRP Filter Coefficient: 4");
    } else {
        NS_LOG_INFO ("  [DEFAULT] Standard A3 Event parameters");
        Config::SetDefault ("ns3::A3RsrpHandoverAlgorithm::Hysteresis", DoubleValue (3.0));
        Config::SetDefault ("ns3::A3RsrpHandoverAlgorithm::TimeToTrigger", TimeValue (MilliSeconds (256)));
    }
    
    if (m_params.handoverAlgorithm == "A2A4") {
        m_lteHelper->SetHandoverAlgorithmType ("ns3::A2A4RsrqHandoverAlgorithm");
        NS_LOG_INFO ("  Handover Algorithm: A2A4 RSRQ");
    } else {
        m_lteHelper->SetHandoverAlgorithmType ("ns3::A3RsrpHandoverAlgorithm");
        NS_LOG_INFO ("  Handover Algorithm: A3 RSRP");
    }
    
    if (m_params.enableDualConnectivity) {
        NS_LOG_INFO ("  [ENABLED] Dual Connectivity (DC) for URLLC slice");
    }
}

void V2xOptimizedSimulation::SetupLteNetwork () {
    NS_LOG_INFO ("Setting up optimized LTE/5G Network...");
    
    m_lteHelper = CreateObject<LteHelper> ();
    m_epcHelper = CreateObject<PointToPointEpcHelper> ();
    
    m_lteHelper->SetEpcHelper (m_epcHelper);
    
    ConfigureHandoverParameters ();
    
    m_lteHelper->SetPathlossModelType (TypeId::LookupByName ("ns3::ThreeLogDistancePropagationLossModel"));
    m_lteHelper->SetFadingModel ("ns3::TraceFadingLossModel");
    
    Config::SetDefault ("ns3::LteEnbPhy::TxPower", DoubleValue (46.0));
    Config::SetDefault ("ns3::LteUePhy::TxPower", DoubleValue (26.0));
    Config::SetDefault ("ns3::LteEnbRrc::DefaultTransmissionMode", UintegerValue (2));
    
    m_lteHelper->SetEnbDeviceAttribute ("DlEarfcn", UintegerValue (100));
    m_lteHelper->SetEnbDeviceAttribute ("UlEarfcn", UintegerValue (18100));
    m_lteHelper->SetEnbDeviceAttribute ("DlBandwidth", UintegerValue (100));
    m_lteHelper->SetEnbDeviceAttribute ("UlBandwidth", UintegerValue (100));
    
    m_enbNetDevices = m_lteHelper->InstallEnbDevice (m_enbNodes);
    m_ueNetDevices = m_lteHelper->InstallUeDevice (m_ueNodes);
    
    PointToPointHelper p2ph;
    p2ph.SetDeviceAttribute ("DataRate", DataRateValue (DataRate ("100Gb/s")));
    p2ph.SetDeviceAttribute ("Mtu", UintegerValue (1500));
    p2ph.SetChannelAttribute ("Delay", TimeValue (MilliSeconds (0.005)));
    
    NetDeviceContainer internetDevices = p2ph.Install (m_epcHelper->GetPgwNode (), m_remoteHost.Get (0));
    
    InternetStackHelper internet;
    internet.Install (m_remoteHost);
    
    Ipv4AddressHelper ipv4h;
    ipv4h.SetBase ("1.0.0.0", "255.0.0.0");
    Ipv4InterfaceContainer internetIpIfaces = ipv4h.Assign (internetDevices);
    
    internet.Install (m_ueNodes);
    
    m_ueIpIfaces = m_epcHelper->AssignUeIpv4Address (NetDeviceContainer (m_ueNetDevices));
    
    for (uint32_t u = 0; u < m_ueNodes.GetN (); ++u) {
        m_lteHelper->Attach (m_ueNetDevices.Get (u), m_enbNetDevices.Get (u % m_enbNodes.GetN ()));
        
        for (auto &slice : m_slices) {
            EpsBearer bearer ((EpsBearer::Qci)slice.qci);
            
            if (m_params.enableDualConnectivity && slice.name == "URLLC") {
                EpsBearer bearerDc ((EpsBearer::Qci)slice.qci);
                m_lteHelper->ActivateDedicatedEpsBearer (m_ueNetDevices.Get (u), bearer, EpcTft::Default ());
                m_lteHelper->ActivateDedicatedEpsBearer (m_ueNetDevices.Get (u), bearerDc, EpcTft::Default ());
            } else {
                m_lteHelper->ActivateDedicatedEpsBearer (m_ueNetDevices.Get (u), bearer, EpcTft::Default ());
            }
        }
    }
    
    ConnectHandoverTraces ();
    
    Ipv4StaticRoutingHelper ipv4RoutingHelper;
    Ptr<Ipv4StaticRouting> remoteHostStaticRouting = ipv4RoutingHelper.GetStaticRouting (m_remoteHost.Get (0)->GetObject<Ipv4> ());
    remoteHostStaticRouting->AddNetworkRouteTo (Ipv4Address ("7.0.0.0"), Ipv4Mask ("255.0.0.0"), 1);
    
    for (uint32_t u = 0; u < m_ueNodes.GetN (); ++u) {
        Ptr<Ipv4StaticRouting> ueStaticRouting = ipv4RoutingHelper.GetStaticRouting (m_ueNodes.Get (u)->GetObject<Ipv4> ());
        ueStaticRouting->SetDefaultRoute (m_epcHelper->GetUeDefaultGatewayAddress (), 1);
    }
    
    NS_LOG_INFO ("LTE network setup complete with high-speed optimizations");
}

void V2xOptimizedSimulation::ConnectHandoverTraces () {
    NS_LOG_INFO ("Connecting handover trace sources...");
    
    Config::Connect ("/NodeList/*/DeviceList/*/LteEnbRrc/HandoverStart",
                    MakeCallback (&V2xOptimizedSimulation::HandoverStart, this));
    
    Config::Connect ("/NodeList/*/DeviceList/*/LteUeRrc/HandoverEndOk",
                    MakeCallback (&V2xOptimizedSimulation::HandoverEndOk, this));
    
    Config::Connect ("/NodeList/*/DeviceList/*/LteUeRrc/HandoverEndError",
                    MakeCallback (&V2xOptimizedSimulation::HandoverEndError, this));
}

void V2xOptimizedSimulation::HandoverStart (std::string context, uint64_t imsi, 
                                              uint16_t cellId, uint16_t rnti) {
    m_handoverStats.totalHandovers++;
    m_handoverStartTime[imsi] = Simulator::Now ().GetSeconds ();
    m_handoverStats.ueHandoverCount[imsi]++;
    
    if (m_lastCellId.find (imsi) != m_lastCellId.end ()) {
        double timeSinceLastHo = Simulator::Now ().GetSeconds () - m_lastHandoverTime[imsi];
        if (timeSinceLastHo < 1.0) {
            m_handoverStats.pingPongHandovers++;
        }
    }
    
    m_lastHandoverTime[imsi] = Simulator::Now ().GetSeconds ();
    m_lastCellId[imsi] = cellId;
    
    NS_LOG_DEBUG ("HO START - IMSI: " << imsi << " Cell: " << cellId);
}

void V2xOptimizedSimulation::HandoverEndOk (std::string context, uint64_t imsi, 
                                             uint16_t cellId, uint16_t rnti) {
    m_handoverStats.successfulHandovers++;
    
    if (m_handoverStartTime.find (imsi) != m_handoverStartTime.end ()) {
        double delay = (Simulator::Now ().GetSeconds () - m_handoverStartTime[imsi]) * 1000;
        m_handoverStats.handoverDelaySum += delay;
        m_handoverStats.handoverTimes.push_back (delay);
    }
}

void V2xOptimizedSimulation::HandoverEndError (std::string context, uint64_t imsi, 
                                                uint16_t cellId, uint16_t rnti) {
    m_handoverStats.failedHandovers++;
    NS_LOG_WARN ("HO FAILED - IMSI: " << imsi << " Cell: " << cellId);
}

void V2xOptimizedSimulation::SetupApplications () {
    NS_LOG_INFO ("Setting up applications for network slices...");
    
    for (uint32_t sliceIdx = 0; sliceIdx < m_slices.size (); ++sliceIdx) {
        SliceConfig &slice = m_slices[sliceIdx];
        NS_LOG_INFO ("Setting up " << slice.name << " slice applications...");
        
        Ptr<Node> serverNode = m_remoteHost.Get (0);
        
        PacketSinkHelper sinkHelper ("ns3::UdpSocketFactory", 
                                    InetSocketAddress (Ipv4Address::GetAny (), slice.port));
        ApplicationContainer sinkApps = sinkHelper.Install (m_ueNodes);
        sinkApps.Start (Seconds (0.1));
        sinkApps.Stop (Seconds (m_params.simTime - 0.1));
        
        uint32_t uesPerSlice = m_params.numUes / m_slices.size ();
        uint32_t startUe = sliceIdx * uesPerSlice;
        uint32_t endUe = std::min (startUe + uesPerSlice, m_params.numUes);
        
        for (uint32_t u = startUe; u < endUe; ++u) {
            Ipv4Address ueAddr = m_ueIpIfaces.GetAddress (u);
            
            OnOffHelper onoff ("ns3::UdpSocketFactory",
                              InetSocketAddress (ueAddr, slice.port));
            onoff.SetConstantRate (slice.dataRate, slice.packetSize);
            onoff.SetAttribute ("PacketSize", UintegerValue (slice.packetSize));
            
            ApplicationContainer apps = onoff.Install (serverNode);
            apps.Start (Seconds (0.5 + u * 0.01));
            apps.Stop (Seconds (m_params.simTime - 0.1));
        }
        
        NS_LOG_INFO ("  " << slice.name << ": " << (endUe - startUe) << " UEs");
    }
}

void V2xOptimizedSimulation::SetupFlowMonitor () {
    NS_LOG_INFO ("Setting up Flow Monitor...");
    m_monitor = m_flowmon.InstallAll ();
}

void V2xOptimizedSimulation::PrintHandoverStats () {
    std::cout << "\n========================================" << std::endl;
    std::cout << "HANDOVER PERFORMANCE STATISTICS" << std::endl;
    std::cout << "========================================" << std::endl;
    
    std::cout << "\n[Configuration]" << std::endl;
    std::cout << "  Optimizations: " << (m_params.enableOptimizations ? "ENABLED" : "DISABLED") << std::endl;
    std::cout << "  Dual Connectivity: " << (m_params.enableDualConnectivity ? "ENABLED" : "DISABLED") << std::endl;
    std::cout << "  UE Speed: " << m_params.ueSpeedMin * 3.6 << " - " << m_params.ueSpeedMax * 3.6 << " km/h" << std::endl;
    std::cout << "  Handover Algorithm: " << m_params.handoverAlgorithm << std::endl;
    
    std::cout << "\n[Handover Stats]" << std::endl;
    std::cout << "  Total Handovers Attempted: " << m_handoverStats.totalHandovers << std::endl;
    std::cout << "  Successful Handovers: " << m_handoverStats.successfulHandovers << std::endl;
    std::cout << "  Failed Handovers: " << m_handoverStats.failedHandovers << std::endl;
    
    double failureRate = m_handoverStats.totalHandovers > 0 ? 
        (double)m_handoverStats.failedHandovers / m_handoverStats.totalHandovers * 100 : 0;
    std::cout << "  Handover Failure Rate: " << failureRate << "%" << std::endl;
    
    std::cout << "  Ping-Pong Handovers (<1s): " << m_handoverStats.pingPongHandovers << std::endl;
    
    if (m_handoverStats.successfulHandovers > 0) {
        double avgDelay = m_handoverStats.handoverDelaySum / m_handoverStats.successfulHandovers;
        std::cout << "  Average Handover Delay: " << avgDelay << " ms" << std::endl;
        
        if (!m_handoverStats.handoverTimes.empty ()) {
            std::sort (m_handoverStats.handoverTimes.begin (), m_handoverStats.handoverTimes.end ());
            double p95 = m_handoverStats.handoverTimes[(uint32_t)(m_handoverStats.handoverTimes.size () * 0.95)];
            double p99 = m_handoverStats.handoverTimes[(uint32_t)(m_handoverStats.handoverTimes.size () * 0.99)];
            std::cout << "  95th Percentile HO Delay: " << p95 << " ms" << std::endl;
            std::cout << "  99th Percentile HO Delay: " << p99 << " ms" << std::endl;
        }
    }
    
    if (!m_handoverStats.ueHandoverCount.empty ()) {
        uint32_t maxHo = 0, totalHoPerUe = 0;
        for (auto &pair : m_handoverStats.ueHandoverCount) {
            totalHoPerUe += pair.second;
            maxHo = std::max (maxHo, pair.second);
        }
        std::cout << "\n  Average Handovers per UE: " << (double)totalHoPerUe / m_handoverStats.ueHandoverCount.size () << std::endl;
        std::cout << "  Max Handovers per UE: " << maxHo << std::endl;
    }
}

void V2xOptimizedSimulation::ProcessResults () {
    NS_LOG_INFO ("Processing simulation results...");
    
    PrintHandoverStats ();
    
    m_monitor->CheckForLostPackets ();
    Ptr<Ipv4FlowClassifier> classifier = DynamicCast<Ipv4FlowClassifier> (m_flowmon.GetClassifier ());
    FlowMonitor::FlowStatsContainer stats = m_monitor->GetFlowStats ();
    
    std::ofstream outFile;
    outFile.open ("../results/simulation_results_optimized.csv");
    outFile << "FlowID,Source,Destination,Slice,TxPackets,RxPackets,LostPackets,"
            << "LossRate,AvgDelay(ms),AvgThroughput(Mbps)" << std::endl;
    
    uint32_t totalTx = 0, totalRx = 0, totalLost = 0;
    
    std::map<std::string, uint32_t> sliceTx, sliceRx, sliceLost;
    std::map<std::string, double> sliceDelay;
    
    for (auto &stat : stats) {
        Ipv4FlowClassifier::FiveTuple t = classifier->FindFlow (stat.first);
        
        std::string sliceName = "Unknown";
        if (t.destinationPort == m_slices[0].port) {
            sliceName = m_slices[0].name;
        } else if (t.destinationPort == m_slices[1].port) {
            sliceName = m_slices[1].name;
        }
        
        double lossRate = (stat.second.txPackets > 0) ? 
            (double)stat.second.lostPackets / stat.second.txPackets : 0;
        double avgDelay = (stat.second.rxPackets > 0) ? 
            stat.second.delaySum.GetMilliSeconds () / stat.second.rxPackets : 0;
        double throughput = (stat.second.rxPackets > 0) ?
            (stat.second.rxBytes * 8.0) / (m_params.simTime * 1e6) : 0;
        
        outFile << stat.first << ","
                << t.sourceAddress << ","
                << t.destinationAddress << ","
                << sliceName << ","
                << stat.second.txPackets << ","
                << stat.second.rxPackets << ","
                << stat.second.lostPackets << ","
                << lossRate << ","
                << avgDelay << ","
                << throughput << std::endl;
        
        totalTx += stat.second.txPackets;
        totalRx += stat.second.rxPackets;
        totalLost += stat.second.lostPackets;
        
        sliceTx[sliceName] += stat.second.txPackets;
        sliceRx[sliceName] += stat.second.rxPackets;
        sliceLost[sliceName] += stat.second.lostPackets;
        sliceDelay[sliceName] += stat.second.delaySum.GetMilliSeconds ();
    }
    
    outFile.close ();
    
    std::cout << "\n========================================" << std::endl;
    std::cout << "NETWORK PERFORMANCE SUMMARY" << std::endl;
    std::cout << "========================================" << std::endl;
    
    for (auto &slice : m_slices) {
        std::string name = slice.name;
        double lossRate = (sliceTx[name] > 0) ? 
            (double)sliceLost[name] / sliceTx[name] : 0;
        double avgDelay = (sliceRx[name] > 0) ? sliceDelay[name] / sliceRx[name] : 0;
        
        std::cout << "\n[" << name << " Slice]" << std::endl;
        std::cout << "  Total Packets TX: " << sliceTx[name] << std::endl;
        std::cout << "  Total Packets RX: " << sliceRx[name] << std::endl;
        std::cout << "  Total Packets Lost: " << sliceLost[name] << std::endl;
        std::cout << "  Packet Loss Rate: " << (lossRate * 100) << "%" << std::endl;
        std::cout << "  Average End-to-End Delay: " << avgDelay << " ms" << std::endl;
    }
    
    std::cout << "\n[Overall]" << std::endl;
    std::cout << "  Total TX: " << totalTx << std::endl;
    std::cout << "  Total RX: " << totalRx << std::endl;
    std::cout << "  Total Lost: " << totalLost << std::endl;
    std::cout << "  Results saved to: ../results/simulation_results_optimized.csv" << std::endl;
}

void V2xOptimizedSimulation::Run () {
    ConfigureSlices ();
    SetupTopology ();
    SetupMobility ();
    SetupLteNetwork ();
    SetupApplications ();
    SetupFlowMonitor ();
    
    NS_LOG_INFO ("Starting simulation for " << m_params.simTime << " seconds...");
    
    Simulator::Stop (Seconds (m_params.simTime));
    Simulator::Run ();
    
    ProcessResults ();
    
    Simulator::Destroy ();
}

int main (int argc, char *argv[]) {
    LogComponentEnable ("V2xLteOptimized", LOG_LEVEL_INFO);
    
    SimulationParams params;
    params.numUes = 40;
    params.simTime = 60.0;
    params.bandwidth = 100e6;
    params.enableOptimizations = true;
    params.enableDualConnectivity = true;
    params.ueSpeedMin = 27.8;
    params.ueSpeedMax = 55.6;
    params.handoverAlgorithm = "A3";
    
    CommandLine cmd;
    cmd.AddValue ("numUes", "Number of UEs", params.numUes);
    cmd.AddValue ("simTime", "Simulation time in seconds", params.simTime);
    cmd.AddValue ("enableOptimizations", "Enable handover optimizations", params.enableOptimizations);
    cmd.AddValue ("enableDualConnectivity", "Enable Dual Connectivity", params.enableDualConnectivity);
    cmd.AddValue ("speedMin", "Minimum UE speed (m/s)", params.ueSpeedMin);
    cmd.AddValue ("speedMax", "Maximum UE speed (m/s)", params.ueSpeedMax);
    cmd.AddValue ("hoAlgorithm", "Handover algorithm (A3/A2A4)", params.handoverAlgorithm);
    cmd.Parse (argc, argv);
    
    std::cout << "========================================" << std::endl;
    std::cout << "V2X LTE/5G OPTIMIZED SIMULATION" << std::endl;
    std::cout << "========================================" << std::endl;
    std::cout << "High-Speed Scenario: " << params.ueSpeedMin * 3.6 << " - " << params.ueSpeedMax * 3.6 << " km/h" << std::endl;
    std::cout << "Handover Optimizations: " << (params.enableOptimizations ? "ENABLED" : "DISABLED") << std::endl;
    std::cout << "Dual Connectivity: " << (params.enableDualConnectivity ? "ENABLED" : "DISABLED") << std::endl;
    std::cout << "========================================\n" << std::endl;
    
    V2xOptimizedSimulation sim (params);
    sim.Run ();
    
    return 0;
}
