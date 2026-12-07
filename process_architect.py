import io
import re
import json
import requests
import pandas as pd


def _try_local_ollama(process_text):
    """Optional: Uses free local Ollama (llama3.2) if running on the PC for rich AI recommendations."""
    prompt = f"""You are a Senior Industrial PLC Automation Engineer at Aryavarta Automation.
Analyze this customer process description and return ONLY valid JSON (no markdown, no extra text) with these exact keys:
{{
  "summary": "1-sentence engineering recommendation",
  "equipment": [
    {{"Tag_Name": "PMP_101", "Description": "...", "Equipment_Type": "PUMP_DOL|VALVE_SOL|PID_LOOP|CIP_SEQ|EVAP_MEE|RO_SKID|APFC_STAGE", "IO_Address": "%Q0.0", "Feedback_Addr": "%I0.0", "Fault_Addr": "%I0.1", "Interlock_Tag": "E_STOP_OK", "Alarm_High": 0, "Alarm_Low": 0, "Unit": "BOOL"}}
  ],
  "steps": [
    {{"Step_No": 10, "Step_Name": "FILL_TANK", "Turn_ON_Tag": "VLV_INLET", "Wait_Condition_Tag": "LVL_HIGH_SW", "Next_Step": 20, "Notes": "Open inlet until high level"}}
  ],
  "interlocks": [
    {{"Rule_Name": "Over_Temp_Trip", "Cause_Tag": "TEMP_PV", "Condition": ">", "Threshold": 85.0, "Action": "TURN OFF (TRIP)", "Effect_Tag": "VLV_STEAM"}}
  ]
}}
Customer Process: {process_text}"""
    try:
        resp = requests.post(
            "http://localhost:11434/api/generate",
            json={"model": "llama3.2", "prompt": prompt, "stream": False, "format": "json"},
            timeout=25
        )
        if resp.status_code == 200:
            raw = resp.json().get("response", "")
            parsed = json.loads(raw)
            if all(k in parsed for k in ("equipment", "steps", "interlocks")):
                parsed["engine"] = "Local AI (Ollama llama3.2)"
                return parsed
    except Exception:
        pass
    return None


