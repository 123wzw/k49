# 边缘计算（MEC）卸载功能说明

## 功能概述

实现了完整的车联网边缘计算（Multi-access Edge Computing, MEC）卸载仿真框架，模拟车辆将感知数据（雷达点云、摄像头图像、激光雷达帧）卸载到路侧单元（RSU）的边缘服务器进行处理的完整过程。

## 核心功能

### 1. 任务模型

支持三种类型的感知数据任务：

| 任务类型 | 数据量 | CPU周期 | 最大时延 | 占比 |
|---------|--------|---------|---------|------|
| **雷达点云 (Radar PointCloud)** | 0.5-2 MB | 1-5 Gcycles | 100 ms | 60% |
| **摄像头图像 (Camera Image)** | 1-5 MB | 5-20 Gcycles | 200 ms | 30% |
| **激光雷达帧 (LiDAR Frame)** | 5-20 MB | 20-100 Gcycles | 50 ms | 10% |

### 2. M/M/1 排队模型

边缘服务器采用 M/M/1 排队模型：
- 泊松到达过程 (Poisson Arrival)
- 指数服务时间 (Exponential Service Time)
- 单服务器队列

### 3. 任务卸载决策算法

基于**时延-能耗联合优化**的决策算法：

```
Score = α * Total_Latency + β * Energy_Consumption
      (α=0.7, β=0.3)
```

考虑因素：
- **传输时延**: 数据量 / 传输速率（根据距离和信道质量计算）
- **排队时延**: 基于当前队列长度估算
- **计算时延**: CPU周期 / CPU频率
- **能耗**: 本地计算能耗 vs 传输能耗

### 4. 延迟组成

```
Total Latency = Transmission Latency + Queueing Latency + Processing Latency
                ┌──────────────┐  ┌─────────────┐  ┌───────────────┐
                │  数据传输    │  │   排队等待  │  │   计算处理    │
                │  (无线链路)  │  │  (M/M/1队列)│  │  (边缘服务器) │
                └──────────────┘  └─────────────┘  └───────────────┘
```

## 架构设计

### 类结构

```
MECSimulation
├── Vehicle (30辆)
│   ├── 位置/速度更新
│   ├── 任务生成
│   ├── 卸载决策
│   └── 本地处理队列 (MM1Queue)
│
├── RSU (6个)
│   ├── 覆盖范围 150m
│   ├── 信道质量计算
│   ├── 数据传输管理
│   └── EdgeServer
│       ├── CPU: 8 GHz
│       └── 任务队列 (MM1Queue)
│
└── Task
    ├── radar_pointcloud
    ├── camera_image
    └── lidar_frame
```

### RSU 部署拓扑

```
              (500,150) RSU5
                                        
                                        
(250,250) RSU0      (500,500) RSU2      (750,250) RSU1
                                        
                                        
(250,750) RSU3      (500,850) RSU5      (750,750) RSU4
```

## 可视化功能

### 1. 决策分析图表

生成 `mec_analysis.png`，包含：
- **左上**: 卸载任务 vs 本地处理任务数量
- **右上**: 卸载比例随时间变化曲线
- **左下**: 各任务类型的卸载决策分布
- **右下**: RSU服务器队列长度动态

### 2. 任务类型分析

生成 `task_types.png`，显示各任务类型的数据量分布和数量统计。

### 3. 队列动态分析

生成 `queue_dynamics.png`，显示各个RSU的任务队列长度变化。

### 4. 仿真动画

生成 `mec_simulation.gif`，动态展示：
- 车辆移动（红色圆点）
- RSU位置和覆盖范围（蓝色方块+圆圈）
- RSU负载（圆圈透明度表示队列长度）
- 仿真时间轴

## 使用方法

### 快速开始

```bash
cd scripts
python mec_offload_sim.py
```

### 自定义仿真

```python
from mec_offload_sim import MECSimulation

# 创建仿真器
sim = MECSimulation(
    num_vehicles=30,      # 车辆数量
    num_rsus=6,            # RSU数量
    sim_time=120.0         # 仿真时长（秒）
)

# 运行仿真
sim.run_simulation(visualize=True)

# 打印结果
sim.print_results()

# 保存结果和可视化
sim.save_results('../results')
sim.generate_visualization('../results')
```

### 修改卸载决策算法

在 `Vehicle.make_offload_decision()` 方法中可以调整：

```python
# 修改权重
score = remote_total * 0.7 + energy_remote * 0.3

# 修改决策阈值
if best_score * 1.2 < local_time:  # 1.2为边缘计算的优势阈值
    return 'offload', best_rsu
```

## 输出结果

### 数据文件

1. **mec_results.json** - 完整仿真结果（JSON格式）
2. **offload_decisions.csv** - 所有卸载决策记录
3. **mec_timeseries.csv** - 时间序列数据

### 性能指标

| 指标 | 说明 |
|------|------|
| 总任务数 | 所有车辆生成的感知任务总数 |
| 卸载比例 | 卸载到边缘服务器的任务比例 |
| 平均队列长度 | RSU服务器的平均排队长度 |
| 平均等待时间 | 任务在队列中的平均等待时间 |
| 平均处理时间 | 任务的平均计算处理时间 |
| 数据传输量 | 总共卸载的数据量（MB） |

## 技术细节

### 信道模型

采用 3GPP UMa 城市宏小区路径损耗模型：

```
Path Loss (dB) = 128.1 + 37.6 * log10(distance_km)
```

### 传输速率计算

基于香农公式：

```
Data Rate = Bandwidth * log2(1 + SNR) * Efficiency
```

### 能耗模型

**本地计算能耗**（基于CMOS动态功耗）：
```
Energy_local = (f_cpu / 1e9)² * t_computation
```

**传输能耗**：
```
Energy_transmit = t_transmission * Transmit_Power
```

## 扩展功能

### 可扩展方向

1. **多目标优化算法**
   - 遗传算法
   - 强化学习（DQN, DDPG）
   - 粒子群优化

2. **更复杂的服务器模型**
   - M/M/c 多服务器队列
   - 优先级队列（URLLC优先）
   - 资源隔离（网络切片）

3. **移动性管理**
   - 任务迁移
   - 预测性卸载
   - 切换期间的任务连续性

4. **能量收集**
   - 太阳能充电模型
   - 能量感知的卸载决策

## 参考资料

1. Mao Y, et al. "A Survey on Mobile Edge Computing: The Communication Perspective." IEEE Communications Surveys, 2017.
2. Mach P, Becvar Z. "Mobile Edge Computing: A Survey on Architecture and Computation Offloading." IEEE Communications Surveys, 2017.
3. 3GPP TR 23.700: "Study on enhancement of network slicing for edge computing."
