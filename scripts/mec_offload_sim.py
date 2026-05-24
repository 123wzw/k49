#!/usr/bin/env python3
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import matplotlib.animation as animation
from matplotlib.patches import Rectangle, Circle
import pandas as pd
import json
import os
from collections import defaultdict, deque
import heapq

class Task:
    def __init__(self, task_id, vehicle_id, task_type, data_size, cpu_cycles, 
                 max_latency, arrival_time):
        self.task_id = task_id
        self.vehicle_id = vehicle_id
        self.task_type = task_type
        self.data_size = data_size
        self.cpu_cycles = cpu_cycles
        self.max_latency = max_latency
        self.arrival_time = arrival_time
        
        self.offload_decision = None
        self.target_rsu = None
        
        self.transmission_start = None
        self.transmission_end = None
        self.queue_start = None
        self.processing_start = None
        self.processing_end = None
        
        self.completed = False
        self.total_latency = None
        self.result_returned = False
        
    def get_state(self):
        return {
            'task_id': self.task_id,
            'vehicle_id': self.vehicle_id,
            'task_type': self.task_type,
            'data_size': self.data_size,
            'cpu_cycles': self.cpu_cycles,
            'max_latency': self.max_latency,
            'offload_decision': self.offload_decision,
            'target_rsu': self.target_rsu,
            'completed': self.completed,
            'total_latency': self.total_latency
        }

class MM1Queue:
    def __init__(self, service_rate, server_id):
        self.service_rate = service_rate
        self.server_id = server_id
        self.queue = deque()
        self.current_task = None
        self.current_task_remaining = 0
        
        self.total_tasks_processed = 0
        self.total_waiting_time = 0
        self.total_processing_time = 0
        self.queue_length_history = []
        
    def add_task(self, task, current_time):
        task.queue_start = current_time
        self.queue.append(task)
        
    def update(self, current_time, time_step):
        self.queue_length_history.append(len(self.queue))
        
        if self.current_task is None and len(self.queue) > 0:
            self.current_task = self.queue.popleft()
            self.current_task.processing_start = current_time
            processing_time = self.current_task.cpu_cycles / self.service_rate
            self.current_task_remaining = processing_time
            
            waiting_time = current_time - self.current_task.queue_start
            self.total_waiting_time += waiting_time
        
        if self.current_task is not None:
            self.current_task_remaining -= time_step
            
            if self.current_task_remaining <= 0:
                self.current_task.processing_end = current_time
                self.current_task.completed = True
                
                processing_time = self.current_task.processing_end - self.current_task.processing_start
                self.total_processing_time += processing_time
                
                self.current_task.total_latency = (
                    self.current_task.processing_end - self.current_task.arrival_time
                )
                
                self.total_tasks_processed += 1
                self.current_task = None
                
                return True
        
        return False
    
    def get_stats(self):
        avg_queue_length = np.mean(self.queue_length_history) if self.queue_length_history else 0
        avg_waiting_time = self.total_waiting_time / self.total_tasks_processed if self.total_tasks_processed > 0 else 0
        avg_processing_time = self.total_processing_time / self.total_tasks_processed if self.total_tasks_processed > 0 else 0
        
        return {
            'server_id': self.server_id,
            'service_rate': self.service_rate,
            'total_tasks': self.total_tasks_processed,
            'avg_queue_length': avg_queue_length,
            'avg_waiting_time': avg_waiting_time,
            'avg_processing_time': avg_processing_time
        }

class EdgeServer:
    def __init__(self, server_id, cpu_frequency=10e9, memory=32e9, 
                 max_concurrent_tasks=10):
        self.server_id = server_id
        self.cpu_frequency = cpu_frequency
        self.memory = memory
        self.max_concurrent_tasks = max_concurrent_tasks
        
        self.task_queue = MM1Queue(cpu_frequency, server_id)
        
        self.cpu_utilization = 0.0
        self.memory_usage = 0.0
        
        self.total_energy_consumed = 0.0
        
    def offload_task(self, task, current_time):
        self.task_queue.add_task(task, current_time)
        return True
    
    def update(self, current_time, time_step):
        completed = self.task_queue.update(current_time, time_step)
        
        if completed:
            self.cpu_utilization = min(1.0, len(self.task_queue.queue) / 10 + 0.3)
        
        return completed
    
    def get_available_resources(self):
        return {
            'cpu': self.cpu_frequency * (1 - self.cpu_utilization),
            'memory': self.memory - self.memory_usage
        }
    
    def get_stats(self):
        return self.task_queue.get_stats()

