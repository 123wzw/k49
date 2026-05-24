#include "ns3/core-module.h"
#include "ns3/network-module.h"
#include "ns3/internet-module.h"
#include "ns3/mobility-module.h"
#include "ns3/applications-module.h"
#include "ns3/point-to-point-module.h"
#include "ns3/config-store-module.h"
#include "ns3/nr-module.h"
#include "ns3/internet-apps-module.h"
#include "ns3/flow-monitor-module.h"
#include "ns3/trace-helper.h"

#include <iomanip>
#include <string>
#include <fstream>
#include <vector>
#include <map>

using namespace ns3;

NS_LOG_COMPONENT_DEFINE ("V2xNrSim");

struct SimulationParams {
    uint32_t numUes;
    double simTime;
    double bandwidth;
    uint32_t numerology;
    std::string scenario;
    bool enableUl;
    bool enableDl;
};

struct SliceConfig {
    uint8_t pqi;
    uint8_t layer;
    std::string name;
    DataRate dataRate;
    double packetInterval;
    uint32_t packetSize;
    uint32_t port;
};

class V2xSimulation {
public:
    V2xSimulation (SimulationParams params);
    ~V2xSimulation ();
    void Run ();
    void ConfigureSlices ();
    void SetupTopology ();
    void SetupMobility ();
    void SetupNrNetwork ();
    void SetupApplications ();
    void SetupFlowMonitor ();
    void ProcessResults ();

private:
    SimulationParams m_params;
    NodeContainer m_ueNodes;
    NodeContainer m_gnbNodes;
    NetDeviceContainer m_ueNetDevices;
    NetDeviceContainer m_gnbNetDevices;
    Ipv4InterfaceContainer m_ueIpIfaces;
    Ipv4InterfaceContainer m_gnbIpIfaces;
    
    Ptr<NrHelper> m_nrHelper;
    Ptr<NrPointToPointEpcHelper> m_epcHelper;
    
    std::vector<SliceConfig> m_slices;
    FlowMonitorHelper m_flowmon;
    Ptr<FlowMonitor> m_monitor;
    
    std::map<uint32_t, uint32_t> m_flowToSliceMap;
};

V2xSimulation::V2xSimulation (SimulationParams params)
    : m_params (params) {
    m_slices.clear ();
}

V2xSimulation::~V2xSimulation () {}

void V2xSimulation::ConfigureSlices () {
    SliceConfig embbSlice;
    embbSlice.name = "eMBB";
    embbSlice.pqi = 8;
    embbSlice.layer = 1;
    embbSlice.dataRate = DataRate ("50Mbps");
    embbSlice.packetInterval = 0.02;
    embbSlice.packetSize = 1200;
    embbSlice.port = 8080;
    m_slices.push_back (embbSlice);

    SliceConfig urllcSlice;
    urllcSlice.name = "URLLC";
    urllcSlice.pqi = 65;
    urllcSlice.layer = 2;
    urllcSlice.dataRate = DataRate ("1Mbps");
    urllcSlice.packetInterval = 0.001;
    urllcSlice.packetSize = 100;
    urllcSlice.port = 8081;
    m_slices.push_back (urllcSlice);

    NS_LOG_INFO ("Configured " << m_slices.size () << " network slices:");
    for (auto &slice : m_slices) {
        NS_LOG_INFO ("  - " << slice.name << " (PQI: " << (uint32_t)slice.pqi 
                      << ", Rate: " << slice.dataRate.GetBitRate () / 1e6 << " Mbps)");
    }
}

void V2xSimulation::SetupTopology () {
    NS_LOG_INFO ("Creating nodes...");
    
    m_ueNodes.Create (m_params.numUes);
    m_gnbNodes.Create (4);
    
    NS_LOG_INFO ("Created " << m_params.numUes << " UEs and " << m_gnbNodes.GetN () << " gNBs");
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
    mobility.Install (m_gnbNodes);
    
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
}

