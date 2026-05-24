# 车联网（V2X）仿真环境

## 项目概述

本项目搭建了一个完整的车联网（V2X）仿真环境，集成了城市交通流模拟和5G网络仿真，支持网络切片性能评估。

## 目录结构

```
k49/
├── sumo/                      # SUMO交通仿真目录
│   ├── v2x.net.xml           # 城市路网文件
│   ├── v2x.rou.xml           # 车辆路由配置
│   └── v2x.sumocfg           # SUMO主配置文件
├── ns3/                       # NS-3网络仿真目录
│   ├── v2x-lte-sim.cc        # LTE/5G仿真代码
│   ├── v2x-nr-sim.cc         # 5G NR模块仿真代码
│   └── CMakeLists.txt        # 编译配置
├── scripts/                   # 工具脚本目录
│   ├── generate_trajectories.py    # SUMO轨迹处理
│   ├── v2x_network_simulator.py    # Python网络仿真
│   └── run_simulation.py           # 仿真运行控制
└── results/                   # 仿真结果输出目录
```

## 快速开始

### 1. 环境要求

#### Python依赖（必选，用于快速演示）
```bash
pip install numpy matplotlib pandas
```

#### SUMO（可选，用于交通流仿真）
- Windows: 从 https://www.eclipse.org/sumo/ 下载安装
- Linux: `sudo apt-get install sumo sumo-tools`

#### NS-3（可选，用于高精度网络仿真）
- 下载 ns-3.40 或更高版本
- 安装 5G NR 模块（可选）

### 2. 运行仿真

#### 快速演示（Python网络仿真）
```bash
cd scripts
python v2x_network_simulator.py
```

#### 完整仿真流程
```bash
cd scripts
python run_simulation.py
```

#### 仅运行网络仿真
```bash
cd scripts
python run_simulation.py --network-only
```

#### 仅运行SUMO交通仿真
```bash
cd scripts
python run_simulation.py --sumo-only
```

## 网络切片配置

### eMBB切片（增强移动宽带）
- **用途**: 车载娱乐、视频流媒体、大流量数据传输
- **QCI**: 9
- **带宽分配**: 60%
- **数据速率**: 50 Mbps
- **包大小**: 1200字节
- **时延要求**: < 50ms

### URLLC切片（超可靠低时延通信）
- **用途**: 自动驾驶控制、安全相关通信
- **QCI**: 1
- **带宽分配**: 40%
- **数据速率**: 1 Mbps
- **包大小**: 100字节
- **时延要求**: < 1ms

## 性能指标

仿真过程中测量以下关键性能指标：

1. **端到端时延 (End-to-End Latency)**
   - 平均时延
   - 99th 百分位时延
   - 时延抖动

2. **丢包率 (Packet Loss Rate)**
   - 各切片独立统计

3. **吞吐量 (Throughput)**
   - 实际数据传输速率
   - 随时间变化曲线

## 仿真结果

运行仿真后，结果保存在 `results/` 目录：

- `simulation_results.json` - JSON格式的详细结果
- `simulation_results.csv` - CSV格式的流量统计
- `time_series.csv` - 时间序列数据
- `simulation_plots.png` - 性能曲线图（时延、丢包、吞吐量、时延分布）

## NS-3仿真使用说明

### 编译NS-3仿真代码
```bash
cd ns3
mkdir build && cd build
cmake .. -DNS3_INSTALL_PATH=/path/to/ns-3
make
```

### 运行LTE仿真
```bash
cd ns3/build
./v2x-lte-sim --numUes=40 --simTime=60
```

### 运行5G NR仿真（需要NR模块）
```bash
cd ns3/build
./v2x-nr-sim --numUes=40 --simTime=60 --numerology=1
```

## 参数调优

### 修改车辆数量
编辑 `v2x_network_simulator.py`:
```python
sim = V2XNetworkSimulator(num_ues=40, sim_time=60.0, num_gnb=4)
```

### 修改切片参数
编辑 `configure_slices()` 函数:
```python
embb_slice = NetworkSlice(
    name='eMBB',
    bandwidth=60,       # 修改带宽
    latency_req=50.0    # 修改时延要求
)
```

### 修改移动模型
编辑 `update_ue_positions()` 函数调整车辆速度和移动模式。

## 参考资料

1. [SUMO官方文档](https://sumo.dlr.de/docs/)
2. [NS-3官方文档](https://www.nsnam.org/documentation/)
3. [3GPP TS 23.501 - 5G系统架构](https://www.3gpp.org/DynaReport/23501.htm)
4. [5G NR Slicing Specification](https://www.3gpp.org/DynaReport/38300.htm)

## 许可证

本项目仅供学术研究使用。
