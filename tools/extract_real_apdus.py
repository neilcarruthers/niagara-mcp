"""Rebuild tests/fixtures/real_apdus.json from the public BACnet captures at kargs.net/captures.

    python tools/extract_real_apdus.py <folder with the .cap/.pcap files>

Needs tshark. The test (tests/test_real_apdus.py) does not: it reads the JSON, which holds only the BACnet
APDU bytes of the frames listed below (no IP addresses, no link layer). Each fixture records the capture file and
the frame number it came from, so any entry can be checked in Wireshark.
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

OUT = Path(__file__).resolve().parent.parent / "tests" / "fixtures" / "real_apdus.json"

# id, capture file, frame number, what it is
FRAMES = [
    # ---- schedules: whole objects read with ReadPropertyMultiple, exception and weekly writes
    ("sched_rpm_retail", "schedule-rpm-foreign.pcap", 6, "RPM-ACK: schedule 'Retail.Sched', 23 exceptions, weekly Mon-Sun, reference list"),
    ("sched_rpm_exterior", "schedule-rpm-foreign.pcap", 24, "RPM-ACK: schedule 'Exterior.Sched', 10 exceptions"),
    ("sched_rpm_weekly_bug", "rpm_multiple_scheduler_bug.pcap", 2, "RPM-ACK: two schedules (weekly + exceptions with a yearly date)"),
    ("sched_rpm_time_ff", "BACnet-exception-schedule-property-2.pcapng", 1, "RPM-ACK: exception-schedule entry whose time has hundredths = 255"),
    ("sched_rpm_empty", "BACnetL_SchedRPM.pcapng", 2, "RPM-ACK: a schedule with an empty weekly-schedule and no exceptions"),
    ("err_rpm_unknown_property", "schedule-rpm-foreign.pcap", 12, "Error to an RPM: property/unknown-property"),
    ("wp_weekly_whole", "wp-weekly-schedule-test.cap", 19, "WriteProperty weekly-schedule, whole array: Monday 08:00/17:00, six empty days"),
    ("wp_weekly_whole_b", "wp-weekly-schedule-test.cap", 21, "WriteProperty weekly-schedule, whole array (a second tester run)"),
    ("wp_weekly_index1", "wp-weekly-schedule-test.cap", 1, "WriteProperty weekly-schedule[1] (Monday only)"),
    ("err_wp_unknown_object", "wp_weekly_schedule.cap", 2, "Error to a WriteProperty: object/unknown-object"),
    ("abort_seg_not_supported", "plugfest-2011-sauter-1.pcap", 132, "Abort: segmentation-not-supported"),
    # ---- trend logs
    ("rr_req_position", "log-buffer_readRange.pcap", 1, "ReadRange request, by position (index 1, count 300)"),
    ("rr_ack_status_records", "log-buffer_readRange.pcap", 2, "ReadRange-ACK: 7 records of log status, failure and a time change"),
    ("rr_ack_42_values", "readrange_malformed.cap", 1, "ReadRange-ACK: 42 real-value records, 941 bytes, last-item only"),
    ("rr_req_time_a", "TrendLogMultipleUsage.pcap", 37, "ReadRange request by time, count 120"),
    ("rr_ack_status_flags", "TrendLogMultipleUsage.pcap", 38, "ReadRange-ACK: 1 record with status flags in-alarm+fault and a first-sequence-number"),
    ("rr_req_time_b", "TrendLogMultipleReadRangeSimple.pcap", 539, "ReadRange request by time on a trend-log"),
    ("rr_ack_six", "TrendLogMultipleReadRangeSimple.pcap", 540, "ReadRange-ACK: 6 records, first-sequence-number 625"),
    # ---- writes
    ("wp_av_real_p10", "write-property.cap", 243, "WriteProperty analog-value present-value Real 100.0 @10"),
    ("wp_av_null_p10", "write-property.cap", 245, "WriteProperty analog-value present-value Null @10 (release)"),
    ("wp_av_real_p16", "write-property.cap", 246, "WriteProperty analog-value present-value Real 0.0 @16"),
    ("wp_ao_real_p8", "plugfest-2011-siemens-1.pcap", 379, "WriteProperty analog-output present-value Real 44.0 @8"),
    ("wp_bv_enum_p8", "write-property-wattstopper-panel.cap", 4, "WriteProperty binary-value present-value Enumerated 1 @8"),
    ("wp_bv_null_p8", "write-property-wattstopper-panel.cap", 19, "WriteProperty binary-value present-value Null @8"),
    ("wp_bv_enum_p16", "nb-binary-output.cap", 203, "WriteProperty binary-value present-value Enumerated 0 @16"),
    ("wp_ack", "write-property.cap", 244, "SimpleACK of a WriteProperty"),
    ("err_write_denied", "plugfest-2011-sauter-1.pcap", 856, "Error to a WriteProperty: property/write-access-denied"),
    ("err_write_out_of_range", "btl-plugfest.cap", 82, "Error to a WriteProperty: property/value-out-of-range"),
    # ---- priority arrays and object reads
    ("pa_ack_ao", "plugfest-2011-siemens-1.pcap", 321, "ReadProperty-ACK priority-array of an analog-output (one real slot)"),
    ("pa_ack_bo_all_null", "WriteProperty_BinaryOutput.cap", 44, "ReadProperty-ACK priority-array of a binary-output, 16 nulls"),
    ("pa_ack_bo_active", "btl-plugfest.cap", 28, "ReadProperty-ACK priority-array of a binary-output with an enumerated slot"),
    ("pa_ack_av_p16", "properties.cap", 6, "ReadProperty-ACK priority-array: 15 nulls and Real 100.0 at priority 16"),
    ("rpm_ao_sauter", "plugfest-2011-sauter-1.pcap", 1110, "RPM-ACK: analog-output with present-value, status-flags, event-state, priority-array"),
    ("rpm_bo_sauter", "plugfest-2011-sauter-1.pcap", 1026, "RPM-ACK: binary-output with priority-array and active/inactive text"),
    ("rpm_av_all_types", "RPM_ALL_Allobjecttypes1.pcap", 57, "RPM-ACK: analog-value with priority-array and relinquish-default"),
    ("rpm_ai_fault", "plugfest-2011-trane-1.pcap", 638, "RPM-ACK: analog-input in alarm and fault (status in-alarm+fault, event-state fault)"),
    ("rpm_ai_oos", "plugfest-2011-trane-1.pcap", 54, "RPM-ACK: analog-input with status out-of-service"),
    # ---- events (niagara-mcp has no code for these; kept to check the pinned library decodes them)
    ("gei_req", "getEventInformation.pcap", 1, "GetEventInformation request"),
    ("gei_ack", "getEventInformation.pcap", 2, "GetEventInformation-ACK with event summaries"),
]


def main(folder: str) -> int:
    root = Path(folder)
    out = []
    for fid, name, frame, note in FRAMES:
        proc = subprocess.run(["tshark", "-r", str(root / name), "-Y", f"frame.number == {frame}", "-T", "json", "-x"],
                              capture_output=True, text=True, check=True)
        layers = json.loads(proc.stdout)[0]["_source"]["layers"]
        out.append({"id": fid, "source": f"{name} frame {frame}", "note": note, "hex": layers["bacapp_raw"][0]})
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(out, indent=1) + "\n", encoding="utf-8")
    print(f"wrote {len(out)} fixtures to {OUT}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]) if len(sys.argv) > 1 else print(__doc__) or 1)
