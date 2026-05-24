#!/usr/bin/env python3
import os
import json
import pandas as pd
import numpy as np

def analyze_simulation_results(results_dir):
    print("=" * 70)
    print("V2X NETWORK SLICING PERFORMANCE ANALYSIS")
    print("=" * 70)
    
    json_file = os.path.join(results_dir, 'simulation_results.json')
    csv_file = os.path.join(results_dir, 'time_series.csv')
    
    if not os.path.exists(json_file):
        print(f"ERROR: Results file not found: {json_file}")
        print("Please run the simulation first:")
        print("  python v2x_network_simulator.py")
        return
    
    with open(json_file, 'r') as f:
        results = json.load(f)
    
    print("\n" + "-" * 70)
    print("PERFORMANCE COMPARISON: eMBB vs URLLC")
    print("-" * 70)
    
    print(f"\n{'Metric':<40} {'eMBB':>15} {'URLLC':>15}")
    print("-" * 70)
    
    metrics = [
        ('Number of UEs', 'num_ues', '', ''),
        ('Packets Sent', 'packets_sent', ',', ''),
        ('Packets Received', 'packets_received', ',', ''),
        ('Packets Lost', 'packets_lost', ',', ''),
        ('Packet Loss Rate', 'loss_rate', '%', 100),
        ('Average Latency (ms)', 'avg_latency_ms', 'ms', ''),
        ('Average Throughput (Mbps)', 'avg_throughput_mbps', 'Mbps', ''),
    ]
    
    embb_stats = results.get('embb', {})
    urllc_stats = results.get('urllc', {})
    
    for metric_name, key, unit, multiplier in metrics:
        embb_val = embb_stats.get(key, 0)
        urllc_val = urllc_stats.get(key, 0)
        
        if multiplier:
            embb_val *= multiplier
            urllc_val *= multiplier
        
        if unit == '%':
            embb_str = f"{embb_val:.4f}%"
            urllc_str = f"{urllc_val:.4f}%"
        elif unit == 'ms':
            embb_str = f"{embb_val:.3f} ms"
            urllc_str = f"{urllc_val:.3f} ms"
        elif unit == 'Mbps':
            embb_str = f"{embb_val:.2f}"
            urllc_str = f"{urllc_val:.2f}"
        else:
            embb_str = f"{embb_val:,}"
            urllc_str = f"{urllc_val:,}"
        
        print(f"{metric_name:<40} {embb_str:>15} {urllc_str:>15}")
    
    print("\n" + "-" * 70)
    print("SLICE REQUIREMENTS VERIFICATION")
    print("-" * 70)
    
    requirements = {
        'embb': {
            'name': 'eMBB (车载娱乐)',
            'latency_req': 50.0,
            'loss_req': 1.0
        },
        'urllc': {
            'name': 'URLLC (自动驾驶)',
            'latency_req': 1.0,
            'loss_req': 0.001
        }
    }
    
    for slice_id, req in requirements.items():
        stats = results.get(slice_id, {})
        latency = stats.get('avg_latency_ms', 0)
        loss_rate = stats.get('loss_rate', 0) * 100
        
        latency_pass = latency <= req['latency_req']
        loss_pass = loss_rate <= req['loss_req']
        
        latency_status = "✓ PASS" if latency_pass else "✗ FAIL"
        loss_status = "✓ PASS" if loss_pass else "✗ FAIL"
        
        print(f"\n[{req['name']}]")
        print(f"  Latency Requirement: < {req['latency_req']} ms")
        print(f"    Actual: {latency:.3f} ms -> {latency_status}")
        print(f"  Packet Loss Requirement: < {req['loss_req']}%")
        print(f"    Actual: {loss_rate:.4f}% -> {loss_status}")
        
        latency_samples = stats.get('latency_samples', [])
        if latency_samples:
            p99 = np.percentile(latency_samples, 99)
            p999 = np.percentile(latency_samples, 99.9)
            std_dev = np.std(latency_samples)
            
            print(f"  99th Percentile Latency: {p99:.3f} ms")
            print(f"  99.9th Percentile Latency: {p999:.3f} ms")
            print(f"  Latency Std Dev: {std_dev:.3f} ms")
    
    print("\n" + "-" * 70)
    print("SUMMARY OBSERVATIONS")
    print("-" * 70)
    
    print("\n1. LATENCY ANALYSIS:")
    embb_latency = embb_stats.get('avg_latency_ms', 0)
    urllc_latency = urllc_stats.get('avg_latency_ms', 0)
    latency_ratio = embb_latency / urllc_latency if urllc_latency > 0 else 0
    print(f"   - URLLC 切片的平均时延比 eMBB 低 {latency_ratio:.1f}x")
    print(f"   - eMBB 适合非实时应用（视频、网页浏览）")
    print(f"   - URLLC 适合自动驾驶控制等实时应用")
    
    print("\n2. RELIABILITY ANALYSIS:")
    embb_loss = embb_stats.get('loss_rate', 0)
    urllc_loss = urllc_stats.get('loss_rate', 0)
    print(f"   - eMBB 丢包率: {embb_loss*100:.4f}%")
    print(f"   - URLLC 丢包率: {urllc_loss*100:.4f}%")
    
    print("\n3. THROUGHPUT ANALYSIS:")
    embb_tp = embb_stats.get('avg_throughput_mbps', 0)
    urllc_tp = urllc_stats.get('avg_throughput_mbps', 0)
    tp_ratio = embb_tp / urllc_tp if urllc_tp > 0 else 0
    print(f"   - eMBB 吞吐量: {embb_tp:.2f} Mbps")
    print(f"   - URLLC 吞吐量: {urllc_tp:.2f} Mbps")
    print(f"   - eMBB 吞吐量约为 URLLC 的 {tp_ratio:.1f}x")
    
    print("\n" + "=" * 70)
    print("ANALYSIS COMPLETE")
    print("=" * 70)


def main():
    base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    results_dir = os.path.join(base_dir, 'results')
    
    analyze_simulation_results(results_dir)


if __name__ == '__main__':
    main()
