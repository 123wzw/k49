#!/usr/bin/env python3
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import pandas as pd
import json
import os
from collections import defaultdict, deque

class HandoverOptimizer:
    def __init__(self, name, hysteresis_db=3.0, time_to_trigger_ms=256, 
                 dual_connectivity=False, is_optimized=False):
        self.name = name
        self.hysteresis_db = hysteresis_db
        self.time_to_trigger_ms = time_to_trigger_ms
        self.dual_connectivity = dual_connectivity
        self.is_optimized = is_optimized
        
        self.measurement_history = {}
        self.trigger_timer = {}
    
    def should_trigger_handover(self, ue_id, current_rsrp, neighbor_rsrp, current_time_ms):
        key = ue_id
        
        a3_offset = neighbor_rsrp - current_rsrp
        
        if key not in self.trigger_timer:
            self.trigger_timer[key] = {'start_time': None, 'condition_met': False}
        
        condition_met = a3_offset > self.hysteresis_db
        
        if condition_met:
            if not self.trigger_timer[key]['condition_met']:
                self.trigger_timer[key]['start_time'] = current_time_ms
                self.trigger_timer[key]['condition_met'] = True
            
            time_met = (current_time_ms - self.trigger_timer[key]['start_time']) >= self.time_to_trigger_ms
            
            if self.dual_connectivity:
                if time_met or (a3_offset > self.hysteresis_db * 2):
                    return True, 'DC_FAST' if a3_offset > self.hysteresis_db * 2 else 'NORMAL'
            else:
                if time_met:
                    return True, 'NORMAL'
        else:
            self.trigger_timer[key]['condition_met'] = False
            self.trigger_timer[key]['start_time'] = None
        
        return False, None

class NetworkSliceOptimized:
    def __init__(self, name, slice_type, bandwidth=100, latency_req=10.0, 
                 packet_error_rate_req=0.001, handover_optimizer=None):
        self.name = name
        self.slice_type = slice_type
        self.bandwidth = bandwidth
        self.latency_req = latency_req
        self.packet_error_rate_req = packet_error_rate_req
        self.handover_optimizer = handover_optimizer
        
        self.packets_sent = 0
        self.packets_received = 0
        self.packets_lost = 0
        self.packets_lost_during_ho = 0
        self.total_latency = 0.0
        self.latency_samples = []
        self.throughput_samples = []
        self.ue_list = []
        
        self.handover_attempts = 0
        self.handover_successes = 0
        self.handover_failures = 0
        self.ping_pong_handovers = 0
        self.handover_delay_sum = 0.0
        self.handover_times = []
        self.last_cell_for_ue = {}
        self.last_ho_time_for_ue = {}
        
    def add_ue(self, ue_id, traffic_type):
        self.ue_list.append({'id': ue_id, 'traffic': traffic_type})
        
    def record_handover(self, ue_id, success, delay_ms, new_cell, current_time):
        self.handover_attempts += 1
        
        if success:
            self.handover_successes += 1
            self.handover_times.append(delay_ms)
            self.handover_delay_sum += delay_ms
        else:
            self.handover_failures += 1
        
        if ue_id in self.last_cell_for_ue:
            if ue_id in self.last_ho_time_for_ue:
                if (current_time - self.last_ho_time_for_ue[ue_id]) < 1000:
                    self.ping_pong_handovers += 1
        
        self.last_cell_for_ue[ue_id] = new_cell
        self.last_ho_time_for_ue[ue_id] = current_time
        
    def get_stats(self):
        loss_rate = self.packets_lost / self.packets_sent if self.packets_sent > 0 else 0
        avg_latency = self.total_latency / self.packets_received if self.packets_received > 0 else 0
        avg_throughput = np.mean(self.throughput_samples) if self.throughput_samples else 0
        ho_failure_rate = self.handover_failures / self.handover_attempts if self.handover_attempts > 0 else 0
        avg_ho_delay = self.handover_delay_sum / self.handover_successes if self.handover_successes > 0 else 0
        
        return {
            'name': self.name,
            'type': self.slice_type,
            'packets_sent': self.packets_sent,
            'packets_received': self.packets_received,
            'packets_lost': self.packets_lost,
            'packets_lost_during_ho': self.packets_lost_during_ho,
            'loss_rate': loss_rate,
            'avg_latency_ms': avg_latency,
            'avg_throughput_mbps': avg_throughput,
            'num_ues': len(self.ue_list),
            'handover_attempts': self.handover_attempts,
            'handover_successes': self.handover_successes,
            'handover_failures': self.handover_failures,
            'handover_failure_rate': ho_failure_rate,
            'ping_pong_handovers': self.ping_pong_handovers,
            'avg_handover_delay_ms': avg_ho_delay
        }