class RSU:
    def __init__(self, rsu_id, position, coverage_radius=150.0, 
                 bandwidth=1e9, tx_power=30.0):
        self.rsu_id = rsu_id
        self.position = position
        self.coverage_radius = coverage_radius
        self.bandwidth = bandwidth
        self.tx_power = tx_power
        
        self.edge_server = EdgeServer(rsu_id, cpu_frequency=8e9)
        
        self.connected_vehicles = set()
        self.transmitting_tasks = {}
        
        self.total_data_transmitted = 0.0
        self.total_transmission_energy = 0.0
        
    def is_vehicle_in_range(self, vehicle_pos):
        distance = np.sqrt(
            (vehicle_pos[0] - self.position[0])**2 +
            (vehicle_pos[1] - self.position[1])**2
        )
        return distance <= self.coverage_radius
    
    def calculate_transmission_rate(self, vehicle_pos):
        distance = np.sqrt(
            (vehicle_pos[0] - self.position[0])**2 +
            (vehicle_pos[1] - self.position[1])**2
        )
        distance = max(distance, 1.0)
        
        path_loss = 128.1 + 37.6 * np.log10(distance / 1000)
        snr_linear = 10 ** ((self.tx_power - path_loss - 114) / 10)
        
        spectral_efficiency = np.log2(1 + snr_linear)
        data_rate = self.bandwidth * spectral_efficiency * 0.5
        
        return max(data_rate, 1e6)
    
    def start_transmission(self, task, vehicle_pos, current_time):
        data_rate = self.calculate_transmission_rate(vehicle_pos)
        transmission_time = task.data_size * 8 / data_rate
        
        self.transmitting_tasks[task.task_id] = {
            'task': task,
            'data_rate': data_rate,
            'remaining_time': transmission_time,
            'start_time': current_time
        }
        
        task.transmission_start = current_time
        return transmission_time
    
    def update_transmissions(self, current_time, time_step):
        completed_transmissions = []
        
        for task_id, trans_info in list(self.transmitting_tasks.items()):
            trans_info['remaining_time'] -= time_step
            
            if trans_info['remaining_time'] <= 0:
                task = trans_info['task']
                task.transmission_end = current_time
                
                self.edge_server.offload_task(task, current_time)
                self.total_data_transmitted += task.data_size
                
                completed_transmissions.append(task_id)
        
        for task_id in completed_transmissions:
            del self.transmitting_tasks[task_id]
        
        return len(completed_transmissions)
    
    def update(self, current_time, time_step):
        self.update_transmissions(current_time, time_step)
        self.edge_server.update(current_time, time_step)
    
    def get_stats(self):
        return {
            'rsu_id': self.rsu_id,
            'position': self.position,
            'connected_vehicles': len(self.connected_vehicles),
            'data_transmitted': self.total_data_transmitted,
            'server_stats': self.edge_server.get_stats()
        }

