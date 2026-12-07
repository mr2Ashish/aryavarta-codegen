import io
import re
import json
import zipfile
import datetime
import requests
import pandas as pd
from jinja2 import Template
from xml.sax.saxutils import escape

STARTER_TEMPLATES = [
    {
        "Equipment_Type": "PUMP_DOL",
        "PLC_Brand": "ALL",
        "Category": "Utility",
        "Description": "Standard DOL Pump with Run Feedback, Overload Fault & Interlock",
        "ST_Template": """(* === PUMP DOL: {{ Tag_Name }} - {{ Description }} === *)
{{ Tag_Name }}_StartPermissive := NOT {{ Fault_Addr }} AND {{ Interlock_Tag }};
IF {{ Tag_Name }}_Cmd AND {{ Tag_Name }}_StartPermissive THEN
    {{ IO_Address }} := TRUE;
ELSE
    {{ IO_Address }} := FALSE;
END_IF;
{{ Tag_Name }}_FailToRun_Alm := {{ IO_Address }} AND NOT {{ Feedback_Addr }};
{{ Tag_Name }}_Trip_Alm := {{ Fault_Addr }};
"""
    },
    {
        "Equipment_Type": "VALVE_SOL",
        "PLC_Brand": "ALL",
        "Category": "Process",
        "Description": "Solenoid Valve with Open Limit Switch & Fail-to-Open Alarm",
        "ST_Template": """(* === SOLENOID VALVE: {{ Tag_Name }} - {{ Description }} === *)
{{ IO_Address }} := {{ Tag_Name }}_OpenCmd AND {{ Interlock_Tag }} AND NOT {{ Fault_Addr }};
{{ Tag_Name }}_FailToOpen_Alm := {{ IO_Address }} AND NOT {{ Feedback_Addr }};
"""
    },
    {
        "Equipment_Type": "PID_LOOP",
        "PLC_Brand": "ALL",
        "Category": "Process Control",
        "Description": "PID Temperature/Level/Pressure Control Loop with High & Low Alarms",
        "ST_Template": """(* === PID LOOP: {{ Tag_Name }} - {{ Description }} === *)
{{ Tag_Name }}_PID(
    ENABLE := {{ Interlock_Tag }},
    PV := {{ IO_Address }},
    SP := {{ Tag_Name }}_SP,
    KP := {{ Tag_Name }}_Kp,
    TI := {{ Tag_Name }}_Ti,
    TD := {{ Tag_Name }}_Td,
    OUT => {{ Feedback_Addr }}
);
{{ Tag_Name }}_High_Alm := {{ IO_Address }} > {{ Alarm_High }};
{{ Tag_Name }}_Low_Alm  := {{ IO_Address }} < {{ Alarm_Low }};
"""
    },
    {
        "Equipment_Type": "CIP_SEQ",
        "PLC_Brand": "ALL",
        "Category": "Dairy CIP",
        "Description": "Dairy 5-Step Cleaning-In-Place Sequence (Pre-Rinse, Caustic, Inter-Rinse, Acid, Final Rinse)",
        "ST_Template": """(* === DAIRY CIP SEQUENCE: {{ Tag_Name }} - {{ Description }} === *)
CASE {{ Tag_Name }}_Step OF
    0: (* IDLE *)
        {{ IO_Address }} := FALSE;
        IF {{ Tag_Name }}_Start AND {{ Interlock_Tag }} THEN {{ Tag_Name }}_Step := 10; END_IF;
    10: (* PRE-RINSE WATER *)
        {{ IO_Address }} := TRUE;
        IF {{ Tag_Name }}_TimerDone THEN {{ Tag_Name }}_Step := 20; END_IF;
    20: (* CAUSTIC CIRCULATION *)
        {{ Tag_Name }}_CausticVlv := TRUE;
        IF {{ Feedback_Addr }} > {{ Alarm_High }} THEN {{ Tag_Name }}_OverTemp_Alm := TRUE; END_IF;
        IF {{ Tag_Name }}_TimerDone THEN {{ Tag_Name }}_Step := 30; END_IF;
    30: (* INTERMEDIATE RINSE *)
        {{ Tag_Name }}_CausticVlv := FALSE;
        IF {{ Tag_Name }}_TimerDone THEN {{ Tag_Name }}_Step := 40; END_IF;
    40: (* ACID WASH *)
        {{ Tag_Name }}_AcidVlv := TRUE;
        IF {{ Tag_Name }}_TimerDone THEN {{ Tag_Name }}_Step := 50; END_IF;
    50: (* FINAL SANITIZE RINSE *)
        {{ Tag_Name }}_AcidVlv := FALSE;
        IF {{ Tag_Name }}_TimerDone THEN {{ Tag_Name }}_Step := 0; END_IF;
END_CASE;
"""
    },
    {
        "Equipment_Type": "EVAP_MEE",
        "PLC_Brand": "ALL",
        "Category": "Sugar & Ethanol",
        "Description": "Multi-Effect Evaporator Calandria Level & Vacuum Safety Interlock",
        "ST_Template": """(* === MULTI-EFFECT EVAPORATOR: {{ Tag_Name }} - {{ Description }} === *)
{{ Tag_Name }}_LevelHigh_Alm := {{ IO_Address }} > {{ Alarm_High }};
{{ Tag_Name }}_LevelLow_Alm  := {{ IO_Address }} < {{ Alarm_Low }};
{{ Tag_Name }}_SteamCut_Trip := {{ Tag_Name }}_LevelLow_Alm OR NOT {{ Interlock_Tag }};
IF {{ Tag_Name }}_SteamCut_Trip THEN
    {{ Feedback_Addr }} := 0.0;
END_IF;
"""
    },
    {
        "Equipment_Type": "RO_SKID",
        "PLC_Brand": "ALL",
        "Category": "Water Treatment",
        "Description": "RO Skid High-Pressure Pump & Differential Pressure Interlock",
        "ST_Template": """(* === WATER TREATMENT RO SKID: {{ Tag_Name }} - {{ Description }} === *)
{{ Tag_Name }}_DP_High_Alm := {{ Feedback_Addr }} > {{ Alarm_High }};
{{ Tag_Name }}_LowFeedPress_Alm := {{ Feedback_Addr }} < {{ Alarm_Low }};
{{ IO_Address }} := {{ Tag_Name }}_AutoRun AND {{ Interlock_Tag }} AND NOT {{ Tag_Name }}_LowFeedPress_Alm AND NOT {{ Fault_Addr }};
"""
    },
    {
        "Equipment_Type": "APFC_STAGE",
        "PLC_Brand": "ALL",
        "Category": "Electrical Panel",
        "Description": "APFC Capacitor Bank Power Factor Switching Stage",
        "ST_Template": """(* === APFC CAPACITOR STAGE: {{ Tag_Name }} - {{ Description }} === *)
IF ({{ Feedback_Addr }} < {{ Alarm_Low }}) AND {{ Interlock_Tag }} AND NOT {{ Fault_Addr }} THEN
    {{ IO_Address }} := TRUE;
ELSIF ({{ Feedback_Addr }} > {{ Alarm_High }}) OR {{ Fault_Addr }} THEN
    {{ IO_Address }} := FALSE;
END_IF;
"""
    }
]