def recommend_process_architecture(process_text, use_ai=True):
    """
    Mastermind Recommender:
    Reads a plain-English process description and suggests:
    1) Complete I/O Equipment List
    2) ISA-88 Step-by-Step Sequence
    3) Cause & Effect Safety Interlocks
    """
    if use_ai:
        ai_result = _try_local_ollama(process_text)
        if ai_result:
            return ai_result

    # Built-in 100% Offline Aryavarta Engineering Knowledge Engine
    txt = process_text.lower()
    equipment = []
    steps = []
    interlocks = [
        {
            "Rule_Name": "Emergency_Stop_Master_Trip",
            "Cause_Tag": "E_STOP_OK",
            "Condition": "IS OFF",
            "Threshold": 0.0,
            "Action": "LATCH ALARM",
            "Effect_Tag": "PLANT_ESTOP_ALM"
        }
    ]
    notes = []

    q_idx, i_idx, iw_idx = 0, 0, 64

    def next_q():
        nonlocal q_idx
        a = f"%Q0.{q_idx}"
        q_idx += 1
        return a

    def next_i():
        nonlocal i_idx
        a = f"%I0.{i_idx}"
        i_idx += 1
        return a

    def next_iw():
        nonlocal iw_idx
        a = f"%IW{iw_idx}"
        iw_idx += 2
        return a

    # Detect Dairy / CIP
    if any(k in txt for k in ["cip", "dairy", "milk", "caustic", "acid", "rinse", "pasteur"]):
        notes.append("Detected Dairy/CIP Hygienic Process: added 5-stage CIP sequence, transfer pump, and temperature safety.")
        equipment.extend([
            ["VLV_INLET", "Process Inlet Solenoid Valve", "VALVE_SOL", next_q(), next_i(), next_i(), "E_STOP_OK", 0, 0, "BOOL"],
            ["PMP_FEED", "Hygienic Transfer Pump", "PUMP_DOL", next_q(), next_i(), next_i(), "TANK_LVL_OK", 0, 0, "BOOL"],
            ["TIC_HEAT", "Heating / Pasteurization PID", "PID_LOOP", next_iw(), "%QW64", next_i(), "PMP_FEED_RUN", 85.0, 72.0, "DegC"],
            ["CIP_SYS01", "Automated CIP Skid Sequence", "CIP_SEQ", next_q(), next_iw(), next_i(), "E_STOP_OK", 82.0, 65.0, "DegC"]
        ])
        steps.extend([
            {"Step_No": 10, "Step_Name": "FILL_TANK", "Turn_ON_Tag": "VLV_INLET", "Wait_Condition_Tag": "TANK_LVL_80_OK", "Next_Step": 20, "Notes": "Fill vessel to working level"},
            {"Step_No": 20, "Step_Name": "HEAT_AND_HOLD", "Turn_ON_Tag": "TIC_HEAT_EN", "Wait_Condition_Tag": "HOLD_TIMER_DN", "Next_Step": 30, "Notes": "Maintain target pasteurization/CIP temp"},
            {"Step_No": 30, "Step_Name": "TRANSFER_DISCHARGE", "Turn_ON_Tag": "PMP_FEED", "Wait_Condition_Tag": "TANK_EMPTY_SW", "Next_Step": 0, "Notes": "Pump out product & return to IDLE"}
        ])
        interlocks.extend([
            {"Rule_Name": "Over_Temp_Steam_Cut", "Cause_Tag": "TIC_HEAT_PV", "Condition": ">", "Threshold": 85.0, "Action": "TURN OFF (TRIP)", "Effect_Tag": "TIC_HEAT_EN"},
            {"Rule_Name": "Dry_Run_Pump_Protect", "Cause_Tag": "TANK_LVL_OK", "Condition": "IS OFF", "Threshold": 0.0, "Action": "TURN OFF (TRIP)", "Effect_Tag": "PMP_FEED"}
        ])

    # Detect Sugar / Ethanol / Evaporator
    elif any(k in txt for k in ["evaporator", "ethanol", "sugar", "distill", "calandria", "vacuum", "ferment"]):
        notes.append("Detected Sugar/Ethanol Process: added Multi-Effect Evaporator vacuum/level safety and feed pump.")
        equipment.extend([
            ["PMP_SLURRY", "Feed / Wash Transfer Pump", "PUMP_DOL", next_q(), next_i(), next_i(), "SUMP_LVL_OK", 0, 0, "BOOL"],
            ["MEE_EFF1", "Multi-Effect Evaporator Effect-1", "EVAP_MEE", next_iw(), "%QW64", next_i(), "VACUUM_OK", 80.0, 20.0, "%"],
            ["TIC_STEAM", "Calandria Steam Pressure PID", "PID_LOOP", next_iw(), "%QW66", next_i(), "VACUUM_OK", 2.5, 0.5, "Bar"]
        ])
        steps.extend([
            {"Step_No": 10, "Step_Name": "PULL_VACUUM", "Turn_ON_Tag": "VAC_PUMP_CMD", "Wait_Condition_Tag": "VACUUM_OK", "Next_Step": 20, "Notes": "Establish condenser vacuum"},
            {"Step_No": 20, "Step_Name": "FEED_CALANDRIA", "Turn_ON_Tag": "PMP_SLURRY", "Wait_Condition_Tag": "MEE_LVL_OK", "Next_Step": 30, "Notes": "Charge Effect-1 calandria"},
            {"Step_No": 30, "Step_Name": "STEAM_EVAPORATION", "Turn_ON_Tag": "TIC_STEAM_EN", "Wait_Condition_Tag": "BATCH_DONE", "Next_Step": 0, "Notes": "Continuous evaporation control"}
        ])
        interlocks.extend([
            {"Rule_Name": "Vacuum_Loss_Steam_Cut", "Cause_Tag": "VACUUM_OK", "Condition": "IS OFF", "Threshold": 0.0, "Action": "TURN OFF (TRIP)", "Effect_Tag": "TIC_STEAM_EN"},
            {"Rule_Name": "Low_Calandria_Level", "Cause_Tag": "MEE_EFF1_LVL", "Condition": "<", "Threshold": 20.0, "Action": "LATCH ALARM", "Effect_Tag": "MEE_LOW_LVL_ALM"}
        ])

    # Detect RO / Water Treatment
    elif any(k in txt for k in ["ro ", "water", "membrane", "wtp", "etp", "filter", "backwash", "dosing"]):
        notes.append("Detected Water Treatment / RO Process: added High-Pressure RO Skid, Flush Valve, and Differential Pressure protection.")
        equipment.extend([
            ["VLV_FLUSH", "RO Auto-Flush Solenoid Valve", "VALVE_SOL", next_q(), next_i(), next_i(), "E_STOP_OK", 0, 0, "BOOL"],
            ["RO_HPP01", "RO High-Pressure Feed Pump", "RO_SKID", next_q(), next_iw(), next_i(), "FEED_TANK_OK", 14.5, 2.0, "Bar"],
            ["PMP_DOSE", "Antiscalant Dosing Pump", "PUMP_DOL", next_q(), next_i(), next_i(), "RO_HPP01_RUN", 0, 0, "BOOL"]
        ])
        steps.extend([
            {"Step_No": 10, "Step_Name": "PRE_FLUSH", "Turn_ON_Tag": "VLV_FLUSH", "Wait_Condition_Tag": "FLUSH_TMR_DN", "Next_Step": 20, "Notes": "Flush membranes for 60s before startup"},
            {"Step_No": 20, "Step_Name": "RO_PRODUCTION", "Turn_ON_Tag": "RO_HPP01", "Wait_Condition_Tag": "PERMEATE_TANK_FULL", "Next_Step": 30, "Notes": "Run HPP and antiscalant dosing"},
            {"Step_No": 30, "Step_Name": "POST_FLUSH_STOP", "Turn_ON_Tag": "VLV_FLUSH", "Wait_Condition_Tag": "POST_FLUSH_DN", "Next_Step": 0, "Notes": "Final membrane rinse and stop"}
        ])
        interlocks.extend([
            {"Rule_Name": "Low_Feed_Pressure_Trip", "Cause_Tag": "RO_FEED_PRESS", "Condition": "<", "Threshold": 2.0, "Action": "TURN OFF (TRIP)", "Effect_Tag": "RO_HPP01"},
            {"Rule_Name": "High_Membrane_DP_Alarm", "Cause_Tag": "RO_MEMBRANE_DP", "Condition": ">", "Threshold": 14.5, "Action": "LATCH ALARM", "Effect_Tag": "RO_FOULING_ALM"}
        ])

    # Detect Electrical / APFC Panel
    elif any(k in txt for k in ["apfc", "capacitor", "power factor", "panel", "mcc", "pcc", "kvar"]):
        notes.append("Detected Electrical Power Panel Process: added APFC switching stages and over-voltage trip protection.")
        equipment.extend([
            ["APFC_STG1", "25 kVAR Capacitor Bank Stage 1", "APFC_STAGE", next_q(), "%MD10", next_i(), "PANEL_HEALTHY", 0.99, 0.92, "PF"],
            ["APFC_STG2", "50 kVAR Capacitor Bank Stage 2", "APFC_STAGE", next_q(), "%MD10", next_i(), "PANEL_HEALTHY", 0.99, 0.90, "PF"]
        ])
        steps.extend([
            {"Step_No": 10, "Step_Name": "STAGE1_ENGAGE", "Turn_ON_Tag": "APFC_STG1", "Wait_Condition_Tag": "DISCHARGE_TMR_DN", "Next_Step": 20, "Notes": "Switch Stage 1 after discharge delay"},
            {"Step_No": 20, "Step_Name": "STAGE2_ENGAGE", "Turn_ON_Tag": "APFC_STG2", "Wait_Condition_Tag": "PF_TARGET_OK", "Next_Step": 0, "Notes": "Engage Stage 2 if PF still lagging"}
        ])
        interlocks.extend([
            {"Rule_Name": "Leading_PF_Disconnect", "Cause_Tag": "PLANT_PF", "Condition": ">", "Threshold": 0.99, "Action": "TURN OFF (TRIP)", "Effect_Tag": "APFC_STG1"},
            {"Rule_Name": "Over_Voltage_Trip", "Cause_Tag": "BUS_VOLT", "Condition": ">", "Threshold": 445.0, "Action": "TURN OFF (TRIP)", "Effect_Tag": "APFC_STG2"}
        ])

    # General Process Builder (Tank, Pump, Valve, Heater, Mixer)
    else:
        notes.append("Detected Custom Tank / Batch Process: built modular Fill → Process → Discharge sequence with safety interlocks.")
        equipment.extend([
            ["VLV_INLET", "Inlet Control Solenoid Valve", "VALVE_SOL", next_q(), next_i(), next_i(), "E_STOP_OK", 0, 0, "BOOL"],
            ["MTR_AGITATOR", "Tank Agitator / Mixer Motor", "PUMP_DOL", next_q(), next_i(), next_i(), "LID_CLOSED_OK", 0, 0, "BOOL"],
            ["TIC_VESSEL", "Vessel Temperature PID Control", "PID_LOOP", next_iw(), "%QW64", next_i(), "MTR_AGITATOR_RUN", 85.0, 60.0, "DegC"],
            ["PMP_OUTLET", "Product Discharge Pump", "PUMP_DOL", next_q(), next_i(), next_i(), "TANK_NOT_EMPTY", 0, 0, "BOOL"]
        ])
        steps.extend([
            {"Step_No": 10, "Step_Name": "FILL_VESSEL", "Turn_ON_Tag": "VLV_INLET", "Wait_Condition_Tag": "TANK_HIGH_LVL", "Next_Step": 20, "Notes": "Fill tank until High Level switch"},
            {"Step_No": 20, "Step_Name": "MIX_AND_HEAT", "Turn_ON_Tag": "MTR_AGITATOR", "Wait_Condition_Tag": "PROCESS_TMR_DN", "Next_Step": 30, "Notes": "Mix and heat for recipe hold time"},
            {"Step_No": 30, "Step_Name": "DISCHARGE_TANK", "Turn_ON_Tag": "PMP_OUTLET", "Wait_Condition_Tag": "TANK_LOW_LVL", "Next_Step": 0, "Notes": "Drain vessel and finish batch"}
        ])
        interlocks.extend([
            {"Rule_Name": "High_Temp_Safety_Cut", "Cause_Tag": "TIC_VESSEL_PV", "Condition": ">", "Threshold": 85.0, "Action": "TURN OFF (TRIP)", "Effect_Tag": "TIC_VESSEL_EN"},
            {"Rule_Name": "Low_Level_Pump_Stop", "Cause_Tag": "TANK_NOT_EMPTY", "Condition": "IS OFF", "Threshold": 0.0, "Action": "TURN OFF (TRIP)", "Effect_Tag": "PMP_OUTLET"}
        ])

    cols = [
        "Tag_Name", "Description", "Equipment_Type", "IO_Address",
        "Feedback_Addr", "Fault_Addr", "Interlock_Tag",
        "Alarm_High", "Alarm_Low", "Unit"
    ]
    eq_dicts = [dict(zip(cols, r)) for r in equipment]

    return {
        "engine": "Aryavarta Offline Engineering Rule Brain",
        "summary": " ".join(notes),
        "equipment": eq_dicts,
        "steps": steps,
        "interlocks": interlocks
    }


