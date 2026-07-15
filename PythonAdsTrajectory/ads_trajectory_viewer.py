import math
import queue
import threading
import time
import tkinter as tk
from collections import deque
from tkinter import ttk

import pyads

#导入和配置
DEFAULT_AMS_NET_ID = "192.168.0.122.1.1"
#DEFAULT_AMS_NET_ID = "127.0.0.1.1.1"
DEFAULT_ADS_PORT = 851
SAMPLE_INTERVAL_SECONDS = 0.02
MAX_POINTS = 500
#定义 PLC 符号字典。
PLC_SYMBOLS = {
    "axis1_target": ("GVL_AdsTrajectory.Axis1TargetPosition", pyads.PLCTYPE_DINT),
    "axis2_target": ("GVL_AdsTrajectory.Axis2TargetPosition", pyads.PLCTYPE_DINT),
    "axis1_actual": ("GVL_AdsTrajectory.Axis1ActualPosition", pyads.PLCTYPE_DINT),
    "axis2_actual": ("GVL_AdsTrajectory.Axis2ActualPosition", pyads.PLCTYPE_DINT),
}
#定义“直接读取 C++ 模块”的备用符号集
FALLBACK_CPLUSPLUS_SYMBOL_SETS = [
    {
        "axis1_target": ("Untitled1_Obj1.Outputs.Axis1TargetPosition", pyads.PLCTYPE_DINT),
        "axis2_target": ("Untitled1_Obj1.Outputs.Axis2TargetPosition", pyads.PLCTYPE_DINT),
        "axis1_actual": ("Untitled1_Obj1.Inputs.Axis1ActualPosition", pyads.PLCTYPE_DINT),
        "axis2_actual": ("Untitled1_Obj1.Inputs.Axis2ActualPosition", pyads.PLCTYPE_DINT),
    },
    {
        "axis1_target": ("Untitled1_Obj1 (Module1).Outputs.Axis1TargetPosition", pyads.PLCTYPE_DINT),
        "axis2_target": ("Untitled1_Obj1 (Module1).Outputs.Axis2TargetPosition", pyads.PLCTYPE_DINT),
        "axis1_actual": ("Untitled1_Obj1 (Module1).Inputs.Axis1ActualPosition", pyads.PLCTYPE_DINT),
        "axis2_actual": ("Untitled1_Obj1 (Module1).Inputs.Axis2ActualPosition", pyads.PLCTYPE_DINT),
    },
    {
        "axis1_target": ("TIXC^Untitled1^Untitled1_Obj1 (Module1)^Outputs^Axis1TargetPosition", pyads.PLCTYPE_DINT),
        "axis2_target": ("TIXC^Untitled1^Untitled1_Obj1 (Module1)^Outputs^Axis2TargetPosition", pyads.PLCTYPE_DINT),
        "axis1_actual": ("TIXC^Untitled1^Untitled1_Obj1 (Module1)^Inputs^Axis1ActualPosition", pyads.PLCTYPE_DINT),
        "axis2_actual": ("TIXC^Untitled1^Untitled1_Obj1 (Module1)^Inputs^Axis2ActualPosition", pyads.PLCTYPE_DINT),
    },
    {
        "axis1_target": ("Outputs.Axis1TargetPosition", pyads.PLCTYPE_DINT),
        "axis2_target": ("Outputs.Axis2TargetPosition", pyads.PLCTYPE_DINT),
        "axis1_actual": ("Inputs.Axis1ActualPosition", pyads.PLCTYPE_DINT),
        "axis2_actual": ("Inputs.Axis2ActualPosition", pyads.PLCTYPE_DINT),
    },
]
#这些备用符号是早期诊断用途。之前测试已证明 C++ TcCOM 模块未公开可读 ADS 符号，因此正常使用时不会走到这里。
SCAN_PORTS = [
    10000,
    851,
    801,
    300,
    301,
    302,
    350,
    501,
    511,
    14000,
]
#定义备用扫描端口列表。只有当你手动把端口改成非 851，而且 PLC 符号读取失败时，脚本才会扫描这些端口尝试直读 C++。
#后台 ADS 读取线程
class AdsReader(threading.Thread):#定义 AdsReader，它继承线程类
    def __init__(self, app):#构造函数，传入图形窗口对象 app
        super().__init__(daemon=True)
        self.app = app
        self.stop_event = threading.Event()
        self.connection = None

    def stop(self):#定义停止函数
        self.stop_event.set()
        if self.connection is not None:
            try:
                self.connection.close()
            except Exception:
                pass
    # 线程真正开始执行的入口
    def run(self):
        if self.app.demo_mode.get():
            self.run_demo()
            return

        ams_net_id = self.app.ams_net_id.get().strip()#读取窗口里填写的 AMS Net ID，并去除首尾空格
        try:
            requested_port = int(self.app.ads_port.get())
        except ValueError:
            self.app.messages.put(("error", "ADS Port must be a number, for example 851"))
            return
        # 尝试连接 ADS 并确认符号存在
        try:
            ads_port, symbols = self.connect_ads_symbols(ams_net_id, requested_port)
        except Exception as exc:
            self.app.messages.put(("error", str(exc)))
            return

        start = time.perf_counter()
        while not self.stop_event.is_set():
            try:
                now = time.perf_counter() - start
                values = {
                    key: self.connection.read_by_name(symbol, plc_type)#字典推导式，读取四个 PLC 变量
                    for key, (symbol, plc_type) in symbols.items()
                }
                self.app.messages.put(("sample", now, values))
            except Exception as exc:
                self.app.messages.put(("error", f"ADS read failed: {exc}"))
                break

            time.sleep(SAMPLE_INTERVAL_SECONDS)
    #连接PLC
    def connect_ads_symbols(self, ams_net_id, requested_port):
        try:
            connection = pyads.Connection(ams_net_id, requested_port)
            connection.open()
            for symbol, plc_type in PLC_SYMBOLS.values():
                connection.read_by_name(symbol, plc_type)
            self.connection = connection
            self.app.messages.put(("status", f"PLC ADS connected: {ams_net_id}:{requested_port}"))
            return requested_port, PLC_SYMBOLS
        except Exception as exc:
            try:
                connection.close()
            except Exception:
                pass

            if requested_port == DEFAULT_ADS_PORT:
                raise RuntimeError(
                    "PLC ADS read failed. Confirm PLC_AdsBridge is logged in/running and port 851 is active.\n"
                    f"Details: {exc}"
                ) from exc

            self.app.messages.put(("status", f"PLC symbols not found on port {requested_port}; trying fallback ports"))
            return self.find_cpp_symbols(ams_net_id, requested_port)
    #旧 C++ 备用扫描
    def find_cpp_symbols(self, ams_net_id, requested_port):
        tested_ports = []
        if requested_port not in tested_ports:
            tested_ports.append(requested_port)
        for port in SCAN_PORTS:
            if port not in tested_ports:
                tested_ports.append(port)

        errors = []
        for port in tested_ports:
            try:
                connection = pyads.Connection(ams_net_id, port)
                connection.open()
            except Exception as exc:
                errors.append(f"{port}: open failed: {exc}")
                continue

            for symbols in FALLBACK_CPLUSPLUS_SYMBOL_SETS:
                first_symbol, first_type = symbols["axis1_target"]
                try:
                    connection.read_by_name(first_symbol, first_type)
                    self.connection = connection
                    self.app.messages.put(("status", f"Direct C++ ADS connected: {ams_net_id}:{port}"))
                    return port, symbols
                except Exception as exc:
                    errors.append(f"{port}: {first_symbol}: {exc}")

            try:
                connection.close()
            except Exception:
                pass

        message = [
            "ADS read failed.",
            "PLC symbols were not available on the requested port, and no tested fallback C++ ADS port exposed readable symbols.",
            "Use TwinCAT to confirm PLC_AdsBridge is running on port 851.",
            "Tested details:",
            *errors[-12:],
        ]
        raise RuntimeError("\n".join(message))
    #演示模式
    def run_demo(self):
        start = time.perf_counter()
        amplitude = 2_000_000
        frequency = 0.5

        self.app.messages.put(("status", "Demo mode: drawing generated sine data"))
        while not self.stop_event.is_set():
            now = time.perf_counter() - start
            phase = 2.0 * math.pi * frequency * now
            axis1 = int(amplitude * math.sin(phase))
            axis2 = int(amplitude * math.sin(phase + math.pi))
            values = {
                "axis1_target": axis1,
                "axis2_target": axis2,
                "axis1_actual": int(axis1 * 0.98),
                "axis2_actual": int(axis2 * 0.98),
            }
            self.app.messages.put(("sample", now, values))
            time.sleep(SAMPLE_INTERVAL_SECONDS)