def fetch_sheet_data(script_url, sheet_name="Templates"):
    if not script_url:
        return []
    try:
        resp = requests.get(script_url, params={"sheet": sheet_name}, timeout=12)
        if resp.status_code == 200:
            data = resp.json()
            return data if isinstance(data, list) else []
    except Exception:
        pass
    return []


def post_to_sheet(script_url, payload):
    if not script_url:
        return {"status": "offline"}
    try:
        resp = requests.post(
            script_url,
            data=json.dumps(payload),
            headers={"Content-Type": "text/plain"},
            timeout=12
        )
        if resp.status_code == 200:
            return resp.json()
    except Exception as ex:
        return {"ok": False, "status": "error", "message": str(ex)}
    return {"ok": False, "status": "error"}


def authenticate_user(script_url, username, password):
    """Checks engineer credentials against Google Sheets Users tab (with local offline fallback)."""
    u = username.strip()
    p = password.strip()
    if not script_url:
        if u.lower() == "admin" and p == "aryavarta123":
            return {"ok": True, "username": "admin", "full_name": "Admin Engineer (Local)", "role": "Admin"}
        return {"ok": False, "message": "Offline mode: use admin / aryavarta123 or paste your Apps Script URL."}

    res = post_to_sheet(script_url, {"action": "login", "username": u, "password": p})
    if res.get("ok"):
        return res
    return {"ok": False, "message": res.get("message", "Invalid username or password.")}


