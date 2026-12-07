import io
import re
import math
import zipfile
import datetime
from html import escape
import pandas as pd


def _classify_signal(addr, unit="BOOL"):
    """Classifies a PLC address into DI, DO, AI, or AO."""
    a = str(addr).strip().upper()
    u = str(unit).strip().upper()
    if any(k in a for k in ("%IW", "AI", "PIW", "D_IN")):
        return "AI"
    if any(k in a for k in ("%QW", "AO", "PQW")):
        return "AO"
    if any(k in a for k in ("%Q", "Y", "O:")):
        return "DO"
    if any(k in a for k in ("%I", "X", "I:")):
        return "DI"
    if a.startswith("%M") or a.startswith("D"):
        return "AI" if u != "BOOL" else "DI"
    return "DO" if u == "BOOL" else "AI"


def analyze_io_and_hardware(df, plc_brand, spare_pct=20):
    """
    MASTERMIND FEATURE 1:
    Counts exact DI/DO/AI/AO channels, applies spare margin, recommends PLC I/O cards,
    calculates 24V DC SMPS power supply rating, and computes Engineering Hours Saved.
    """
    counts = {"DI": 0, "DO": 0, "AI": 0, "AO": 0}

    for _, row in df.iterrows():
        unit = str(row.get("Unit", "BOOL")).strip()
        for col, default_sig in [("IO_Address", None), ("Feedback_Addr", "DI"), ("Fault_Addr", "DI")]:
            val = str(row.get(col, "")).strip()
            if not val or val.lower() in ("nan", "none", "false", "true", "-"):
                continue
            sig = _classify_signal(val, unit if col == "IO_Address" else "BOOL")
            if col == "Fault_Addr" and sig not in ("DI", "AI"):
                sig = "DI"
            counts[sig] += 1

    # Add spare engineering margin
    factor = 1.0 + (spare_pct / 100.0)
    req_di = math.ceil(counts["DI"] * factor) if counts["DI"] > 0 else 0
    req_do = math.ceil(counts["DO"] * factor) if counts["DO"] > 0 else 0
    req_ai = math.ceil(counts["AI"] * factor) if counts["AI"] > 0 else 0
    req_ao = math.ceil(counts["AO"] * factor) if counts["AO"] > 0 else 0

    # Standard Industrial Module Capacities
    di_cards = math.ceil(req_di / 16) if req_di else 0
    do_cards = math.ceil(req_do / 16) if req_do else 0
    ai_cards = math.ceil(req_ai / 8) if req_ai else 0
    ao_cards = math.ceil(req_ao / 4) if req_ao else 0

    brand_models = {
        "Siemens TIA Portal": ("S7-1200 / S7-1500 CPU", "SM 1221 / 1521 (16x24VDC DI)", "SM 1222 / 1522 (16xDO Relay/24V)", "SM 1231 / 1531 (8xAI 4-20mA)", "SM 1232 / 1532 (4xAO 4-20mA)"),
        "Allen-Bradley Studio 5000": ("CompactLogix 5380 CPU", "5069-IB16 (16-Pt 24VDC DI)", "5069-OB16 / OW16 (16-Pt DO)", "5069-IF8 (8-Ch Analog In)", "5069-OF4 (4-Ch Analog Out)"),
        "Delta ISPSoft": ("DVP-SE / AS228P CPU", "AS16AM10N-A (16-Pt DI)", "AS16AN01R-A (16-Pt Relay DO)", "AS08AD-B (8-Ch Analog In)", "AS04DA-A (4-Ch Analog Out)"),
        "Schneider EcoStruxure": ("Modicon M241 / M340 CPU", "TM3DI16 / BMXDDI1602 (16-Pt DI)", "TM3DQ16R / BMXDRA1605 (16-Pt DO)", "TM3AI8 / BMXAMI0810 (8-Ch AI)", "TM3AQ4 / BMXAMO0410 (4-Ch AO)")
    }
    cpu_m, di_m, do_m, ai_m, ao_m = brand_models.get(plc_brand, brand_models["Siemens TIA Portal"])

    # 24V DC SMPS Load Calculation (PLC CPU + Cards + Field Sensors + Relay Coils + 30% safety)
    raw_amps = 1.5 + (counts["DI"] * 0.015) + (counts["DO"] * 0.08) + (counts["AI"] * 0.025) + (counts["AO"] * 0.025)
    safe_amps = round(raw_amps * 1.3, 2)
    if safe_amps <= 2.5:
        smps_rating = "24V DC / 2.5A (60W) Industrial SMPS"
    elif safe_amps <= 5.0:
        smps_rating = "24V DC / 5A (120W) Industrial SMPS"
    elif safe_amps <= 10.0:
        smps_rating = "24V DC / 10A (240W) Industrial SMPS"
    else:
        smps_rating = "24V DC / 20A (480W) Industrial SMPS"

    total_io = sum(counts.values())
    tb_count = math.ceil((total_io * 2) * factor) + 12  # Signal + Common + Power TBs

    bom_rows = [
        {"Category": "PLC Controller", "Recommended_Model": cpu_m, "Actual_IO": "-", "With_Spare": "-", "Qty": 1, "Notes": "Main PLC Processor with Ethernet/Modbus"},
        {"Category": "Digital Input (DI)", "Recommended_Model": di_m, "Actual_IO": counts["DI"], "With_Spare": req_di, "Qty": di_cards, "Notes": "16-Channel 24V DC Sink/Source"},
        {"Category": "Digital Output (DO)", "Recommended_Model": do_m, "Actual_IO": counts["DO"], "With_Spare": req_do, "Qty": do_cards, "Notes": "Use 24V DC Interposing Relays for MCC coils"},
        {"Category": "Analog Input (AI)", "Recommended_Model": ai_m, "Actual_IO": counts["AI"], "With_Spare": req_ai, "Qty": ai_cards, "Notes": "4-20mA / 0-10V Transmitters & RTDs"},
        {"Category": "Analog Output (AO)", "Recommended_Model": ao_m, "Actual_IO": counts["AO"], "With_Spare": req_ao, "Qty": ao_cards, "Notes": "VFD Speed Ref / Control Valves"},
        {"Category": "Power Supply", "Recommended_Model": smps_rating, "Actual_IO": f"{round(raw_amps, 2)} A", "With_Spare": f"{safe_amps} A", "Qty": 1, "Notes": "Includes 30% continuous load safety margin"},
        {"Category": "Interposing Relays", "Recommended_Model": "24V DC 1CO Slim Relay Module", "Actual_IO": counts["DO"], "With_Spare": req_do, "Qty": req_do, "Notes": "Protects PLC DO cards from field surges"},
        {"Category": "Terminal Blocks", "Recommended_Model": "2.5 sq.mm DIN Rail Terminal Block (Grey/Blue)", "Actual_IO": total_io * 2, "With_Spare": tb_count, "Qty": tb_count, "Notes": "Includes 24V+ / 0V distribution terminals"}
    ]

    # ROI Engineering Time Calculation
    n_units = len(df)
    manual_hrs = round((n_units * 0.85) + (total_io * 0.12) + 2.5, 1)  # Logic + Tags + Alarms + Wiring + Modbus + FAT
    auto_hrs = round(max(0.4, n_units * 0.08), 1)
    saved_hrs = round(max(0.0, manual_hrs - auto_hrs), 1)
    pct_saved = round((saved_hrs / manual_hrs) * 100, 1) if manual_hrs > 0 else 0

    return {
        "counts": counts,
        "total_io": total_io,
        "bom_df": pd.DataFrame(bom_rows),
        "smps_amps": safe_amps,
        "recommended_smps": smps_rating,
        "roi": {
            "manual_hrs": manual_hrs,
            "auto_hrs": auto_hrs,
            "saved_hrs": saved_hrs,
            "pct_saved": pct_saved
        }
    }


