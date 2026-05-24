#!/usr/bin/env python3
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import pandas as pd
import json
import os
from collections import defaultdict

class NetworkSlice:
    def __init__(self, name, slice_type, bandwidth=100, latency_req=10.0, 
                 packet_error_rate_req=0.001, scheduler='round_robin'):
        self.name = name
        self.slice_type = slice_type
        self.bandwidth = bandwidth
        self.latency_req = latency_req
        self.packet_error_rate_req = packet_error_rate_req
        self.scheduler = scheduler
        
        self.packets_sent = 0
        self.packets_received = 0
        self.packets_lost = 0
        self.total_latency = 0.0
        self.latency_samples = []
        self.throughput_samples = []
        self.ue_list = []
        
    def add_ue(self, ue_id, traffic_type):
        self.ue_list.append({'id': ue_id, 'traffic': traffic_type})
        
    def get_stats(self):
        loss_rate = self.packets_lost / self.packets_sent if self.packets_sent > 0 else 0
        avg_latency = self.total_latency / self.packets_received if self.packets_received > 0 else 0
        avg_throughput = np.mean(self.throughput_samples) if self.throughput_samples else 0
        
        return {
            'name': self.name,
            'type': self.slice_type,
            'packets_sent': self.packets_sent,
            'packets_received': self.packets_received,
            'packets_lost': self.packets_lost,
            'loss_rate': loss_rate,
            'avg_latency_ms': avg_latency,
            'avg_throughput_mbps': avg_throughput,
            'num_ues': len(self.ue_list)
        }

