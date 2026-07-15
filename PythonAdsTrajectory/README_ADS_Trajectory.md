# TwinCAT C++ Direct ADS Trajectory Viewer

本文件夹用于在 Python/PyCharm 中绘制两个电机随时间变化的轨迹。

当前采用的目标方案是：

```text
Python
  -> ADS
  -> TwinCAT C++ TcCOM module: Untitled1_Obj1
  -> Inputs / Outputs data area
```

也就是尽量直接读 C++ 模块变量，不通过 PLC GVL 中转。

## 1. 当前已知工程信息

从 `TwinCAT Project1.tsproj` 中确认：

```text
C++ 对象名: Untitled1_Obj1 (Module1)
Object ID:  #x03000011

Inputs data area:
  AreaNo = 0
  Axis1ActualPosition bit offset = 32
  Axis2ActualPosition bit offset = 96

Outputs data area:
  AreaNo = 1
  Axis1TargetPosition bit offset = 16
  Axis2TargetPosition bit offset = 208
```

换算成字节偏移：

```text
Axis1ActualPosition:  Inputs + 4 bytes
Axis2ActualPosition:  Inputs + 12 bytes
Axis1TargetPosition: Outputs + 2 bytes
Axis2TargetPosition: Outputs + 26 bytes
```

## 2. 为什么不能只写变量名就一定能读到

Visual Studio 在线窗口能看到：

```text
Untitled1_Obj1.Outputs.Axis1TargetPosition
```

但这不等于 pyads 一定能这样读：

```python
read_by_name("Untitled1_Obj1.Outputs.Axis1TargetPosition")
```

原因是：

```text
VS 在线窗口可以通过 TwinCAT 工程/调试接口查看对象数据
pyads.read_by_name 需要目标 ADS Server 提供符号表
当前 C++ TcCOM 对象没有在常见 ADS 端口暴露这些符号名
```

已经测试过的端口包括：

```text
10000, 851, 801, 300, 301, 302, 350, 501, 511, 14000
```

测试结果：

```text
没有任何一个端口能按变量名直接读到 C++ 模块符号
```

## 3. 文件说明

### ads_trajectory_viewer.py

图形窗口程序。

默认参数：

```text
AMS Net ID: 192.168.0.122.1.1
ADS Port:   10000
```

程序会自动尝试多个端口和多种 C++ 符号名前缀。

如果成功，会实时画：

```text
Axis1 Target
Axis2 Target
Axis1 Actual
Axis2 Actual
```

如果失败，会显示直接 C++ ADS 读取失败的原因。

### diagnose_cpp_ads.py

命令行诊断工具。

用途：

```text
测试当前 TwinCAT 是否已经允许 Python 直接读取 C++ 模块符号
```

运行：

```text
python diagnose_cpp_ads.py
```

## 4. PyCharm 运行步骤

1. 打开 PyCharm。
2. 打开文件夹：

```text
C:\Users\Z_zy_\Desktop\DGJ\TwinCAT\TwinCAT Project1\PythonAdsTrajectory
```

3. 打开：

```text
ads_trajectory_viewer.py
```

4. 选择 Python 解释器：

```text
A:\Python314\python.exe
```

5. 如果只测试窗口绘图：

```text
勾选 Demo
点击 Start
```

6. 如果读取真实 TwinCAT C++ 模块：

```text
取消 Demo
确认 TwinCAT 已经 Activate Configuration
确认 TwinCAT Runtime 在 Run
点击 Start
```

## 5. 要让直接 C++ ADS 读取成功，需要确认什么

需要在 TwinCAT/VS 中确认 `Untitled1_Obj1 (Module1)` 是否有可用于外部 ADS 访问的端口或符号访问功能。

重点检查：

```text
Untitled1_Obj1 (Module1)
  -> Properties
  -> ADS / Symbol / TMC / DataArea 相关设置
```

需要找到类似含义的选项：

```text
Create symbols
Enable ADS symbol access
Enable external ADS access
Enable symbol download
ADS port
```

如果能查到这个对象的 ADS Port，把 Python 窗口里的 `ADS Port` 改成那个端口，再点 Start。

## 6. 原理

Python 读 C++ 模块变量有两种常见方式：

### 方式 A：按符号名读取

```python
read_by_name("Untitled1_Obj1.Outputs.Axis1TargetPosition")
```

优点：

```text
简单直观
变量名清楚
```

前提：

```text
目标 ADS Server 必须提供 C++ 模块符号表
```

### 方式 B：按数据区偏移读取

```text
Object ID + DataArea + ByteOffset
```

优点：

```text
不依赖变量名
更接近 C++ TcCOM 内存布局
```

前提：

```text
必须知道 TwinCAT 对 TcCOM ADI/DataArea 的 ADS 索引组规则
```

当前脚本先实现了方式 A，并提供诊断工具。方式 B 需要确认 Beckhoff TcCOM ADI 的 ADS IndexGroup 规则后才能安全写入。