class Vehicle:
    def __init__(self, vehicle_id, position, velocity, 
                 local_cpu_frequency=2e9, battery_capacity=100.0):
        self.vehicle_id = vehicle_id
        self.position = np.array(position)
        self.velocity = np.array(velocity)
        
        self.local_cpu_frequency = local_cpu_frequency
        self.battery_capacity = battery_capacity
        self.battery_level = battery_capacity
        
        self.local_task_queue = MM1Queue(local_cpu_frequency, f'vehicle_{vehicle_id}')
        
        self.task_counter = 0
        self.generated_tasks = []
        self.completed_tasks = []
        
        self.decision_history = []
        
    def generate_task(self, current_time):
        self.task_counter += 1
        
        rand = np.random.random()
        if rand < 0.6:
            task_type = 'radar_pointcloud'
            data_size = np.random.uniform(0.5, 2.0) * 1e6
            cpu_cycles = np.random.uniform(1e9, 5e9)
            max_latency = 100.0
        elif rand < 0.9:
            task_type = 'camera_image'
            data_size = np.random.uniform(1.0, 5.0) * 1e6
            cpu_cycles = np.random.uniform(5e9, 20e9)
            max_latency = 200.0
        else:
            task_type = 'lidar_frame'
            data_size = np.random.uniform(5.0, 20.0) * 1e6
            cpu_cycles = np.random.uniform(20e9, 100e9)
            max_latency = 50.0
        
        task = Task(
            task_id=f'veh{self.vehicle_id}_t{self.task_counter}',
            vehicle_id=self.vehicle_id,
            task_type=task_type,
            data_size=data_size,
            cpu_cycles=cpu_cycles,
            max_latency=max_latency,
            arrival_time=current_time
        )
        
        self.generated_tasks.append(task)
        return task
    
    def make_offload_decision(self, task, rsus):
        best_rsu = None
        best_score = float('inf')
        
        for rsu in rsus:
            if rsu.is_vehicle_in_range(self.position):
                trans_rate = rsu.calculate_transmission_rate(self.position)
                trans_time = task.data_size * 8 / trans_rate
                
                queue_len = len(rsu.edge_server.task_queue.queue)
                estimated_wait = queue_len * 0.01
                
                remote_processing = task.cpu_cycles / rsu.edge_server.cpu_frequency
                remote_total = trans_time + estimated_wait + remote_processing
                
                local_processing = task.cpu_cycles / self.local_cpu_frequency
                
                energy_local = (self.local_cpu_frequency / 1e9) ** 2 * local_processing
                energy_remote = trans_time * 0.5
                
                score = remote_total * 0.7 + energy_remote * 0.3
                
                if score < best_score:
                    best_score = score
                    best_rsu = rsu
        
        if best_rsu is not None:
            local_time = task.cpu_cycles / self.local_cpu_frequency
            
            if best_score * 1.2 < local_time:
                return 'offload', best_rsu
        
        return 'local', None
    
    def process_task_locally(self, task, current_time):
        self.local_task_queue.add_task(task, current_time)
    
    def update_position(self, time_step):
        self.position += self.velocity * time_step
        
        if self.position[0] < 50 or self.position[0] > 950:
            self.velocity[0] = -self.velocity[0]
            self.position[0] = np.clip(self.position[0], 50, 950)
        if self.position[1] < 50 or self.position[1] > 950:
            self.velocity[1] = -self.velocity[1]
            self.position[1] = np.clip(self.position[1], 50, 950)
    
    def update(self, current_time, time_step):
        self.update_position(time_step)
        self.local_task_queue.update(current_time, time_step)
    
    def get_stats(self):
        local_stats = self.local_task_queue.get_stats()
        
        offloaded = sum(1 for t in self.generated_tasks if t.offload_decision == 'offload')
        local = sum(1 for t in self.generated_tasks if t.offload_decision == 'local')
        
        return {
            'vehicle_id': self.vehicle_id,
            'position': self.position.tolist(),
            'tasks_generated': len(self.generated_tasks),
            'tasks_offloaded': offloaded,
            'tasks_local': local,
            'local_stats': local_stats
        }