def _clean_tag(val, default_name):
    s = re.sub(r"[^A-Za-z0-9_]", "_", str(val).strip())
    if not s or s.lower() == "nan":
        return default_name
    if s[0].isdigit():
        s = "T_" + s
    return s


def compile_custom_process_logic(process_name, steps_df, interlocks_df):
    """
    Compiles user-defined ISA-88 Steps + Cause & Effect Matrix into:
    1) Ready-to-import IEC 61131-3 Structured Text (.st)
    2) Interactive Ladder Rungs (compatible with ladder_viewer.py & Studio 5000 .L5X)
    """
    p_tag = _clean_tag(process_name, "PROC")
    st_lines = [
        f"(* ======================================================",
        f"   ARYAVARTA CODEGEN - CUSTOM PROCESS LOGIC & SAFETY C&E",
        f"   Process: {process_name}",
        f"   ====================================================== *)",
        f"PROGRAM PRG_{p_tag}_Process",
        "",
        "(* --- PART 1: ISA-88 STEP-BY-STEP PROCESS SEQUENCE --- *)",
        f"CASE {p_tag}_Step OF",
        f"    0: (* IDLE *)",
        f"        IF {p_tag}_Start AND E_STOP_OK THEN",
    ]

    rungs = []
    first_step = int(steps_df.iloc[0]["Step_No"]) if not steps_df.empty else 10
    st_lines.append(f"            {p_tag}_Step := {first_step};")
    st_lines.append("        END_IF;")

    # Start Rung (Step 0 -> First Step)
    rungs.append({
        "number": len(rungs),
        "comment": f"PROCESS START: When in IDLE (Step 0) and Start + E_STOP_OK are ON -> Jump to Step {first_step}",
        "text": f"EQU({p_tag}_Step,0)XIC({p_tag}_Start)XIC(E_STOP_OK)MOV({first_step},{p_tag}_Step);"
    })

    # Compile each step
    for _, row in steps_df.iterrows():
        s_no = int(row.get("Step_No", 10))
        s_name = _clean_tag(row.get("Step_Name", f"STEP_{s_no}"), f"STEP_{s_no}")
        on_tag = _clean_tag(row.get("Turn_ON_Tag", ""), "OUT_CMD")
        wait_tag = _clean_tag(row.get("Wait_Condition_Tag", ""), "STEP_DONE")
        nxt = int(row.get("Next_Step", 0))
        note = str(row.get("Notes", "")).strip()

        st_lines.append(f"    {s_no}: (* {s_name} - {note} *)")
        st_lines.append(f"        {on_tag} := TRUE;")
        st_lines.append(f"        IF {wait_tag} THEN")
        st_lines.append(f"            {on_tag} := FALSE;")
        st_lines.append(f"            {p_tag}_Step := {nxt};")
        st_lines.append("        END_IF;")

        rungs.append({
            "number": len(rungs),
            "comment": f"STEP {s_no} ({s_name}): Energize {on_tag} | When {wait_tag} is TRUE -> Go to Step {nxt}",
            "text": f"EQU({p_tag}_Step,{s_no})[OTE({on_tag}),XIC({wait_tag})MOV({nxt},{p_tag}_Step)];"
        })

    st_lines.append("END_CASE;")
    st_lines.append("")
    st_lines.append("(* --- PART 2: CAUSE & EFFECT (C&E) SAFETY INTERLOCKS --- *)")

    for _, row in interlocks_df.iterrows():
        r_name = str(row.get("Rule_Name", "Safety_Rule")).strip()
        cause = _clean_tag(row.get("Cause_Tag", ""), "SENSOR_IN")
        cond = str(row.get("Condition", "IS ON")).strip().upper()
        thresh = float(row.get("Threshold", 0.0) or 0.0)
        action = str(row.get("Action", "TURN OFF (TRIP)")).strip().upper()
        effect = _clean_tag(row.get("Effect_Tag", ""), "OUT_TARGET")

        # Structured Text Condition
        if cond == "IS ON":
            st_cond = cause
            ld_cond = f"XIC({cause})"
        elif cond == "IS OFF":
            st_cond = f"NOT {cause}"
            ld_cond = f"XIO({cause})"
        elif cond == ">":
            st_cond = f"{cause} > {thresh}"
            ld_cond = f"GRT({cause},{thresh})"
        else:
            st_cond = f"{cause} < {thresh}"
            ld_cond = f"LES({cause},{thresh})"

        # Structured Text & Ladder Effect
        if "TURN ON" in action:
            st_eff = f"{effect} := TRUE;"
            ld_eff = f"OTL({effect})"
        elif "LATCH" in action:
            st_eff = f"{effect} := TRUE; (* Latched Alarm *)"
            ld_eff = f"OTL({effect})"
        else:
            st_eff = f"{effect} := FALSE; (* Safety Trip *)"
            ld_eff = f"OTU({effect})"

        st_lines.append(f"(* C&E Rule: {r_name} *)")
        st_lines.append(f"IF {st_cond} THEN")
        st_lines.append(f"    {st_eff}")
        st_lines.append("END_IF;")

        rungs.append({
            "number": len(rungs),
            "comment": f"C&E INTERLOCK ({r_name}): IF {cause} {cond} {thresh if cond in ('>', '<') else ''} -> {action} {effect}",
            "text": f"{ld_cond}{ld_eff};"
        })

    st_lines.append("")
    st_lines.append("END_PROGRAM")
    return "\n".join(st_lines), rungs


def dataframe_to_excel_bytes(df):
    buf = io.BytesIO()
    with pd.ExcelWriter(buf, engine="openpyxl") as writer:
        df.to_excel(writer, index=False, sheet_name="IO_List")
    return buf.getvalue()