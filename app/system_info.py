from __future__ import annotations
import os, shutil, socket
from pathlib import Path

def _meminfo():
    out={}
    try:
        for line in Path("/proc/meminfo").read_text().splitlines():
            k,v=line.split(":",1); out[k]=int(v.split()[0])*1024
    except Exception: pass
    return out

def _uptime():
    try: return int(float(Path("/proc/uptime").read_text().split()[0]))
    except Exception: return 0

def _bytes(v):
    s=float(max(0,v))
    for u in ("B","KiB","MiB","GiB","TiB"):
        if s<1024 or u=="TiB": return f"{s:.1f} {u}" if u!="B" else f"{int(s)} B"
        s/=1024

def _duration(sec):
    d,r=divmod(max(0,sec),86400); h,r=divmod(r,3600); m=r//60
    return f"{d}д {h}ч {m}м" if d else (f"{h}ч {m}м" if h else f"{m}м")

def overview():
    mem=_meminfo(); total=int(mem.get("MemTotal",0)); avail=int(mem.get("MemAvailable",0)); used=max(0,total-avail)
    disk=shutil.disk_usage("/"); l1,l5,l15=os.getloadavg()
    return {
        "hostname":socket.gethostname(),"uptime":_duration(_uptime()),"cpu_count":os.cpu_count() or 1,
        "load1":f"{l1:.2f}","load5":f"{l5:.2f}","load15":f"{l15:.2f}",
        "memory_used":_bytes(used),"memory_total":_bytes(total),"memory_percent":round(used*100/total,1) if total else 0,
        "disk_used":_bytes(disk.used),"disk_total":_bytes(disk.total),"disk_percent":round(disk.used*100/disk.total,1) if disk.total else 0,
    }