def create_sample_excel_bytes():
    sample_rows = [
        ["PMP_101", "Raw Milk Transfer Pump", "PUMP_DOL", "%Q0.0", "%I0.0", "%I0.1", "E_STOP_OK", 0, 0, "BOOL"],
        ["VLV_201", "CIP Supply Solenoid Valve", "VALVE_SOL", "%Q0.1", "%I0.2", "%I0.3", "E_STOP_OK", 0, 0, "BOOL"],
        ["TIC_301", "Pasteurizer Temp PID Loop", "PID_LOOP", "%IW64", "%QW64", "%I0.4", "PMP_101_RUN", 85.0, 72.0, "DegC"],
        ["CIP_LINE1", "Dairy Line-1 CIP Sequence", "CIP_SEQ", "%Q0.2", "%IW66", "%I0.5", "TANK_LVL_OK", 82.0, 65.0, "DegC"],
        ["MEE_EFF1", "Ethanol Evaporator Effect-1", "EVAP_MEE", "%IW68", "%QW66", "%I0.6", "VACUUM_OK", 80.0, 20.0, "%"],
        ["RO_HPP01", "RO Skid High Pressure Pump", "RO_SKID", "%Q0.3", "%IW70", "%I0.7", "FEED_TANK_OK", 14.5, 2.0, "Bar"],
        ["APFC_KVAR1", "APFC 25 kVAR Capacitor Bank 1", "APFC_STAGE", "%Q0.4", "%MD10", "%I1.0", "PANEL_HEALTHY", 0.99, 0.92, "PF"]
    ]
    columns = [
        "Tag_Name", "Description", "Equipment_Type", "IO_Address",
        "Feedback_Addr", "Fault_Addr", "Interlock_Tag",
        "Alarm_High", "Alarm_Low", "Unit"
    ]
    df = pd.DataFrame(sample_rows, columns=columns)
    output = io.BytesIO()
    with pd.ExcelWriter(output, engine="openpyxl") as writer:
        df.to_excel(writer, index=False, sheet_name="IO_List")
    return output.getvalue()


def validate_io_list(df):
    errors = []
    required_cols = ["Tag_Name", "Equipment_Type", "IO_Address"]
    for col in required_cols:
        if col not in df.columns:
            errors.append(f"Missing required column: {col}")
    if errors:
        return errors

    dupes = df[df["Tag_Name"].duplicated()]["Tag_Name"].dropna().tolist()
    if dupes:
        errors.append(f"Duplicate Tag Names found: {', '.join(map(str, dupes))}")

    for idx, row in df.iterrows():
        tag = str(row.get("Tag_Name", "")).strip()
        addr = str(row.get("IO_Address", "")).strip()
        if not tag or tag == "nan":
            errors.append(f"Row {idx + 2}: Tag_Name is blank.")
        elif " " in tag:
            errors.append(f"Row {idx + 2}: Tag '{tag}' contains spaces (use underscores like PUMP_101).")
        if not addr or addr == "nan":
            errors.append(f"Row {idx + 2}: IO_Address is blank for '{tag}'.")
    return errors


def _ab_safe_tag(raw_name, fallback):
    s = str(raw_name).strip()
    if not s or s.lower() == "nan":
        return fallback
    if s.startswith("%"):
        return "IO_" + re.sub(r"[^A-Za-z0-9_]", "_", s[1:])
    cleaned = re.sub(r"[^A-Za-z0-9_:.]", "_", s)
    if cleaned[0].isdigit():
        cleaned = "T_" + cleaned
    return cleaned


