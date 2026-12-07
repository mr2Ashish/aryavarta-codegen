import streamlit as st
import streamlit.components.v1 as components
import pandas as pd

from codegen_engine import (
    STARTER_TEMPLATES,
    fetch_sheet_data,
    post_to_sheet,
    authenticate_user,
    create_sample_excel_bytes,
    validate_io_list,
    compile_codegen_package
)
from ladder_viewer import build_ladder_viewer_html
from process_architect import (
    recommend_process_architecture,
    compile_custom_process_logic,
    dataframe_to_excel_bytes
)
from mastermind_suite import (
    analyze_io_and_hardware,
    build_wiring_schedule,
    build_modbus_map,
    build_fat_checklist_html,
    build_master_turnkey_zip
)

st.set_page_config(
    page_title="Aryavarta CodeGen v3.0 | Ultimate PLC Suite",
    page_icon="⚙️",
    layout="wide"
)


def get_saved_script_url():
    try:
        return st.secrets.get("APPS_SCRIPT_URL", "")
    except Exception:
        return ""


for key, default_val in [
    ("user", None),
    ("script_url", get_saved_script_url()),
    ("last_result", None),
    ("last_df", None),
    ("last_meta", {}),
    ("custom_proc_st", None),
    ("custom_proc_rungs", None)
]:
    if key not in st.session_state:
        st.session_state[key] = default_val

# ================= LOGIN SCREEN =================
if not st.session_state.user:
    _, col_m, _ = st.columns([1, 1.4, 1])
    with col_m:
        st.title("⚙️ Aryavarta CodeGen v3.0")
        st.caption("Ultimate PLC, Ladder, Process Architect, Panel BOM & FAT Automation Suite")

        with st.expander("🔗 Google Sheets Database Connection", expanded=(not bool(st.session_state.script_url))):
            url_input = st.text_input(
                "Apps Script Web App URL (leave blank for offline demo)",
                value=st.session_state.script_url,
                type="password"
            )
            st.session_state.script_url = url_input.strip()

        with st.form("login_form"):
            st.subheader("🔐 Engineer Login")
            username = st.text_input("Username", placeholder="e.g., admin")
            password = st.text_input("Password", type="password", placeholder="Enter password")
            if st.form_submit_button("Sign In", type="primary", use_container_width=True):
                res = authenticate_user(st.session_state.script_url, username, password)
                if res.get("ok"):
                    st.session_state.user = res
                    st.rerun()
                else:
                    st.error(res.get("message", "Login failed."))

        if not st.session_state.script_url:
            st.info("Offline test login → Username: `admin` | Password: `aryavarta123`")
    st.stop()

# ================= SIDEBAR =================
user = st.session_state.user
script_url = st.session_state.script_url

with st.sidebar:
    st.markdown(f"### 👤 {user['full_name']}")
    st.caption(f"Role: **{user['role']}** | User: `{user['username']}`")
    if st.button("🚪 Logout", use_container_width=True):
        st.session_state.user = None
        st.session_state.last_result = None
        st.rerun()

    st.divider()
    st.header("🔗 Google Sheets Database")
    new_url = st.text_input("Apps Script Web App URL", value=script_url, type="password")
    if new_url.strip() != script_url:
        st.session_state.script_url = new_url.strip()
        st.rerun()

    if script_url:
        st.success("Connected to Google Sheets")
    else:
        st.warning("Offline mode (using built-in starter templates).")

    st.divider()
    spare_margin = st.slider("Panel I/O Spare Margin (%)", min_value=10, max_value=40, value=20, step=5)
    fat_lang = st.selectbox("FAT Sheet Language", ["English", "Hindi", "Marathi"])

    if user["role"].lower() == "admin":
        st.divider()
        st.subheader("🚀 Admin Setup")
        if st.button("Load 7 Aryavarta Starter FBs into Google Sheets", use_container_width=True):
            if not script_url:
                st.error("Paste your Google Apps Script URL above first.")
            else:
                progress = st.progress(0)
                for idx, tpl in enumerate(STARTER_TEMPLATES):
                    post_to_sheet(script_url, {"action": "add_template", **tpl})
                    progress.progress((idx + 1) / len(STARTER_TEMPLATES))
                st.success("All 7 standard Function Blocks saved to Google Sheets!")

# ================= MAIN HEADER & TABS =================
st.title("⚙️ Aryavarta CodeGen v3.0 — Ultimate Mastermind Suite")
st.caption("PLC Logic + Live Ladder Simulator + Process Architect + Panel Hardware BOM + Wiring Sheet + Modbus Map + Multilingual FAT")

