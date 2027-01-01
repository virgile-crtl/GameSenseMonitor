import psutil, clr
from datetime import datetime
from utils import get_resource_path

try:
    clr.AddReference(get_resource_path("assets\\lib\\LibreHardwareMonitorLib.dll"))
except Exception as e:
    my_e = type(e)(f"Error while loading the dll.\n{e}")
    raise my_e from e

from LibreHardwareMonitor.Hardware import Computer # type: ignore

class Data:

    def __init__(self):
        try:
            self.computer = Computer()
            self.computer.IsGpuEnabled = True
            self.computer.IsCpuEnabled = True
            self.computer.Open()
            self.cpus = {}
            self.gpus = {}
            for hardware in self.computer.Hardware:
                # Some integrated GPUs have no temperature sensor
                if not self.get_temp_sensors(hardware):
                    continue
                if hardware.HardwareType.ToString().find("Cpu") != -1:
                    self.cpus[hardware.Name] = hardware
                if hardware.HardwareType.ToString().find("Gpu") != -1:
                    self.gpus[hardware.Name] = hardware
        except Exception as e:
            my_e = type(e)(f"Error accessing monitoring data.\n{e}")
            raise my_e from e

    def get_hour(self):
        try:
            return datetime.now().strftime("%H:%M %d/%m")
        except Exception as e:
            return "N/A"

    def get_temp_sensors(self, hardware):
        hardware.Update()
        return [
            sensor for sensor in hardware.Sensors
            if sensor.SensorType.ToString() == "Temperature" and "Distance to TjMax" not in sensor.Name
        ]

    def get_sensor_names(self, devices):
        return {
            name: [sensor.Name for sensor in self.get_temp_sensors(hardware)]
            for name, hardware in devices.items()
        }

    def get_device(self, devices, saved):
        # By default, the last one read
        return saved if saved in devices else list(devices or [""])[-1]

    def get_temp(self, devices, device, sensor_name):
        try:
            for sensor in self.get_temp_sensors(devices[device]):
                if sensor.Name == sensor_name:
                    return str(int(sensor.Value)) + "°C"
        except Exception as e:
            pass
        return "N/A"

    def get_ram_usage(self):
        try:
            return str(psutil.virtual_memory().percent) + "%"
        except Exception as e:
            return "N/A"

    def get_all_info(self, infos):
        return {
            "cpu_temp": self.get_temp(self.cpus, infos["cpu"], infos["cpu_sensor"]),
            "gpu_temp": self.get_temp(self.gpus, infos["gpu"], infos["gpu_sensor"]),
            "ram_usage": self.get_ram_usage(),
            "hour": self.get_hour()
        }

