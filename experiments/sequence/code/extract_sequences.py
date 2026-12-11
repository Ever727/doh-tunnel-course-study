"""Extract real bidirectional TCP sessions and reassembled TLS record lengths.

Only aggregate 48-hour PCAPs are read; hourly copies are excluded. A retained
session starts with a client SYN and has a FIN or RST, application records in
both directions, and no gaps/conflicting overlaps in captured TCP payload.
"""
import argparse
import hashlib
import json
import socket
import struct
from collections import Counter
from pathlib import Path

import numpy as np
import pandas as pd
from scapy.utils import RawPcapReader

TOOLS = ['dnstt', 'tcp-over-dns', 'tuns']
STATS = ['down_iat_mean', 'up_iat_std', 'down_length_mean', 'down_length_std',
         'up_length_mean', 'up_length_std', 'down_burst_bytes_std', 'up_burst_bytes_std']


def packets(path):
    with RawPcapReader(str(path)) as reader:
        for data, meta in reader:
            link = getattr(meta, 'linktype', getattr(reader, 'linktype', 1))
            if hasattr(meta, 'tshigh'):
                time = ((meta.tshigh << 32) + meta.tslow) / meta.tsresol
            else:
                time = meta.sec + meta.usec / (1e9 if getattr(reader, 'nano', False) else 1e6)
            offset = {1: 14, 113: 16, 101: 0}.get(link)
            if offset is None or len(data) < offset + 40 or data[offset] >> 4 != 4:
                continue
            ihl = (data[offset] & 15) * 4
            if data[offset + 9] != 6:
                continue
            ip_length = struct.unpack_from('!H', data, offset + 2)[0]
            if len(data) < offset + ip_length:
                continue
            tcp = offset + ihl
            sport, dport, seq = struct.unpack_from('!HHI', data, tcp)
            if sport != 443 and dport != 443:
                continue
            source, destination = data[offset+12:offset+16], data[offset+16:offset+20]
            direction = 1 if dport == 443 else -1
            key = (source, sport, destination, dport) if direction == 1 else (destination, dport, source, sport)
            flags = data[tcp+13]
            start = tcp + 4 * (data[tcp+12] >> 4)
            payload = data[start:offset+ip_length]
            yield time, key, direction, ip_length, flags, seq, payload


def tls_lengths(segments):
    if not segments:
        return [], 'empty'
    parts = sorted(segments, key=lambda x: x[0])
    start = parts[0][0]
    stream = bytearray()
    for seq, value in parts:
        offset = seq - start
        if offset > len(stream):
            return [], 'tcp_gap'
        overlap = min(len(value), len(stream)-offset)
        if stream[offset:offset+overlap] != value[:overlap]:
            return [], 'tcp_conflict'
        stream.extend(value[overlap:])
    lengths, pos = [], 0
    while pos < len(stream):
        if pos + 5 > len(stream):
            return [], 'tls_truncated'
        kind, major, minor, length = struct.unpack_from('!BBBH', stream, pos)
        if kind not in (20, 21, 22, 23, 24) or major != 3 or minor > 4 or length > 18432:
            return [], 'tls_invalid'
        if pos + 5 + length > len(stream):
            return [], 'tls_truncated'
        if kind == 23:
            lengths.append(length)
        pos += 5 + length
    return lengths, 'ok'


def summarize(session, tool, index):
    times = np.array(session['time'], dtype=np.float64)
    lengths = np.array(session['length'], dtype=np.float64)
    direction = np.array(session['direction'], dtype=np.int8)
    relative = times - times[0]
    if np.any(np.diff(times) < 0):
        return None, 'nonmonotonic'
    records = []
    for side in (1, -1):
        values, status = tls_lengths(session['segments'][side])
        if status != 'ok':
            return None, status
        if not values:
            return None, 'no_tls_application'
        records.append(values)
    up, down = direction == 1, direction == -1
    delta_up, delta_down = np.diff(times[up]), np.diff(times[down])
    bursts = {1: [], -1: []}
    last, total = int(direction[0]), 0
    for side, length in zip(direction, lengths):
        if side != last:
            bursts[last].append(total)
            last, total = int(side), 0
        total += length
    bursts[last].append(total)
    mean = lambda a: float(np.mean(a)) if len(a) else 0.
    std = lambda a: float(np.std(a)) if len(a) else 0.
    statistics = [mean(delta_down), std(delta_up), mean(lengths[down]), std(lengths[down]),
                  mean(lengths[up]), std(lengths[up]), std(bursts[-1]), std(bursts[1])]
    n = min(len(lengths), 32)
    spatial = np.zeros((32, 2), np.float32)
    spatial[:n, 0] = lengths[:n]
    spatial[:n, 1] = (direction[:n] == 1).astype(np.float32)
    temporal = np.zeros((32, 1), np.float32)
    temporal[:n, 0] = relative[:n]
    tls = np.zeros((2, 32), dtype=np.int32)
    for side, values in enumerate(records):
        tls[side, :min(32, len(values))] = np.asarray(values[:32]) + 1
    key = session['key']
    identity = f'{tool}|{index}|{key}|{times[0]:.6f}'
    # Compare actual model inputs without absolute capture time or network IDs.
    fingerprint = hashlib.sha256(spatial.tobytes()+temporal.tobytes()+tls.tobytes()+
                                np.round(statistics, 8).astype(np.float64).tobytes()).hexdigest()
    row = {'session_id': hashlib.sha256(identity.encode()).hexdigest(), 'tool': tool,
           'label': TOOLS.index(tool), 'start': times[0], 'end': times[-1],
           'packets': len(times), 'up_tls_records': len(records[0]), 'down_tls_records': len(records[1]),
           'client': socket.inet_ntoa(key[0]), 'server': socket.inet_ntoa(key[2]),
           'client_port': key[1], 'fingerprint': fingerprint}
    return (row, spatial, temporal, statistics, tls, n), 'retained'