def build_wiring_schedule(df):
    """
    MASTERMIND FEATURE 2:
    Generates shopfloor-ready Electrical Panel Terminal Block (TB) & Ferrule Wiring Sheet.
    """
    rows = []
    tb_counters = {"DI": 1, "DO": 1, "AI": 1, "AO": 1}
    tb_strip = {"DI": "TB-DI", "DO": "TB-DO", "AI": "TB-AI", "AO": "TB-AO"}
    cable_spec = {
        "DI": "1.0 sq.mm Copper (2-Core Shielded / PVC)",
        "DO": "1.5 sq.mm Copper (Control Cable via Relay)",
        "AI": "1.0 sq.mm 2-Core Shielded Twisted Pair (4-20mA)",
        "AO": "1.0 sq.mm 2-Core Shielded Twisted Pair (4-20mA)"
    }

    for _, row in df.iterrows():
        tag = str(row.get("Tag_Name", "")).strip()
        desc = str(row.get("Description", "")).strip()
        unit = str(row.get("Unit", "BOOL")).strip()

        signals = [
            ("Main Control / Sensor", row.get("IO_Address", ""), unit),
            ("Run / Open Feedback", row.get("Feedback_Addr", ""), "BOOL" if _classify_signal(row.get("Feedback_Addr", ""), "BOOL") in ("DI", "DO") else unit),
            ("Overload / Fault Trip", row.get("Fault_Addr", ""), "BOOL")
        ]

        for role, addr, sig_unit in signals:
            a = str(addr).strip()
            if not a or a.lower() in ("nan", "none", "false", "true", "-"):
                continue
            stype = _classify_signal(a, sig_unit)
            if "Fault" in role:
                stype = "DI"
            idx = tb_counters[stype]
            tb_counters[stype] += 1

            rows.append({
                "TB_Strip": tb_strip[stype],
                "Terminal_No": f"{tb_strip[stype]}-{idx:02d}",
                "Wire_Ferrule_Tag": f"W-{stype}{idx:02d}",
                "Signal_Type": stype,
                "PLC_Address": a,
                "Equipment_Tag": tag,
                "Wire_Function": f"{desc} ({role})",
                "Voltage_Signal": "4-20 mA" if stype in ("AI", "AO") else "24V DC",
                "Recommended_Cable": cable_spec[stype]
            })

    return pd.DataFrame(rows)


