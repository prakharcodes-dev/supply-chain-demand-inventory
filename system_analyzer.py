import os
import platform
import socket
import psutil

class SystemAnalyzer:
    """Analyzes system hardware performance, detects health issues, and provides smart optimization suggestions."""

    def __init__(self, cpu_high_threshold=85, ram_high_threshold=85, disk_low_gb=10, battery_low_pct=20):
        self.cpu_high_threshold = cpu_high_threshold
        self.ram_high_threshold = ram_high_threshold
        self.disk_low_gb = disk_low_gb
        self.battery_low_pct = battery_low_pct

    def get_system_overview(self):
        """Returns hardware specifications and OS details."""
        uname = platform.uname()
        boot_time_timestamp = psutil.boot_time()
        import datetime
        boot_time = datetime.datetime.fromtimestamp(boot_time_timestamp).strftime("%Y-%m-%d %H:%M:%S")

        return {
            "os": f"{uname.system} {uname.release} ({uname.version})",
            "architecture": uname.machine,
            "hostname": uname.node,
            "processor": uname.processor or platform.processor(),
            "boot_time": boot_time,
            "python_version": platform.python_version()
        }

    def get_cpu_stats(self):
        """Returns CPU usage per core, total usage, and core count."""
        cpu_percent = psutil.cpu_percent(interval=0.5)
        per_core = psutil.cpu_percent(percpu=True)
        physical_cores = psutil.cpu_count(logical=False) or 1
        logical_cores = psutil.cpu_count(logical=True) or 1

        freq = None
        try:
            freq_info = psutil.cpu_freq()
            if freq_info:
                freq = {
                    "current": round(freq_info.current, 2),
                    "min": round(freq_info.min, 2),
                    "max": round(freq_info.max, 2)
                }
        except Exception:
            pass

        return {
            "total_percent": cpu_percent,
            "per_core": per_core,
            "physical_cores": physical_cores,
            "logical_cores": logical_cores,
            "frequency_mhz": freq
        }

    def get_memory_stats(self):
        """Returns RAM and Swap memory details."""
        mem = psutil.virtual_memory()
        swap = psutil.swap_memory()

        def bytes_to_gb(bytes_val):
            return round(bytes_val / (1024 ** 3), 2)

        return {
            "ram_total_gb": bytes_to_gb(mem.total),
            "ram_used_gb": bytes_to_gb(mem.used),
            "ram_free_gb": bytes_to_gb(mem.available),
            "ram_percent": mem.percent,
            "swap_total_gb": bytes_to_gb(swap.total),
            "swap_used_gb": bytes_to_gb(swap.used),
            "swap_percent": swap.percent
        }

    def get_disk_stats(self):
        """Returns disk partitions, total, used, free space, and usage %."""
        disks = []
        for part in psutil.disk_partitions(all=False):
            if os.name == 'nt' and 'cdrom' in part.opts:
                continue
            try:
                usage = psutil.disk_usage(part.mountpoint)
                disks.append({
                    "device": part.device,
                    "mountpoint": part.mountpoint,
                    "fstype": part.fstype,
                    "total_gb": round(usage.total / (1024 ** 3), 2),
                    "used_gb": round(usage.used / (1024 ** 3), 2),
                    "free_gb": round(usage.free / (1024 ** 3), 2),
                    "percent": usage.percent
                })
            except (PermissionError, FileNotFoundError):
                continue
        return disks

    def get_battery_stats(self):
        """Returns battery status if available (laptops/tablets)."""
        if not hasattr(psutil, "sensors_battery"):
            return None

        bat = psutil.sensors_battery()
        if bat is None:
            return None

        secs_left = bat.secsleft
        time_left_str = "Calculating..."
        if secs_left == psutil.POWER_TIME_UNLIMITED:
            time_left_str = "Plugged in (Full)"
        elif secs_left == psutil.POWER_TIME_UNKNOWN:
            time_left_str = "Unknown"
        elif secs_left > 0:
            hrs = secs_left // 3600
            mins = (secs_left % 3600) // 60
            time_left_str = f"{hrs}h {mins}m remaining"

        return {
            "percent": bat.percent,
            "power_plugged": bat.power_plugged,
            "time_left": time_left_str
        }

    def get_top_processes(self, limit=5, sort_by="memory"):
        """Returns top processes sorted by RAM or CPU consumption."""
        processes = []
        for proc in psutil.process_iter(['pid', 'name', 'cpu_percent', 'memory_percent', 'memory_info']):
            try:
                pinfo = proc.info
                mem_mb = round((pinfo['memory_info'].rss if pinfo['memory_info'] else 0) / (1024 * 1024), 2)
                processes.append({
                    "pid": pinfo['pid'],
                    "name": pinfo['name'] or "Unknown",
                    "cpu_percent": round(pinfo['cpu_percent'] or 0.0, 1),
                    "memory_mb": mem_mb,
                    "memory_percent": round(pinfo['memory_percent'] or 0.0, 1)
                })
            except (psutil.NoSuchProcess, psutil.AccessDenied, psutil.ZombieProcess):
                pass

        if sort_by == "cpu":
            processes.sort(key=lambda x: x["cpu_percent"], reverse=True)
        else:
            processes.sort(key=lambda x: x["memory_mb"], reverse=True)

        return processes[:limit]

    def analyze_health_and_problems(self):
        """Diagnoses system performance, identifies issues, and provides suggestions."""
        cpu = self.get_cpu_stats()
        mem = self.get_memory_stats()
        disks = self.get_disk_stats()
        battery = self.get_battery_stats()
        top_procs = self.get_top_processes(limit=5, sort_by="memory")

        problems = []
        suggestions = []
        health_status = "OPTIMAL"

        # CPU Diagnostic
        if cpu["total_percent"] > self.cpu_high_threshold:
            problems.append(f"High CPU utilization: {cpu['total_percent']}% load.")
            suggestions.append("Heavy background tasks are running. Consider closing idle applications or stopping heavy processes.")
            health_status = "WARNING"

        # Memory Diagnostic
        if mem["ram_percent"] > self.ram_high_threshold:
            problems.append(f"High Memory usage: {mem['ram_percent']}% ({mem['ram_used_gb']} GB of {mem['ram_total_gb']} GB used).")
            if top_procs:
                highest = top_procs[0]
                suggestions.append(f"Process '{highest['name']}' is consuming {highest['memory_mb']} MB of RAM. Closing unused tabs or apps will free memory.")
            else:
                suggestions.append("Consider closing memory-heavy applications like browser instances or background services.")
            health_status = "WARNING" if health_status != "CRITICAL" else "CRITICAL"

        # Storage Diagnostic
        for d in disks:
            if d["free_gb"] < self.disk_low_gb or d["percent"] > 90:
                problems.append(f"Low storage on partition '{d['mountpoint']}' ({d['free_gb']} GB free out of {d['total_gb']} GB, {d['percent']}% full).")
                suggestions.append(f"Clear temporary files, empty Recycle Bin, or move large files from drive {d['mountpoint']}.")
                health_status = "WARNING"

        # Battery Diagnostic
        if battery:
            if not battery["power_plugged"] and battery["percent"] <= self.battery_low_pct:
                problems.append(f"Low Battery: {battery['percent']}% remaining and charger is unplugged.")
                suggestions.append("Plug in the AC charger immediately to avoid unexpected system shutdown.")
                health_status = "CRITICAL"

        if not problems:
            suggestions.append("System is performing smoothly with healthy resource utilization. No immediate action required.")

        return {
            "health_status": health_status,
            "problems": problems,
            "suggestions": suggestions,
            "metrics": {
                "cpu": cpu,
                "memory": mem,
                "disks": disks,
                "battery": battery,
                "top_processes": top_procs
            }
        }

    def generate_spoken_report(self):
        """Generates a concise, natural-sounding voice summary of system status."""
        analysis = self.analyze_health_and_problems()
        cpu_pct = analysis["metrics"]["cpu"]["total_percent"]
        ram_pct = analysis["metrics"]["memory"]["ram_percent"]
        status = analysis["health_status"]
        problems = analysis["problems"]
        suggestions = analysis["suggestions"]

        report = f"System health is currently {status}. CPU load is at {cpu_pct} percent, and RAM usage is at {ram_pct} percent."
        
        if problems:
            report += f" I detected {len(problems)} potential issue{'s' if len(problems) > 1 else ''}. " + " ".join(problems[:2])
            report += " " + suggestions[0]
        else:
            report += " All core parameters are operating within normal parameters."

        return report

if __name__ == "__main__":
    analyzer = SystemAnalyzer()
    import json
    print(json.dumps(analyzer.analyze_health_and_problems(), indent=2))
    print("\nSPOKEN REPORT:\n", analyzer.generate_spoken_report())
