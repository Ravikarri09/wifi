#!/usr/bin/env python3
"""
Wi-Fi Throughput Logger
=======================

Runs iperf3 tests at regular intervals, records Wi-Fi signal (RSSI) before and
after every test, and saves everything to a CSV file with timestamps.
Optionally plots throughput vs RSSI.

Works on:
  * Windows  -> reads Wi-Fi info from `netsh wlan show interfaces`
  * Linux    -> reads Wi-Fi info from `iw dev <iface> link`
  * Other OS -> throughput is still logged, Wi-Fi columns stay empty

Quick examples
--------------
  # 10 TCP download tests, one every 60 s, tagged with the room name
  python wifi_logger.py -s 192.168.1.10 --count 10 --interval 60 -R --label bedroom

  # UDP test at 50 Mbit/s, 4 parallel streams, plot at the end
  python wifi_logger.py -s 192.168.1.10 -u -b 50M -P 4 --count 5 --plot

  # Only plot an existing CSV
  python wifi_logger.py --plot-only wifi_log.csv
"""

import argparse
import csv
import json
import os
import platform
import re
import shutil
import subprocess
import sys
import time
from datetime import datetime

CSV_FIELDS = [
    "timestamp",
    "run",
    "label",
    "server",
    "protocol",
    "direction",
    "streams",
    "duration_s",
    # Wi-Fi side
    "ssid",
    "bssid",
    "channel",
    "band",
    "radio_type",
    "signal_pct",
    "rssi_dbm",
    "rssi_source",
    "link_rx_mbps",
    "link_tx_mbps",
    # iperf3 side
    "throughput_mbps",       # what the receiver actually got (the true result)
    "sender_mbps",
    "interval_min_mbps",
    "interval_max_mbps",
    "retransmits",
    "jitter_ms",
    "lost_packets",
    "total_packets",
    "lost_pct",
    "error",
]


# --------------------------------------------------------------------------
# Small helpers
# --------------------------------------------------------------------------
def run_cmd(cmd, timeout):
    """Run a command and return (returncode, stdout, stderr). Never raises."""
    try:
        p = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=timeout,
            encoding="utf-8",
            errors="replace",
        )
        return p.returncode, p.stdout, p.stderr
    except FileNotFoundError:
        return None, "", f"command not found: {cmd[0]}"
    except subprocess.TimeoutExpired:
        return None, "", f"timed out after {timeout}s"


def to_float(value):
    """Turn '144.4', '77%', '-52' into a float. Returns None if not possible."""
    if value is None:
        return None
    m = re.search(r"-?\d+(?:\.\d+)?", str(value))
    return float(m.group()) if m else None


def bps_to_mbps(bps):
    return round(bps / 1e6, 2) if bps is not None else None


def percent_to_dbm(pct):
    """
    Windows reports signal as a percentage, not dBm.
    Common rough mapping: dBm ~= (percent / 2) - 100.
    This is only an estimate; real drivers differ.
    """
    return None if pct is None else round(pct / 2 - 100, 1)


def freq_to_channel(freq_mhz):
    """Convert centre frequency (MHz) to (channel, band label)."""
    if freq_mhz is None:
        return None, None
    f = int(round(freq_mhz))
    if f == 2484:
        return 14, "2.4 GHz"
    if 2412 <= f <= 2472:
        return (f - 2407) // 5, "2.4 GHz"
    if 5150 <= f <= 5895:
        return (f - 5000) // 5, "5 GHz"
    if 5925 <= f <= 7125:
        return (f - 5950) // 5, "6 GHz"
    return None, None


# --------------------------------------------------------------------------
# Wi-Fi info: Windows (netsh)
# --------------------------------------------------------------------------
_NETSH_LINE = re.compile(r"^\s*(.+?)\s+:\s(.*)$")


def parse_netsh(text):
    """
    Parse `netsh wlan show interfaces` output.
    Returns a dict for the first CONNECTED interface, or None.
    Note: labels are in English. On a non-English Windows the labels differ,
    and the Wi-Fi columns will be empty (throughput is still logged).
    """
    blocks, current = [], {}
    for line in text.splitlines():
        m = _NETSH_LINE.match(line)
        if not m:
            continue
        key, value = m.group(1).strip(), m.group(2).strip()
        if key == "Name" and current:
            blocks.append(current)
            current = {}
        current[key] = value
    if current:
        blocks.append(current)

    for b in blocks:
        if b.get("State", "").lower() != "connected":
            continue
        pct = to_float(b.get("Signal"))
        channel = to_float(b.get("Channel"))
        return {
            "ssid": b.get("SSID"),
            # Windows 10 says "BSSID", Windows 11 says "AP BSSID"
            "bssid": b.get("AP BSSID") or b.get("BSSID"),
            "channel": int(channel) if channel is not None else None,
            "band": b.get("Band"),
            "radio_type": b.get("Radio type"),
            "signal_pct": pct,
            "rssi_dbm": percent_to_dbm(pct),
            "rssi_source": "estimated_from_percent",
            "link_rx_mbps": to_float(b.get("Receive rate (Mbps)")),
            "link_tx_mbps": to_float(b.get("Transmit rate (Mbps)")),
        }
    return None