def build_modbus_map(df):
    """
    MASTERMIND FEATURE 3:
    Auto-generates collision-free Modbus TCP / RTU Register Map for SCADA / HMI / IIoT.
    """
    rows = []
    coil_addr = 1       # 00001 (FC01/05 Read/Write Coils)
    di_addr = 10001     # 10001 (FC02 Read-Only Discrete Inputs / Alarms)
    hr_addr = 40001     # 40001 (FC03/06/16 Holding Registers - 32-bit FLOAT = 2 registers)

    for _, row in df.iterrows():
        tag = str(row.get("Tag_Name", "")).strip()
        desc = str(row.get("Description", "")).strip()
        eq = str(row.get("Equipment_Type", "")).strip().upper()
        unit = str(row.get("Unit", "BOOL")).strip()

        # 1. Start / Command Coil
        rows.append({
            "Modbus_Address": f"{coil_addr:05d}",
            "Register_Type": "Coil (0x)",
            "Function_Code": "FC01 / FC05",
            "Access": "Read/Write",
            "Data_Type": "BOOL",
            "PLC_Tag": f"{tag}_Cmd",
            "Unit": "BOOL",
            "Description": f"{desc} - Start/Open Command"
        })
        coil_addr += 1

        # 2. Trip Alarm Discrete Input
        rows.append({
            "Modbus_Address": f"{di_addr:05d}",
            "Register_Type": "Discrete Input (1x)",
            "Function_Code": "FC02",
            "Access": "Read Only",
            "Data_Type": "BOOL",
            "PLC_Tag": f"{tag}_Trip_Alm",
            "Unit": "BOOL",
            "Description": f"{desc} - Fault / Overload Trip Alarm"
        })
        di_addr += 1

        # 3. Feedback Mismatch Alarm (for pumps/valves)
        if eq in ("PUMP_DOL", "VALVE_SOL"):
            rows.append({
                "Modbus_Address": f"{di_addr:05d}",
                "Register_Type": "Discrete Input (1x)",
                "Function_Code": "FC02",
                "Access": "Read Only",
                "Data_Type": "BOOL",
                "PLC_Tag": f"{tag}_FailFeedback_Alm",
                "Unit": "BOOL",
                "Description": f"{desc} - Feedback Mismatch Alarm"
            })
            di_addr += 1

        # 4. Analog PV & Setpoint Holding Registers (32-bit Float = +2 register stride)
        hi = pd.to_numeric(row.get("Alarm_High", 0), errors="coerce")
        lo = pd.to_numeric(row.get("Alarm_Low", 0), errors="coerce")
        is_analog = (unit.upper() != "BOOL") or (pd.notna(hi) and hi != 0) or (pd.notna(lo) and lo != 0)

        if is_analog:
            rows.append({
                "Modbus_Address": f"{hr_addr:05d}",
                "Register_Type": "Holding Reg (4x)",
                "Function_Code": "FC03",
                "Access": "Read Only",
                "Data_Type": "FLOAT32 (2 Regs)",
                "PLC_Tag": f"{tag}_PV",
                "Unit": unit,
                "Description": f"{desc} - Live Process Value"
            })
            hr_addr += 2

            rows.append({
                "Modbus_Address": f"{hr_addr:05d}",
                "Register_Type": "Holding Reg (4x)",
                "Function_Code": "FC03 / FC16",
                "Access": "Read/Write",
                "Data_Type": "FLOAT32 (2 Regs)",
                "PLC_Tag": f"{tag}_SP",
                "Unit": unit,
                "Description": f"{desc} - Operator Setpoint"
            })
            hr_addr += 2

    return pd.DataFrame(rows)