def generate_ladder_data(df):
    """Creates structured Ladder tags and rungs shared by both .L5X export and Visual Preview."""
    tags_dict = {}
    rungs = []

    def add_tag(name, dtype, desc=""):
        if ":" not in name and "." not in name and name not in tags_dict:
            tags_dict[name] = (dtype, desc)

    def add_rung(comment, neutral_text):
        rungs.append({"number": len(rungs), "comment": comment, "text": neutral_text})

    for _, row in df.iterrows():
        tag = _ab_safe_tag(row["Tag_Name"], "EQ_01")
        desc = str(row.get("Description", tag)).strip()
        eq = str(row["Equipment_Type"]).strip().upper()
        out_t = _ab_safe_tag(row.get("IO_Address", ""), f"{tag}_Out")
        fb_t = _ab_safe_tag(row.get("Feedback_Addr", ""), f"{tag}_FB")
        flt_t = _ab_safe_tag(row.get("Fault_Addr", ""), f"{tag}_Flt")
        ilk_t = _ab_safe_tag(row.get("Interlock_Tag", ""), "E_STOP_OK")
        hi = float(row.get("Alarm_High", 0) or 0)
        lo = float(row.get("Alarm_Low", 0) or 0)

        add_tag(ilk_t, "BOOL", "Safety Interlock Permissive")
        add_tag(flt_t, "BOOL", f"{desc} Fault Input")

        if eq == "PUMP_DOL":
            add_tag(f"{tag}_Cmd", "BOOL", f"{desc} Start Command")
            add_tag(out_t, "BOOL", f"{desc} Motor Contactor Output")
            add_tag(fb_t, "BOOL", f"{desc} Run Feedback")
            add_tag(f"{tag}_FailToRun_Tmr", "TIMER", f"{desc} Feedback Delay Timer")
            add_tag(f"{tag}_FailToRun_Alm", "BOOL", f"{desc} Fail To Run Alarm")
            add_tag(f"{tag}_Trip_Alm", "BOOL", f"{desc} Overload Trip Alarm")

            add_rung(
                f"PUMP DOL ({tag}) - {desc}: Start/Stop with Interlock & Fault Protection",
                f"XIC({tag}_Cmd)XIC({ilk_t})XIO({flt_t})OTE({out_t});"
            )
            add_rung(
                f"PUMP DOL ({tag}) - Run Feedback Mismatch 5s Delay Alarm",
                f"XIC({out_t})XIO({fb_t})TON({tag}_FailToRun_Tmr,5000,0)XIC({tag}_FailToRun_Tmr.DN)OTE({tag}_FailToRun_Alm);"
            )
            add_rung(
                f"PUMP DOL ({tag}) - Overload Trip Alarm",
                f"XIC({flt_t})OTE({tag}_Trip_Alm);"
            )

        elif eq == "VALVE_SOL":
            add_tag(f"{tag}_OpenCmd", "BOOL", f"{desc} Open Command")
            add_tag(out_t, "BOOL", f"{desc} Solenoid Output")
            add_tag(fb_t, "BOOL", f"{desc} Open Limit Switch")
            add_tag(f"{tag}_FailOpen_Tmr", "TIMER", f"{desc} Valve Travel Timer")
            add_tag(f"{tag}_FailToOpen_Alm", "BOOL", f"{desc} Fail To Open Alarm")

            add_rung(
                f"SOLENOID VALVE ({tag}) - {desc}: Valve Energize Logic",
                f"XIC({tag}_OpenCmd)XIC({ilk_t})XIO({flt_t})OTE({out_t});"
            )
            add_rung(
                f"SOLENOID VALVE ({tag}) - Open Limit Feedback Alarm (5s)",
                f"XIC({out_t})XIO({fb_t})TON({tag}_FailOpen_Tmr,5000,0)XIC({tag}_FailOpen_Tmr.DN)OTE({tag}_FailToOpen_Alm);"
            )

        elif eq == "PID_LOOP":
            add_tag(out_t, "REAL", f"{desc} Process Variable (PV)")
            add_tag(fb_t, "REAL", f"{desc} Control Output (CV)")
            add_tag(f"{tag}_SP", "REAL", f"{desc} Setpoint")
            add_tag(f"{tag}_PID_Ctrl", "PID", f"{desc} PID Control Structure")
            add_tag(f"{tag}_High_Alm", "BOOL", f"{desc} High Alarm")
            add_tag(f"{tag}_Low_Alm", "BOOL", f"{desc} Low Alarm")

            add_rung(
                f"PID LOOP ({tag}) - {desc}: High Threshold Alarm (> {hi})",
                f"GRT({out_t},{hi})OTE({tag}_High_Alm);"
            )
            add_rung(
                f"PID LOOP ({tag}) - {desc}: Low Threshold Alarm (< {lo})",
                f"LES({out_t},{lo})OTE({tag}_Low_Alm);"
            )

        elif eq == "CIP_SEQ":
            add_tag(f"{tag}_Start", "BOOL", f"{desc} Cycle Start")
            add_tag(f"{tag}_Step", "DINT", f"{desc} Current CIP Step")
            add_tag(f"{tag}_StepDone", "BOOL", f"{desc} Step Timer Done")
            add_tag(out_t, "BOOL", f"{desc} CIP Supply Pump Output")
            add_tag(fb_t, "REAL", f"{desc} Return Temperature")
            add_tag(f"{tag}_OverTemp_Alm", "BOOL", f"{desc} Caustic Over-Temp Alarm")

            add_rung(
                f"DAIRY CIP ({tag}) - {desc}: Start Sequence (Step 0 -> Step 10 Pre-Rinse)",
                f"EQU({tag}_Step,0)XIC({tag}_Start)XIC({ilk_t})MOV(10,{tag}_Step);"
            )
            add_rung(
                f"DAIRY CIP ({tag}) - Step 10 Pre-Rinse Pump Run & Advance to Step 20",
                f"EQU({tag}_Step,10)[OTE({out_t}),XIC({tag}_StepDone)MOV(20,{tag}_Step)];"
            )
            add_rung(
                f"DAIRY CIP ({tag}) - Caustic Over-Temperature Protection (> {hi})",
                f"GRT({fb_t},{hi})OTE({tag}_OverTemp_Alm);"
            )

        elif eq == "EVAP_MEE":
            add_tag(out_t, "REAL", f"{desc} Calandria Level")
            add_tag(fb_t, "REAL", f"{desc} Steam Control Valve Output")
            add_tag(f"{tag}_LevelHigh_Alm", "BOOL", f"{desc} High Level Alarm")
            add_tag(f"{tag}_LevelLow_Alm", "BOOL", f"{desc} Low Level Alarm")
            add_tag(f"{tag}_SteamCut_Trip", "BOOL", f"{desc} Emergency Steam Cut Trip")

            add_rung(
                f"EVAPORATOR ({tag}) - {desc}: Level High & Low Supervision",
                f"[GRT({out_t},{hi})OTE({tag}_LevelHigh_Alm),LES({out_t},{lo})OTE({tag}_LevelLow_Alm)];"
            )
            add_rung(
                f"EVAPORATOR ({tag}) - Low Level / Vacuum Loss Steam Valve Safety Close",
                f"[XIC({tag}_LevelLow_Alm),XIO({ilk_t})][OTE({tag}_SteamCut_Trip),MOV(0.0,{fb_t})];"
            )

        elif eq == "RO_SKID":
            add_tag(f"{tag}_AutoRun", "BOOL", f"{desc} Auto Run Command")
            add_tag(out_t, "BOOL", f"{desc} High Pressure Pump Output")
            add_tag(fb_t, "REAL", f"{desc} Feed/DP Pressure")
            add_tag(f"{tag}_DP_High_Alm", "BOOL", f"{desc} Membrane High DP Alarm")
            add_tag(f"{tag}_LowFeedPress_Alm", "BOOL", f"{desc} Low Feed Pressure Trip")

            add_rung(
                f"RO SKID ({tag}) - {desc}: Membrane DP High & Low Feed Pressure Checks",
                f"[GRT({fb_t},{hi})OTE({tag}_DP_High_Alm),LES({fb_t},{lo})OTE({tag}_LowFeedPress_Alm)];"
            )
            add_rung(
                f"RO SKID ({tag}) - High Pressure Pump Interlocked Start",
                f"XIC({tag}_AutoRun)XIC({ilk_t})XIO({tag}_LowFeedPress_Alm)XIO({flt_t})OTE({out_t});"
            )

        elif eq == "APFC_STAGE":
            add_tag(out_t, "BOOL", f"{desc} Capacitor Contactor Output")
            add_tag(fb_t, "REAL", f"{desc} Measured Power Factor")

            add_rung(
                f"APFC STAGE ({tag}) - {desc}: Latch Capacitor Bank ON when PF < {lo}",
                f"LES({fb_t},{lo})XIC({ilk_t})XIO({flt_t})OTL({out_t});"
            )
            add_rung(
                f"APFC STAGE ({tag}) - {desc}: Unlatch Capacitor Bank OFF when PF > {hi} or Fault",
                f"[GRT({fb_t},{hi}),XIC({flt_t})]OTU({out_t});"
            )

        else:
            add_tag(f"{tag}_Cmd", "BOOL", f"{desc} Command")
            add_tag(out_t, "BOOL", f"{desc} Output")
            add_rung(
                f"CUSTOM ({tag}) - {desc}: Standard Interlocked Output",
                f"XIC({tag}_Cmd)XIC({ilk_t})XIO({flt_t})OTE({out_t});"
            )

    return tags_dict, rungs