# --------------------------------------------------------------------------
# Wi-Fi info: Linux (iw)
# --------------------------------------------------------------------------
def find_linux_wifi_iface():
    code, out, _ = run_cmd(["iw", "dev"], timeout=5)
    if code != 0:
        return None
    m = re.search(r"Interface\s+(\S+)", out)
    return m.group(1) if m else None


def parse_iw_link(text):
    """Parse `iw dev <iface> link` output. Returns dict or None."""
    if not text or "Not connected" in text:
        return None

    def grab(pattern):
        m = re.search(pattern, text)
        return m.group(1).strip() if m else None

    freq = to_float(grab(r"freq:\s*([\d.]+)"))
    channel, band = freq_to_channel(freq)
    rssi = to_float(grab(r"signal:\s*(-?\d+(?:\.\d+)?)\s*dBm"))
    return {
        "ssid": grab(r"SSID:\s*(.+)"),
        "bssid": grab(r"Connected to\s+([0-9a-fA-F:]{17})"),
        "channel": channel,
        "band": band,
        "radio_type": None,
        "signal_pct": None,
        "rssi_dbm": rssi,
        "rssi_source": "measured_dbm",
        "link_rx_mbps": to_float(grab(r"rx bitrate:\s*([\d.]+)")),
        "link_tx_mbps": to_float(grab(r"tx bitrate:\s*([\d.]+)")),
    }


# --------------------------------------------------------------------------
# Wi-Fi info: pick the right tool for this OS
# --------------------------------------------------------------------------
def get_wifi_info(iface=None):
    system = platform.system()
    if system == "Windows":
        code, out, _ = run_cmd(["netsh", "wlan", "show", "interfaces"], timeout=10)
        return parse_netsh(out) if code == 0 else None
    if system == "Linux":
        iface = iface or find_linux_wifi_iface()
        if not iface:
            return None
        code, out, _ = run_cmd(["iw", "dev", iface, "link"], timeout=5)
        return parse_iw_link(out) if code == 0 else None
    return None


def merge_wifi(before, after):
    """
    RSSI is sampled before AND after each test, because the signal can change
    during the test. Numbers are averaged; text fields come from 'after'
    (or 'before' if 'after' is missing). A roam (BSSID changed) is flagged.
    """
    if not before and not after:
        return {}
    if not before or not after:
        return dict(before or after)

    merged = dict(after)
    for key in ("signal_pct", "rssi_dbm", "link_rx_mbps", "link_tx_mbps"):
        vals = [v for v in (before.get(key), after.get(key)) if v is not None]
        merged[key] = round(sum(vals) / len(vals), 1) if vals else None
    if before.get("bssid") and after.get("bssid") and before["bssid"] != after["bssid"]:
        merged["bssid"] = f"{before['bssid']}->{after['bssid']} (roamed)"
    return merged


# --------------------------------------------------------------------------
# iperf3
# --------------------------------------------------------------------------
def parse_iperf_json(data, udp=False):
    """Extract the useful numbers from iperf3 -J output."""
    result = {k: None for k in (
        "throughput_mbps", "sender_mbps", "interval_min_mbps", "interval_max_mbps",
        "retransmits", "jitter_ms", "lost_packets", "total_packets", "lost_pct", "error",
    )}

    if data.get("error"):
        result["error"] = data["error"]
        return result

    end = data.get("end", {})

    # Per-second min/max: shows how stable the link was during the test
    per_sec = [
        iv.get("sum", {}).get("bits_per_second")
        for iv in data.get("intervals", [])
        if not iv.get("sum", {}).get("omitted")
    ]
    per_sec = [v for v in per_sec if v is not None]
    if per_sec:
        result["interval_min_mbps"] = bps_to_mbps(min(per_sec))
        result["interval_max_mbps"] = bps_to_mbps(max(per_sec))

    if not udp:
        sent = end.get("sum_sent", {})
        recv = end.get("sum_received", {})
        result["sender_mbps"] = bps_to_mbps(sent.get("bits_per_second"))
        result["throughput_mbps"] = bps_to_mbps(recv.get("bits_per_second"))
        # Retransmits are only reported on some OSes (Linux, macOS).
        # Windows builds usually leave this out -> stays empty in the CSV.
        result["retransmits"] = sent.get("retransmits")
    else:
        # Newer iperf3 versions have sum_sent/sum_received for UDP;
        # older ones only have "sum". Prefer the receiver's view.
        recv = end.get("sum_received") or {}
        summ = end.get("sum") or {}
        sent = end.get("sum_sent") or summ
        loss_src = recv if "jitter_ms" in recv else summ
        result["sender_mbps"] = bps_to_mbps(sent.get("bits_per_second"))
        result["throughput_mbps"] = bps_to_mbps(
            recv.get("bits_per_second", summ.get("bits_per_second"))
        )
        jit = loss_src.get("jitter_ms")
        result["jitter_ms"] = round(jit, 3) if jit is not None else None
        result["lost_packets"] = loss_src.get("lost_packets")
        result["total_packets"] = loss_src.get("packets")
        lp = loss_src.get("lost_percent")
        result["lost_pct"] = round(lp, 3) if lp is not None else None

    if result["throughput_mbps"] is None and result["error"] is None:
        result["error"] = "no summary in iperf3 output"
    return result


