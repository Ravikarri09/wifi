# 📶 Wi-Fi Throughput Logger

A Python tool that measures **how fast your Wi-Fi really is** and **how strong the signal is**, at the same time, again and again, and saves every result to a CSV file with a timestamp. It can also draw a **Throughput vs RSSI** graph.

> **In one line:** it answers the question *"How does my Wi-Fi speed change when the signal gets weaker?"* with real measured data.

---

## 📑 Table of Contents

1. [Why this project?](#-why-this-project)
2. [Key concepts (simple explanation)](#-key-concepts-simple-explanation)
3. [Features](#-features)
4. [How it works (workflow)](#-how-it-works-workflow)
5. [Project structure](#-project-structure)
6. [Requirements](#-requirements)
7. [Installation (Windows)](#-installation-windows)
8. [Execution, step by step](#-execution-step-by-step)
9. [Command options](#-command-options)
10. [Output: CSV columns explained](#-output-csv-columns-explained)
11. [Output: the plot](#-output-the-plot)
12. [Running on Linux](#-running-on-linux)
13. [Troubleshooting](#-troubleshooting)
14. [Limitations](#-limitations)
15. [Testing](#-testing)
16. [What I learned](#-what-i-learned)
17. [Future improvements](#-future-improvements)

---

## 🎯 Why this project?

When someone says *"Wi-Fi is slow in my bedroom"*, a wireless engineer needs **numbers**, not feelings:

- How strong is the signal there? (RSSI)
- How much data actually gets through? (Throughput)
- Is it stable, or does it jump up and down?

Doing this by hand means running `iperf3`, then `netsh`, then copying numbers into Excel, many times. This tool **automates the whole process**.

**Real-world example:**
You walk from the hall to the bedroom with your laptop. The tool shows that the signal dropped from −45 dBm to −72 dBm and the speed fell from 60 Mbps to 15 Mbps. Now you have proof, and you can decide whether to move the router or add a mesh node.

---

## 📘 Key concepts (simple explanation)

| Term | Simple meaning | Everyday example |
|---|---|---|
| **Throughput** | Real data speed you actually get (Mbps) | How fast cars actually move on a road |
| **PHY / link rate** | Maximum speed Wi-Fi *could* use | The speed limit sign on the road |
| **RSSI** | How strong the Wi-Fi signal is, in dBm. Closer to 0 = stronger (−40 is strong, −80 is weak) | How loud someone's voice is from across a room |
| **iperf3** | A free tool that sends data between two devices and measures speed | Timing a runner between two points |
| **Server / Client** | Server waits and receives; client starts the test | One person throws the ball, the other catches it |
| **Upload / Download** | Laptop → server is upload; server → laptop (`-R`) is download | Sending vs receiving a parcel |
| **TCP** | Careful protocol: slows down when the network is busy, resends lost data | A careful driver |
| **UDP** | Sends at a fixed speed even if packets get lost | A driver on cruise control |
| **Retransmission** | TCP sending a lost packet again | Re-sending a letter that got lost |
| **Jitter** | How much packet arrival time varies (UDP) | Buses arriving at uneven times |
| **Packet loss** | Packets that never arrived (UDP) | Letters lost in the post |
| **BSSID** | MAC address of the access-point radio you are connected to | The exact tower your phone is using |
| **Roaming** | Your device switching from one AP to another | Your phone call moving to the next tower while you drive |

---

## ✨ Features

- ✅ Runs `iperf3 -c <server> -J` again and again at a fixed interval
- ✅ Reads the **JSON output** and extracts the throughput, retransmissions, and UDP jitter/loss
- ✅ Reads Wi-Fi info from **`netsh wlan show interfaces`** (Windows) or **`iw`** (Linux)
- ✅ Measures RSSI **before and after** each test and stores the average (the signal can change during a test)
- ✅ Detects **roaming** (BSSID changed during a test)
- ✅ Records the **slowest and fastest second** of each test, which shows how stable the link is
- ✅ Saves everything to a **CSV file** with timestamps (new runs are added to the end)
- ✅ Supports **TCP / UDP**, **upload / download**, and **parallel streams**
- ✅ **Labels** each session (e.g. room name), so one CSV can hold a whole home survey
- ✅ Saves **failed runs too**, with the error message, so gaps in the data are visible
- ✅ Draws a **Throughput vs RSSI** plot plus a timeline graph (matplotlib)
- ✅ Includes unit tests for all the parsers

---

## 🔄 How it works (workflow)

### Big picture

```mermaid
flowchart LR
    A[Laptop<br/>wifi_logger.py<br/>iperf3 client] -- Wi-Fi --> B[Router / AP]
    B -- cable or Wi-Fi --> C[Server device<br/>iperf3 -s]
    A --> D[(wifi_log.csv)]
    D --> E[wifi_log.png<br/>Throughput vs RSSI]
```

### What happens in every run

```mermaid
flowchart TD
    S([Start]) --> W1[1. Read Wi-Fi info BEFORE test<br/>netsh / iw]
    W1 --> I[2. Run iperf3 -c server -J]
    I --> J[3. Parse JSON<br/>throughput, retransmits, jitter, loss]
    J --> W2[4. Read Wi-Fi info AFTER test]
    W2 --> M[5. Merge: average RSSI,<br/>check for roaming]
    M --> C[6. Append one row to CSV]
    C --> P[7. Print summary line]
    P --> Q{More runs?}
    Q -- Yes --> Z[Wait for next interval] --> W1
    Q -- No / Ctrl+C --> G{--plot?}
    G -- Yes --> PL[Draw graph PNG]
    G -- No --> E([End])
    PL --> E
```

### Step-by-step in plain words

1. **Read the signal.** The script runs `netsh wlan show interfaces` (Windows) or `iw dev wlan0 link` (Linux) and reads the SSID, BSSID, channel, band, signal and link rate.
2. **Run the speed test.** It runs `iperf3` with `-J`, so the output comes back as JSON, which is easy for code to read.
3. **Pick out the numbers.** From the JSON it takes:
   - TCP: `end.sum_received.bits_per_second` (real speed), `end.sum_sent.retransmits`
   - UDP: `jitter_ms`, `lost_packets`, `lost_percent`
   - Each second's speed, to find the slowest and fastest second
4. **Read the signal again**, because the signal may have changed during the test.
5. **Combine both readings.** The two RSSI readings are averaged. If the BSSID changed, the row is marked `(roamed)`.
6. **Save** one row to the CSV, with a timestamp.
7. **Wait** until the next interval, then repeat.
8. **Plot** (optional): read the CSV and draw the graphs.

### Example of the timing

With `-t 10 -i 60`:
```
00:00  test 1 runs (10 s) → saved → wait 50 s
01:00  test 2 runs (10 s) → saved → wait 50 s
02:00  test 3 ...
```
The interval is counted **from the start of one test to the start of the next**.

---

## 📁 Project structure

```
wifi_throughput_logger/
├── wifi_logger.py        # Main script (logger + parsers + plot)
├── test_wifi_logger.py   # Unit tests for the parsers
├── requirements.txt      # Python packages (matplotlib)
└── README.md             # This file
```

**Main functions inside `wifi_logger.py`:**

| Function | Job |
|---|---|
| `get_wifi_info()` | Picks netsh (Windows) or iw (Linux) |
| `parse_netsh()` | Reads the Windows Wi-Fi details |
| `parse_iw_link()` | Reads the Linux Wi-Fi details |
| `percent_to_dbm()` | Converts Windows signal % → approximate dBm |
| `freq_to_channel()` | Converts frequency (MHz) → channel number and band |
| `merge_wifi()` | Averages before/after readings, detects roaming |
| `build_iperf_cmd()` | Builds the iperf3 command from your options |
| `run_iperf()` | Runs iperf3 and handles errors and timeouts |
| `parse_iperf_json()` | Extracts throughput, retransmits, jitter, loss |
| `append_row()` | Writes one row to the CSV |
| `plot_csv()` | Draws the Throughput vs RSSI and timeline graphs |
| `main()` | Reads the options and runs the loop |

---

## 🧰 Requirements

| Item | Why | Where to get it |
|---|---|---|
| **Python 3.8+** | Runs the script | python.org |
| **iperf3** | Does the speed test | Windows: a Windows build linked from iperf.fr · Linux: `sudo apt install iperf3` |
| **matplotlib** | Draws the graphs (optional) | `pip install matplotlib` |
| **A second device** | Acts as the iperf3 server | Another PC (best if wired to the router) or an Android iperf3 app |
| `iw` (Linux only) | Reads the Wi-Fi signal | `sudo apt install iw` |

---

## ⚙️ Installation (Windows)

### 1. Install Python
- Download it from **python.org** and run the installer.
- ⚠️ Tick **"Add python.exe to PATH"** on the first screen.
- Check it:
  ```
  python --version
  ```
  If that fails, use `py` instead of `python` everywhere.

### 2. Get the project
- Extract the ZIP to `C:\wifi_throughput_logger`
- Or clone it from GitHub:
  ```
  git clone https://github.com/Amareshkoti/wifi_throughput_logger.git
  ```

### 3. Install matplotlib
```
cd C:\wifi_throughput_logger
python -m pip install -r requirements.txt
```

### 4. Install iperf3
- Download the Windows build and extract it to `C:\iperf3`.
- Keep the `.dll` files next to `iperf3.exe`.
- Check it:
  ```
  C:\iperf3\iperf3.exe --version
  ```
- *(Optional)* Add `C:\iperf3` to your Windows PATH. Then you won't need `--iperf` in commands.

---

## ▶️ Execution, step by step

### Step 1: Quick check on your own laptop

This only checks that the script works. Traffic stays inside your PC (`127.0.0.1`) and does **not** use Wi-Fi.

**Window 1 (server):**
```
C:\iperf3\iperf3.exe -s
```
Click **Allow** if the firewall asks.

**Window 2 (logger):**
```
cd C:\wifi_throughput_logger
python wifi_logger.py -s 127.0.0.1 --iperf C:\iperf3\iperf3.exe -n 2 -i 15
```

You should see two lines in this format:
```
[<time>] run 1: RSSI <value> dBm  ch <channel>  tput <speed> Mbps  retr -
```
Then delete `wifi_log.csv` before the real test.

### Step 2: Start the real server on another device

**Option A: second PC (best)**
```
C:\iperf3\iperf3.exe -s
```
Find its IP with `ipconfig` (the IPv4 Address line).

**Option B: Android phone**
Install an iperf3 app with a server mode, start the server, and note the phone's IP (Settings → Wi-Fi → your network). Keep the phone **next to the router**.

> Both devices must be on the **same Wi-Fi network**, not the guest network (guest networks usually block device-to-device traffic).

### Step 3: Single test
```
python wifi_logger.py -s <SERVER_IP> --iperf C:\iperf3\iperf3.exe -n 1
```

### Step 4: Home RSSI survey (main use case)

Go to each place, stay still, and run:

```
python wifi_logger.py -s <SERVER_IP> --iperf C:\iperf3\iperf3.exe -R -n 3 -i 30 --label near
python wifi_logger.py -s <SERVER_IP> --iperf C:\iperf3\iperf3.exe -R -n 3 -i 30 --label bedroom
python wifi_logger.py -s <SERVER_IP> --iperf C:\iperf3\iperf3.exe -R -n 3 -i 30 --label far_room
```

All results are added to the **same** `wifi_log.csv`.

### Step 5: Draw the graph
```
python wifi_logger.py --plot-only wifi_log.csv
```
This creates **wifi_log.png**.

### More examples

| Goal | Command |
|---|---|
| Log every 5 min, until Ctrl+C | `python wifi_logger.py -s <IP> -i 300` |
| Upload test, 30 s each | `python wifi_logger.py -s <IP> -t 30 -n 5` |
| Download test | `python wifi_logger.py -s <IP> -R -n 5` |
| UDP at 50 Mbit/s (jitter + loss) | `python wifi_logger.py -s <IP> -u -b 50M -n 5` |
| 4 parallel TCP streams | `python wifi_logger.py -s <IP> -P 4 -n 5` |
| Save to a different file | `python wifi_logger.py -s <IP> -o evening.csv` |
| Log and plot at the end | `python wifi_logger.py -s <IP> -n 10 --plot` |
| Open the plot window too | `python wifi_logger.py --plot-only wifi_log.csv --show` |

**Stop at any time with `Ctrl + C`.** Rows already saved stay in the file.

---

## 🎛️ Command options

| Option | Meaning | Default |
|---|---|---|
| `-s`, `--server` | iperf3 server IP or name | **required** |
| `-p`, `--port` | Server port | `5201` |
| `-t`, `--duration` | Seconds per test | `10` |
| `-i`, `--interval` | Seconds from one test start to the next | `60` |
| `-n`, `--count` | Number of tests (`0` = until Ctrl+C) | `0` |
| `-R`, `--reverse` | Download test (server → laptop) | upload |
| `-u`, `--udp` | Use UDP instead of TCP | TCP |
| `-b`, `--bitrate` | UDP target speed, e.g. `10M`, `50M` | `10M` |
| `-P`, `--parallel` | Number of parallel streams | `1` |
| `-o`, `--output` | CSV file name | `wifi_log.csv` |
| `--label` | Tag for this session (room name) | empty |
| `--iface` | Linux Wi-Fi interface | auto |
| `--iperf` | Path to iperf3 | `iperf3` |
| `--plot` | Save the graph when finished | off |
| `--show` | Also open the graph window | off |
| `--plot-only FILE` | Only plot an existing CSV | — |

See all options with:
```
python wifi_logger.py --help
```

---

## 📊 Output: CSV columns explained

Each row = **one test**.

| Column | Meaning |
|---|---|
| `timestamp` | Date and time the test started |
| `run` | Test number in this session |
| `label` | Your tag (e.g. room) |
| `server` | Server IP |
| `protocol` | TCP or UDP |
| `direction` | upload or download |
| `streams` | Parallel streams used |
| `duration_s` | Test length in seconds |
| `ssid` | Wi-Fi network name |
| `bssid` | AP radio MAC (shows `old->new (roamed)` if it changed) |
| `channel` | Wi-Fi channel |
| `band` | 2.4 / 5 / 6 GHz |
| `radio_type` | e.g. 802.11n / ac / ax (Windows) |
| `signal_pct` | Windows signal % |
| `rssi_dbm` | Signal strength in dBm (average of before and after) |
| `rssi_source` | `measured_dbm` (Linux) or `estimated_from_percent` (Windows) |
| `link_rx_mbps` / `link_tx_mbps` | PHY link rate (the "speed limit") |
| `throughput_mbps` | ⭐ **Real speed received**. Use this number |
| `sender_mbps` | Speed the sender pushed |
| `interval_min_mbps` / `interval_max_mbps` | Slowest and fastest second (stability) |
| `retransmits` | TCP resends (usually empty on Windows) |
| `jitter_ms` | UDP jitter |
| `lost_packets` / `total_packets` / `lost_pct` | UDP loss |
| `error` | Reason if the test failed |

**How to read a row (example of the format):**
If `rssi_dbm = -62`, `link_rx_mbps = 144.4` and `throughput_mbps = 55`, it means: medium-good signal, Wi-Fi link "speed limit" 144.4 Mbps, real speed about 55 Mbps. That's normal, because real throughput is usually well below the link rate.

---

## 📈 Output: the plot

`wifi_log.png` has two graphs:

| Left: Throughput vs RSSI | Right: Over time |
|---|---|
| Each dot = one test, one colour per label. Strong signal is on the left. | Blue line = throughput, orange dashed line = RSSI, over time. |

**What you usually see:**
- Strong signal → high, flat throughput (already at the top speed level)
- As RSSI drops → throughput falls **in steps** (Wi-Fi switches to a slower MCS)
- Below about −75 to −80 dBm → low and unstable speed

| RSSI | Quality |
|---|---|
| −30 to −55 dBm | Excellent |
| −55 to −67 dBm | Good (−67 is a common target for voice/video) |
| −67 to −75 dBm | Fair to weak |
| below −80 dBm | Poor / unstable |

---

## 🐧 Running on Linux

```bash
sudo apt install iperf3 iw python3-pip
pip install matplotlib
python3 wifi_logger.py -s <SERVER_IP> -R -n 5 --label lab --plot
```
- The Wi-Fi interface is found automatically. To choose it yourself, use `--iface wlan0`.
- On Linux, RSSI is a **real dBm value**, not an estimate.
- Retransmissions are usually reported on Linux.

---

## 🛠️ Troubleshooting

| Problem | Cause | Fix |
|---|---|---|
| `'python' is not recognized` | Python not on PATH | Use `py`, or reinstall with "Add to PATH" |
| `Cannot find iperf3` | Wrong path | Use `--iperf C:\iperf3\iperf3.exe` |
| iperf3 won't start | Missing `.dll` files | Keep all files from the iperf3 ZIP together |
| `unable to connect to server` | Server not running, wrong IP, firewall | Start `iperf3 -s`, check the IP, allow the firewall, set the network to **Private** |
| `the server is busy` | Another test is still running | Wait a few seconds |
| RSSI shows `-` | Not connected, or Windows not in English | Connect to Wi-Fi. Throughput is still logged |
| Very high speed (thousands of Mbps) | Using `127.0.0.1` | Use a server on **another device** |
| Guest phone can't be reached | Guest network isolation | Use the main Wi-Fi network |
| `No module named matplotlib` | Not installed | `python -m pip install matplotlib` |

---

## ⚠️ Limitations

- **Windows RSSI is an estimate:** dBm ≈ (signal % ÷ 2) − 100. Real values depend on the driver.
- **Windows labels must be in English** for netsh parsing.
- **Retransmissions** are usually not available on Windows iperf3 builds.
- If the **server is on Wi-Fi** (e.g. a phone), data crosses the air twice, so results are lower than with a wired server.
- Wi-Fi changes all the time (neighbours, people moving). **Repeat each test 3+ times** and compare averages.
- macOS: throughput is logged, but the Wi-Fi columns stay empty.

---

## 🧪 Testing

```
python test_wifi_logger.py
```
or, with pytest:
```
python -m pytest test_wifi_logger.py -v
```

The tests check:
- netsh parsing (connected and disconnected)
- iw parsing and frequency → channel conversion
- RSSI averaging and roaming detection
- iperf3 JSON parsing for TCP, UDP and error cases

---

## 💡 What I learned

- How **RSSI affects throughput**, and why speed drops in steps (MCS rate adaptation)
- The difference between **PHY link rate and real throughput**
- **TCP vs UDP** behaviour: retransmissions vs jitter and loss
- Reading **JSON output** from command-line tools with Python
- Parsing **OS-specific command output** (`netsh`, `iw`) with regex
- Writing **robust automation**: timeouts, error logging, Ctrl+C handling
- Presenting network data with **matplotlib**

**Interview summary (fill in your own results):**
> "I built a Python tool that automates iperf3 throughput tests and records RSSI from netsh/iw into a timestamped CSV. In a home survey, at ___ dBm I measured ___ Mbps, and at ___ dBm it dropped to ___ Mbps, showing MCS rate adaptation. Each point is an average of 3 runs."

---

## 🚀 Future improvements

- Live graph while tests are running
- Ping latency column (to the gateway and the internet)
- Read channel utilisation / noise where the OS allows it
- Support for non-English Windows
- Simple web dashboard for the CSV
- Automatic summary report (average per label)

---

## 👤 Author

**Amaresh**
🌐 [amaresh.tech](https://amaresh.tech) · 💻 [github.com/Amareshkoti](https://github.com/Amareshkoti)