def build_ab_l5x(project_name, tags_dict, rungs):
    now_str = datetime.datetime.now().strftime("%a %b %d %H:%M:%S %Y")
    routine_name = re.sub(r"[^A-Za-z0-9_]", "_", project_name)[:32] or "Aryavarta_Main"

    tag_xml = []
    for t_name, (t_type, t_desc) in tags_dict.items():
        if t_type in ("TIMER", "PID"):
            tag_xml.append(
                f'      <Tag Name="{escape(t_name)}" TagType="Base" DataType="{t_type}" ExternalAccess="Read/Write">\n'
                f'        <Description><![CDATA[{t_desc}]]></Description>\n'
                f'      </Tag>'
            )
        else:
            tag_xml.append(
                f'      <Tag Name="{escape(t_name)}" TagType="Base" DataType="{t_type}" Radix="Decimal" ExternalAccess="Read/Write">\n'
                f'        <Description><![CDATA[{t_desc}]]></Description>\n'
                f'      </Tag>'
            )

    rung_xml = []
    for r in rungs:
        rung_xml.append(
            f'            <Rung Number="{r["number"]}" Type="N">\n'
            f'              <Comment><![CDATA[{r["comment"]}]]></Comment>\n'
            f'              <Text><![CDATA[{r["text"]}]]></Text>\n'
            f'            </Rung>'
        )

    return f"""<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<RSLogix5000Content SchemaRevision="1.0" SoftwareRevision="32.00" TargetName="{escape(routine_name)}" TargetType="Routine" TargetSubType="RLL" ContainsContext="true" Owner="Aryavarta Automation" ExportDate="{now_str}" ExportOptions="References NoRawData L5KData DecoratedData Context Dependencies ForceProtectedEncoding AllProjDocTrans">
  <Controller Use="Context" Name="Aryavarta_PLC">
    <Tags Use="Context">
{chr(10).join(tag_xml)}
    </Tags>
    <Programs Use="Context">
      <Program Use="Context" Name="MainProgram">
        <Routines Use="Context">
          <Routine Use="Target" Name="{escape(routine_name)}" Type="RLL">
            <RLLContent>
{chr(10).join(rung_xml)}
            </RLLContent>
          </Routine>
        </Routines>
      </Program>
    </Programs>
  </Controller>
</RSLogix5000Content>
"""