def build_iperf_cmd(args):
    cmd = [args.iperf, "-c", args.server, "-p", str(args.port),
           "-t", str(args.duration), "-J"]
    if args.reverse:
        cmd.append("-R")
    if args.parallel > 1:
        cmd += ["-P", str(args.parallel)]
    if args.udp:
        cmd += ["-u", "-b", args.bitrate]
    return cmd


def run_iperf(args):
    cmd = build_iperf_cmd(args)
    code, out, err = run_cmd(cmd, timeout=args.duration + 30)
    try:
        data = json.loads(out)
    except (json.JSONDecodeError, TypeError):
        msg = (err or out or "no output").strip().splitlines()
        return parse_iperf_json({"error": msg[0] if msg else "iperf3 failed"})
    return parse_iperf_json(data, udp=args.udp)


# --------------------------------------------------------------------------
# CSV
# --------------------------------------------------------------------------
def append_row(path, row):
    new_file = not os.path.exists(path) or os.path.getsize(path) == 0
    with open(path, "a", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=CSV_FIELDS, extrasaction="ignore")
        if new_file:
            writer.writeheader()
        writer.writerow({k: ("" if row.get(k) is None else row.get(k)) for k in CSV_FIELDS})


# --------------------------------------------------------------------------
# Plot
# --------------------------------------------------------------------------
def plot_csv(csv_path, out_png=None, show=False):
    try:
        import matplotlib
        if not show:
            matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except ImportError:
        print("matplotlib is not installed. Run: pip install matplotlib")
        return None

    with open(csv_path, newline="", encoding="utf-8") as f:
        rows = [r for r in csv.DictReader(f) if not r.get("error")]

    points = [r for r in rows if r.get("rssi_dbm") and r.get("throughput_mbps")]
    if not rows:
        print("No successful runs in the CSV, nothing to plot.")
        return None

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13, 5))

    # Left: throughput vs RSSI, one colour per label (location)
    if points:
        labels = sorted({r.get("label") or "(no label)" for r in points})
        for lab in labels:
            sel = [r for r in points if (r.get("label") or "(no label)") == lab]
            ax1.scatter([float(r["rssi_dbm"]) for r in sel],
                        [float(r["throughput_mbps"]) for r in sel],
                        label=lab, s=50, alpha=0.8)
        ax1.invert_xaxis()  # strong signal (e.g. -40) on the left
        if len(labels) > 1:
            ax1.legend(title="Label")
        est = any(r.get("rssi_source") == "estimated_from_percent" for r in points)
        ax1.set_xlabel("RSSI (dBm)" + ("  [estimated from Windows %]" if est else ""))
    else:
        ax1.text(0.5, 0.5, "No RSSI data recorded", ha="center", va="center",
                 transform=ax1.transAxes)
        ax1.set_xlabel("RSSI (dBm)")
    ax1.set_ylabel("Throughput (Mbps)")
    ax1.set_title("Throughput vs RSSI")
    ax1.grid(True, alpha=0.3)

    # Right: throughput and RSSI over time
    times = [datetime.fromisoformat(r["timestamp"]) for r in rows]
    tput = [float(r["throughput_mbps"]) if r.get("throughput_mbps") else None for r in rows]
    ax2.plot(times, tput, marker="o", label="Throughput")
    ax2.set_ylabel("Throughput (Mbps)")
    ax2.set_title("Over time")
    ax2.grid(True, alpha=0.3)
    if any(r.get("rssi_dbm") for r in rows):
        ax3 = ax2.twinx()
        rssi = [float(r["rssi_dbm"]) if r.get("rssi_dbm") else None for r in rows]
        ax3.plot(times, rssi, marker="s", linestyle="--", color="tab:orange", label="RSSI")
        ax3.set_ylabel("RSSI (dBm)")
    fig.autofmt_xdate()
    fig.tight_layout()

    out_png = out_png or os.path.splitext(csv_path)[0] + ".png"
    fig.savefig(out_png, dpi=120)
    print(f"Plot saved: {out_png}")
    if show:
        plt.show()
    return out_png


