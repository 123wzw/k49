#!/usr/bin/env python3
import os
import sys
import subprocess
import argparse

def run_sumo_simulation(sumo_dir):
    print("=" * 60)
    print("Running SUMO Traffic Simulation")
    print("=" * 60)
    
    sumocfg = os.path.join(sumo_dir, 'v2x.sumocfg')
    
    if not os.path.exists(sumocfg):
        print(f"ERROR: SUMO config file not found: {sumocfg}")
        return False
    
    try:
        cmd = ['sumo', '-c', sumocfg]
        print(f"Executing: {' '.join(cmd)}")
        
        result = subprocess.run(cmd, cwd=sumo_dir, capture_output=True, text=True)
        
        print("\nSUMO Output:")
        print(result.stdout)
        
        if result.stderr:
            print("\nSUMO Warnings/Errors:")
            print(result.stderr)
        
        if result.returncode == 0:
            print("\n✓ SUMO simulation completed successfully!")
            return True
        else:
            print(f"\n✗ SUMO simulation failed with return code: {result.returncode}")
            return False
            
    except FileNotFoundError:
        print("ERROR: 'sumo' command not found. Please install SUMO first.")
        print("  Download: https://www.eclipse.org/sumo/")
        print("  Or install via:")
        print("    - Ubuntu/Debian: sudo apt-get install sumo sumo-tools")
        print("    - Windows: Download from official website")
        return False

def process_trajectories(script_path):
    print("\n" + "=" * 60)
    print("Processing Vehicle Trajectories")
    print("=" * 60)
    
    try:
        cmd = [sys.executable, script_path]
        print(f"Executing: {' '.join(cmd)}")
        
        result = subprocess.run(cmd, capture_output=True, text=True)
        
        print("\nTrajectory Processing Output:")
        print(result.stdout)
        
        if result.stderr:
            print("\nErrors:")
            print(result.stderr)
        
        if result.returncode == 0:
            print("\n✓ Trajectory processing completed!")
            return True
        else:
            return False
            
    except Exception as e:
        print(f"ERROR: {e}")
        return False

def run_network_simulation(script_path):
    print("\n" + "=" * 60)
    print("Running V2X Network Simulation")
    print("=" * 60)
    
    try:
        cmd = [sys.executable, script_path]
        print(f"Executing: {' '.join(cmd)}")
        print()
        
        result = subprocess.run(cmd, capture_output=False)
        
        if result.returncode == 0:
            print("\n✓ Network simulation completed successfully!")
            return True
        else:
            print(f"\n✗ Network simulation failed with return code: {result.returncode}")
            return False
            
    except Exception as e:
        print(f"ERROR: {e}")
        return False

def main():
    parser = argparse.ArgumentParser(description='V2X Simulation Suite')
    parser.add_argument('--skip-sumo', action='store_true', help='Skip SUMO simulation')
    parser.add_argument('--skip-network', action='store_true', help='Skip network simulation')
    parser.add_argument('--sumo-only', action='store_true', help='Run only SUMO simulation')
    parser.add_argument('--network-only', action='store_true', help='Run only network simulation')
    
    args = parser.parse_args()
    
    base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    sumo_dir = os.path.join(base_dir, 'sumo')
    scripts_dir = os.path.join(base_dir, 'scripts')
    
    traj_script = os.path.join(scripts_dir, 'generate_trajectories.py')
    net_script = os.path.join(scripts_dir, 'v2x_network_simulator.py')
    
    print("\n" + "=" * 60)
    print("V2X SIMULATION FRAMEWORK")
    print("=" * 60)
    print(f"Base Directory: {base_dir}")
    print()
    
    if args.network_only:
        run_network_simulation(net_script)
        return
    
    if args.sumo_only:
        if not args.skip_sumo:
            run_sumo_simulation(sumo_dir)
            process_trajectories(traj_script)
        return
    
    if not args.skip_sumo:
        if not run_sumo_simulation(sumo_dir):
            print("\nWarning: SUMO simulation failed, but continuing with network simulation...")
        else:
            process_trajectories(traj_script)
    
    if not args.skip_network:
        run_network_simulation(net_script)
    
    print("\n" + "=" * 60)
    print("SIMULATION WORKFLOW COMPLETE")
    print("=" * 60)
    print(f"Results directory: {os.path.join(base_dir, 'results')}")
    print("=" * 60 + "\n")

if __name__ == '__main__':
    main()