void V2xSimulation::SetupNrNetwork () {
    NS_LOG_INFO ("Setting up 5G NR Network...");
    
    m_nrHelper = CreateObject<NrHelper> ();
    m_epcHelper = CreateObject<NrPointToPointEpcHelper> ();
    
    m_nrHelper->SetEpcHelper (m_epcHelper);
    
    m_nrHelper->SetPathlossModelType (TypeId::LookupByName ("ns3::ThreeGppIndoorOpenOfficePropagationLossModel"));
    m_nrHelper->SetChannelConditionModelType ("ns3::NeverLosChannelConditionModel");
    
    Config::SetDefault ("ns3::LteEnbRrc::SrsPeriodicity", UintegerValue (160));
    Config::SetDefault ("ns3::LteEnbRrc::DefaultTransmissionMode", UintegerValue (1));
    
    BandwidthPartInfoPtrVector allBwps;
    double centralFrequency = 28e9;
    double bandwidth = 100e6;
    
    for (uint32_t i = 0; i < m_gnbNodes.GetN (); ++i) {
        Ptr<Node> gnb = m_gnbNodes.Get (i);
        BandwidthPartInfoPtr bwp = CreateObject<BandwidthPartInfo> ();
        bwp->m_dlBandwidth = 50;
        bwp->m_ulBandwidth = 50;
        bwp->m_dlFreq = centralFrequency;
        bwp->m_ulFreq = centralFrequency - 3e9;
        allBwps.push_back (bwp);
    }
    
    m_nrHelper->InitializeOperationChannels (allBwps, m_gnbNodes.GetN ());
    
    m_nrHelper->SetGnbPhyAttribute ("Numerology", UintegerValue (m_params.numerology));
    m_nrHelper->SetGnbPhyAttribute ("TxPower", DoubleValue (43.0));
    m_nrHelper->SetGnbPhyAttribute ("NoiseFigure", DoubleValue (3.0));
    
    m_nrHelper->SetUePhyAttribute ("TxPower", DoubleValue (23.0));
    m_nrHelper->SetUePhyAttribute ("NoiseFigure", DoubleValue (6.0));
    
    m_nrHelper->SetGnbMacAttribute ("NumberOfRaPreambles", UintegerValue (64));
    m_nrHelper->SetUeMacAttribute ("RaPreambleTransMax", UintegerValue (10));
    
    m_gnbNetDevices = m_nrHelper->InstallGnbDevice (m_gnbNodes, allBwps);
    m_ueNetDevices = m_nrHelper->InstallUeDevice (m_ueNodes, allBwps);
    
    for (uint32_t i = 0; i < m_gnbNetDevices.GetN (); ++i) {
        DynamicCast<NrGnbNetDevice> (m_gnbNetDevices.Get (i))->UpdateConfig ();
    }
    
    for (uint32_t i = 0; i < m_ueNetDevices.GetN (); ++i) {
        DynamicCast<NrUeNetDevice> (m_ueNetDevices.Get (i))->UpdateConfig ();
    }
    
    InternetStackHelper internet;
    internet.Install (m_ueNodes);
    internet.Install (m_gnbNodes);
    
    m_ueIpIfaces = m_epcHelper->AssignUeIpv4Address (NetDeviceContainer (m_ueNetDevices));
    
    for (uint32_t u = 0; u < m_ueNodes.GetN (); ++u) {
        Ptr<Node> ue = m_ueNodes.Get (u);
        Ptr<NetDevice> ueDevice = m_ueNetDevices.Get (u);
        m_epcHelper->Attach (ueDevice);
    }
    
    Ipv4StaticRoutingHelper ipv4RoutingHelper;
    for (uint32_t u = 0; u < m_ueNodes.GetN (); ++u) {
        Ptr<Ipv4StaticRouting> ueStaticRouting = ipv4RoutingHelper.GetStaticRouting (m_ueNodes.Get (u)->GetObject<Ipv4> ());
        ueStaticRouting->SetDefaultRoute (m_epcHelper->GetUeDefaultGatewayAddress (), 1);
    }
    
    NS_LOG_INFO ("NR network setup complete");
}

