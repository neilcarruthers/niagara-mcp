"""Virtual JACE: a simulated Niagara station in front of simulated BACnet field controllers.

plant.py    the building (weather, zones, coils, boilers) and each field controller's own control logic
bacnet.py   turns those controllers into real BACnet devices on routed networks
station.py  the station: driver network, export table, priority arrays, alarms, histories, schedules, Fox hello
web.py      the bench page: watch the station, override from "Workbench", inject faults
app.py      the command line

It contains no Tridium code and is not a Niagara runtime. See docs/VIRTUAL_JACE.md.
"""