live_templates = fetch_sheet_data(script_url, "Templates") if script_url else []
active_templates = live_templates if live_templates else STARTER_TEMPLATES

tab_names = [
    "⚡ 1. Turnkey PLC Generator",
    "🧠 2. Process Architect (Custom Logic)",
    "🧱 3. Function Block Library",
    "📊 4. Project History"
]
if user["role"].lower() == "admin":
    tab_names.append("👥 5. Manage Engineers")

tabs = st.tabs(tab_names)

# ================= TAB 1: TURNKEY PLC GENERATOR =================
with tabs[0]:
    col1, col2, col3 = st.columns(3)
    with col1:
        project_name = st.text_input("Project Name", value="Dairy_CIP_Skid_01")
    with col2:
        engineer_name = st.text_input("Engineer Name", value=user["full_name"])
    with col3:
        plc_brand = st.selectbox(
            "Target PLC Software",
            [
                "Allen-Bradley Studio 5000",
                "Siemens TIA Portal",
                "Delta ISPSoft",
                "Schneider EcoStruxure"
            ]
        )

    st.markdown("### Upload Excel I/O List")
    c_up, c_dl = st.columns([3, 1])
    with c_dl:
        st.download_button(
            label="📥 Download Sample Excel I/O List",
            data=create_sample_excel_bytes(),
            file_name="Aryavarta_Sample_IO_List.xlsx",
            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            use_container_width=True
        )
    with c_up:
        uploaded_file = st.file_uploader("Upload your filled Excel I/O List (.xlsx)", type=["xlsx"])

    if uploaded_file:
        df = pd.read_excel(uploaded_file)
        st.dataframe(df, use_container_width=True)

        errors = validate_io_list(df)
        if errors:
            st.error("Please fix these typos in your Excel sheet before compiling:")
            for err in errors:
                st.write(f"- {err}")
        else:
            st.success(f"Zero typos found! Ready to compile {len(df)} equipment blocks for {plc_brand}.")

            if st.button("🚀 Generate Complete Turnkey Engineering Package", type="primary", use_container_width=True):
                result = compile_codegen_package(df, active_templates, project_name, plc_brand)
                st.session_state.last_result = result
                st.session_state.last_df = df
                st.session_state.last_meta = {
                    "project_name": project_name,
                    "engineer_name": engineer_name,
                    "plc_brand": plc_brand
                }

                if script_url:
                    units_summary = ", ".join(df["Equipment_Type"].astype(str).unique().tolist())
                    post_to_sheet(script_url, {
                        "action": "log",
                        "project_name": project_name,
                        "engineer_name": engineer_name,
                        "plc_brand": plc_brand,
                        "total_tags": len(df),
                        "units_generated": units_summary
                    })

    if st.session_state.last_result and st.session_state.last_df is not None:
        res = st.session_state.last_result
        df_done = st.session_state.last_df
        meta = st.session_state.last_meta

        # Run Mastermind Generators
        hw = analyze_io_and_hardware(df_done, meta["plc_brand"], spare_pct=spare_margin)
        wiring_df = build_wiring_schedule(df_done)
        modbus_df = build_modbus_map(df_done)
        fat_html = build_fat_checklist_html(
            df_done, meta["project_name"], meta["engineer_name"], meta["plc_brand"], lang=fat_lang
        )
        master_zip = build_master_turnkey_zip(
            meta["project_name"], meta["plc_brand"], res,
            hw["bom_df"], wiring_df, modbus_df, fat_html,
            custom_proc_st=st.session_state.custom_proc_st
        )

        # ROI KPI Banner
        st.divider()
        m1, m2, m3, m4, m5 = st.columns(5)
        m1.metric("Total Field I/O", hw["total_io"], f"DI:{hw['counts']['DI']} DO:{hw['counts']['DO']} AI:{hw['counts']['AI']} AO:{hw['counts']['AO']}")
        m2.metric("24V DC SMPS Load", f"{hw['smps_amps']} A", "30% Safety Margin")
        m3.metric("Modbus Tags Mapped", len(modbus_df), "SCADA Ready")
        m4.metric("Manual Time Est.", f"{hw['roi']['manual_hrs']} hrs")
        m5.metric("Time Saved", f"{hw['roi']['saved_hrs']} hrs", f"-{hw['roi']['pct_saved']}%")

        if res["missing_types"]:
            st.warning(f"Missing templates in Google Sheets for: {', '.join(res['missing_types'])}")

        st.download_button(
            label="📦 Download MASTER TURNKEY PACKAGE (.ZIP — PLC + L5X + HMI + BOM + Wiring + Modbus + FAT)",
            data=master_zip,
            file_name=f"{meta['project_name'].replace(' ', '_')}_MASTER_TURNKEY.zip",
            mime="application/zip",
            type="primary",
            use_container_width=True
        )

        p_tabs = st.tabs([
            "🪜 Visual Ladder Simulator",
            "🔩 Panel Hardware BOM",
            "🔌 TB Wiring & Ferrules",
            "📡 Modbus SCADA Map",
            "✅ Printable FAT Sheet",
            "📄 Structured Text / XML / L5X"
        ])

        with p_tabs[0]:
            components.html(build_ladder_viewer_html(res["ladder_rungs"], meta["project_name"]), height=680, scrolling=True)

        with p_tabs[1]:
            st.subheader(f"Recommended PLC Hardware & Panel BOM ({meta['plc_brand']} — +{spare_margin}% Spare)")
            st.dataframe(hw["bom_df"], use_container_width=True)

        with p_tabs[2]:
            st.subheader("Shopfloor Terminal Block (TB) Wiring & Ferrule Label Schedule")
            st.dataframe(wiring_df, use_container_width=True)

        with p_tabs[3]:
            st.subheader("Auto-Generated Modbus TCP / RTU SCADA Register Map")
            st.dataframe(modbus_df, use_container_width=True)

        with p_tabs[4]:
            st.caption(f"Showing FAT Loop Check Sheet in **{fat_lang}** (switch language in the left sidebar).")
            components.html(fat_html, height=680, scrolling=True)

        with p_tabs[5]:
            c1, c2, c3, c4 = st.tabs(["Structured Text", "Allen-Bradley .L5X", "PLCopen .XML", "HMI Alarms .CSV"])
            with c1:
                st.code(res["st_code"], language="pascal")
            with c2:
                st.code(res["l5x_code"], language="xml")
            with c3:
                st.code(res["xml_code"], language="xml")
            with c4:
                st.text(res["hmi_csv"])