def extract(path, tool):
    sessions, output, audit = {}, [], Counter()
    connections = 0
    def finish(value):
        if not value['closed']:
            audit['no_close'] += 1
            return
        record, status = summarize(value, tool, value['index'])
        audit[status] += 1
        if record is not None:
            output.append(record)
    for time, key, side, length, flags, seq, payload in packets(path):
        audit['tcp_packets'] += 1
        if flags & 2 and not flags & 16 and side == 1:
            if key in sessions and sessions[key]['syn_seq'] != seq:
                finish(sessions.pop(key))
            if key not in sessions:
                connections += 1
                sessions[key] = {'key': key, 'index': connections, 'syn_seq': seq, 'closed': False,
                                 'time': [], 'length': [], 'direction': [], 'segments': {1: [], -1: []}}
        if key not in sessions:
            audit['without_initial_syn_packets'] += 1
            continue
        value = sessions[key]
        value['time'].append(time); value['length'].append(length); value['direction'].append(side)
        if payload:
            value['segments'][side].append((seq + bool(flags & 2), payload))
        value['closed'] |= bool(flags & (1 | 4))
    for value in sessions.values():
        finish(value)
    audit['syn_connections'] = connections
    return output, dict(audit)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('pcaps', type=Path)
    ap.add_argument('output', type=Path)
    args = ap.parse_args(); args.output.mkdir(parents=True, exist_ok=True)
    records, audit = [], {}
    for tool in TOOLS:
        part, counts = extract(args.pcaps/f'{tool}-48h.pcap', tool)
        records.extend(part); audit[tool] = counts
        print(tool, counts, flush=True)
    metadata = pd.DataFrame([r[0] for r in records])
    conflicting = metadata.groupby('fingerprint').label.transform('nunique') > 1
    keep = ~conflicting & ~metadata.fingerprint.duplicated()
    ids = np.flatnonzero(keep)
    metadata = metadata.loc[keep].reset_index(drop=True)
    metadata['elapsed_hours'] = metadata.groupby('tool').start.transform(lambda x: (x-x.min())/3600)
    metadata.to_csv(args.output/'sessions.csv', index=False)
    np.savez_compressed(args.output/'sequences.npz', spatial=np.stack([records[i][1] for i in ids]),
                        temporal=np.stack([records[i][2] for i in ids]), stats=np.stack([records[i][3] for i in ids]),
                        tls=np.stack([records[i][4] for i in ids]), lengths=np.array([records[i][5] for i in ids]),
                        y=metadata.label.to_numpy(), session_id=metadata.session_id.to_numpy(dtype=str))
    audit = {'by_tool':audit,'retained_rows':len(metadata),'conflicting_rows':int(conflicting.sum()),
             'identical_input_rows_removed':int((~keep & ~conflicting).sum()),'stats':STATS,
             'rules':{'unit':'TCP connection from SYN through FIN/RST; no fixed-window pseudo-sessions',
                      'packet_length':'IPv4 total length; all captured TCP packets including handshake and retransmissions',
                      'time':'seconds from first packet', 'direction':'client to 443 is 1, reverse is 0',
                      'statistics':'whole-session directional IAT and IP lengths; bursts are consecutive packets with same direction',
                      'tls':'TCP reassembly with overlap/gap checks; TLS outer content_type 23 records, no payload decryption',
                      'TLS13_limit':'encrypted handshake records may use outer type 23; cannot remove them without keys'}}
    (args.output/'extraction_audit.json').write_text(json.dumps(audit, indent=2))
    print(metadata.groupby('tool').size().to_dict(), flush=True)


if __name__ == '__main__':
    main()