def build_plcopen_xml(project_name, st_code, df):
    now_iso = datetime.datetime.now().strftime("%Y-%m-%dT%H:%M:%S")
    var_xml_lines = []
    for _, row in df.iterrows():
        tag = escape(str(row["Tag_Name"]).strip())
        desc = escape(str(row.get("Description", "")))
        var_type = "BOOL" if str(row.get("Unit", "BOOL")).upper() == "BOOL" else "REAL"
        var_xml_lines.append(
            f'          <variable name="{tag}_Cmd">\n'
            f'            <type><{var_type}/></type>\n'
            f'            <documentation><xhtml xmlns="http://www.w3.org/1999/xhtml">{desc}</xhtml></documentation>\n'
            f'          </variable>'
        )

    return f"""<?xml version="1.0" encoding="utf-8"?>
<project xmlns="http://www.plcopen.org/xml/tc6_0201">
  <fileHeader companyName="Aryavarta Automation" productName="Aryavarta CodeGen" productVersion="2.5" creationDateTime="{now_iso}"/>
  <contentHeader name="{escape(project_name)}" modificationDateTime="{now_iso}">
    <coordinateInfo>
      <fbd><scaling x="1" y="1"/></fbd>
      <ld><scaling x="1" y="1"/></ld>
      <sfc><scaling x="1" y="1"/></sfc>
    </coordinateInfo>
  </contentHeader>
  <types>
    <dataTypes/>
    <pous>
      <pou name="PRG_Aryavarta_Main" pouType="program">
        <interface>
          <localVars>
{chr(10).join(var_xml_lines)}
          </localVars>
        </interface>
        <body>
          <ST>
            <xhtml xmlns="http://www.w3.org/1999/xhtml">
{escape(st_code)}
            </xhtml>
          </ST>
        </body>
      </pou>
    </pous>
  </types>
</project>
"""