# ================= TAB 2: PROCESS ARCHITECT =================
with tabs[1]:
    st.subheader("🧠 Smart Process Architect — Turn Any Custom Process into PLC Logic")
    st.write("Describe your customer's process in plain English. Get recommended I/O equipment, editable ISA-88 steps, and Safety Cause & Effect interlocks—compiled directly into Structured Text and Live Ladder Logic.")

    c_p1, c_p2 = st.columns([3, 1])
    proc_name = c_p1.text_input("Process Name", value="Milk_Pasteurizer_Unit1")
    use_local_ai = c_p2.checkbox("Use Local AI (Ollama)", value=True, help="Uses local Ollama llama3.2 if running, else instant offline engineering brain.")

    proc_story = st.text_area(
        "Describe your process in simple English:",
        value="We have a Dairy Milk Heating Tank. Open inlet valve until tank level is 80%, then heat and hold at 72 DegC, then start transfer pump to discharge. If temperature crosses 85 DegC or E-Stop is pressed, cut steam and raise alarm.",
        height=95
    )

    if st.button("✨ Recommend Equipment, Steps & Safety Interlocks", type="primary"):
        rec = recommend_process_architecture(proc_story, use_ai=use_local_ai)
        st.session_state["proc_rec"] = rec
        st.success(f"Recommendation ready via **{rec['engine']}**! — {rec['summary']}")

    if "proc_rec" in st.session_state:
        rec = st.session_state["proc_rec"]

        st.markdown("### 1️⃣ Recommended Equipment & I/O List")
        eq_df = pd.DataFrame(rec["equipment"])
        st.dataframe(eq_df, use_container_width=True)
        st.download_button(
            "📥 Download Recommended Excel I/O List (Upload in Tab 1 for BOM, Wiring & FAT!)",
            data=dataframe_to_excel_bytes(eq_df),
            file_name=f"{proc_name}_Recommended_IO_List.xlsx",
            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
        )

        st.divider()
        st.markdown("### 2️⃣ Customize Your Step-by-Step Process Sequence (ISA-88)")
        edited_steps = st.data_editor(pd.DataFrame(rec["steps"]), num_rows="dynamic", use_container_width=True, key="steps_editor")

        st.markdown("### 3️⃣ Customize Your Safety Cause & Effect (C&E) Interlocks")
        edited_interlocks = st.data_editor(pd.DataFrame(rec["interlocks"]), num_rows="dynamic", use_container_width=True, key="ce_editor")

        if st.button("⚙️ Compile Custom Process Sequence + Safety Logic", type="primary", use_container_width=True):
            st_proc_code, proc_rungs = compile_custom_process_logic(proc_name, edited_steps, edited_interlocks)
            st.session_state.custom_proc_st = st_proc_code
            st.session_state.custom_proc_rungs = proc_rungs
            st.success("Compiled! This custom process logic will also be auto-included inside your Master Turnkey ZIP in Tab 1.")

        if st.session_state.custom_proc_st:
            st.download_button(
                "📥 Download Custom Process Structured Text (.st)",
                data=st.session_state.custom_proc_st,
                file_name=f"{proc_name}_Process_Logic.st",
                mime="text/plain"
            )
            cp1, cp2 = st.tabs(["🪜 Live Process Ladder Simulator", "📄 Process Structured Text (.st)"])
            with cp1:
                components.html(build_ladder_viewer_html(st.session_state.custom_proc_rungs, proc_name), height=640, scrolling=True)
            with cp2:
                st.code(st.session_state.custom_proc_st, language="pascal")

