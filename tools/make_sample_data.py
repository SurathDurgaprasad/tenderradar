"""Regenerate data/tenders.json and data/tenders.csv. ALL DATA IS INVENTED.

Issuing bodies are fictional; contacts use example.com and +91 90000 000XX.
Run: .venv/Scripts/python tools/make_sample_data.py
"""
from __future__ import annotations

import csv
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

ISO9 = ["ISO 9001"]
LIC = ["Electrical Contractor Licence Class A"]

# id, title, body, category, state, city, value, emd, published, deadline, (turnover, years, certs), description
ROWS = [
    ("Supply, installation and commissioning of CCTV surveillance for 40 junctions",
     "Sundarnagar Smart City Corporation (fictional)", "IT & Security", "Telangana", "Sundarnagar",
     8_500_000, 170_000, "2026-12-20", "2027-01-22", (20_000_000, 3, ISO9),
     "IP CCTV cameras, PoE switches, fibre optic backbone and a control-room video wall. Five-year AMC."),
    ("Structured cabling and LAN upgrade for district hospital",
     "Kondapalli District Hospital Society (fictional)", "IT Networking", "Andhra Pradesh", "Kondapalli",
     3_200_000, 64_000, "2026-12-22", "2027-01-15", (10_000_000, 3, ISO9),
     "Cat6A structured cabling, 600 nodes, networking racks, wifi access points and UPS for server room."),
    ("Electrical wiring and LED lighting retrofit, 12 school buildings",
     "Krishnapuram Municipal Council (fictional)", "Electrical", "Telangana", "Krishnapuram",
     4_800_000, 96_000, "2026-12-24", "2026-12-31", (15_000_000, 5, LIC),
     "Rewiring, distribution boards, earthing and LED lighting with occupancy sensors."),
    ("Solar street lighting along municipal ring corridor",
     "Godavari Valley Water Board (fictional)", "Electrical", "Andhra Pradesh", "Rajavaram",
     12_000_000, 240_000, "2026-12-21", "2027-01-30", (30_000_000, 5, LIC),
     "Supply and erection of 450 solar street lighting poles with LED luminaires and remote monitoring."),
    ("Data centre power and UPS refresh",
     "Nallamala Institute of Technology (fictional)", "Electrical & IT", "Telangana", "Nallamala",
     6_500_000, 130_000, "2026-12-23", "2027-01-10", (20_000_000, 4, ISO9),
     "Modular UPS 2x120 kVA, server rack power distribution, earthing pits and data centre electrical installation."),
    ("Access control and fire alarm system for administrative block",
     "Seshadri Public Library Board (fictional)", "Security Systems", "Telangana", "Seshadripet",
     1_900_000, 38_000, "2026-12-26", "2026-12-30", (5_000_000, 2, []),
     "Biometric access control, addressable fire alarm panel and CCTV for the reading halls."),
    ("Campus wifi and fibre optic ring",
     "Palmyra Agricultural University (fictional)", "IT Networking", "Karnataka", "Palmyra Nagar",
     9_000_000, 180_000, "2026-12-19", "2027-01-25", (25_000_000, 5, ISO9),
     "Outdoor wifi, fibre optic ring across 14 buildings, core networking switches and LAN integration."),
    ("Pan-India rollout of branch CCTV and networking kits",
     "Vindhya Cooperative Bank Federation (fictional)", "IT & Security", "Pan-India", "",
     15_000_000, 250_000, "2026-12-25", "2027-02-05", (30_000_000, 5, ISO9),
     "Standard CCTV kit, small-office networking and UPS for 220 branches; regional installation teams."),
    # --- near misses: hard eligibility fails -------------------------------------
    ("Smart city command centre: CCTV, networking and data centre",
     "Sundarnagar Smart City Corporation (fictional)", "IT & Security", "Telangana", "Sundarnagar",
     18_000_000, 280_000, "2026-12-22", "2027-01-28", (100_000_000, 5, ISO9),
     "Integrated command centre with CCTV analytics, data centre, server farm and fibre optic network."),
    ("Secure LAN and server room for revenue records office",
     "Krishnapuram Municipal Council (fictional)", "IT Networking", "Telangana", "Krishnapuram",
     2_700_000, 54_000, "2026-12-24", "2027-01-18", (5_000_000, 3, ["ISO 9001", "ISO 27001"]),
     "Structured cabling, networking, server rack and UPS. Bidder must hold ISO 27001."),
    ("Substation-adjacent electrical installation and earthing",
     "Tungabhadra Power Distribution Co. (fictional)", "Electrical", "Andhra Pradesh", "Hosapuram",
     7_500_000, 150_000, "2026-12-23", "2027-01-20", (20_000_000, 10, LIC),
     "HT/LT electrical installation, earthing grid and LED lighting for a 33 kV yard. 10 years experience."),
    ("Port-wide CCTV surveillance upgrade",
     "Coastal Ports Trust of Ravipatnam (fictional)", "IT & Security", "Andhra Pradesh", "Ravipatnam",
     19_500_000, 450_000, "2026-12-21", "2027-01-29", (25_000_000, 5, ISO9),
     "Thermal and PTZ CCTV, fibre optic backhaul and surveillance control room. EMD 4.5 lakh."),
    ("Hostel electrical wiring and solar water heating",
     "Nallamala Institute of Technology (fictional)", "Electrical", "Telangana", "Nallamala",
     3_900_000, 78_000, "2026-12-26", "2027-01-02", (40_000_000, 3, LIC),
     "Electrical wiring, solar water heaters and LED lighting for three hostels. Turnover 4 crore."),
    # --- below threshold / weaker fits -------------------------------------------
    ("CCTV for bus depots",
     "Vindhya State Transport Undertaking (fictional)", "IT & Security", "Punjab", "Vindhyagarh",
     2_000_000, 40_000, "2026-12-20", "2027-01-14", (5_000_000, 2, []),
     "CCTV cameras and NVRs for 18 bus depots."),
    ("Minor electrical repairs in staff quarters",
     "Seshadri Public Library Board (fictional)", "Electrical", "Telangana", "Seshadripet",
     180_000, 0, "2026-12-26", "2027-01-08", (0, 0, []),
     "Replacement of switches and electrical wiring in 6 quarters."),
    ("Wifi hotspots in bus stations, western region",
     "Vindhya State Transport Undertaking (fictional)", "IT Networking", "Gujarat", "Vindhyagarh",
     30_000_000, 290_000, "2026-12-24", "2027-02-01", (20_000_000, 3, []),
     "Public wifi hotspots and networking backhaul for 60 bus stations."),
    ("UPS batteries replacement",
     "Kondapalli District Hospital Society (fictional)", "Electrical", "Maharashtra", "Kondapalli",
     650_000, 13_000, "2026-12-27", "2026-12-29", (1_000_000, 1, []),
     "Replacement of UPS batteries for 4 kVA units."),
    # --- expired ---------------------------------------------------------------
    ("LED lighting for stadium",
     "Krishnapuram Municipal Council (fictional)", "Electrical", "Telangana", "Krishnapuram",
     5_500_000, 110_000, "2026-12-01", "2026-12-20", (10_000_000, 3, LIC),
     "High-mast LED lighting and electrical installation for the district stadium."),
    ("CCTV for municipal markets",
     "Sundarnagar Smart City Corporation (fictional)", "IT & Security", "Telangana", "Sundarnagar",
     2_400_000, 48_000, "2026-12-05", "2026-12-26", (5_000_000, 2, []),
     "CCTV and networking for four vegetable markets."),
    ("Networking for panchayat offices",
     "Godavari Valley Water Board (fictional)", "IT Networking", "Andhra Pradesh", "Rajavaram",
     1_500_000, 30_000, "2026-11-28", "2026-12-15", (3_000_000, 2, []),
     "LAN, structured cabling and wifi for 25 offices."),
    # --- excluded by keyword ---------------------------------------------------
    ("Hostel block civil construction with electrical wiring",
     "Palmyra Agricultural University (fictional)", "Civil & Electrical", "Telangana", "Palmyra Nagar",
     14_000_000, 280_000, "2026-12-22", "2027-01-24", (30_000_000, 5, []),
     "Civil construction of a G+3 hostel including electrical wiring and fire alarm."),
    ("Canteen catering and housekeeping services",
     "Nallamala Institute of Technology (fictional)", "Services", "Telangana", "Nallamala",
     3_000_000, 60_000, "2026-12-23", "2027-01-12", (5_000_000, 2, []),
     "Catering, housekeeping and CCTV monitoring staff for the campus canteen."),
    # --- irrelevant --------------------------------------------------------------
    ("Supply of laboratory glassware",
     "Palmyra Agricultural University (fictional)", "Lab Supplies", "Telangana", "Palmyra Nagar",
     900_000, 18_000, "2026-12-21", "2027-01-11", (2_000_000, 1, []),
     "Beakers, flasks and burettes for soil testing labs."),
    ("Annual printing of examination booklets",
     "Seshadri Public Library Board (fictional)", "Printing", "Andhra Pradesh", "Seshadripet",
     1_200_000, 24_000, "2026-12-22", "2027-01-16", (2_000_000, 2, []),
     "Printing and binding of 2 lakh examination booklets."),
    ("Desilting of irrigation canals",
     "Godavari Valley Water Board (fictional)", "Water Works", "Andhra Pradesh", "Rajavaram",
     8_000_000, 160_000, "2026-12-20", "2027-01-19", (10_000_000, 3, []),
     "Mechanical desilting of 30 km of canals and disposal of silt."),
    ("Uniforms for transport staff",
     "Vindhya State Transport Undertaking (fictional)", "Textiles", "Telangana", "Vindhyagarh",
     2_200_000, 44_000, "2026-12-25", "2027-01-21", (3_000_000, 2, []),
     "Stitched cotton uniforms and shoes for 1,800 staff."),
    ("Ambulance hiring on monthly rental",
     "Kondapalli District Hospital Society (fictional)", "Transport", "Andhra Pradesh", "Kondapalli",
     4_000_000, 80_000, "2026-12-24", "2027-01-17", (5_000_000, 3, []),
     "Hiring of 6 ambulances with drivers for 12 months."),
    # --- published tomorrow (shows up only in the 2026-12-28 digest) ------------
    ("Fibre optic and LAN for new court complex",
     "Krishnapuram Municipal Council (fictional)", "IT Networking", "Telangana", "Krishnapuram",
     5_000_000, 100_000, "2026-12-28", "2027-01-27", (10_000_000, 3, ISO9),
     "Fibre optic backbone, structured cabling, wifi and UPS for a new court complex."),
    ("Street lighting maintenance contract, value undisclosed",
     "Tungabhadra Power Distribution Co. (fictional)", "Electrical", "Andhra Pradesh", "Hosapuram",
     None, None, "2026-12-28", "2027-01-26", (5_000_000, 3, LIC),
     "Three-year maintenance of LED street lighting, electrical installation repairs and earthing."),
    ("Server room CCTV and access control",
     "Coastal Ports Trust of Ravipatnam (fictional)", "IT & Security", "Tamil Nadu", "Ravipatnam",
     2_500_000, 50_000, "2026-12-28", "2027-01-23", (5_000_000, 2, []),
     "CCTV, access control and server room fire alarm."),
]


