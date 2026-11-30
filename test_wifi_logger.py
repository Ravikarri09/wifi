"""
Unit tests for the parsers in wifi_logger.py.
Run:  python -m pytest test_wifi_logger.py -v      (or: python test_wifi_logger.py)

The netsh / iw texts below are SAMPLE layouts written for testing the parser.
They are not real measurements.
"""
import wifi_logger as wl

NETSH_SAMPLE = """
There is 1 interface on the system:

    Name                   : Wi-Fi
    Description            : Sample Wireless Adapter
    GUID                   : 00000000-0000-0000-0000-000000000000
    Physical address       : aa:bb:cc:dd:ee:ff
    Interface type         : Primary
    State                  : connected
    SSID                   : TEST_SSID
    AP BSSID               : 11:22:33:44:55:66
    Band                   : 2.4 GHz
    Channel                : 1
    Network type           : Infrastructure
    Radio type             : 802.11n
    Authentication         : WPA2-Personal
    Cipher                 : CCMP
    Connection mode        : Auto Connect
    Receive rate (Mbps)    : 144.4
    Transmit rate (Mbps)   : 130
    Signal                 : 77%
    Profile                : TEST_SSID

    Hosted network status  : Not available
"""

NETSH_DISCONNECTED = """
    Name                   : Wi-Fi
    State                  : disconnected
"""

IW_SAMPLE = """Connected to 11:22:33:44:55:66 (on wlan0)
\tSSID: TEST_SSID
\tfreq: 5180
\tRX: 123456 bytes (789 packets)
\tTX: 23456 bytes (120 packets)
\tsignal: -52 dBm
\trx bitrate: 866.7 MBit/s VHT-MCS 9 80MHz short GI VHT-NSS 2
\ttx bitrate: 780.0 MBit/s VHT-MCS 9 80MHz VHT-NSS 2
"""


def test_netsh_connected():
    w = wl.parse_netsh(NETSH_SAMPLE)
    assert w["ssid"] == "TEST_SSID"
    assert w["bssid"] == "11:22:33:44:55:66"
    assert w["channel"] == 1
    assert w["band"] == "2.4 GHz"
    assert w["signal_pct"] == 77
    assert w["rssi_dbm"] == -61.5          # 77/2 - 100
    assert w["link_rx_mbps"] == 144.4
    assert w["link_tx_mbps"] == 130


def test_netsh_disconnected():
    assert wl.parse_netsh(NETSH_DISCONNECTED) is None


def test_iw_link():
    w = wl.parse_iw_link(IW_SAMPLE)
    assert w["rssi_dbm"] == -52
    assert w["channel"] == 36 and w["band"] == "5 GHz"
    assert w["link_rx_mbps"] == 866.7
    assert w["bssid"] == "11:22:33:44:55:66"
    assert wl.parse_iw_link("Not connected.") is None


def test_freq_to_channel():
    assert wl.freq_to_channel(2412) == (1, "2.4 GHz")
    assert wl.freq_to_channel(2437) == (6, "2.4 GHz")
    assert wl.freq_to_channel(2462) == (11, "2.4 GHz")
    assert wl.freq_to_channel(5745) == (149, "5 GHz")
    assert wl.freq_to_channel(5955) == (1, "6 GHz")


def test_merge_wifi_average_and_roam():
    a = {"rssi_dbm": -60.0, "signal_pct": 80.0, "bssid": "aa"}
    b = {"rssi_dbm": -64.0, "signal_pct": 72.0, "bssid": "bb"}
    m = wl.merge_wifi(a, b)
    assert m["rssi_dbm"] == -62.0
    assert m["signal_pct"] == 76.0
    assert "roamed" in m["bssid"]


def test_iperf_error():
    r = wl.parse_iperf_json({"error": "unable to connect to server"})
    assert r["error"] == "unable to connect to server"
    assert r["throughput_mbps"] is None


def test_iperf_tcp_structure():
    data = {
        "intervals": [{"sum": {"bits_per_second": 40e6}}, {"sum": {"bits_per_second": 60e6}}],
        "end": {
            "sum_sent": {"bits_per_second": 52e6, "retransmits": 7},
            "sum_received": {"bits_per_second": 50e6},
        },
    }
    r = wl.parse_iperf_json(data)
    assert r["throughput_mbps"] == 50.0
    assert r["sender_mbps"] == 52.0
    assert r["retransmits"] == 7
    assert r["interval_min_mbps"] == 40.0 and r["interval_max_mbps"] == 60.0


def test_iperf_udp_old_format():
    data = {"end": {"sum": {"bits_per_second": 10e6, "jitter_ms": 1.5,
                            "lost_packets": 3, "packets": 1000, "lost_percent": 0.3}}}
    r = wl.parse_iperf_json(data, udp=True)
    assert r["throughput_mbps"] == 10.0
    assert r["jitter_ms"] == 1.5 and r["lost_pct"] == 0.3


if __name__ == "__main__":
    import sys
    fails = 0
    for name, fn in list(globals().items()):
        if name.startswith("test_") and callable(fn):
            try:
                fn()
                print(f"PASS  {name}")
            except AssertionError as e:
                fails += 1
                print(f"FAIL  {name}: {e}")
    sys.exit(1 if fails else 0)