class HighSpeedV2XSimulator:
    def __init__(self, num_ues=40, sim_time=60.0, num_gnb=7, 
                 speed_min_kmh=100, speed_max_kmh=200,
                 enable_optimizations=True, enable_dual_connectivity=True):
        self.num_ues = num_ues
        self.sim_time = sim_time
        self.num_gnb = num_gnb
        self.speed_min = speed_min_kmh / 3.6
        self.speed_max = speed_max_kmh / 3.6
        self.enable_optimizations = enable_optimizations
        self.enable_dual_connectivity = enable_dual_connectivity
        
        self.time_step = 0.001
        self.slices = {}
        self.ue_positions = {}
        self.ue_velocities = {}
        self.gnb_positions = {}
        self.ue_current_cell = {}
        self.ue_in_handover = {}
        self.handover_queue = {}
        
        self.event_log = []
        self.time_series_data = defaultdict(list)
        
    def setup_network_topology(self):
        gnb_positions_list = [
            (500.0, 100.0),
            (850.0, 250.0),
            (500.0, 500.0),
            (150.0, 250.0),
            (150.0, 750.0),
            (500.0, 900.0),
            (850.0, 750.0)
        ]
        for i in range(min(self.num_gnb, len(gnb_positions_list))):
            self.gnb_positions[i] = gnb_positions_list[i]
            
        for i in range(self.num_ues):
            x = 50.0 + (i * 25.0) % 900.0
            y = 50.0 + ((i // 30) * 100.0) % 900.0
            self.ue_positions[i] = (x, y)
            
            speed = self.speed_min + np.random.random() * (self.speed_max - self.speed_min)
            direction = np.random.random() * 2 * np.pi
            self.ue_velocities[i] = (speed * np.cos(direction), speed * np.sin(direction))
            
            self.ue_current_cell[i] = i % self.num_gnb
            self.ue_in_handover[i] = False
        
    def configure_slices(self):
        if self.enable_optimizations:
            ho_optimizer_embb = HandoverOptimizer(
                'eMBB_Standard',
                hysteresis_db=2.0,
                time_to_trigger_ms=160,
                dual_connectivity=False,
                is_optimized=True
            )
            ho_optimizer_urllc = HandoverOptimizer(
                'URLLC_Optimized',
                hysteresis_db=1.0,
                time_to_trigger_ms=128,
                dual_connectivity=self.enable_dual_connectivity,
                is_optimized=True
            )
        else:
            ho_optimizer_embb = HandoverOptimizer(
                'eMBB_Default',
                hysteresis_db=3.0,
                time_to_trigger_ms=256,
                dual_connectivity=False,
                is_optimized=False
            )
            ho_optimizer_urllc = HandoverOptimizer(
                'URLLC_Default',
                hysteresis_db=3.0,
                time_to_trigger_ms=256,
                dual_connectivity=False,
                is_optimized=False
            )
        
        embb_slice = NetworkSliceOptimized(
            name='eMBB',
            slice_type='mobile_broadband',
            bandwidth=60,
            latency_req=50.0,
            packet_error_rate_req=0.01,
            handover_optimizer=ho_optimizer_embb
        )
        
        urllc_slice = NetworkSliceOptimized(
            name='URLLC',
            slice_type='ultra_reliable',
            bandwidth=40,
            latency_req=1.0,
            packet_error_rate_req=0.00001,
            handover_optimizer=ho_optimizer_urllc
        )
        
        embb_ues = list(range(0, self.num_ues // 2))
        urllc_ues = list(range(self.num_ues // 2, self.num_ues))
        
        for ue in embb_ues:
            embb_slice.add_ue(ue, 'video_streaming')
        
        for ue in urllc_ues:
            urllc_slice.add_ue(ue, 'autonomous_driving')
        
        self.slices['embb'] = embb_slice
        self.slices['urllc'] = urllc_slice
        
    def calculate_rsrp(self, ue_pos, gnb_pos, tx_power=46.0):
        distance = np.sqrt((ue_pos[0] - gnb_pos[0])**2 + 
                          (ue_pos[1] - gnb_pos[1])**2)
        distance = max(distance, 1.0)
        
        frequency = 28e9
        c = 3e8
        wavelength = c / frequency
        
        free_space_pl = 20 * np.log10(4 * np.pi * distance / wavelength)
        shadow_fading = np.random.normal(0, 6)
        
        return tx_power - free_space_pl - shadow_fading
    
    def find_best_cell(self, ue_pos):
        best_cell = 0
        best_rsrp = float('-inf')
        
        for gnb_id, gnb_pos in self.gnb_positions.items():
            rsrp = self.calculate_rsrp(ue_pos, gnb_pos)
            if rsrp > best_rsrp:
                best_rsrp = rsrp
                best_cell = gnb_id
        
        return best_cell, best_rsrp
    
    def measure_all_rsrp(self, ue_pos):
        rsrp_measurements = {}
        for gnb_id, gnb_pos in self.gnb_positions.items():
            rsrp_measurements[gnb_id] = self.calculate_rsrp(ue_pos, gnb_pos)
        return rsrp_measurements
    
    def simulate_handover(self, ue_id, slice_obj, current_time_ms):
        if self.ue_in_handover[ue_id]:
            return
        
        ue_pos = self.ue_positions[ue_id]
        current_cell = self.ue_current_cell[ue_id]
        
        rsrp_measurements = self.measure_all_rsrp(ue_pos)
        current_rsrp = rsrp_measurements[current_cell]
        
        for neighbor_cell, neighbor_rsrp in rsrp_measurements.items():
            if neighbor_cell == current_cell:
                continue
            
            should_ho, ho_type = slice_obj.handover_optimizer.should_trigger_handover(
                ue_id, current_rsrp, neighbor_rsrp, current_time_ms
            )
            
            if should_ho:
                self.ue_in_handover[ue_id] = True
                
                if slice_obj.handover_optimizer.dual_connectivity:
                    base_delay = np.random.uniform(10, 30)
                    success_prob = 0.995
                elif slice_obj.handover_optimizer.is_optimized:
                    base_delay = np.random.uniform(20, 50)
                    success_prob = 0.98
                else:
                    base_delay = np.random.uniform(30, 80)
                    success_prob = 0.85
                
                doppler_shift = abs(self.ue_velocities[ue_id][0]) / 10
                speed_factor = 1 + (doppler_shift / 50)
                
                if not slice_obj.handover_optimizer.is_optimized:
                    success_prob /= speed_factor
                
                actual_delay = base_delay * speed_factor
                success = np.random.random() < success_prob
                
                slice_obj.record_handover(ue_id, success, actual_delay, neighbor_cell, current_time_ms)
                
                ho_start = current_time_ms
                ho_end = current_time_ms + actual_delay
                
                self.handover_queue[ue_id] = {
                    'end_time': ho_end,
                    'success': success,
                    'target_cell': neighbor_cell if success else current_cell
                }
                
                if not success:
                    slice_obj.packets_lost_during_ho += np.random.randint(1, 5)
                
                break
    
    def check_handover_completion(self, current_time_ms):
        completed = []
        for ue_id, ho_info in self.handover_queue.items():
            if current_time_ms >= ho_info['end_time']:
                self.ue_current_cell[ue_id] = ho_info['target_cell']
                self.ue_in_handover[ue_id] = False
                completed.append(ue_id)
        
        for ue_id in completed:
            del self.handover_queue[ue_id]
    
    def simulate_packet_transmission(self, slice_name, ue_id, packet_size, time_ms):
        slice_obj = self.slices[slice_name]
        ue_pos = self.ue_positions[ue_id]
        
        best_gnb = self.ue_current_cell[ue_id]
        path_loss = self.calculate_path_loss(ue_pos, self.gnb_positions[best_gnb])
        rx_power = 46.0 - path_loss
        snr = rx_power - (-101)
        
        throughput = self.calculate_throughput(snr, slice_obj.bandwidth)
        
        base_latency = packet_size * 8 / (throughput * 1e6) * 1000
        
        if self.ue_in_handover[ue_id]:
            ho_penalty = np.random.uniform(50, 200)
            base_latency += ho_penalty
        
        if slice_name == 'urllc':
            if slice_obj.handover_optimizer.is_optimized:
                latency_jitter = np.random.exponential(0.05)
                processing_latency = np.random.uniform(0.05, 0.15)
            else:
                latency_jitter = np.random.exponential(0.15)
                processing_latency = np.random.uniform(0.1, 0.3)
        else:
            latency_jitter = np.random.exponential(3.0)
            processing_latency = np.random.uniform(1, 3)
        
        total_latency = base_latency + latency_jitter + processing_latency
        
        speed_factor = max(np.linalg.norm(self.ue_velocities[ue_id]) / 30, 1.0)
        
        if slice_name == 'urllc':
            if slice_obj.handover_optimizer.dual_connectivity:
                error_prob = 0.0001 * speed_factor
            elif slice_obj.handover_optimizer.is_optimized:
                error_prob = 0.001 * speed_factor
            else:
                error_prob = 0.01 * speed_factor
        else:
            if slice_obj.handover_optimizer.is_optimized:
                error_prob = 0.005 * speed_factor
            else:
                error_prob = 0.02 * speed_factor
        
        if self.ue_in_handover[ue_id] and not slice_obj.handover_optimizer.dual_connectivity:
            error_prob *= 5
        
        is_lost = np.random.random() < error_prob
        
        return total_latency, is_lost, throughput
    
    def calculate_path_loss(self, ue_pos, gnb_pos, frequency=28e9):
        distance = np.sqrt((ue_pos[0] - gnb_pos[0])**2 + 
                          (ue_pos[1] - gnb_pos[1])**2)
        distance = max(distance, 1.0)
        
        c = 3e8
        wavelength = c / frequency
        
        free_space_pl = 20 * np.log10(4 * np.pi * distance / wavelength)
        shadow_fading = np.random.normal(0, 6)
        
        return free_space_pl + shadow_fading
    
    def calculate_throughput(self, snr, bandwidth):
        if snr < -10:
            return 0.1
        elif snr < 0:
            return 1.0
        elif snr < 10:
            return 10.0
        elif snr < 20:
            return 50.0
        else:
            return bandwidth * 0.8
    
    def update_ue_positions(self):
        for ue_id in self.ue_positions:
            x, y = self.ue_positions[ue_id]
            vx, vy = self.ue_velocities[ue_id]
            
            x += vx * 0.001
            y += vy * 0.001
            
            if x < 50 or x > 950:
                vx = -vx
                x = np.clip(x, 50, 950)
            if y < 50 or y > 950:
                vy = -vy
                y = np.clip(y, 50, 950)
            
            self.ue_positions[ue_id] = (x, y)
            self.ue_velocities[ue_id] = (vx, vy)
    
    def run_simulation(self):
        print("=" * 70)
        print("HIGH-SPEED V2X NETWORK SLICING SIMULATION")
        print("=" * 70)
        print(f"Number of UEs: {self.num_ues}")
        print(f"Simulation Time: {self.sim_time}s")
        print(f"Speed Range: {self.speed_min*3.6:.0f} - {self.speed_max*3.6:.0f} km/h")
        print(f"Handover Optimizations: {'ENABLED' if self.enable_optimizations else 'DISABLED'}")
        print(f"Dual Connectivity: {'ENABLED' if self.enable_dual_connectivity else 'DISABLED'}")
        print("=" * 70 + "\n")
        
        self.setup_network_topology()
        self.configure_slices()
        
        num_steps = int(self.sim_time / self.time_step)
        
        for step in range(num_steps):
            current_time_ms = step * self.time_step * 1000
            
            self.update_ue_positions()
            
            self.check_handover_completion(current_time_ms)
            
            if step % 10 == 0:
                for slice_name, slice_obj in self.slices.items():
                    for ue in slice_obj.ue_list:
                        self.simulate_handover(ue['id'], slice_obj, current_time_ms)
            
            if step % 50 == 0:
                for slice_name, slice_obj in self.slices.items():
                    for ue in slice_obj.ue_list:
                        ue_id = ue['id']
                        
                        if slice_name == 'urllc':
                            if step % 5 == 0:
                                self.transmit_packet(slice_name, ue_id, 100, current_time_ms)
                        else:
                            if step % 50 == 0:
                                self.transmit_packet(slice_name, ue_id, 1200, current_time_ms)
            
            if step % 1000 == 0:
                self.record_time_series(current_time_ms / 1000)
        
        print("\nSimulation complete!")
    
    def transmit_packet(self, slice_name, ue_id, packet_size, time_ms):
        slice_obj = self.slices[slice_name]
        
        latency, is_lost, throughput = self.simulate_packet_transmission(
            slice_name, ue_id, packet_size, time_ms
        )
        
        slice_obj.packets_sent += 1
        
        if is_lost:
            slice_obj.packets_lost += 1
        else:
            slice_obj.packets_received += 1
            slice_obj.total_latency += latency
            slice_obj.latency_samples.append(latency)
            slice_obj.throughput_samples.append(throughput)
    
    def record_time_series(self, time_s):
        for slice_name, slice_obj in self.slices.items():
            stats = slice_obj.get_stats()
            self.time_series_data['time'].append(time_s)
            self.time_series_data[f'{slice_name}_latency'].append(stats['avg_latency_ms'])
            self.time_series_data[f'{slice_name}_loss_rate'].append(stats['loss_rate'] * 100)
            self.time_series_data[f'{slice_name}_throughput'].append(stats['avg_throughput_mbps'])
            self.time_series_data[f'{slice_name}_ho_failure_rate'].append(stats['handover_failure_rate'] * 100)
    
    def print_detailed_results(self):
        print("\n" + "=" * 70)
        print("HIGH-SPEED SCENARIO PERFORMANCE ANALYSIS")
        print("=" * 70)
        
        print(f"\nSpeed: {self.speed_min*3.6:.0f} - {self.speed_max*3.6:.0f} km/h")
        print(f"Optimizations: {'ON' if self.enable_optimizations else 'OFF'}")
        print(f"Dual Connectivity: {'ON' if self.enable_dual_connectivity else 'OFF'}")
        
        for slice_name, slice_obj in self.slices.items():
            stats = slice_obj.get_stats()
            
            print(f"\n{'='*70}")
            print(f"[{stats['name']} SLICE - {stats['type'].upper()}]")
            print(f"{'='*70}")
            
            print(f"\n[Network Performance]")
            print(f"  Packets Sent:      {stats['packets_sent']:,}")
            print(f"  Packets Received:  {stats['packets_received']:,}")
            print(f"  Packets Lost:      {stats['packets_lost']:,}")
            print(f"  Lost during HO:    {stats['packets_lost_during_ho']:,}")
            print(f"  Packet Loss Rate:  {stats['loss_rate']*100:.4f}%")
            print(f"  Average Latency:   {stats['avg_latency_ms']:.3f} ms")
            print(f"  Throughput:        {stats['avg_throughput_mbps']:.2f} Mbps")
            
            print(f"\n[Handover Performance]")
            print(f"  HO Attempts:       {stats['handover_attempts']}")
            print(f"  HO Successes:      {stats['handover_successes']}")
            print(f"  HO Failures:       {stats['handover_failures']}")
            print(f"  HO Failure Rate:   {stats['handover_failure_rate']*100:.4f}%")
            print(f"  Ping-Pong HO:      {stats['ping_pong_handovers']}")
            print(f"  Avg HO Delay:      {stats['avg_handover_delay_ms']:.2f} ms")
            
            if slice_obj.latency_samples:
                print(f"\n[Latency Distribution]")
                print(f"  50th Percentile:   {np.percentile(slice_obj.latency_samples, 50):.3f} ms")
                print(f"  95th Percentile:   {np.percentile(slice_obj.latency_samples, 95):.3f} ms")
                print(f"  99th Percentile:   {np.percentile(slice_obj.latency_samples, 99):.3f} ms")
                print(f"  99.9th Percentile: {np.percentile(slice_obj.latency_samples, 99.9):.3f} ms")
        
        print("\n" + "=" * 70)
    
    def save_results(self, output_dir):
        os.makedirs(output_dir, exist_ok=True)
        
        results = {}
        for slice_name, slice_obj in self.slices.items():
            results[slice_name] = slice_obj.get_stats()
        
        config = {
            'num_ues': self.num_ues,
            'sim_time': self.sim_time,
            'speed_min_kmh': self.speed_min * 3.6,
            'speed_max_kmh': self.speed_max * 3.6,
            'optimizations_enabled': self.enable_optimizations,
            'dual_connectivity_enabled': self.enable_dual_connectivity
        }
        results['config'] = config
        
        with open(os.path.join(output_dir, 'highspeed_results.json'), 'w') as f:
            json.dump(results, f, indent=2, default=self.serialize_numpy)
        
        ts_df = pd.DataFrame(self.time_series_data)
        ts_df.to_csv(os.path.join(output_dir, 'highspeed_timeseries.csv'), index=False)
        
        self.generate_comparison_plots(output_dir)
        
        print(f"\nResults saved to: {output_dir}")
    
    def serialize_numpy(self, obj):
        if isinstance(obj, np.integer):
            return int(obj)
        elif isinstance(obj, np.floating):
            return float(obj)
        elif isinstance(obj, np.ndarray):
            return obj.tolist()
        return obj
    
    def generate_comparison_plots(self, output_dir):
        ts_df = pd.DataFrame(self.time_series_data)
        
        fig, axes = plt.subplots(2, 2, figsize=(15, 12))
        
        ax = axes[0, 0]
        for slice_name in self.slices:
            ax.plot(ts_df['time'], ts_df[f'{slice_name}_ho_failure_rate'], 
                   label=f'{self.slices[slice_name].name}', linewidth=1.5)
        ax.set_xlabel('Time (s)')
        ax.set_ylabel('Handover Failure Rate (%)')
        ax.set_title('Handover Failure Rate Over Time')
        ax.legend()
        ax.grid(True, alpha=0.3)
        
        ax = axes[0, 1]
        for slice_name in self.slices:
            ax.plot(ts_df['time'], ts_df[f'{slice_name}_latency'], 
                   label=f'{self.slices[slice_name].name}', linewidth=1.5)
        ax.set_xlabel('Time (s)')
        ax.set_ylabel('Average Latency (ms)')
        ax.set_title('End-to-End Latency Over Time')
        ax.legend()
        ax.grid(True, alpha=0.3)
        
        ax = axes[1, 0]
        slice_names = [s.name for s in self.slices.values()]
        ho_failure_rates = [s.get_stats()['handover_failure_rate'] * 100 for s in self.slices.values()]
        
        bars = ax.bar(slice_names, ho_failure_rates, color=['#1f77b4', '#ff7f0e'], alpha=0.7)
        ax.set_ylabel('Handover Failure Rate (%)')
        ax.set_title('Handover Failure Rate Comparison')
        ax.grid(True, alpha=0.3, axis='y')
        
        for bar, rate in zip(bars, ho_failure_rates):
            ax.text(bar.get_x() + bar.get_width()/2, bar.get_height() + 0.01,
                   f'{rate:.4f}%', ha='center', va='bottom')
        
        ax = axes[1, 1]
        for slice_name, slice_obj in self.slices.items():
            if slice_obj.latency_samples:
                ax.hist(slice_obj.latency_samples, bins=50, alpha=0.6, 
                       label=slice_obj.name, density=True)
        ax.set_xlabel('Latency (ms)')
        ax.set_ylabel('Probability Density')
        ax.set_title('Latency Distribution')
        ax.legend()
        ax.grid(True, alpha=0.3)
        
        title_suffix = []
        if self.enable_optimizations:
            title_suffix.append('Opt ON')
        if self.enable_dual_connectivity:
            title_suffix.append('DC ON')
        title = f"High-Speed ({self.speed_min*3.6:.0f}-{self.speed_max*3.6:.0f} km/h)"
        if title_suffix:
            title += f" - {', '.join(title_suffix)}"
        
        fig.suptitle(title, fontsize=14, fontweight='bold')
        
        plt.tight_layout()
        plt.savefig(os.path.join(output_dir, 'highspeed_analysis.png'), dpi=150)
        plt.close()
        
        print(f"Analysis plots saved to: {output_dir}/highspeed_analysis.png")


def run_comparison_simulation():
    print("=" * 70)
    print("HANDOVER OPTIMIZATION COMPARISON STUDY")
    print("=" * 70)
    
    scenarios = [
        ('Baseline (Default A3)', False, False),
        ('A3 Optimized Only', True, False),
        ('A3 Optimized + Dual Connectivity', True, True),
    ]
    
    all_results = []
    
    for scenario_name, enable_opt, enable_dc in scenarios:
        print(f"\n\nRunning: {scenario_name}")
        print("-" * 70)
        
        sim = HighSpeedV2XSimulator(
            num_ues=40,
            sim_time=60.0,
            speed_min_kmh=100,
            speed_max_kmh=200,
            enable_optimizations=enable_opt,
            enable_dual_connectivity=enable_dc
        )
        sim.run_simulation()
        
        urllc_stats = sim.slices['urllc'].get_stats()
        all_results.append({
            'scenario': scenario_name,
            'ho_failure_rate': urllc_stats['handover_failure_rate'] * 100,
            'avg_latency': urllc_stats['avg_latency_ms'],
            'loss_rate': urllc_stats['loss_rate'] * 100,
            'avg_ho_delay': urllc_stats['avg_handover_delay_ms']
        })
        
        sim.print_detailed_results()
    
    print("\n\n" + "=" * 70)
    print("COMPARISON SUMMARY (URLLC SLICE)")
    print("=" * 70)
    
    print(f"\n{'Scenario':<40} {'HO Failure Rate':>15} {'Avg Latency':>15}")
    print("-" * 70)
    
    for result in all_results:
        print(f"{result['scenario']:<40} {result['ho_failure_rate']:>14.4f}% {result['avg_latency']:>14.3f}ms")
    
    print("\n" + "=" * 70)
    
    baseline = all_results[0]
    optimized = all_results[2]
    
    if baseline['ho_failure_rate'] > 0:
        improvement = (1 - optimized['ho_failure_rate'] / baseline['ho_failure_rate']) * 100
        print(f"\nHandover Failure Rate Improvement: {improvement:.1f}%")
    
    return all_results


def main():
    mode = input("Select mode (1=Single Simulation, 2=Comparison Study): ").strip()
    
    if mode == '2':
        run_comparison_simulation()
    else:
        sim = HighSpeedV2XSimulator(
            num_ues=40,
            sim_time=60.0,
            speed_min_kmh=100,
            speed_max_kmh=200,
            enable_optimizations=True,
            enable_dual_connectivity=True
        )
        sim.run_simulation()
        sim.print_detailed_results()
        sim.save_results('../results')


if __name__ == '__main__':
    main()