def build_tag_table_csv(df, plc_brand):
    rows = []
    for _, r in df.iterrows():
        tag = str(r["Tag_Name"]).strip()
        addr = str(r["IO_Address"]).strip()
        desc = str(r.get("Description", "")).strip()
        dtype = "Bool" if str(r.get("Unit", "BOOL")).upper() == "BOOL" else "Real"

        if plc_brand == "Siemens TIA Portal":
            rows.append({
                "Name": tag, "Path": "Aryavarta_Tags", "Data Type": dtype,
                "Logical Address": addr, "Comment": desc
            })
        elif plc_brand == "Allen-Bradley Studio 5000":
            rows.append({
                "TYPE": "TAG", "SCOPE": "", "NAME": tag,
                "DESCRIPTION": desc, "DATATYPE": dtype.upper(), "SPECIFIER": _ab_safe_tag(addr, tag)
            })
        elif plc_brand == "Delta ISPSoft":
            rows.append({
                "Identifier": tag, "Type": dtype.upper(),
                "Address": addr, "Comment": desc
            })
        else:
            rows.append({
                "Name": tag, "Type": dtype.upper(),
                "Address": addr, "Comment": desc
            })
    return pd.DataFrame(rows).to_csv(index=False)


def build_hmi_alarms_csv(df):
    alarms = []
    alarm_id = 1
    for _, r in df.iterrows():
        tag = str(r["Tag_Name"]).strip()
        desc = str(r.get("Description", tag)).strip()
        eq = str(r["Equipment_Type"]).strip().upper()
        hi = r.get("Alarm_High", 0)
        lo = r.get("Alarm_Low", 0)
        unit = str(r.get("Unit", "")).strip()

        alarms.append({
            "Alarm_ID": alarm_id, "HMI_Trigger_Tag": f"{tag}_Trip_Alm",
            "Severity": "Critical", "Message": f"{desc} ({tag}) - Fault / Overload Trip"
        })
        alarm_id += 1

        if eq in ["PUMP_DOL", "VALVE_SOL"]:
            alarms.append({
                "Alarm_ID": alarm_id, "HMI_Trigger_Tag": f"{tag}_FailFeedback_Alm",
                "Severity": "High", "Message": f"{desc} ({tag}) - Feedback Mismatch Alarm"
            })
            alarm_id += 1

        if pd.notna(hi) and float(hi) != 0:
            alarms.append({
                "Alarm_ID": alarm_id, "HMI_Trigger_Tag": f"{tag}_High_Alm",
                "Severity": "High", "Message": f"{desc} ({tag}) - High Threshold Exceeded ({hi} {unit})"
            })
            alarm_id += 1

        if pd.notna(lo) and float(lo) != 0:
            alarms.append({
                "Alarm_ID": alarm_id, "HMI_Trigger_Tag": f"{tag}_Low_Alm",
                "Severity": "Medium", "Message": f"{desc} ({tag}) - Low Threshold Breached ({lo} {unit})"
            })
            alarm_id += 1

    return pd.DataFrame(alarms).to_csv(index=False)


