---
name: Field report (real controller data)
about: Share what a real controller returned so a vendor bolt-on's UNVERIFIED claims can be confirmed
labels: field-report
---

**Vendor and controller model**

**Firmware / software version as the controller reports it**

**Device object properties** (vendor ID, vendor name, model name, firmware revision, application software version)

**Which guide claim this confirms or corrects** (file in `niagara_mcp/vendors/guides/` and the line)

Have a Wireshark capture instead? `python tools/pcap_identity.py capture.pcap` prints these properties for every device in it.

Remove IP addresses, device names and anything that identifies the site.
