# Wi-Fi Throughput Logger

A Python script that runs **iperf3** tests at regular intervals, records your **Wi-Fi signal (RSSI)** before and after each test, and saves everything to a **CSV file with timestamps**. It can also draw a **throughput vs RSSI** plot.

## What you need

| Item | How to get it |
|---|---|
| Python 3.8+ | python.org |
| iperf3 | Windows: download a Windows build (linked from iperf.fr) and extract it. Linux: `sudo apt install iperf3` |
| matplotlib (only for plots) | `pip install matplotlib` |
| An iperf3 server | Another PC (best if wired to the router) or a phone app, running `iperf3 -s` |

## Quick start (Windows)

1. On the server machine: `iperf3 -s`
2. On your laptop, in the folder with `wifi_logger.py`:

```
python wifi_logger.py -s 192.168.1.10 --iperf C:\tools\iperf3\iperf3.exe -n 5 -i 30 -R --label hall --plot
```

This runs 5 download tests, one every 30 seconds, tags them "hall", and makes `wifi_log.png` at the end.

If `iperf3.exe` is already on your PATH, you can leave out `--iperf`.

## All options

| Option | Meaning | Default |
|---|---|---|
| `-s` | iperf3 server IP | required |
| `-p` | server port | 5201 |
| `-t` | seconds per test | 10 |
| `-i` | seconds from the start of one test to the next | 60 |
| `-n` | number of tests (0 = until Ctrl+C) | 0 |
| `-R` | download test (server → you) | upload |
| `-u` | UDP instead of TCP | TCP |
| `-b` | UDP bitrate, e.g. `50M` | 10M |
| `-P` | parallel streams | 1 |
| `-o` | CSV file name | wifi_log.csv |
| `--label` | tag, e.g. a room name | empty |
| `--iface` | Linux Wi-Fi interface (auto-detected) | auto |
| `--iperf` | path to iperf3 | iperf3 |
| `--plot` | save a PNG plot at the end | off |
| `--show` | also open the plot window | off |
| `--plot-only FILE` | only plot an existing CSV | - |

## RSSI survey (the interview project)

Run the script at each location with a different label. Every run appends to **the same CSV**:

```
python wifi_logger.py -s 192.168.1.10 -R -n 3 -i 30 --label near
python wifi_logger.py -s 192.168.1.10 -R -n 3 -i 30 --label bedroom
python wifi_logger.py -s 192.168.1.10 -R -n 3 -i 30 --label far_room
python wifi_logger.py --plot-only wifi_log.csv
```

The left plot shows one colour per location. The right plot shows throughput and RSSI over time.

## CSV columns

| Column | Meaning |
|---|---|
| `timestamp`, `run`, `label` | When, which run, which location |
| `ssid`, `bssid`, `channel`, `band`, `radio_type` | Which network and AP radio you were on |
| `signal_pct` | Windows signal % (empty on Linux) |
| `rssi_dbm` | Average of the readings **before and after** the test |
| `rssi_source` | `measured_dbm` (Linux iw) or `estimated_from_percent` (Windows) |
| `link_rx_mbps`, `link_tx_mbps` | PHY link rate (the "speed limit", not real speed) |
| `throughput_mbps` | **Receiver** result: the real number to use |
| `sender_mbps` | What the sender pushed |
| `interval_min_mbps`, `interval_max_mbps` | Slowest and fastest second: shows how stable the link was |
| `retransmits` | TCP retransmissions (usually **empty on Windows**: iperf3 can't read them there) |
| `jitter_ms`, `lost_packets`, `total_packets`, `lost_pct` | UDP only |
| `error` | Filled if the test failed (server down, firewall, etc.) |

If the BSSID changes during a test, it is written as `old->new (roamed)`.

## Things to know

- **Windows RSSI is an estimate.** Windows gives signal in %, so the script uses `dBm ≈ (% ÷ 2) − 100`. For true dBm, use Linux, or check against a tool like NirSoft WifiInfoView.
- **Non-English Windows:** netsh labels are translated, so the Wi-Fi columns will be empty. Throughput is still logged.
- **Firewall:** if every run says "unable to connect", allow iperf3 through the firewall on the server, or set the network to Private.
- **127.0.0.1 tests your PC, not Wi-Fi.** Always use a server on another device for real results.
- A failed run is still written to the CSV (with `error` filled in), so gaps in your data are visible.

## Tests

```
python test_wifi_logger.py
```

Checks the netsh, iw and iperf3 JSON parsers against sample text.
"# wifi_throughput" 
"# wifi" 
