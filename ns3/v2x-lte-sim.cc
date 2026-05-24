#include "ns3/core-module.h"
#include "ns3/network-module.h"
#include "ns3/internet-module.h"
#include "ns3/mobility-module.h"
#include "ns3/lte-module.h"
#include "ns3/applications-module.h"
#include "ns3/point-to-point-module.h"
#include "ns3/config-store-module.h"
#include "ns3/flow-monitor-module.h"

#include <iomanip>
#include <string>
#include <fstream>
#include <vector>
#include <map>

using namespace ns3;

NS_LOG_COMPONENT_DEFINE ("V2xLteSim");

struct SimulationParams {
    uint32_t numUes;
    double simTime;
    double bandwidth;
    std::string scenario;
    bool enableUl;
    bool enableDl;
};

struct SliceConfig {
    uint8_t qci;
    std::string name;
    DataRate dataRate;
    double packetInterval;
    uint32_t packetSize;
    uint16_t port;
};

class V2xSimulation {
public:
    V2xSimulation (SimulationParams params);
    ~V2xSimulation ();
    void Run ();
    void ConfigureSlices ();
    void SetupTopology ();
    void SetupMobility ();
    void SetupLteNetwork ();
    void SetupApplications ();
    void SetupFlowMonitor ();
    void ProcessResults ();

private:
    SimulationParams m_params;
    NodeContainer m_ueNodes;
    NodeContainer m_enbNodes;
    NodeContainer m_remoteHost;
    NetDeviceContainer m_ueNetDevices;
    NetDeviceContainer m_enbNetDevices;
    Ipv4InterfaceContainer m_ueIpIfaces;
    Ipv4InterfaceContainer m_enbIpIfaces;
    
    Ptr<LteHelper> m_lteHelper;
    Ptr<PointToPointEpcHelper> m_epcHelper;
    
    std::vector<SliceConfig> m_slices;
    FlowMonitorHelper m_flowmon;
    Ptr<FlowMonitor> m_monitor;
};

V2xSimulation::V2xSimulation (SimulationParams params)
    : m_params (params) {
    m_slices.clear ();
}

V2xSimulation::~V2xSimulation () {}