def build_fat_checklist_html(df, project_name, engineer_name, plc_brand, lang="English"):
    """
    MASTERMIND FEATURE 4:
    Generates a printable, branded Aryavarta Automation FAT & Site Loop Check Sheet
    with English / Hindi / Marathi shopfloor test guidance.
    """
    labels = {
        "English": {
            "title": "FACTORY ACCEPTANCE TEST (FAT) & I/O LOOP CHECK SHEET",
            "guide": "Verify wire continuity, 24V/4-20mA signal, PLC tag response, interlock trip, and HMI alarm popup for every tag.",
            "col_cont": "Wiring & Ferrule OK",
            "col_io": "PLC Force / Signal OK",
            "col_ilk": "Interlock Trip OK",
            "col_hmi": "HMI Alarm Popup OK",
            "sign_eng": "Testing Engineer Sign",
            "sign_qa": "QA / Panel Head Sign",
            "sign_cli": "Client / Witness Sign"
        },
        "Hindi": {
            "title": "फैक्टरी एक्सेप्टेंस टेस्ट (FAT) और I/O लूप चेक शीट",
            "guide": "हर टैग के लिए वायर कंटिन्यूटी, 24V/4-20mA सिग्नल, PLC फोर्स टेस्ट, इंटरलॉक ट्रिप और HMI अलार्म की जांच करें।",
            "col_cont": "वायरिंग व फेरूल OK",
            "col_io": "PLC सिग्नल / फोर्स OK",
            "col_ilk": "इंटरलॉक ट्रिप OK",
            "col_hmi": "HMI अलार्म OK",
            "sign_eng": "टेस्टिंग इंजीनियर हस्ताक्षर",
            "sign_qa": "QA / पैनल हेड हस्ताक्षर",
            "sign_cli": "क्लाइंट हस्ताक्षर"
        },
        "Marathi": {
            "title": "फॅक्टरी अ‍ॅक्सेप्टन्स टेस्ट (FAT) व I/O लूप चेक शीट",
            "guide": "प्रत्येक टॅगसाठी वायर कंटिन्युइटी, 24V/4-20mA सिग्नल, PLC फोर्स टेस्ट, इंटरलॉक ट्रिप आणि HMI अलार्म तपासा.",
            "col_cont": "वायरिंग व फेरूल OK",
            "col_io": "PLC सिग्नल / फोर्स OK",
            "col_ilk": "इंटरलॉक ट्रिप OK",
            "col_hmi": "HMI अलार्म OK",
            "sign_eng": "टेस्टिंग इंजिनिअर सही",
            "sign_qa": "QA / पॅनल हेड सही",
            "sign_cli": "क्लायंट सही"
        }
    }
    t = labels.get(lang, labels["English"])
    today = datetime.datetime.now().strftime("%d-%b-%Y %H:%M")

    tr_html = []
    for idx, row in df.iterrows():
        tag = escape(str(row.get("Tag_Name", "")))
        desc = escape(str(row.get("Description", "")))
        eq = escape(str(row.get("Equipment_Type", "")))
        addr = escape(str(row.get("IO_Address", "")))
        ilk = escape(str(row.get("Interlock_Tag", "")))
        hi = escape(str(row.get("Alarm_High", 0)))
        lo = escape(str(row.get("Alarm_Low", 0)))

        tr_html.append(f"""
        <tr>
          <td style="text-align:center">{idx + 1}</td>
          <td><b>{tag}</b><br><span style="font-size:11px;color:#555">{desc}</span></td>
          <td>{eq}</td>
          <td><code>{addr}</code></td>
          <td><code>{ilk}</code><br><span style="font-size:10px;color:#666">Hi:{hi} / Lo:{lo}</span></td>
          <td style="text-align:center"><input type="checkbox"></td>
          <td style="text-align:center"><input type="checkbox"></td>
          <td style="text-align:center"><input type="checkbox"></td>
          <td style="text-align:center"><input type="checkbox"></td>
          <td></td>
        </tr>""")

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<style>
  body {{ font-family: 'Segoe UI', Arial, sans-serif; margin: 16px; color: #111827; background: #fff; }}
  .hdr {{ display: flex; justify-content: space-between; align-items: center; border-bottom: 3px solid #1d4ed8; padding-bottom: 10px; margin-bottom: 12px; }}
  .brand {{ font-size: 20px; font-weight: 800; color: #1e3a8a; }}
  .sub {{ font-size: 12px; color: #4b5563; }}
  .meta {{ display: grid; grid-template-columns: repeat(4, 1fr); gap: 8px; background: #f3f4f6; padding: 10px; border-radius: 6px; font-size: 12px; margin-bottom: 10px; }}
  .guide {{ background: #eff6ff; border-left: 4px solid #2563eb; padding: 8px 12px; font-size: 12px; margin-bottom: 12px; }}
  table {{ width: 100%; border-collapse: collapse; font-size: 12px; }}
  th, td {{ border: 1px solid #cbd5e1; padding: 6px; text-align: left; }}
  th {{ background: #1e3a8a; color: #fff; font-size: 11px; text-align: center; }}
  input[type=checkbox] {{ width: 16px; height: 16px; cursor: pointer; }}
  .signs {{ display: grid; grid-template-columns: repeat(3, 1fr); gap: 20px; margin-top: 28px; text-align: center; font-size: 12px; }}
  .sig-box {{ border-top: 1px solid #374151; padding-top: 6px; margin-top: 34px; }}
  .btn-print {{ background: #1d4ed8; color: #fff; border: none; padding: 8px 14px; border-radius: 6px; font-weight: 600; cursor: pointer; }}
  @media print {{ .no-print {{ display: none; }} body {{ margin: 0; }} }}
</style>
</head>
<body>
  <div class="hdr">
    <div>
      <div class="brand">ARYAVARTA AUTOMATION</div>
      <div class="sub">{escape(t["title"])}</div>
    </div>
    <button class="btn-print no-print" onclick="window.print()">🖨️ Print / Save FAT PDF</button>
  </div>
  <div class="meta">
    <div><b>Project:</b> {escape(project_name)}</div>
    <div><b>PLC Platform:</b> {escape(plc_brand)}</div>
    <div><b>Engineer:</b> {escape(engineer_name)}</div>
    <div><b>Date:</b> {today}</div>
  </div>
  <div class="guide">{escape(t["guide"])}</div>
  <table>
    <thead>
      <tr>
        <th>#</th>
        <th>Tag & Equipment</th>
        <th>Type</th>
        <th>PLC Addr</th>
        <th>Interlock / Alarms</th>
        <th>{escape(t["col_cont"])}</th>
        <th>{escape(t["col_io"])}</th>
        <th>{escape(t["col_ilk"])}</th>
        <th>{escape(t["col_hmi"])}</th>
        <th style="width:110px">Remarks</th>
      </tr>
    </thead>
    <tbody>
      {"".join(tr_html)}
    </tbody>
  </table>
  <div class="signs">
    <div class="sig-box"><b>{escape(t["sign_eng"])}</b><br>{escape(engineer_name)}</div>
    <div class="sig-box"><b>{escape(t["sign_qa"])}</b></div>
    <div class="sig-box"><b>{escape(t["sign_cli"])}</b></div>
  </div>
</body>
</html>"""


def build_master_turnkey_zip(project_name, plc_brand, base_result, bom_df, wiring_df, modbus_df, fat_html, custom_proc_st=None):
    """
    MASTERMIND FEATURE 5:
    Packs EVERY PLC, HMI, Hardware BOM, Wiring Sheet, Modbus Map, FAT Sheet, and Custom Process file
    into one Turnkey Engineering Deliverable ZIP.
    """
    buf = io.BytesIO()
    safe_name = re.sub(r"[^A-Za-z0-9_-]", "_", project_name)
    st_ext = "scl" if plc_brand == "Siemens TIA Portal" else "st"

    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr(f"01_PLC_Code/{safe_name}_Equipment_Logic.{st_ext}", base_result["st_code"])
        zf.writestr(f"01_PLC_Code/{safe_name}_PLCopen_IEC61131.xml", base_result["xml_code"])
        zf.writestr(f"01_PLC_Code/{safe_name}_AllenBradley_Ladder.L5X", base_result["l5x_code"])
        if custom_proc_st:
            zf.writestr(f"01_PLC_Code/{safe_name}_Custom_Process_Logic.{st_ext}", custom_proc_st)
        zf.writestr(f"02_Tags_And_HMI/{safe_name}_PLC_Tag_Table.csv", base_result["tag_csv"])
        zf.writestr(f"02_Tags_And_HMI/{safe_name}_HMI_Alarm_List.csv", base_result["hmi_csv"])
        zf.writestr(f"02_Tags_And_HMI/{safe_name}_Modbus_SCADA_Map.csv", modbus_df.to_csv(index=False))
        zf.writestr(f"03_Panel_And_Wiring/{safe_name}_Hardware_IO_BOM.csv", bom_df.to_csv(index=False))
        zf.writestr(f"03_Panel_And_Wiring/{safe_name}_TB_Wiring_And_Ferrules.csv", wiring_df.to_csv(index=False))
        zf.writestr(f"04_Commissioning_FAT/{safe_name}_FAT_Loop_Check_Sheet.html", fat_html)

    return buf.getvalue()