"""Audit the published HKD table and extract a bounded DoH-Gen capture prefix."""

import argparse
import contextlib
import csv
import hashlib
import io
import json
import struct
import sys
import warnings
import zlib
from pathlib import Path

import numpy as np
import pandas as pd

from compare_detectors import FEATURES


def sha256(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def extract_pcap_prefix(archive, output):
    decompress = zlib.decompressobj(31)
    decoded = decompress.decompress(archive.read_bytes())
    position = 0
    while position + 512 <= len(decoded):
        header = decoded[position:position + 512]
        name = header[:100].split(b"\0")[0].decode()
        size = int(header[124:136].split(b"\0")[0] or b"0", 8)
        position += 512
        if name.endswith(".pcap"):
            content = decoded[position:position + size]
            break
        position += ((size + 511) // 512) * 512
    else:
        raise ValueError("No PCAP member found in the downloaded prefix.")
    if content[:4] != b"\x0a\x0d\x0d\x0a":
        raise ValueError("Expected a pcapng section header.")
    endian = "<" if content[8:12] == b"\x4d\x3c\x2b\x1a" else ">"
    end, packets = 0, 0
    while end + 12 <= len(content):
        kind, length = struct.unpack_from(endian + "II", content, end)
        if length < 12 or end + length > len(content):
            break
        if struct.unpack_from(endian + "I", content, end + length - 4)[0] != length:
            raise ValueError("Corrupted pcapng block.")
        packets += kind == 6
        end += length
    output.write_bytes(content[:end])
    return {"member": name, "full_member_bytes": size, "downloaded_compressed_bytes": archive.stat().st_size,
            "archive_prefix_sha256": sha256(archive), "pcap_bytes": end, "pcap_packets": packets}


def flow_statistics(pcap, vendor, output):
    sys.path.insert(0, str(vendor.resolve()))
    from scapy.layers.inet import IP, TCP
    from scapy.utils import PcapReader
    from meter import constants
    from meter.flow import Flow
    from meter.flow_session import FlowSession
    from meter.features.context import packet_flow_key
    from meter.features.context.packet_direction import PacketDirection

    # Fix the upstream module/enum reference. Statistical formulas are unchanged.
    packet_flow_key.packet_direction = PacketDirection
    constants.DOH_IPS = {"185.222.222.222"}
    original_data = Flow.get_data

    def with_end_time(flow):
        values = original_data(flow)
        values["EndEpoch"] = float(flow.latest_timestamp)
        return values

    Flow.get_data = with_end_time
    # Directly drive the old session callback, avoiding changed Scapy sniffer APIs.
    session = FlowSession.__new__(FlowSession)
    session.output_mode, session.flows, session.csv_line, session.packets_count = "flow", {}, 0, 0
    text = io.StringIO()
    session.csv_writer = csv.writer(text)
    first, last = None, None
    with warnings.catch_warnings(), contextlib.redirect_stdout(io.StringIO()), PcapReader(str(pcap)) as packets:
        warnings.simplefilter("ignore", RuntimeWarning)
        for packet in packets:
            packet.time = float(packet.time)
            first = packet.time if first is None else first
            last = packet.time
            if IP in packet and TCP in packet and (packet[TCP].sport == 443 or packet[TCP].dport == 443):
                session.on_packet_received(packet)
        session.garbage_collect(None)
    flows = pd.read_csv(io.StringIO(text.getvalue()))
    dns = flows.loc[flows.DoH].copy()
    # Conservatively exclude the final 120 seconds of flow end times at the prefix boundary.
    complete = dns.loc[dns.EndEpoch < last - 120].copy()
    invalid = ~np.isfinite(complete[FEATURES]).all(axis=1)
    complete = complete.loc[~invalid].drop_duplicates(FEATURES)
    complete["Label"] = "Benign"
    complete.to_csv(output, index=False)
    return {"first_packet_epoch": first, "last_packet_epoch": last,
            "capture_duration_seconds": last - first, "doh_flows_before_end_filter": len(dns),
            "retained_unique_finite_flows": len(complete), "excluded_nonfinite": int(invalid.sum()),
            "retained_end_cutoff_seconds": 120, "endpoint": "185.222.222.222", "sni": "doh.dns.sb",
            "source": "https://zenodo.org/records/5957677",
            "lyzer_files": {str(p.relative_to(vendor)): sha256(p) for p in vendor.rglob("*.py")}}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("reference_dir", type=Path)
    parser.add_argument("output_dir", type=Path)
    args = parser.parse_args()
    args.output_dir.mkdir(parents=True, exist_ok=True)
    hkd_path = args.reference_dir / "hkddoh.csv"
    hkd = pd.read_csv(hkd_path)
    positive = hkd.loc[hkd.Label == 1, FEATURES].drop_duplicates()
    if not np.isfinite(positive).all().all():
        raise ValueError("Non-finite HKD data.")
    positive.to_csv(args.output_dir / "hkd_tunnel_unique.csv.gz", index=False)
    audit = {"hkd": {"rows": len(hkd), "class_counts": hkd.Label.value_counts().to_dict(),
                     "unique_tunnel_vectors": len(positive), "sha256": sha256(hkd_path),
                     "source": "https://github.com/soreettihussein/Stacked-ensemble-meta-learning-IDS-for-DoH-network-traffic/blob/main/HKD-DoH-IDS/hkddoh.csv"}}
    pcap = args.reference_dir / "dnssb_sample.pcapng"
    archive_audit = extract_pcap_prefix(args.reference_dir / "dohgen_256m.tar.gz", pcap)
    audit["dohgen"] = {**archive_audit, **flow_statistics(
        pcap, args.reference_dir / "dohlyzer", args.output_dir / "dnssb_benign.csv")}
    audit["dohgen"]["lyzer_git_revision"] = json.loads(
        (args.reference_dir / "dohlyzer_tree.json").read_text())["sha"]
    audit["hkd"]["repository_revision"] = json.loads(
        (args.reference_dir / "github_tree.json").read_text())["sha"]
    (args.output_dir / "audit.json").write_text(json.dumps(audit, indent=2) + "\n")
    print(json.dumps({key: {k: v for k, v in value.items() if k != "lyzer_files"}
                      for key, value in audit.items()}, indent=2))


if __name__ == "__main__":
    main()