def compile_codegen_package(df, templates, project_name, plc_brand):
    template_map = {}
    for t in templates:
        eq_key = str(t.get("Equipment_Type", "")).strip().upper()
        brand = str(t.get("PLC_Brand", "ALL")).strip()
        if eq_key not in template_map or brand == plc_brand:
            template_map[eq_key] = t.get("ST_Template", "")

    header = (
        f"(* ======================================================\n"
        f"   ARYAVARTA AUTOMATION - AUTOMATED PLC CODE GENERATOR\n"
        f"   Project   : {project_name}\n"
        f"   PLC Brand : {plc_brand}\n"
        f"   Generated : {datetime.datetime.now().strftime('%Y-%m-%d %H:%M')}\n"
        f"   ====================================================== *)\n\n"
        f"PROGRAM PRG_Aryavarta_Main\n\n"
    )

    body_chunks = []
    missing_types = set()

    for _, row in df.iterrows():
        eq = str(row["Equipment_Type"]).strip().upper()
        raw_tpl = template_map.get(eq)
        if not raw_tpl:
            missing_types.add(eq)
            body_chunks.append(f"(* WARNING: No template found for Equipment_Type: {eq} ({row['Tag_Name']}) *)\n")
            continue

        context = {
            "Tag_Name": str(row.get("Tag_Name", "")).strip(),
            "Description": str(row.get("Description", "")).strip(),
            "IO_Address": str(row.get("IO_Address", "%Q0.0")).strip(),
            "Feedback_Addr": str(row.get("Feedback_Addr", "%I0.0")).strip(),
            "Fault_Addr": str(row.get("Fault_Addr", "FALSE")).strip(),
            "Interlock_Tag": str(row.get("Interlock_Tag", "TRUE")).strip(),
            "Alarm_High": row.get("Alarm_High", 100.0),
            "Alarm_Low": row.get("Alarm_Low", 0.0),
            "Unit": str(row.get("Unit", "")).strip()
        }
        body_chunks.append(Template(raw_tpl).render(**context))

    full_st = header + "\n".join(body_chunks) + "\nEND_PROGRAM\n"
    plcopen_xml = build_plcopen_xml(project_name, full_st, df)
    tags_dict, ladder_rungs = generate_ladder_data(df)
    l5x_code = build_ab_l5x(project_name, tags_dict, ladder_rungs)
    tag_csv = build_tag_table_csv(df, plc_brand)
    hmi_csv = build_hmi_alarms_csv(df)

    zip_buffer = io.BytesIO()
    safe_name = re.sub(r"[^A-Za-z0-9_-]", "_", project_name)
    st_ext = "scl" if plc_brand == "Siemens TIA Portal" else "st"

    with zipfile.ZipFile(zip_buffer, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr(f"{safe_name}_Logic.{st_ext}", full_st)
        zf.writestr(f"{safe_name}_PLCopen_IEC61131.xml", plcopen_xml)
        zf.writestr(f"{safe_name}_AllenBradley_Ladder.L5X", l5x_code)
        zf.writestr(f"{safe_name}_PLC_Tag_Table.csv", tag_csv)
        zf.writestr(f"{safe_name}_HMI_Alarm_List.csv", hmi_csv)

    return {
        "st_code": full_st,
        "xml_code": plcopen_xml,
        "l5x_code": l5x_code,
        "ladder_rungs": ladder_rungs,
        "tag_csv": tag_csv,
        "hmi_csv": hmi_csv,
        "zip_bytes": zip_buffer.getvalue(),
        "missing_types": list(missing_types)
    }