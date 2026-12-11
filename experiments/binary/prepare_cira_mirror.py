"""Prepare and audit the Layer-2 DoH flows in the CIRA-CIC Kaggle mirror."""

import argparse
import hashlib
import json
from pathlib import Path
from zipfile import ZipFile

import numpy as np
import pandas as pd

from compare_detectors import FEATURES, IP_TO_RESOLVER


MEMBERS = {
    "benign-csvs/benign-chrome.csv": ("Benign", "Chrome"),
    "benign-csvs/benign-firefox.csv": ("Benign", "Firefox"),
    "malic-csvs/mal-dns2tcp.csv": ("Malicious", "dns2tcp"),
    "malic-csvs/mal-dnscat2.csv": ("Malicious", "dnscat2"),
    "malic-csvs/mal-iodine.csv": ("Malicious", "iodine"),
}


def collect_flows(archive_path):
    frames, files = [], []
    with ZipFile(archive_path) as archive:
        for member, (label, origin) in MEMBERS.items():
            with archive.open(member) as file:
                rows = pd.read_csv(file)
            if not pd.api.types.is_bool_dtype(rows["DoH"]):
                raise ValueError(f"Expected a boolean DoH column in {member}.")
            doh = rows.loc[rows["DoH"]].drop(columns="DoH").copy()
            doh["Label"] = label
            doh["CaptureOrigin"] = origin
            frames.append(doh)
            files.append({"member": member, "source_rows": len(rows), "doh_rows": len(doh)})
    return pd.concat(frames, ignore_index=True), files


def audit_flows(flows):
    source = flows["SourceIP"].map(IP_TO_RESOLVER)
    destination = flows["DestinationIP"].map(IP_TO_RESOLVER)
    matches = source.notna() ^ destination.notna()
    mapped = flows.loc[matches].copy()
    mapped["Resolver"] = destination.fillna(source)[matches]
    mapped["Day"] = pd.to_datetime(mapped["TimeStamp"], format="mixed", errors="coerce").dt.date
    # Mirror the pilot's conservative treatment of identical model inputs for comparison.
    mapped[FEATURES] = mapped[FEATURES].replace([np.inf, -np.inf], np.nan)
    identical = mapped.groupby(FEATURES, sort=False, dropna=False)
    conflicts = (identical["Label"].transform("nunique") > 1) | (
        identical["Resolver"].transform("nunique") > 1
    )
    unique = mapped.loc[~conflicts].drop_duplicates(FEATURES)
    return {
        "layer_2_rows": len(flows),
        "class_counts": flows["Label"].value_counts().to_dict(),
        "duplicate_full_rows": int(flows.duplicated().sum()),
        "no_resolver_match": int((source.isna() & destination.isna()).sum()),
        "both_endpoints_match": int((source.notna() & destination.notna()).sum()),
        "rows_with_conflicting_equal_features": int(conflicts.sum()),
        "collapsed_equal_features": len(mapped) - int(conflicts.sum()) - len(unique),
        "mapped_by_resolver_and_label": pd.crosstab(mapped["Resolver"], mapped["Label"]).to_dict("index"),
        "unique_by_resolver_and_label": pd.crosstab(unique["Resolver"], unique["Label"]).to_dict("index"),
        "mapped_by_resolver_and_origin": pd.crosstab(mapped["Resolver"], mapped["CaptureOrigin"]).to_dict("index"),
        "mapped_days_by_resolver_and_label": mapped.pivot_table(
            index="Resolver", columns="Label", values="Day", aggfunc="nunique", fill_value=0
        ).to_dict("index"),
        "days_shared_by_both_labels": len(
            set(mapped.loc[mapped["Label"] == "Benign", "Day"].dropna())
            & set(mapped.loc[mapped["Label"] == "Malicious", "Day"].dropna())
        ),
        "missing_capture_day": int(mapped["Day"].isna().sum()),
        "top_unmatched_destination_ips": flows.loc[source.isna() & destination.isna(), "DestinationIP"]
        .value_counts().head(8).to_dict(),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("output_dir", type=Path)
    args = parser.parse_args()
    flows, members = collect_flows(args.archive)
    audit = audit_flows(flows)
    with args.archive.open("rb") as file:
        audit["archive_sha256"] = hashlib.file_digest(file, "sha256").hexdigest()
    audit["members"] = members
    args.output_dir.mkdir(parents=True, exist_ok=True)
    flows.to_csv(args.output_dir / "cira_layer2.csv.gz", index=False,
                 compression={"method": "gzip", "compresslevel": 3, "mtime": 0})
    (args.output_dir / "cira_layer2_audit.json").write_text(
        json.dumps(audit, indent=2) + "\n", encoding="utf-8"
    )


if __name__ == "__main__":
    main()