class MECSimulation:
    def __init__(self, num_vehicles=30, num_rsus=6, sim_time=120.0):
        self.num_vehicles = num_vehicles
        self.num_rsus = num_rsus
        self.sim_time = sim_time
        self.time_step = 0.01
        
        self.vehicles = {}
        self.rsus = {}
        
        self.global_task_counter = 0
        self.event_log = []
        
        self.time_series_data = defaultdict(list)
        self.decision_log = []
        
        self.frames_data = []
        
    def setup_topology(self):
        rsu_positions = [
            (250.0, 250.0),
            (750.0, 250.0),
            (500.0, 500.0),
            (250.0, 750.0),
            (750.0, 750.0),
            (500.0, 150.0),
            (500.0, 850.0)
        ]
        
        for i in range(min(self.num_rsus, len(rsu_positions))):
            self.rsus[i] = RSU(i, rsu_positions[i])
        
        for i in range(self.num_vehicles):
            x = 100.0 + np.random.random() * 800.0
            y = 100.0 + np.random.random() * 800.0
            
            speed = 5.0 + np.random.random() * 15.0
            angle = np.random.random() * 2 * np.pi
            velocity = [speed * np.cos(angle), speed * np.sin(angle)]
            
            self.vehicles[i] = Vehicle(i, (x, y), velocity)
    
    def run_simulation(self, visualize=True):
        print("=" * 70)
        print("MEC EDGE COMPUTING OFFLOADING SIMULATION")
        print("=" * 70)
        print(f"Number of Vehicles: {self.num_vehicles}")
        print(f"Number of RSUs: {self.num_rsus}")
        print(f"Simulation Time: {self.sim_time}s")
        print("=" * 70 + "\n")
        
        self.setup_topology()
        
        num_steps = int(self.sim_time / self.time_step)
        
        for step in range(num_steps):
            current_time = step * self.time_step
            
            for vid, vehicle in self.vehicles.items():
                if np.random.random() < 0.05:
                    task = vehicle.generate_task(current_time)
                    
                    decision, target_rsu = vehicle.make_offload_decision(task, list(self.rsus.values()))
                    task.offload_decision = decision
                    
                    self.decision_log.append({
                        'time': current_time,
                        'vehicle': vid,
                        'task': task.task_id,
                        'task_type': task.task_type,
                        'data_size': task.data_size,
                        'decision': decision,
                        'target_rsu': target_rsu.rsu_id if target_rsu else None
                    })
                    
                    if decision == 'offload' and target_rsu:
                        task.target_rsu = target_rsu.rsu_id
                        target_rsu.start_transmission(task, vehicle.position, current_time)
                    else:
                        vehicle.process_task_locally(task, current_time)
            
            for vid, vehicle in self.vehicles.items():
                vehicle.update(current_time, self.time_step)
            
            for rid, rsu in self.rsus.items():
                rsu.update(current_time, self.time_step)
            
            if step % 100 == 0:
                self.record_time_series(current_time)
                
                if visualize and step % 500 == 0:
                    self.capture_frame(current_time)
            
            if step % 1000 == 0:
                progress = (step / num_steps) * 100
                print(f"Progress: {progress:.1f}% ({current_time:.1f}s)", end='\r')
        
        print("\n\nSimulation complete!")
    
    def record_time_series(self, time):
        total_offloaded = 0
        total_local = 0
        total_tasks = 0
        
        for vehicle in self.vehicles.values():
            for task in vehicle.generated_tasks:
                if task.offload_decision == 'offload':
                    total_offloaded += 1
                elif task.offload_decision == 'local':
                    total_local += 1
                total_tasks += 1
        
        avg_queue_length = np.mean([
            len(rsu.edge_server.task_queue.queue)
            for rsu in self.rsus.values()
        ])
        
        self.time_series_data['time'].append(time)
        self.time_series_data['total_tasks'].append(total_tasks)
        self.time_series_data['offloaded_tasks'].append(total_offloaded)
        self.time_series_data['local_tasks'].append(total_local)
        self.time_series_data['avg_rsu_queue'].append(avg_queue_length)
    
    def capture_frame(self, time):
        frame_data = {
            'time': time,
            'vehicles': [],
            'rsus': []
        }
        
        for vid, vehicle in self.vehicles.items():
            frame_data['vehicles'].append({
                'id': vid,
                'x': vehicle.position[0],
                'y': vehicle.position[1],
                'tasks_local': vehicle.local_task_queue.total_tasks_processed
            })
        
        for rid, rsu in self.rsus.items():
            frame_data['rsus'].append({
                'id': rid,
                'x': rsu.position[0],
                'y': rsu.position[1],
                'queue_length': len(rsu.edge_server.task_queue.queue),
                'coverage': rsu.coverage_radius
            })
        
        self.frames_data.append(frame_data)
    
    def print_results(self):
        print("\n" + "=" * 70)
        print("MEC OFFLOADING PERFORMANCE ANALYSIS")
        print("=" * 70)
        
        total_tasks = 0
        total_offloaded = 0
        total_local = 0
        total_completed = 0
        
        for vehicle in self.vehicles.values():
            for task in vehicle.generated_tasks:
                total_tasks += 1
                if task.offload_decision == 'offload':
                    total_offloaded += 1
                elif task.offload_decision == 'local':
                    total_local += 1
                if task.completed:
                    total_completed += 1
        
        print(f"\n[Task Statistics]")
        print(f"  Total Tasks Generated:   {total_tasks}")
        print(f"  Tasks Offloaded to MEC:  {total_offloaded} ({total_offloaded/total_tasks*100:.1f}%)")
        print(f"  Tasks Processed Locally: {total_local} ({total_local/total_tasks*100:.1f}%)")
        print(f"  Tasks Completed:         {total_completed}")
        
        print(f"\n[RSU Statistics]")
        for rid, rsu in self.rsus.items():
            stats = rsu.get_stats()
            server_stats = stats['server_stats']
            print(f"\n  RSU {rid} at {stats['position']}:")
            print(f"    Tasks Processed:       {server_stats['total_tasks']}")
            print(f"    Avg Queue Length:      {server_stats['avg_queue_length']:.2f}")
            print(f"    Avg Waiting Time:      {server_stats['avg_waiting_time']*1000:.2f} ms")
            print(f"    Avg Processing Time:   {server_stats['avg_processing_time']*1000:.2f} ms")
            print(f"    Data Transmitted:      {stats['data_transmitted']/1e6:.2f} MB")
        
        print("\n" + "=" * 70)
    
    def generate_visualization(self, output_dir):
        os.makedirs(output_dir, exist_ok=True)
        
        self.plot_offloading_decisions(output_dir)
        self.plot_queue_dynamics(output_dir)
        self.create_animation(output_dir)
        self.plot_task_type_analysis(output_dir)
        
        print(f"\nVisualizations saved to: {output_dir}")
    
    def plot_offloading_decisions(self, output_dir):
        fig, axes = plt.subplots(2, 2, figsize=(15, 12))
        
        ts_df = pd.DataFrame(self.time_series_data)
        
        ax = axes[0, 0]
        ax.plot(ts_df['time'], ts_df['offloaded_tasks'], label='Offloaded', linewidth=2)
        ax.plot(ts_df['time'], ts_df['local_tasks'], label='Local', linewidth=2)
        ax.set_xlabel('Time (s)')
        ax.set_ylabel('Number of Tasks')
        ax.set_title('Task Offloading vs Local Processing')
        ax.legend()
        ax.grid(True, alpha=0.3)
        
        ax = axes[0, 1]
        if len(ts_df) > 0:
            offload_ratio = ts_df['offloaded_tasks'] / (ts_df['offloaded_tasks'] + ts_df['local_tasks'] + 1e-6) * 100
            ax.plot(ts_df['time'], offload_ratio, linewidth=2, color='green')
            ax.set_xlabel('Time (s)')
            ax.set_ylabel('Offloading Ratio (%)')
            ax.set_title('Offloading Ratio Over Time')
            ax.grid(True, alpha=0.3)
        
        ax = axes[1, 0]
        decision_df = pd.DataFrame(self.decision_log)
        if len(decision_df) > 0:
            task_type_stats = decision_df.groupby('task_type')['decision'].value_counts(normalize=True).unstack()
            task_type_stats.plot(kind='bar', stacked=True, ax=ax, alpha=0.7)
            ax.set_xlabel('Task Type')
            ax.set_ylabel('Proportion')
            ax.set_title('Offloading Decisions by Task Type')
            ax.legend(title='Decision')
            ax.tick_params(axis='x', rotation=15)
        
        ax = axes[1, 1]
        ax.plot(ts_df['time'], ts_df['avg_rsu_queue'], linewidth=2, color='red')
        ax.set_xlabel('Time (s)')
        ax.set_ylabel('Average Queue Length')
        ax.set_title('RSU Server Queue Dynamics')
        ax.grid(True, alpha=0.3)
        
        plt.tight_layout()
        plt.savefig(os.path.join(output_dir, 'mec_analysis.png'), dpi=150)
        plt.close()
        
        print("  Generated: mec_analysis.png")
    
    def plot_task_type_analysis(self, output_dir):
        decision_df = pd.DataFrame(self.decision_log)
        
        if len(decision_df) == 0:
            return
        
        fig, ax = plt.subplots(figsize=(10, 6))
        
        task_summary = decision_df.groupby('task_type').agg({
            'data_size': ['mean', 'count']
        }).round(2)
        
        task_summary.columns = ['avg_data_size_MB', 'count']
        task_summary['avg_data_size_MB'] /= 1e6
        
        colors = ['#1f77b4', '#ff7f0e', '#2ca02c']
        task_summary['avg_data_size_MB'].plot(kind='bar', ax=ax, color=colors, alpha=0.7)
        
        for i, (idx, row) in enumerate(task_summary.iterrows()):
            ax.text(i, row['avg_data_size_MB'] + 0.1, 
                   f"{row['avg_data_size_MB']:.1f} MB\n(n={int(row['count'])})",
                   ha='center', va='bottom')
        
        ax.set_xlabel('Task Type')
        ax.set_ylabel('Average Data Size (MB)')
        ax.set_title('Task Type Distribution and Data Size')
        ax.tick_params(axis='x', rotation=0)
        ax.grid(True, alpha=0.3, axis='y')
        
        plt.tight_layout()
        plt.savefig(os.path.join(output_dir, 'task_types.png'), dpi=150)
        plt.close()
        
        print("  Generated: task_types.png")
    
    def plot_queue_dynamics(self, output_dir):
        fig, ax = plt.subplots(figsize=(12, 6))
        
        for rid, rsu in self.rsus.items():
            queue_hist = rsu.edge_server.task_queue.queue_length_history
            
            downsample = max(1, len(queue_hist) // 500)
            sampled = queue_hist[::downsample]
            times = np.arange(len(sampled)) * self.time_step * downsample
            
            ax.plot(times, sampled, label=f'RSU {rid}', linewidth=1.5, alpha=0.8)
        
        ax.set_xlabel('Time (s)')
        ax.set_ylabel('Queue Length')
        ax.set_title('RSU Task Queue Dynamics')
        ax.legend()
        ax.grid(True, alpha=0.3)
        
        plt.tight_layout()
        plt.savefig(os.path.join(output_dir, 'queue_dynamics.png'), dpi=150)
        plt.close()
        
        print("  Generated: queue_dynamics.png")
    
    def create_animation(self, output_dir):
        if not self.frames_data:
            print("  Skipping animation (no frames captured)")
            return
        
        fig, ax = plt.subplots(figsize=(10, 10))
        
        ax.set_xlim(0, 1000)
        ax.set_ylim(0, 1000)
        ax.set_aspect('equal')
        ax.set_xlabel('X Position (m)')
        ax.set_ylabel('Y Position (m)')
        ax.set_title('MEC Offloading Simulation')
        ax.grid(True, alpha=0.3)
        
        rsu_circles = []
        for rsu_data in self.frames_data[0]['rsus']:
            circle = Circle((rsu_data['x'], rsu_data['y']), rsu_data['coverage'],
                          alpha=0.1, color='blue')
            ax.add_patch(circle)
            rsu_circles.append(circle)
        
        vehicle_scatter = ax.scatter([], [], c='red', s=50, label='Vehicles')
        rsu_scatter = ax.scatter([], [], c='blue', s=200, marker='s', label='RSUs')
        
        time_text = ax.text(0.02, 0.98, '', transform=ax.transAxes,
                           va='top', bbox=dict(facecolor='white', alpha=0.8))
        
        ax.legend()
        
        def update(frame):
            frame_data = self.frames_data[frame]
            
            vehicle_x = [v['x'] for v in frame_data['vehicles']]
            vehicle_y = [v['y'] for v in frame_data['vehicles']]
            vehicle_scatter.set_offsets(np.column_stack((vehicle_x, vehicle_y)))
            
            rsu_x = [r['x'] for r in frame_data['rsus']]
            rsu_y = [r['y'] for r in frame_data['rsus']]
            rsu_scatter.set_offsets(np.column_stack((rsu_x, rsu_y)))
            
            for i, rsu_data in enumerate(frame_data['rsus']):
                queue_norm = min(rsu_data['queue_length'] / 10, 1.0)
                rsu_circles[i].set_alpha(0.1 + queue_norm * 0.2)
            
            time_text.set_text(f"Time: {frame_data['time']:.1f}s")
            
            return vehicle_scatter, rsu_scatter, time_text, *rsu_circles
        
        ani = animation.FuncAnimation(fig, update, frames=len(self.frames_data),
                                     interval=100, blit=True)
        
        try:
            writer = animation.PillowWriter(fps=10)
            ani.save(os.path.join(output_dir, 'mec_simulation.gif'), writer=writer)
            print("  Generated: mec_simulation.gif")
        except Exception as e:
            print(f"  Animation save failed: {e}")
        
        plt.close()
    
    def save_results(self, output_dir):
        os.makedirs(output_dir, exist_ok=True)
        
        results = {
            'config': {
                'num_vehicles': self.num_vehicles,
                'num_rsus': self.num_rsus,
                'sim_time': self.sim_time
            },
            'rsu_stats': {rid: rsu.get_stats() for rid, rsu in self.rsus.items()},
            'vehicle_stats': {vid: vehicle.get_stats() for vid, vehicle in self.vehicles.items()}
        }
        
        with open(os.path.join(output_dir, 'mec_results.json'), 'w') as f:
            json.dump(results, f, indent=2, default=str)
        
        decision_df = pd.DataFrame(self.decision_log)
        decision_df.to_csv(os.path.join(output_dir, 'offload_decisions.csv'), index=False)
        
        ts_df = pd.DataFrame(self.time_series_data)
        ts_df.to_csv(os.path.join(output_dir, 'mec_timeseries.csv'), index=False)
        
        print(f"\nResults saved to: {output_dir}")


def main():
    sim = MECSimulation(num_vehicles=30, num_rsus=6, sim_time=120.0)
    sim.run_simulation(visualize=True)
    sim.print_results()
    sim.save_results('../results')
    sim.generate_visualization('../results')


if __name__ == '__main__':
    main()
