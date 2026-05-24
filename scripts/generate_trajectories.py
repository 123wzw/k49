#!/usr/bin/env python3
import os
import sys
import xml.etree.ElementTree as ET
import json
import csv

def parse_fcd_output(fcd_file, output_csv, output_json):
    tree = ET.parse(fcd_file)
    root = tree.getroot()
    
    trajectories = {}
    
    with open(output_csv, 'w', newline='') as csvfile:
        fieldnames = ['time', 'vehicle_id', 'x', 'y', 'speed', 'angle', 'type']
        writer = csv.DictWriter(csvfile, fieldnames=fieldnames)
        writer.writeheader()
        
        for timestep in root.findall('timestep'):
            time = float(timestep.get('time'))
            
            for vehicle in timestep.findall('vehicle'):
                veh_id = vehicle.get('id')
                x = float(vehicle.get('x'))
                y = float(vehicle.get('y'))
                speed = float(vehicle.get('speed'))
                angle = float(vehicle.get('angle'))
                veh_type = vehicle.get('type', 'passenger')
                
                writer.writerow({
                    'time': time,
                    'vehicle_id': veh_id,
                    'x': x,
                    'y': y,
                    'speed': speed,
                    'angle': angle,
                    'type': veh_type
                })
                
                if veh_id not in trajectories:
                    trajectories[veh_id] = {
                        'type': veh_type,
                        'positions': []
                    }
                
                trajectories[veh_id]['positions'].append({
                    'time': time,
                    'x': x,
                    'y': y,
                    'speed': speed,
                    'angle': angle
                })
    
    with open(output_json, 'w') as f:
        json.dump(trajectories, f, indent=2)
    
    num_vehicles = len(trajectories)
    print(f"Trajectory data saved: {num_vehicles} vehicles processed")
    return trajectories

def generate_ns3_mobility(trajectories, output_file):
    with open(output_file, 'w') as f:
        f.write("# NS-3 Mobility Trace File\n")
        f.write("# Format: Time(s) NodeId X(m) Y(m) Z(m) Speed(m/s) Angle(deg)\n\n")
        
        node_id = 0
        node_map = {}
        
        for veh_id, data in trajectories.items():
            node_map[veh_id] = node_id
            node_id += 1
            
            for pos in data['positions']:
                f.write(f"{pos['time']:.2f} {node_map[veh_id]} {pos['x']:.2f} {pos['y']:.2f} 1.5 {pos['speed']:.2f} {pos['angle']:.2f}\n")
    
    with open(output_file.replace('.txt', '_nodes.json'), 'w') as f:
        json.dump(node_map, f, indent=2)
    
    print(f"NS-3 mobility file generated: {node_id} nodes")
    return node_map

def main():
    sumo_dir = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'sumo')
    results_dir = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'results')
    
    os.makedirs(results_dir, exist_ok=True)
    
    fcd_file = os.path.join(sumo_dir, 'fcd_output.xml')
    traj_csv = os.path.join(results_dir, 'trajectories.csv')
    traj_json = os.path.join(results_dir, 'trajectories.json')
    ns3_mobility = os.path.join(results_dir, 'ns3_mobility.txt')
    
    if not os.path.exists(fcd_file):
        print(f"FCD output file not found: {fcd_file}")
        print("Please run SUMO simulation first:")
        print(f"  cd {sumo_dir} && sumo -c v2x.sumocfg")
        sys.exit(1)
    
    trajectories = parse_fcd_output(fcd_file, traj_csv, traj_json)
    node_map = generate_ns3_mobility(trajectories, ns3_mobility)
    
    print("\n=== Summary ===")
    print(f"Total vehicles: {len(trajectories)}")
    print(f"CSV file: {traj_csv}")
    print(f"JSON file: {traj_json}")
    print(f"NS-3 mobility: {ns3_mobility}")

if __name__ == '__main__':
    main()