void V2xSimulation::SetupApplications () {
    NS_LOG_INFO ("Setting up applications for network slices...");
    
    uint16_t port = 5000;
    
    for (uint32_t sliceIdx = 0; sliceIdx < m_slices.size (); ++sliceIdx) {
        SliceConfig &slice = m_slices[sliceIdx];
        NS_LOG_INFO ("Setting up " << slice.name << " slice applications...");
        
        Ptr<Node> serverNode = m_gnbNodes.Get (0);
        Address serverAddress = Address (m_epcHelper->GetUeDefaultGatewayAddress ());
        
        PacketSinkHelper sinkHelper ("ns3::UdpSocketFactory", 
                                    InetSocketAddress (Ipv4Address::GetAny (), slice.port));
        ApplicationContainer sinkApps = sinkHelper.Install (m_ueNodes);
        sinkApps.Start (Seconds (0.1));
        sinkApps.Stop (Seconds (m_params.simTime - 0.1));
        
        uint32_t uesPerSlice = m_params.numUes / m_slices.size ();
        uint32_t startUe = sliceIdx * uesPerSlice;
        uint32_t endUe = std::min (startUe + uesPerSlice, m_params.numUes);
        
        for (uint32_t u = startUe; u < endUe; ++u) {
            Ptr<Node> ue = m_ueNodes.Get (u);
            Ipv4Address ueAddr = m_ueIpIfaces.GetAddress (u);
            
            OnOffHelper onoff ("ns3::UdpSocketFactory",
                              InetSocketAddress (ueAddr, slice.port));
            onoff.SetConstantRate (slice.dataRate, slice.packetSize);
            onoff.SetAttribute ("PacketSize", UintegerValue (slice.packetSize));
            
            ApplicationContainer apps = onoff.Install (serverNode);
            apps.Start (Seconds (0.5 + u * 0.01));
            apps.Stop (Seconds (m_params.simTime - 0.1));
            
            Ptr<FlowMonitor> fm;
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
    double totalDelay = 0;
    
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
        
        double lossRate = stat.second.lostPackets > 0 ? 
            (double)stat.second.lostPackets / (stat.second.rxPackets + stat.second.lostPackets) : 0;
        double avgDelay = stat.second.rxPackets > 0 ? 
            stat.second.delaySum.GetMilliSeconds () / stat.second.rxPackets : 0;
        double throughput = stat.second.rxPackets > 0 ?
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
        totalDelay += stat.second.delaySum.GetMilliSeconds ();
        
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
        double lossRate = sliceLost[name] > 0 ? 
            (double)sliceLost[name] / (sliceRx[name] + sliceLost[name]) : 0;
        double avgDelay = sliceRx[name] > 0 ? sliceDelay[name] / sliceRx[name] : 0;
        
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
    SetupNrNetwork ();
    SetupApplications ();
    SetupFlowMonitor ();
    
    NS_LOG_INFO ("Starting simulation for " << m_params.simTime << " seconds...");
    
    Simulator::Stop (Seconds (m_params.simTime));
    Simulator::Run ();
    
    ProcessResults ();
    
    Simulator::Destroy ();
}

int main (int argc, char *argv[]) {
    LogComponentEnable ("V2xNrSim", LOG_LEVEL_INFO);
    
    SimulationParams params;
    params.numUes = 40;
    params.simTime = 60.0;
    params.bandwidth = 100e6;
    params.numerology = 1;
    params.scenario = "V2X";
    params.enableUl = true;
    params.enableDl = true;
    
    CommandLine cmd;
    cmd.AddValue ("numUes", "Number of UEs", params.numUes);
    cmd.AddValue ("simTime", "Simulation time in seconds", params.simTime);
    cmd.AddValue ("numerology", "NR numerology", params.numerology);
    cmd.Parse (argc, argv);
    
    std::cout << "========================================" << std::endl;
    std::cout << "V2X 5G NR Network Simulation" << std::endl;
    std::cout << "========================================" << std::endl;
    std::cout << "Number of UEs: " << params.numUes << std::endl;
    std::cout << "Simulation Time: " << params.simTime << "s" << std::endl;
    std::cout << "NR Numerology: " << params.numerology << std::endl;
    std::cout << "========================================\n" << std::endl;
    
    V2xSimulation sim (params);
    sim.Run ();
    
    return 0;
}