void V2xSimulation::ConfigureSlices () {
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

void V2xSimulation::SetupTopology () {
    NS_LOG_INFO ("Creating nodes...");
    
    m_ueNodes.Create (m_params.numUes);
    m_enbNodes.Create (4);
    m_remoteHost.Create (1);
    
    NS_LOG_INFO ("Created " << m_params.numUes << " UEs, " << m_enbNodes.GetN () << " eNBs, 1 Remote Host");
}

void V2xSimulation::SetupMobility () {
    NS_LOG_INFO ("Setting up mobility...");
    
    MobilityHelper mobility;
    Ptr<ListPositionAllocator> positionAlloc = CreateObject<ListPositionAllocator> ();
    
    positionAlloc->Add (Vector (250.0, 250.0, 30.0));
    positionAlloc->Add (Vector (750.0, 250.0, 30.0));
    positionAlloc->Add (Vector (250.0, 750.0, 30.0));
    positionAlloc->Add (Vector (750.0, 750.0, 30.0));
    
    mobility.SetPositionAllocator (positionAlloc);
    mobility.SetMobilityModel ("ns3::ConstantPositionMobilityModel");
    mobility.Install (m_enbNodes);
    
    std::vector<Vector> startPositions;
    for (uint32_t i = 0; i < m_params.numUes; ++i) {
        double x = 100.0 + (i * 50.0) % 900.0;
        double y = 100.0 + ((i / 20) * 100.0) % 900.0;
        startPositions.push_back (Vector (x, y, 1.5));
    }
    
    Ptr<ListPositionAllocator> uePositionAlloc = CreateObject<ListPositionAllocator> ();
    for (auto &pos : startPositions) {
        uePositionAlloc->Add (pos);
    }
    
    mobility.SetPositionAllocator (uePositionAlloc);
    mobility.SetMobilityModel ("ns3::RandomWalk2dMobilityModel",
                               "Bounds", RectangleValue (Rectangle (0, 1000, 0, 1000)),
                               "Speed", StringValue ("ns3::UniformRandomVariable[Min=5.0|Max=27.0]"),
                               "Direction", StringValue ("ns3::UniformRandomVariable[Min=0.0|Max=6.283185307]"),
                               "Time", StringValue ("ns3::ConstantRandomVariable[Constant=1.0]"));
    mobility.Install (m_ueNodes);
    
    Ptr<ListPositionAllocator> rhPositionAlloc = CreateObject<ListPositionAllocator> ();
    rhPositionAlloc->Add (Vector (500.0, 500.0, 100.0));
    mobility.SetPositionAllocator (rhPositionAlloc);
    mobility.SetMobilityModel ("ns3::ConstantPositionMobilityModel");
    mobility.Install (m_remoteHost);
}

void V2xSimulation::SetupLteNetwork () {
    NS_LOG_INFO ("Setting up LTE/5G Network...");
    
    m_lteHelper = CreateObject<LteHelper> ();
    m_epcHelper = CreateObject<PointToPointEpcHelper> ();
    
    m_lteHelper->SetEpcHelper (m_epcHelper);
    
    m_lteHelper->SetPathlossModelType (TypeId::LookupByName ("ns3::ThreeLogDistancePropagationLossModel"));
    m_lteHelper->SetFadingModel ("ns3::TraceFadingLossModel");
    
    Config::SetDefault ("ns3::LteEnbPhy::TxPower", DoubleValue (43.0));
    Config::SetDefault ("ns3::LteUePhy::TxPower", DoubleValue (23.0));
    Config::SetDefault ("ns3::LteEnbRrc::SrsPeriodicity", UintegerValue (160));
    
    m_lteHelper->SetEnbDeviceAttribute ("DlEarfcn", UintegerValue (100));
    m_lteHelper->SetEnbDeviceAttribute ("UlEarfcn", UintegerValue (18100));
    m_lteHelper->SetEnbDeviceAttribute ("DlBandwidth", UintegerValue (50));
    m_lteHelper->SetEnbDeviceAttribute ("UlBandwidth", UintegerValue (50));
    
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
            m_lteHelper->ActivateDedicatedEpsBearer (m_ueNetDevices.Get (u), bearer, EpcTft::Default ());
        }
    }
    
    Ipv4StaticRoutingHelper ipv4RoutingHelper;
    Ptr<Ipv4StaticRouting> remoteHostStaticRouting = ipv4RoutingHelper.GetStaticRouting (m_remoteHost.Get (0)->GetObject<Ipv4> ());
    remoteHostStaticRouting->AddNetworkRouteTo (Ipv4Address ("7.0.0.0"), Ipv4Mask ("255.0.0.0"), 1);
    
    for (uint32_t u = 0; u < m_ueNodes.GetN (); ++u) {
        Ptr<Ipv4StaticRouting> ueStaticRouting = ipv4RoutingHelper.GetStaticRouting (m_ueNodes.Get (u)->GetObject<Ipv4> ());
        ueStaticRouting->SetDefaultRoute (m_epcHelper->GetUeDefaultGatewayAddress (), 1);
    }
    
    NS_LOG_INFO ("LTE network setup complete");
}

void V2xSimulation::SetupApplications () {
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

void V2xSimulation::SetupFlowMonitor () {
    NS_LOG_INFO ("Setting up Flow Monitor...");
    m_monitor = m_flowmon.InstallAll ();
}

void V2xSimulation::ProcessResults () {
    NS_LOG_INFO ("Processing simulation results...");
    
    m_monitor->CheckForLostPackets ();
    Ptr<Ipv4FlowClassifier> classifier = DynamicCast<Ipv4FlowClassifier> (m_flowmon.GetClassifier ());
    FlowMonitor::FlowStatsContainer stats = m_monitor->GetFlowStats ();
    
    std::ofstream outFile;
    outFile.open ("../results/simulation_results.csv");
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
    std::cout << "SIMULATION RESULTS SUMMARY" << std::endl;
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
    std::cout << "  Results saved to: ../results/simulation_results.csv" << std::endl;
}

void V2xSimulation::Run () {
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
    LogComponentEnable ("V2xLteSim", LOG_LEVEL_INFO);
    
    SimulationParams params;
    params.numUes = 40;
    params.simTime = 60.0;
    params.bandwidth = 100e6;
    params.scenario = "V2X";
    params.enableUl = true;
    params.enableDl = true;
    
    CommandLine cmd;
    cmd.AddValue ("numUes", "Number of UEs", params.numUes);
    cmd.AddValue ("simTime", "Simulation time in seconds", params.simTime);
    cmd.Parse (argc, argv);
    
    std::cout << "========================================" << std::endl;
    std::cout << "V2X LTE/5G Network Simulation" << std::endl;
    std::cout << "========================================" << std::endl;
    std::cout << "Number of UEs: " << params.numUes << std::endl;
    std::cout << "Simulation Time: " << params.simTime << "s" << std::endl;
    std::cout << "========================================\n" << std::endl;
    
    V2xSimulation sim (params);
    sim.Run ();
    
    return 0;
}