class V2XNetworkSimulator:
    def __init__(self, num_ues=40, sim_time=60.0, num_gnb=4):
        self.num_ues = num_ues
        self.sim_time = sim_time
        self.num_gnb = num_gnb
        self.time_step = 0.001
        
        self.slices = {}
        self.ue_positions = {}
        self.gnb_positions = {}
        self.channel_conditions = defaultdict(dict)
        
        self.event_log = []
        self.time_series_data = defaultdict(list)
        
    def setup_network_topology(self):
        gnb_positions_list = [
            (250.0, 250.0),
            (750.0, 250.0),
            (250.0, 750.0),
            (750.0, 750.0)
        ]
        for i in range(min(self.num_gnb, len(gnb_positions_list))):
            self.gnb_positions[i] = gnb_positions_list[i]
            
        for i in range(self.num_ues):
            x = 100.0 + (i * 50.0) % 900.0
            y = 100.0 + ((i // 20) * 100.0) % 900.0
            self.ue_positions[i] = (x, y)
            
    def configure_slices(self):
        embb_slice = NetworkSlice(
            name='eMBB',
            slice_type='mobile_broadband',
            bandwidth=60,
            latency_req=50.0,
            packet_error_rate_req=0.01,
            scheduler='proportional_fair'
        )
        
        urllc_slice = NetworkSlice(
            name='URLLC',
            slice_type='ultra_reliable',
            bandwidth=40,
            latency_req=1.0,
            packet_error_rate_req=0.00001,
            scheduler='priority'
        )
        
        embb_ues = list(range(0, self.num_ues // 2))
        urllc_ues = list(range(self.num_ues // 2, self.num_ues))
        
        for ue in embb_ues:
            embb_slice.add_ue(ue, 'video_streaming')
        
        for ue in urllc_ues:
            urllc_slice.add_ue(ue, 'autonomous_driving')
        
        self.slices['embb'] = embb_slice
        self.slices['urllc'] = urllc_slice
        
    def calculate_path_loss(self, ue_pos, gnb_pos, frequency=28e9):
        distance = np.sqrt((ue_pos[0] - gnb_pos[0])**2 + 
                          (ue_pos[1] - gnb_pos[1])**2)
        distance = max(distance, 1.0)
        
        c = 3e8
        wavelength = c / frequency
        
        free_space_pl = 20 * np.log10(4 * np.pi * distance / wavelength)
        
        shadow_fading = np.random.normal(0, 8)
        
        return free_space_pl + shadow_fading
    
    def calculate_snr(self, path_loss, tx_power=43, noise_floor=-101):
        rx_power = tx_power - path_loss
        snr = rx_power - noise_floor
        return max(snr, -20)
    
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
    
    def simulate_packet_transmission(self, slice_name, ue_id, packet_size, time):
        ue_pos = self.ue_positions[ue_id]
        
        best_gnb = 0
        best_path_loss = float('inf')
        for gnb_id, gnb_pos in self.gnb_positions.items():
            pl = self.calculate_path_loss(ue_pos, gnb_pos)
            if pl < best_path_loss:
                best_path_loss = pl
                best_gnb = gnb_id
        
        snr = self.calculate_snr(best_path_loss)
        throughput = self.calculate_throughput(snr, self.slices[slice_name].bandwidth)
        
        base_latency = packet_size * 8 / (throughput * 1e6) * 1000
        
        if slice_name == 'urllc':
            latency_jitter = np.random.exponential(0.1)
            processing_latency = np.random.uniform(0.1, 0.3)
            error_prob = 0.001 * (1 - np.exp(-snr / 10))
        else:
            latency_jitter = np.random.exponential(5.0)
            processing_latency = np.random.uniform(1, 5)
            error_prob = 0.02 * (1 - np.exp(-snr / 15))
        
        total_latency = base_latency + latency_jitter + processing_latency
        
        is_lost = np.random.random() < error_prob
        
        return total_latency, is_lost, throughput
        
    def run_simulation(self):
        print("Starting V2X Network Simulation...")
        print(f"Number of UEs: {self.num_ues}")
        print(f"Simulation Time: {self.sim_time}s")
        print(f"Number of gNBs: {self.num_gnb}")
        
        self.setup_network_topology()
        self.configure_slices()
        
        num_steps = int(self.sim_time / self.time_step)
        
        for step in range(num_steps):
            current_time = step * self.time_step
            
            if step % 1000 == 0:
                self.update_ue_positions(current_time)
            
            if step % 50 == 0:
                for slice_name, slice_obj in self.slices.items():
                    for ue in slice_obj.ue_list:
                        if slice_name == 'urllc':
                            if step % 10 == 0:
                                self.transmit_packet(slice_name, ue['id'], 100, current_time)
                        else:
                            if step % 50 == 0:
                                self.transmit_packet(slice_name, ue['id'], 1200, current_time)
            
            if step % 1000 == 0:
                self.record_time_series(current_time)
        
        print("Simulation complete!")
        
    def update_ue_positions(self, time):
        for ue_id in self.ue_positions:
            x, y = self.ue_positions[ue_id]
            
            speed = 5.0 + np.random.random() * 22.0
            direction = np.random.random() * 2 * np.pi
            
            dx = speed * np.cos(direction) * 0.1
            dy = speed * np.sin(direction) * 0.1
            
            x = np.clip(x + dx, 50, 950)
            y = np.clip(y + dy, 50, 950)
            
            self.ue_positions[ue_id] = (x, y)
    
    def transmit_packet(self, slice_name, ue_id, packet_size, time):
        slice_obj = self.slices[slice_name]
        
        latency, is_lost, throughput = self.simulate_packet_transmission(
            slice_name, ue_id, packet_size, time
        )
        
        slice_obj.packets_sent += 1
        
        if is_lost:
            slice_obj.packets_lost += 1
            self.event_log.append({
                'time': time,
                'type': 'packet_loss',
                'slice': slice_name,
                'ue': ue_id
            })
        else:
            slice_obj.packets_received += 1
            slice_obj.total_latency += latency
            slice_obj.latency_samples.append(latency)
            slice_obj.throughput_samples.append(throughput)
            
            self.event_log.append({
                'time': time,
                'type': 'packet_received',
                'slice': slice_name,
                'ue': ue_id,
                'latency': latency,
                'throughput': throughput
            })
    
    def record_time_series(self, time):
        for slice_name, slice_obj in self.slices.items():
            stats = slice_obj.get_stats()
            self.time_series_data['time'].append(time)
            self.time_series_data[f'{slice_name}_latency'].append(stats['avg_latency_ms'])
            self.time_series_data[f'{slice_name}_loss_rate'].append(stats['loss_rate'] * 100)
            self.time_series_data[f'{slice_name}_throughput'].append(stats['avg_throughput_mbps'])
    
    def print_results(self):
        print("\n" + "="*60)
        print("SIMULATION RESULTS")
        print("="*60)
        
        for slice_name, slice_obj in self.slices.items():
            stats = slice_obj.get_stats()
            
            print(f"\n[{stats['name']} Slice - {stats['type']}]")
            print(f"  Number of UEs: {stats['num_ues']}")
            print(f"  Packets Sent: {stats['packets_sent']:,}")
            print(f"  Packets Received: {stats['packets_received']:,}")
            print(f"  Packets Lost: {stats['packets_lost']:,}")
            print(f"  Packet Loss Rate: {stats['loss_rate']*100:.4f}%")
            print(f"  Average End-to-End Delay: {stats['avg_latency_ms']:.3f} ms")
            print(f"  Average Throughput: {stats['avg_throughput_mbps']:.2f} Mbps")
            
            if slice_obj.latency_samples:
                print(f"  99th Percentile Latency: {np.percentile(slice_obj.latency_samples, 99):.3f} ms")
                print(f"  Latency Std Dev: {np.std(slice_obj.latency_samples):.3f} ms")
    
    def save_results(self, output_dir):
        os.makedirs(output_dir, exist_ok=True)
        
        results = {}
        for slice_name, slice_obj in self.slices.items():
            results[slice_name] = slice_obj.get_stats()
            results[slice_name]['latency_samples'] = slice_obj.latency_samples[-1000:]
        
        with open(os.path.join(output_dir, 'simulation_results.json'), 'w') as f:
            json.dump(results, f, indent=2, default=self.serialize_numpy)
        
        ts_df = pd.DataFrame(self.time_series_data)
        ts_df.to_csv(os.path.join(output_dir, 'time_series.csv'), index=False)
        
        self.generate_plots(output_dir)
        
        print(f"\nResults saved to: {output_dir}")
    
    def serialize_numpy(self, obj):
        if isinstance(obj, np.integer):
            return int(obj)
        elif isinstance(obj, np.floating):
            return float(obj)
        elif isinstance(obj, np.ndarray):
            return obj.tolist()
        return obj
    
    def generate_plots(self, output_dir):
        ts_df = pd.DataFrame(self.time_series_data)
        
        fig, axes = plt.subplots(2, 2, figsize=(14, 10))
        
        ax = axes[0, 0]
        for slice_name in self.slices:
            ax.plot(ts_df['time'], ts_df[f'{slice_name}_latency'], 
                   label=self.slices[slice_name].name, linewidth=1.5)
        ax.set_xlabel('Time (s)')
        ax.set_ylabel('Average Latency (ms)')
        ax.set_title('End-to-End Latency Over Time')
        ax.legend()
        ax.grid(True, alpha=0.3)
        
        ax = axes[0, 1]
        for slice_name in self.slices:
            ax.plot(ts_df['time'], ts_df[f'{slice_name}_loss_rate'], 
                   label=self.slices[slice_name].name, linewidth=1.5)
        ax.set_xlabel('Time (s)')
        ax.set_ylabel('Packet Loss Rate (%)')
        ax.set_title('Packet Loss Rate Over Time')
        ax.legend()
        ax.grid(True, alpha=0.3)
        
        ax = axes[1, 0]
        for slice_name in self.slices:
            ax.plot(ts_df['time'], ts_df[f'{slice_name}_throughput'], 
                   label=self.slices[slice_name].name, linewidth=1.5)
        ax.set_xlabel('Time (s)')
        ax.set_ylabel('Throughput (Mbps)')
        ax.set_title('Throughput Over Time')
        ax.legend()
        ax.grid(True, alpha=0.3)
        
        ax = axes[1, 1]
        for i, (slice_name, slice_obj) in enumerate(self.slices.items()):
            if slice_obj.latency_samples:
                ax.hist(slice_obj.latency_samples, bins=50, alpha=0.6, 
                       label=slice_obj.name, density=True)
        ax.set_xlabel('Latency (ms)')
        ax.set_ylabel('Probability Density')
        ax.set_title('Latency Distribution')
        ax.legend()
        ax.grid(True, alpha=0.3)
        
        plt.tight_layout()
        plt.savefig(os.path.join(output_dir, 'simulation_plots.png'), dpi=150)
        plt.close()
        
        print(f"Plots saved to: {output_dir}/simulation_plots.png")


def main():
    sim = V2XNetworkSimulator(num_ues=40, sim_time=60.0, num_gnb=4)
    sim.run_simulation()
    sim.print_results()
    sim.save_results('../results')


if __name__ == '__main__':
    main()