#图形窗口类
class TrajectoryViewer(tk.Tk):
    def __init__(self):
        super().__init__()

        self.title("TwinCAT ADS Trajectory Viewer")
        self.geometry("1100x720")
        self.minsize(900, 560)

        self.ams_net_id = tk.StringVar(value=DEFAULT_AMS_NET_ID)
        self.ads_port = tk.StringVar(value=str(DEFAULT_ADS_PORT))
        self.demo_mode = tk.BooleanVar(value=False)
        self.status = tk.StringVar(value="Ready")

        self.messages = queue.Queue()
        self.reader = None

        self.t_data = deque(maxlen=MAX_POINTS)
        self.series = {
            "axis1_target": deque(maxlen=MAX_POINTS),
            "axis2_target": deque(maxlen=MAX_POINTS),
            "axis1_actual": deque(maxlen=MAX_POINTS),
            "axis2_actual": deque(maxlen=MAX_POINTS),
        }
        self.baseline = {}

        self.build_ui()
        self.after(30, self.process_messages)

    def build_ui(self):
        toolbar = ttk.Frame(self, padding=10)
        toolbar.pack(fill=tk.X)

        ttk.Label(toolbar, text="AMS Net ID").pack(side=tk.LEFT)
        ttk.Entry(toolbar, textvariable=self.ams_net_id, width=20).pack(side=tk.LEFT, padx=(6, 14))

        ttk.Label(toolbar, text="ADS Port").pack(side=tk.LEFT)
        ttk.Entry(toolbar, textvariable=self.ads_port, width=8).pack(side=tk.LEFT, padx=(6, 14))

        ttk.Checkbutton(toolbar, text="Demo", variable=self.demo_mode).pack(side=tk.LEFT, padx=(0, 14))

        ttk.Button(toolbar, text="Start", command=self.start_reader).pack(side=tk.LEFT)
        ttk.Button(toolbar, text="Stop", command=self.stop_reader).pack(side=tk.LEFT, padx=(6, 0))
        ttk.Button(toolbar, text="Clear", command=self.clear_data).pack(side=tk.LEFT, padx=(6, 0))

        ttk.Label(toolbar, textvariable=self.status).pack(side=tk.LEFT, padx=(18, 0))

        self.canvas = tk.Canvas(self, bg="#101418", highlightthickness=0)
        self.canvas.pack(fill=tk.BOTH, expand=True, padx=10, pady=(0, 10))
        self.canvas.bind("<Configure>", lambda _event: self.draw())

        legend = ttk.Frame(self, padding=(10, 0, 10, 10))
        legend.pack(fill=tk.X)
        for label, color in [
            ("Axis1 Target", "#4cc9f0"),
            ("Axis2 Target", "#f72585"),
            ("Axis1 Actual", "#80ed99"),
            ("Axis2 Actual", "#fcbf49"),
        ]:
            swatch = tk.Canvas(legend, width=18, height=10, highlightthickness=0)
            swatch.create_rectangle(0, 0, 18, 10, fill=color, outline=color)
            swatch.pack(side=tk.LEFT, padx=(0, 5))
            ttk.Label(legend, text=label).pack(side=tk.LEFT, padx=(0, 18))
    #Start、Stop、清空
    def start_reader(self):
        self.stop_reader()
        self.clear_data()
        self.reader = AdsReader(self)
        self.reader.start()

    def stop_reader(self):
        if self.reader is not None:
            self.reader.stop()
            self.reader = None
        self.status.set("Stopped")

    def clear_data(self):
        self.t_data.clear()
        for values in self.series.values():
            values.clear()
        self.baseline.clear()
        self.draw()
    # 线程与界面间传输数据
    def process_messages(self):#定义消息处理函数
        while True:
            try:
                message = self.messages.get_nowait()
            except queue.Empty:
                break

            kind = message[0]
            if kind == "sample":
                _, timestamp, values = message
                self.t_data.append(timestamp)
                for key, value in values.items():
                    self.baseline.setdefault(key, value)
                    self.series[key].append(value)
                self.draw()
            elif kind == "status":
                self.status.set(message[1])
            elif kind == "error":
                self.status.set(message[1])
                if self.reader is not None:
                    self.reader.stop()
                    self.reader = None

        self.after(30, self.process_messages)
    #绘图
    def draw(self):
        canvas_width = self.canvas.winfo_width()
        canvas_height = self.canvas.winfo_height()
        self.canvas.delete("all")

        if canvas_width <= 2 or canvas_height <= 2:
            return

        margin_left = 70
        margin_right = 20
        margin_top = 25
        margin_bottom = 45

        plot_left = margin_left
        plot_right = canvas_width - margin_right
        plot_top = margin_top
        plot_bottom = canvas_height - margin_bottom

        self.canvas.create_rectangle(plot_left, plot_top, plot_right, plot_bottom, outline="#34404a")

        for i in range(1, 5):
            y = plot_top + (plot_bottom - plot_top) * i / 5
            self.canvas.create_line(plot_left, y, plot_right, y, fill="#25313a")

        for i in range(1, 10):
            x = plot_left + (plot_right - plot_left) * i / 10
            self.canvas.create_line(x, plot_top, x, plot_bottom, fill="#1c252d")

        if len(self.t_data) < 2:
            self.canvas.create_text(
                canvas_width / 2,
                canvas_height / 2,
                text="Press Start to read ADS variables",
                fill="#d8dee9",
                font=("Segoe UI", 16),
            )
            return

        all_values = []
        for key, values in self.series.items():
            all_values.extend(value - self.baseline.get(key, 0) for value in values)

        y_min = min(all_values)
        y_max = max(all_values)
        if y_min == y_max:
            y_min -= 1
            y_max += 1

        t_min = self.t_data[0]
        t_max = self.t_data[-1]
        if t_min == t_max:
            t_max = t_min + 1.0

        def to_x(timestamp):
            return plot_left + (timestamp - t_min) / (t_max - t_min) * (plot_right - plot_left)

        def to_y(value):
            return plot_bottom - (value - y_min) / (y_max - y_min) * (plot_bottom - plot_top)

        colors = {
            "axis1_target": "#4cc9f0",
            "axis2_target": "#f72585",
            "axis1_actual": "#80ed99",
            "axis2_actual": "#fcbf49",
        }

        for key, values in self.series.items():
            points = []
            for timestamp, value in zip(self.t_data, values):
                relative_value = value - self.baseline.get(key, 0)
                points.extend((to_x(timestamp), to_y(relative_value)))
            if len(points) >= 4:
                self.canvas.create_line(*points, fill=colors[key], width=2)

        self.canvas.create_text(plot_left, plot_bottom + 24, text=f"{t_min:.1f}s", fill="#b8c0cc", anchor=tk.W)
        self.canvas.create_text(plot_right, plot_bottom + 24, text=f"{t_max:.1f}s", fill="#b8c0cc", anchor=tk.E)
        self.canvas.create_text(12, plot_top, text=f"{int(y_max)}", fill="#b8c0cc", anchor=tk.W)
        self.canvas.create_text(12, plot_bottom, text=f"{int(y_min)}", fill="#b8c0cc", anchor=tk.W)
   # 程序退出与入口
    def destroy(self):
        self.stop_reader()
        super().destroy()


if __name__ == "__main__":
    app = TrajectoryViewer()
    app.mainloop()