# ================= TAB 3: FUNCTION BLOCK LIBRARY =================
with tabs[2]:
    st.subheader("Reusable Standard Function Blocks")
    st.dataframe(pd.DataFrame(active_templates)[["Equipment_Type", "PLC_Brand", "Category", "Description"]], use_container_width=True)

    st.divider()
    st.subheader("➕ Add a New Function Block to Google Sheets")
    with st.form("add_fb_form"):
        f1, f2, f3 = st.columns(3)
        eq_type = f1.text_input("Equipment Type Code (e.g., VFD_MOTOR)")
        brand_opt = f2.selectbox("PLC Brand", ["ALL", "Allen-Bradley Studio 5000", "Siemens TIA Portal", "Delta ISPSoft", "Schneider EcoStruxure"])
        category = f3.text_input("Industry Category (e.g., Sugar/Ethanol, Dairy CIP)")
        desc = st.text_input("Short Description")
        st_tpl = st.text_area(
            "Structured Text Template (Use {{ Tag_Name }}, {{ IO_Address }}, {{ Feedback_Addr }}, {{ Fault_Addr }}, {{ Interlock_Tag }}, {{ Alarm_High }}, {{ Alarm_Low }})",
            height=180
        )
        if st.form_submit_button("💾 Save New Block to Google Sheets"):
            if not script_url:
                st.error("Connect your Google Apps Script URL in the sidebar first.")
            elif not eq_type or not st_tpl:
                st.error("Equipment Type and Structured Text Template are required.")
            else:
                res = post_to_sheet(script_url, {
                    "action": "add_template",
                    "Equipment_Type": eq_type.strip().upper(),
                    "PLC_Brand": brand_opt,
                    "Category": category,
                    "Description": desc,
                    "ST_Template": st_tpl
                })
                if res.get("status") == "template_added":
                    st.success(f"Saved '{eq_type.upper()}' to Google Sheets! Refresh to use it.")
                else:
                    st.error("Could not reach Google Sheets. Check your Web App URL.")

# ================= TAB 4: PROJECT HISTORY =================
with tabs[3]:
    st.subheader("Generated Projects Log (Live from Google Sheets)")
    if not script_url:
        st.info("Connect your Google Apps Script URL in the sidebar to view live project history.")
    else:
        logs = fetch_sheet_data(script_url, "Generation_Logs")
        if logs:
            st.dataframe(pd.DataFrame(logs), use_container_width=True)
        else:
            st.info("No projects logged yet. Generate your first PLC package in Tab 1!")

# ================= TAB 5: ADMIN - MANAGE ENGINEERS =================
if user["role"].lower() == "admin":
    with tabs[4]:
        st.subheader("👥 Add New Engineer Account (Saved to Google Sheets)")
        with st.form("add_user_form"):
            u1, u2 = st.columns(2)
            new_username = u1.text_input("Username (e.g., rohit.k)")
            new_password = u2.text_input("Password", type="password")
            u3, u4 = st.columns(2)
            new_fullname = u3.text_input("Full Name (e.g., Rohit Kulkarni)")
            new_role = u4.selectbox("Role", ["Engineer", "Admin"])

            if st.form_submit_button("➕ Create Engineer Login", type="primary"):
                if not script_url:
                    st.error("Connect your Google Apps Script URL in the sidebar first.")
                elif not new_username or not new_password or not new_fullname:
                    st.error("Please fill in Username, Password, and Full Name.")
                else:
                    res = post_to_sheet(script_url, {
                        "action": "add_user",
                        "username": new_username.strip(),
                        "password": new_password.strip(),
                        "full_name": new_fullname.strip(),
                        "role": new_role
                    })
                    if res.get("status") == "user_added":
                        st.success(f"Created login for {new_fullname} ({new_username}) in Google Sheets!")
                    else:
                        st.error("Failed to add user. Check your Apps Script deployment.")