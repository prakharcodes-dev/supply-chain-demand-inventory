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
        try:
            swap = psutil.swap_memory()
        except Exception:
            swap = None

        def bytes_to_gb(bytes_val):
            return round(bytes_val / (1024 ** 3), 2)

        return {
            "ram_total_gb": bytes_to_gb(mem.total),
            "ram_used_gb": bytes_to_gb(mem.used),
            "ram_free_gb": bytes_to_gb(mem.available),
            "ram_percent": mem.percent,
            "swap_total_gb": bytes_to_gb(swap.total) if swap else None,
            "swap_used_gb": bytes_to_gb(swap.used) if swap else None,
            "swap_percent": swap.percent if swap else None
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

    def get_thermal_stats(self):
        """Returns hardware temperature readings if supported by system sensors."""
        temps = {}
        if hasattr(psutil, "sensors_temperatures"):
            try:
                sensor_data = psutil.sensors_temperatures()
                if sensor_data:
                    for name, entries in sensor_data.items():
                        temps[name] = [
                            {"label": entry.label or name, "current": entry.current, "high": entry.high, "critical": entry.critical}
                            for entry in entries
                        ]
            except Exception:
                pass
        return temps

    def analyze_health_and_problems(self):
        """
        Diagnoses system performance, identifies abnormal PC behavior,
        explains the root causes in detail, and provides actionable solutions.
        """
        cpu = self.get_cpu_stats()
        mem = self.get_memory_stats()
        disks = self.get_disk_stats()
        battery = self.get_battery_stats()
        thermals = self.get_thermal_stats()
        
        top_mem_procs = self.get_top_processes(limit=5, sort_by="memory")
        top_cpu_procs = self.get_top_processes(limit=5, sort_by="cpu")

        problems = []
        detailed_explanations = []
        solutions = []
        health_status = "OPTIMAL"

        # 1. CPU Load & Runaway Process Diagnostic
        if cpu["total_percent"] > self.cpu_high_threshold:
            health_status = "WARNING"
            prob_title = f"Abnormal CPU Utilization Spike ({cpu['total_percent']}% load across {cpu['logical_cores']} cores)"
            problems.append(prob_title)

            if top_cpu_procs and top_cpu_procs[0]["cpu_percent"] > 25.0:
                top_cpu = top_cpu_procs[0]
                exp = (f"Cause: Process '{top_cpu['name']}' (PID {top_cpu['pid']}) is demanding "
                       f"{top_cpu['cpu_percent']}% CPU capacity, causing computational throttling.")
                sol = f"Solution: End task '{top_cpu['name']}' (PID {top_cpu['pid']}) via Task Manager or close active background tabs."
            else:
                exp = "Cause: Multiple background services or concurrent applications are competing for processor clock cycles."
                sol = "Solution: Open Task Manager to inspect background processes and terminate unresponsive applications."

            detailed_explanations.append({"problem": prob_title, "explanation": exp, "solution": sol})
            solutions.append(sol)

        # 2. Memory (RAM) Shortage & Leak Diagnostic
        if mem["ram_percent"] > self.ram_high_threshold or mem["ram_free_gb"] < 1.5:
            health_status = "WARNING" if health_status != "CRITICAL" else "CRITICAL"
            prob_title = f"High Memory Consumption ({mem['ram_percent']}% RAM used, only {mem['ram_free_gb']} GB available)"
            problems.append(prob_title)

            if top_mem_procs:
                top_mem = top_mem_procs[0]
                exp = (f"Cause: Application '{top_mem['name']}' (PID {top_mem['pid']}) is consuming "
                       f"{top_mem['memory_mb']} MB RAM ({top_mem['memory_percent']}% of total memory), causing Windows paging thrash.")
                sol = f"Solution: Close unused windows in '{top_mem['name']}' or restart the application to purge leaked memory."
            else:
                exp = "Cause: Combined RAM usage from system services and open applications is exceeding safe operational limits."
                sol = "Solution: Save your work and close heavy desktop applications or browser windows."

            detailed_explanations.append({"problem": prob_title, "explanation": exp, "solution": sol})
            solutions.append(sol)

        # 3. Storage Space Depletion Diagnostic
        for d in disks:
            if d["free_gb"] < self.disk_low_gb or d["percent"] > 90:
                health_status = "WARNING" if health_status != "CRITICAL" else "CRITICAL"
                prob_title = f"Low Disk Storage on Partition '{d['mountpoint']}' ({d['free_gb']} GB free out of {d['total_gb']} GB, {d['percent']}% full)"
                problems.append(prob_title)

                exp = f"Cause: Drive {d['mountpoint']} has less than {self.disk_low_gb} GB remaining space, which impairs Windows swap file allocation and temp file writing."
                sol = f"Solution: Run Windows Disk Cleanup on drive {d['mountpoint']}, clear Recycle Bin, or move large video/download files to secondary storage."

                detailed_explanations.append({"problem": prob_title, "explanation": exp, "solution": sol})
                solutions.append(sol)

        # 4. Battery & Power Status Diagnostic
        if battery:
            if not battery["power_plugged"] and battery["percent"] <= self.battery_low_pct:
                health_status = "CRITICAL"
                prob_title = f"Critical Low Battery Level ({battery['percent']}% remaining)"
                problems.append(prob_title)

                exp = f"Cause: System is running on battery power without AC adapter connected. Remaining estimated runtime is {battery['time_left']}."
                sol = "Solution: Connect the AC power supply immediately to prevent hardware power shutoff and data corruption."

                detailed_explanations.append({"problem": prob_title, "explanation": exp, "solution": sol})
                solutions.append(sol)

        # 5. Thermal Diagnostics (if supported)
        if thermals:
            for name, entries in thermals.items():
                for entry in entries:
                    if entry["current"] and entry["current"] > 85:
                        health_status = "CRITICAL"
                        prob_title = f"High System Temperature Alert on {entry['label']}: {entry['current']}°C"
                        problems.append(prob_title)
                        exp = f"Cause: Sensor {entry['label']} is reporting high thermal levels ({entry['current']}°C), which may cause CPU thermal throttling."
                        sol = "Solution: Ensure cooling fans are clear of obstruction, place computer on a hard flat surface, or reduce CPU load."
                        detailed_explanations.append({"problem": prob_title, "explanation": exp, "solution": sol})
                        solutions.append(sol)

        if not problems:
            solutions.append("System is performing smoothly with healthy resource utilization. No immediate action required.")

        return {
            "health_status": health_status,
            "problems": problems,
            "detailed_explanations": detailed_explanations,
            "suggestions": solutions,
            "metrics": {
                "cpu": cpu,
                "memory": mem,
                "disks": disks,
                "battery": battery,
                "thermals": thermals,
                "top_memory_processes": top_mem_procs,
                "top_cpu_processes": top_cpu_procs
            }
        }

    def generate_spoken_report(self):
        """Generates a concise, natural-sounding voice summary of system status."""
        analysis = self.analyze_health_and_problems()
        cpu_pct = analysis["metrics"]["cpu"]["total_percent"]
        ram_pct = analysis["metrics"]["memory"]["ram_percent"]
        status = analysis["health_status"]
        problems = analysis["problems"]
        details = analysis["detailed_explanations"]

        report = f"System health is currently {status}. CPU load is at {cpu_pct} percent, and RAM usage is at {ram_pct} percent."
        
        if details:
            first_issue = details[0]
            report += f" Attention required: {first_issue['problem']}. {first_issue['explanation']} {first_issue['solution']}"
        else:
            report += " All core hardware parameters are operating smoothly within normal thresholds."

        return report

if __name__ == "__main__":
    analyzer = SystemAnalyzer()
    import json
    print(json.dumps(analyzer.analyze_health_and_problems(), indent=2))
    print("\nSPOKEN REPORT:\n", analyzer.generate_spoken_report())