# --------------------------------------------------------------------------
# Main loop
# --------------------------------------------------------------------------
def fmt(v, unit="", nd=1):
    if v is None or v == "":
        return "-"
    return f"{v:.{nd}f}{unit}" if isinstance(v, float) else f"{v}{unit}"


def main():
    p = argparse.ArgumentParser(
        description="Log iperf3 throughput together with Wi-Fi RSSI to a CSV file.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__.split("Quick examples")[1] if "Quick examples" in __doc__ else "",
    )
    p.add_argument("-s", "--server", help="iperf3 server IP or hostname")
    p.add_argument("-p", "--port", type=int, default=5201, help="server port (default 5201)")
    p.add_argument("-t", "--duration", type=int, default=10, help="seconds per test (default 10)")
    p.add_argument("-i", "--interval", type=float, default=60,
                   help="seconds from the start of one test to the next (default 60)")
    p.add_argument("-n", "--count", type=int, default=0,
                   help="number of tests, 0 = run until Ctrl+C (default 0)")
    p.add_argument("-R", "--reverse", action="store_true", help="download test (server sends)")
    p.add_argument("-u", "--udp", action="store_true", help="UDP instead of TCP")
    p.add_argument("-b", "--bitrate", default="10M", help="UDP target bitrate (default 10M)")
    p.add_argument("-P", "--parallel", type=int, default=1, help="parallel streams (default 1)")
    p.add_argument("-o", "--output", default="wifi_log.csv", help="CSV file (default wifi_log.csv)")
    p.add_argument("--label", default="", help="tag for this session, e.g. a room name")
    p.add_argument("--iface", help="Linux only: Wi-Fi interface name (auto-detected if empty)")
    p.add_argument("--iperf", default="iperf3", help="path to iperf3 (default: iperf3 on PATH)")
    p.add_argument("--plot", action="store_true", help="make a PNG plot when logging ends")
    p.add_argument("--show", action="store_true", help="also open the plot in a window")
    p.add_argument("--plot-only", metavar="CSV", help="only plot an existing CSV and exit")
    args = p.parse_args()

    if args.plot_only:
        plot_csv(args.plot_only, show=args.show)
        return

    if not args.server:
        p.error("--server is required (unless you use --plot-only)")

    if not (shutil.which(args.iperf) or os.path.isfile(args.iperf)):
        sys.exit(f"Cannot find iperf3 ('{args.iperf}'). Put it on PATH or use --iperf <path>.")

    proto = "UDP" if args.udp else "TCP"
    direction = "download" if args.reverse else "upload"
    print(f"Logging {proto} {direction} to {args.server}:{args.port}  "
          f"-> {args.output}  (Ctrl+C to stop)")
    if platform.system() == "Windows":
        print("Note: Windows gives signal in %, so RSSI dBm is an estimate: (% / 2) - 100")

    run = 0
    try:
        while args.count == 0 or run < args.count:
            run += 1
            start = time.monotonic()
            stamp = datetime.now().isoformat(timespec="seconds")

            wifi_before = get_wifi_info(args.iface)
            result = run_iperf(args)
            wifi_after = get_wifi_info(args.iface)
            wifi = merge_wifi(wifi_before, wifi_after)

            row = {
                "timestamp": stamp, "run": run, "label": args.label,
                "server": args.server, "protocol": proto, "direction": direction,
                "streams": args.parallel, "duration_s": args.duration,
                **wifi, **result,
            }
            append_row(args.output, row)

            line = (f"[{stamp}] run {run}: "
                    f"RSSI {fmt(wifi.get('rssi_dbm'), ' dBm')}  "
                    f"ch {fmt(wifi.get('channel'))}  "
                    f"tput {fmt(result['throughput_mbps'], ' Mbps', 2)}")
            if args.udp:
                line += (f"  jitter {fmt(result['jitter_ms'], ' ms', 3)}"
                         f"  loss {fmt(result['lost_pct'], '%', 2)}")
            else:
                line += f"  retr {fmt(result['retransmits'])}"
            if result["error"]:
                line += f"  ERROR: {result['error']}"
            print(line)

            if args.count and run >= args.count:
                break
            time.sleep(max(0.0, args.interval - (time.monotonic() - start)))
    except KeyboardInterrupt:
        print("\nStopped by user.")

    print(f"Done. {run} run(s) written to {args.output}")
    if args.plot or args.show:
        plot_csv(args.output, show=args.show)


if __name__ == "__main__":
    main()