def build() -> list[dict]:
    out = []
    for i, (title, body, cat, state, city, value, emd, pub, dl, (to, yrs, certs), desc) in enumerate(ROWS, 1):
        out.append({
            "id": f"TR-2026-{i:03d}",
            "title": title,
            "issuing_body": body,
            "category": cat,
            "location": state,
            "city": city,
            "estimated_value": value,
            "emd": emd,
            "published": pub,
            "deadline": dl,
            "eligibility": {"min_turnover": to, "min_years": yrs, "certifications": list(certs)},
            "description": desc,
            "contact_email": f"tenders-{i:02d}@example.com",
            "contact_phone": f"+91 90000 000{i:02d}",
        })
    return out


def main() -> None:
    tenders = build()
    data = ROOT / "data"
    data.mkdir(exist_ok=True)
    (data / "tenders.json").write_text(json.dumps(tenders, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    cols = ["id", "title", "issuing_body", "category", "location", "city", "estimated_value", "emd",
            "published", "deadline", "min_turnover", "min_years", "certifications", "description",
            "contact_email", "contact_phone"]
    with (data / "tenders.csv").open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=cols)
        w.writeheader()
        for t in tenders:
            e = t["eligibility"]
            row = {k: t.get(k) for k in cols if k in t}
            row.update(min_turnover=e["min_turnover"], min_years=e["min_years"],
                       certifications=";".join(e["certifications"]))
            row = {k: ("" if v is None else v) for k, v in row.items()}
            w.writerow(row)
    print(f"wrote {len(tenders)} tenders")


if __name__ == "__main__":
    main()
