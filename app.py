import json
import streamlit as st
import streamlit.components.v1 as components
import requests
import pandas as pd
import numpy as np
from scipy.optimize import milp, LinearConstraint, Bounds

st.set_page_config(page_title="FPL-Ibu", page_icon="⚽", layout="wide")

st.markdown("""
<style>
    .block-container { padding-top: 0.7rem; padding-bottom: 1.5rem; max-width: 1100px; }
    .brand-bar {
        display: flex; justify-content: space-between; align-items: center;
        background: linear-gradient(135deg, #37003c 0%, #4b0052 100%);
        padding: 11px 16px; border-radius: 12px; margin-bottom: 8px;
        border-bottom: 3px solid #00ff87;
    }
    .brand-title { font-size: 23px; font-weight: 900; color: #ffffff; letter-spacing: 0.5px; margin: 0; }
    .brand-title span { color: #00ff87; }
    .kpi-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(140px, 1fr)); gap: 8px; margin: 8px 0; }
    .kpi-card {
        background: #1a1a2e; border-left: 4px solid #00ff87;
        padding: 9px 11px; border-radius: 10px; color: #ffffff;
    }
    .kpi-label { font-size: 10px; color: #a0a0b8; text-transform: uppercase; letter-spacing: 0.5px; }
    .kpi-value { font-size: 16px; font-weight: 800; color: #ffffff; margin-top: 2px; }
    .kpi-sub { font-size: 11px; font-weight: 700; margin-top: 2px; }
    .ai-box {
        background: #16213e; border: 1.5px solid #00ff87; padding: 12px 14px;
        border-radius: 10px; margin: 8px 0; color: #ffffff; font-size: 14px;
    }
    .gw-banner {
        background: #1a1a2e; border: 1px solid #37003c; border-radius: 10px;
        padding: 7px 10px; text-align: center; font-weight: 900; font-size: 16px;
        color: #00ff87; letter-spacing: 0.5px;
    }
    div[data-testid="stRadio"] > div {
        display: grid; grid-template-columns: repeat(4, 1fr); gap: 6px; width: 100%;
    }
    div[data-testid="stRadio"] label {
        background: #1a1a2e; border: 1px solid #333; border-radius: 10px;
        padding: 9px 4px; text-align: center; justify-content: center;
        font-weight: 700; font-size: 12px; cursor: pointer; margin: 0 !important;
    }
    div[data-testid="stRadio"] label[data-checked="true"],
    div[data-testid="stRadio"] div[aria-checked="true"] {
        background: #37003c !important; border-color: #00ff87 !important; color: #00ff87 !important;
    }
</style>
""", unsafe_allow_html=True)

@st.cache_data(ttl=60)
def load_live_fpl():
    fpl_base = "https://" + "fantasy" + "." + "premierleague" + "." + "com/api/"
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
        "Accept": "application/json",
        "Cache-Control": "no-cache"
    }
    try:
        bs = requests.get(fpl_base + "bootstrap-static/", headers=headers, timeout=12).json()
        fx = requests.get(fpl_base + "fixtures/", headers=headers, timeout=12).json()
        return pd.DataFrame(bs['elements']), pd.DataFrame(bs['teams']), pd.DataFrame(bs['events']), pd.DataFrame(fx), "Live FPL Server"
    except Exception:
        domain_gh = "raw" + "." + "githubusercontent" + "." + "com"
        base_url = "https://" + domain_gh + "/vaastav/Fantasy-Premier-League/master/data/2026-27/"
        return pd.read_csv(base_url + "players_raw.csv"), pd.read_csv(base_url + "teams.csv"), pd.DataFrame(), pd.read_csv(base_url + "fixtures.csv"), "Backup Mirror"

players, teams, events, fixtures, data_source = load_live_fpl()

next_gw, curr_gw, deadline_iso, avg_gw_score = 19, 18, "", 50
if not events.empty and 'is_next' in events.columns:
    next_ev = events[events['is_next'] == True]
    curr_ev = events[events['is_current'] == True]
    if not next_ev.empty:
        next_gw = int(next_ev.iloc[0]['id'])
        deadline_iso = str(next_ev.iloc[0]['deadline_time'])
    if not curr_ev.empty:
        curr_gw = int(curr_ev.iloc[0]['id'])
        avg_gw_score = int(curr_ev.iloc[0].get('average_entry_score', 50) or 50)
    else:
        curr_gw = max(next_gw - 1, 1)
else:
    up_tmp = fixtures[fixtures['finished'] == False]
    if not up_tmp.empty:
        next_gw = int(up_tmp['event'].min())
        curr_gw = max(next_gw - 1, 1)

h1, h2 = st.columns([4, 1])
with h1:
    st.markdown(f"""
    <div class="brand-bar">
        <div class="brand-title">⚽ FPL-<span>Ibu</span></div>
        <div style="font-size:12px; color:#00ff87; font-weight:700;">🟢 {data_source}</div>
    </div>
    """, unsafe_allow_html=True)
with h2:
    if st.button("🔄 Sync Live", use_container_width=True):
        st.cache_data.clear()
        st.rerun()

if deadline_iso:
    components.html(f"""
    <div style="background: #1a1a2e; border: 1px solid #37003c; padding: 9px 14px; border-radius: 10px; font-family: sans-serif; display: flex; justify-content: space-between; align-items: center;">
        <div style="font-size: 12px; color: #00ff87; font-weight: 800;">⏰ GW {next_gw} DEADLINE</div>
        <div id="fpl-timer" style="font-size: 16px; font-weight: 900; color: #ffffff; font-variant-numeric: tabular-nums;">Loading...</div>
    </div>
    <script>
        const target = new Date("{deadline_iso}").getTime();
        function updateTimer() {{
            const diff = target - new Date().getTime();
            if (diff <= 0) {{ document.getElementById("fpl-timer").innerHTML = "🔒 DEADLINE PASSED"; return; }}
            const d = Math.floor(diff / 86400000);
            const h = Math.floor((diff % 86400000) / 3600000);
            const m = Math.floor((diff % 3600000) / 60000);
            const s = Math.floor((diff % 60000) / 1000);
            document.getElementById("fpl-timer").innerHTML =
                (d > 0 ? d + "d " : "") + String(h).padStart(2,'0') + "h : " + String(m).padStart(2,'0') + "m : " + String(s).padStart(2,'0') + "s";
        }}
        updateTimer(); setInterval(updateTimer, 1000);
    </script>
    """, height=48)

nav_choice = st.radio(
    "Navigation",
    ["⚽ Pitch & AI", "📋 All Players", "💰 Price Changes", "🗓️ Fixtures"],
    horizontal=True,
    label_visibility="collapsed"
)

# --- SESSION STATE ---
for key, default in [
    ('loaded_team_id', ''), ('squad_ids', []), ('starter_ids', []),
    ('cap_id', None), ('vc_id', None), ('bank_bal', 0.0),
    ('manager_info', None), ('ai_suggestion', None), ('view_gw', next_gw)
]:
    if key not in st.session_state:
        st.session_state[key] = default

if st.session_state.view_gw < next_gw:
    st.session_state.view_gw = next_gw

active_plan_gw = st.session_state.view_gw

# --- PROCESS ALL PLAYERS METRICS FOR ACTIVE_PLAN_GW ---
team_map = dict(zip(teams['id'], teams['short_name']))
pos_map = {1: 'GKP', 2: 'DEF', 3: 'MID', 4: 'FWD'}

df = players.copy()
df['Team'] = df['team'].map(team_map)
df['Pos'] = df['element_type'].map(pos_map)
df['Price'] = (df['now_cost'] / 10.0).round(1)
df['Full_Name'] = df['first_name'] + " " + df['second_name']

num_cols = ['minutes', 'total_points', 'form', 'points_per_game', 'expected_goals', 'expected_assists',
            'expected_goals_conceded', 'clearances_blocks_interceptions', 'tackles', 'recoveries',
            'transfers_in_event', 'transfers_out_event', 'event_points']
for col in num_cols:
    df[col] = pd.to_numeric(df[col], errors='coerce').fillna(0) if col in df.columns else 0
df['Own_%'] = pd.to_numeric(df['selected_by_percent'], errors='coerce').fillna(0.0).round(1)
df['Form'] = df['form'].round(1)

df['90s'] = np.where(df['minutes'] >= 90, df['minutes'] / 90.0, 1.0)
active = df['minutes'] >= 90

df['xG_90'] = np.where(active, df['expected_goals'] / df['90s'], 0.0).round(2)
df['xA_90'] = np.where(active, df['expected_assists'] / df['90s'], 0.0).round(2)
df['xGC_90'] = np.where(active, df['expected_goals_conceded'] / df['90s'], 1.5).round(2)
df['CS_%'] = (np.exp(-df['xGC_90']) * 100).round(1)

df['DefCon_90'] = np.where(
    ~active, 0.0,
    np.where(df['Pos'] == 'DEF',
             (df['clearances_blocks_interceptions'] + df['tackles']) / df['90s'],
             (df['clearances_blocks_interceptions'] + df['tackles'] + df['recoveries']) / df['90s'])
).round(1)

df['xDefCon'] = np.where(
    df['Pos'] == 'DEF', np.minimum(df['DefCon_90'] / 10.0, 1.0) * 2.0,
    np.where(df['Pos'].isin(['MID', 'FWD']), np.minimum(df['DefCon_90'] / 12.0, 1.0) * 2.0, 0.0)
).round(2)

df['Net_Trans'] = (df['transfers_in_event'] - df['transfers_out_event']).astype(int)
df['Price_Delta'] = ((df['Net_Trans'] / (np.maximum(df['Own_%'], 0.1) * 100000)) * 100).round(1)
df['Price_Trend'] = np.where(df['Price_Delta'] >= 80, "🔥 High Rise",
                    np.where(df['Price_Delta'] >= 40, "📈 Rising",
                    np.where(df['Price_Delta'] <= -80, "❄️ High Fall",
                    np.where(df['Price_Delta'] <= -40, "📉 Falling", "➖ Stable"))))

# Dynamic Fixture & xPts for active_plan_gw (GW 19, GW 20, GW 21...)
upcoming = fixtures[fixtures['finished'] == False].copy()
target_gw_mult, target_gw_opp = {}, {}
for _, t in teams.iterrows():
    tid = t['id']
    gw_m = upcoming[(upcoming['event'] == active_plan_gw) & ((upcoming['team_h'] == tid) | (upcoming['team_a'] == tid))]
    if len(gw_m) == 0:
        target_gw_mult[tid], target_gw_opp[tid] = 0.0, "BLANK"
    else:
        mult, opps = 0.0, []
        for _, m in gw_m.iterrows():
            is_h = (m['team_h'] == tid)
            opp = team_map[m['team_a']] if is_h else team_map[m['team_h']]
            diff = m['team_h_difficulty'] if is_h else m['team_a_difficulty']
            mult += (1.35 - (diff * 0.12))
            opps.append(f"{opp}({'H' if is_h else 'A'})")
        target_gw_mult[tid], target_gw_opp[tid] = mult, "/".join(opps)

df['Plan_Fix'] = df['team'].map(target_gw_opp).fillna("-")
df['GW_Mult'] = df['team'].map(target_gw_mult).fillna(1.0)
df['Avail'] = np.where(df['status'] == 'a', 1.0, np.where(df['status'] == 'd', 0.65, 0.0))

goal_pts = df['Pos'].map({'GKP': 6, 'DEF': 6, 'MID': 5, 'FWD': 4})
cs_pts = df['Pos'].map({'GKP': 4, 'DEF': 4, 'MID': 1, 'FWD': 0})
base_xpts = 2.0 + (df['xG_90'] * goal_pts) + (df['xA_90'] * 3.0) + ((df['CS_%'] / 100.0) * cs_pts) + df['xDefCon'] + (df['Form'] * 0.15)
df['xPts'] = (base_xpts * df['GW_Mult'] * df['Avail']).round(2)

def load_user_squad(clean_id):
    fpl_base = "https://" + "fantasy" + "." + "premierleague" + "." + "com/api/"
    headers = {"User-Agent": "Mozilla/5.0"}
    entry_res = requests.get(f"{fpl_base}entry/{int(clean_id)}/", headers=headers, timeout=8).json()
    manager_name = f"{entry_res.get('name', 'Squad')} ({entry_res.get('player_first_name', '')} {entry_res.get('player_last_name', '')})"
    overall_pts = entry_res.get('summary_overall_points', 0)
    overall_rank = entry_res.get('summary_overall_rank', 0)
    gw_pts_summary = entry_res.get('summary_event_points', 0)
    gw_rank = entry_res.get('summary_event_rank', 0)

    loaded_gw = curr_gw
    picks_res = None
    for try_gw in [next_gw, curr_gw]:
        r = requests.get(f"{fpl_base}entry/{int(clean_id)}/event/{try_gw}/picks/", headers=headers, timeout=8)
        if r.status_code == 200:
            picks_res = r.json()
            loaded_gw = try_gw
            break

    raw_picks = picks_res['picks']
    active_chip = picks_res.get('active_chip')
    fh_note = ""

    if active_chip == 'freehit' and loaded_gw < next_gw and loaded_gw > 1:
        prev_gw = loaded_gw - 1
        prev_r = requests.get(f"{fpl_base}entry/{int(clean_id)}/event/{prev_gw}/picks/", headers=headers, timeout=8)
        if prev_r.status_code == 200:
            prev_res = prev_r.json()
            active_picks = prev_res['picks']
            bank = prev_res['entry_history']['bank'] / 10.0
            fh_note = f"GW {prev_gw} Squad (GW {loaded_gw} FH Reverted)"
        else:
            active_picks = raw_picks
            bank = picks_res['entry_history']['bank'] / 10.0
    else:
        active_picks = raw_picks
        bank = picks_res['entry_history']['bank'] / 10.0

    live_gw_pts = gw_pts_summary
    prev_rank = overall_rank
    try:
        live_res = requests.get(f"{fpl_base}event/{loaded_gw}/live/", headers=headers, timeout=8).json()
        live_pts_map = {el['id']: el['stats']['total_points'] for el in live_res['elements']}
        hit_cost = picks_res['entry_history'].get('event_transfers_cost', 0)
        calc_live = sum(live_pts_map.get(p['element'], 0) * p['multiplier'] for p in raw_picks) - hit_cost
        if calc_live > 0 or loaded_gw == next_gw:
            live_gw_pts = calc_live

        hist_res = requests.get(f"{fpl_base}entry/{int(clean_id)}/history/", headers=headers, timeout=8).json()
        past_gws = hist_res.get('current', [])
        if len(past_gws) >= 2:
            prev_rank = past_gws[-2].get('overall_rank', overall_rank)
    except Exception:
        pass

    st.session_state.squad_ids = [p['element'] for p in active_picks]
    st.session_state.starter_ids = [p['element'] for p in active_picks if p['position'] <= 11]
    cap_list = [p['element'] for p in active_picks if p.get('is_captain')]
    vc_list = [p['element'] for p in active_picks if p.get('is_vice_captain')]
    st.session_state.cap_id = cap_list[0] if cap_list else st.session_state.starter_ids[0]
    st.session_state.vc_id = vc_list[0] if vc_list else st.session_state.starter_ids[1]
    st.session_state.bank_bal = bank
    st.session_state.loaded_team_id = clean_id
    st.session_state.ai_suggestion = None
    st.session_state.view_gw = next_gw
    st.session_state.manager_info = {
        'name': manager_name, 'overall_pts': overall_pts, 'overall_rank': overall_rank,
        'prev_rank': prev_rank, 'live_gw_pts': live_gw_pts, 'gw_rank': gw_rank,
        'loaded_gw': loaded_gw, 'fh_note': fh_note
    }

# --- HANDLE DIRECT PITCH CARD CLICK ACTIONS ---
qp = st.query_params
if "act" in qp and "pid" in qp and len(st.session_state.squad_ids) == 15:
    act = qp["act"]
    pid = int(qp["pid"])
    if act == "cap" and pid in st.session_state.starter_ids:
        if st.session_state.vc_id == pid:
            st.session_state.vc_id = st.session_state.cap_id
        st.session_state.cap_id = pid
        st.query_params.clear()
        st.rerun()
    elif act == "vc" and pid in st.session_state.starter_ids:
        if st.session_state.cap_id == pid:
            st.session_state.cap_id = st.session_state.vc_id
        st.session_state.vc_id = pid
        st.query_params.clear()
        st.rerun()
    elif act == "sub" and "tid" in qp:
        tid = int(qp["tid"])
        if pid in st.session_state.starter_ids and tid not in st.session_state.starter_ids:
            st.session_state.starter_ids = [tid if x == pid else x for x in st.session_state.starter_ids]
            if st.session_state.cap_id == pid:
                st.session_state.cap_id = tid
            if st.session_state.vc_id == pid:
                st.session_state.vc_id = tid
        elif pid not in st.session_state.starter_ids and tid in st.session_state.starter_ids:
            st.session_state.starter_ids = [pid if x == tid else x for x in st.session_state.starter_ids]
            if st.session_state.cap_id == tid:
                st.session_state.cap_id = pid
            if st.session_state.vc_id == tid:
                st.session_state.vc_id = pid
        st.query_params.clear()
        st.rerun()
    elif act == "tr" and "tid" in qp:
        tid = int(qp["tid"])
        old_price = float(df.loc[df['id'] == pid, 'Price'].values[0])
        new_price = float(df.loc[df['id'] == tid, 'Price'].values[0])
        if old_price + st.session_state.bank_bal >= new_price and tid not in st.session_state.squad_ids:
            st.session_state.squad_ids = [tid if x == pid else x for x in st.session_state.squad_ids]
            st.session_state.starter_ids = [tid if x == pid else x for x in st.session_state.starter_ids]
            if st.session_state.cap_id == pid:
                st.session_state.cap_id = tid
            if st.session_state.vc_id == pid:
                st.session_state.vc_id = tid
            st.session_state.bank_bal = round(st.session_state.bank_bal + old_price - new_price, 1)
        st.query_params.clear()
        st.rerun()

# ==========================================
# TAB 1: PITCH & ON-DEMAND AI TRANSFER
# ==========================================
if nav_choice == "⚽ Pitch & AI":
    c1, c2, c3 = st.columns([2, 1, 1])
    with c1:
        team_id_input = st.text_input("Enter FPL Team ID", value="", placeholder="e.g. 116472")
    with c2:
        free_transfers = st.selectbox("Free Transfers", [1, 2, 3, 4, 5], index=0)
    with c3:
        st.write("")
        st.write("")
        load_btn = st.button("📥 Load Squad", use_container_width=True)

    clean_id = team_id_input.strip()
    if clean_id and clean_id.isdigit() and (load_btn or st.session_state.loaded_team_id != clean_id):
        try:
            load_user_squad(clean_id)
        except Exception:
            st.error(f"⚠️ Team #{clean_id} load kora jayni. Sothik FPL Team ID dao.")
    elif clean_id and not clean_id.isdigit():
        st.error("⚠️ Sudhu numeric FPL Team ID dao (jemon: 116472).")

    if st.session_state.manager_info:
        m = st.session_state.manager_info
        rank_diff = m['prev_rank'] - m['overall_rank']
        arrow = f"<span style='color:#00ff87;'>▲ +{rank_diff:,}</span>" if rank_diff > 0 else (f"<span style='color:#ff2882;'>▼ -{abs(rank_diff):,}</span>" if rank_diff < 0 else "<span style='color:#ffe659;'>➖ 0</span>")
        sq_label = m['fh_note'] if m['fh_note'] else f"GW {m['loaded_gw']} Squad"

        st.markdown(f"""
        <div class="kpi-grid">
            <div class="kpi-card">
                <div class="kpi-label">Manager</div>
                <div class="kpi-value" style="font-size:14px;">{m['name']}</div>
                <div class="kpi-sub" style="color:#00ff87;">Bank: £{st.session_state.bank_bal:.1f}m</div>
            </div>
            <div class="kpi-card">
                <div class="kpi-label">Live Overall Rank</div>
                <div class="kpi-value">{m['overall_rank']:,}</div>
                <div class="kpi-sub">{arrow} vs prev GW</div>
            </div>
            <div class="kpi-card">
                <div class="kpi-label">GW {m['loaded_gw']} Live Points</div>
                <div class="kpi-value">{m['live_gw_pts']} pts <span style="font-size:11px;color:#a0a0b8;">(Avg {avg_gw_score})</span></div>
                <div class="kpi-sub" style="color:#00ff87;">GW Rank: {m['gw_rank']:,}</div>
            </div>
            <div class="kpi-card">
                <div class="kpi-label">Season Points</div>
                <div class="kpi-value">{m['overall_pts']:,}</div>
                <div class="kpi-sub" style="color:#ffe659;">{sq_label}</div>
            </div>
        </div>
        """, unsafe_allow_html=True)

        b1, b2 = st.columns([1, 1])
        with b1:
            if st.button(f"🤖 AI Transfer Suggest (GW {active_plan_gw})", use_container_width=True, type="primary"):
                df_opt = df.reset_index(drop=True).copy()
                n = len(df_opt)
                xpts = df_opt['xPts'].values
                prices = df_opt['Price'].values
                my_ids = st.session_state.squad_ids
                in_curr = df_opt['id'].isin(my_ids).astype(float).values
                total_budget = round(float(df_opt.loc[df_opt['id'].isin(my_ids), 'Price'].sum()) + st.session_state.bank_bal, 1)

                c = np.concatenate([-0.1 * xpts, -0.9 * xpts])
                integrality = np.ones(2 * n)
                bounds = Bounds(np.zeros(2 * n), np.ones(2 * n))

                rows, lb, ub = [], [], []
                rows.append(np.concatenate([prices, np.zeros(n)])); lb.append(-np.inf); ub.append(total_budget)
                rows.append(np.concatenate([np.ones(n), np.zeros(n)])); lb.append(15); ub.append(15)
                rows.append(np.concatenate([np.zeros(n), np.ones(n)])); lb.append(11); ub.append(11)

                for pos, cnt in [('GKP', 2), ('DEF', 5), ('MID', 5), ('FWD', 3)]:
                    mask = (df_opt['Pos'] == pos).astype(float).values
                    rows.append(np.concatenate([mask, np.zeros(n)])); lb.append(cnt); ub.append(cnt)

                for pos, lo, hi in [('GKP', 1, 1), ('DEF', 3, 5), ('MID', 2, 5), ('FWD', 1, 3)]:
                    mask = (df_opt['Pos'] == pos).astype(float).values
                    rows.append(np.concatenate([np.zeros(n), mask])); lb.append(lo); ub.append(hi)

                for t in df_opt['Team'].unique():
                    t_mask = (df_opt['Team'] == t).astype(float).values
                    rows.append(np.concatenate([t_mask, np.zeros(n)])); lb.append(-np.inf); ub.append(3)

                for i in range(n):
                    r = np.zeros(2 * n); r[i] = -1.0; r[n + i] = 1.0
                    rows.append(r); lb.append(-np.inf); ub.append(0.0)

                rows.append(np.concatenate([in_curr, np.zeros(n)])); lb.append(15 - free_transfers); ub.append(15)

                res = milp(c=c, integrality=integrality, bounds=bounds, constraints=LinearConstraint(np.array(rows), lb, ub))
                df_opt['New_Squad'] = np.round(res.x[:n])
                df_opt['Starting'] = np.round(res.x[n:])

                sold_df = df_opt[(df_opt['id'].isin(my_ids)) & (df_opt['New_Squad'] == 0)]
                bought_df = df_opt[(~df_opt['id'].isin(my_ids)) & (df_opt['New_Squad'] == 1)]
                st.session_state.ai_suggestion = {
                    'sold': sold_df.to_dict(orient='records'),
                    'bought': bought_df.to_dict(orient='records'),
                    'new_squad_ids': df_opt[df_opt['New_Squad'] == 1]['id'].tolist(),
                    'new_starter_ids': df_opt[df_opt['Starting'] == 1]['id'].tolist()
                }
        with b2:
            if st.button("↩️ Reset Original Squad", use_container_width=True):
                load_user_squad(st.session_state.loaded_team_id)
                st.rerun()

        if st.session_state.ai_suggestion is not None:
            sug = st.session_state.ai_suggestion
            if len(sug['sold']) == 0:
                st.success(f"✅ Underlying xG, CS%, DefCon & GW {active_plan_gw} Fixture data onujayi tomar squad already optimal!")
            else:
                st.markdown(f"<div class='ai-box'><b>🤖 AI Transfer Suggestion for GW {active_plan_gw}:</b><br><br>", unsafe_allow_html=True)
                for s_p, b_p in zip(sug['sold'], sug['bought']):
                    gain = round(b_p['xPts'] - s_p['xPts'], 2)
                    st.write(f"❌ **SELL:** {s_p['web_name']} ({s_p['Team']}, £{s_p['Price']}m | {s_p['Plan_Fix']} | {s_p['xPts']} pts) ➡️ ✅ **BUY:** {b_p['web_name']} ({b_p['Team']}, £{b_p['Price']}m | {b_p['Plan_Fix']} | {b_p['xPts']} pts) | **+{gain} xPts**")
                st.markdown("</div>", unsafe_allow_html=True)

                c_yes, c_no = st.columns(2)
                with c_yes:
                    if st.button("✅ Confirm AI Transfer", use_container_width=True, type="primary"):
                        sold_cost = sum(p['Price'] for p in sug['sold'])
                        bought_cost = sum(p['Price'] for p in sug['bought'])
                        st.session_state.squad_ids = sug['new_squad_ids']
                        st.session_state.starter_ids = sug['new_starter_ids']
                        st.session_state.bank_bal = round(st.session_state.bank_bal + sold_cost - bought_cost, 1)
                        if st.session_state.cap_id not in st.session_state.starter_ids:
                            st.session_state.cap_id = st.session_state.starter_ids[0]
                        if st.session_state.vc_id not in st.session_state.starter_ids:
                            st.session_state.vc_id = st.session_state.starter_ids[1]
                        st.session_state.ai_suggestion = None
                        st.rerun()
                with c_no:
                    if st.button("❌ Cancel", use_container_width=True):
                        st.session_state.ai_suggestion = None
                        st.rerun()

        # --- GW SWITCHER BAR RIGHT ABOVE SQUAD PITCH (PREVIOUS GW | GW 19 | NEXT GW) ---
        nav_l, nav_c, nav_r = st.columns([1.2, 2, 1.2])
        with nav_l:
            if st.button("◀️ Previous GW", disabled=(active_plan_gw <= next_gw), use_container_width=True):
                st.session_state.view_gw -= 1
                st.session_state.ai_suggestion = None
                st.rerun()
        with nav_c:
            st.markdown(f"<div class='gw-banner'>🏟️ GW {active_plan_gw}</div>", unsafe_allow_html=True)
        with nav_r:
            if st.button("Next GW ▶️", disabled=(active_plan_gw >= 38), use_container_width=True):
                st.session_state.view_gw += 1
                st.session_state.ai_suggestion = None
                st.rerun()

        # --- INTERACTIVE FULL-FIT PITCH (DIRECT TAP ON PLAYER CARD) ---
        squad_df = df[df['id'].isin(st.session_state.squad_ids)].copy()
        squad_df['Is_Starter'] = squad_df['id'].isin(st.session_state.starter_ids)
        starters = squad_df[squad_df['Is_Starter']].copy()
        bench = squad_df[~squad_df['Is_Starter']].copy()
        bench['Pos_Ord'] = bench['Pos'].map({'GKP': 1, 'DEF': 2, 'MID': 3, 'FWD': 4})
        bench = bench.sort_values(by=['Pos_Ord', 'xPts'], ascending=[True, False])

        cap_id = st.session_state.cap_id
        vc_id = st.session_state.vc_id
        cap_xpts = starters.loc[starters['id'] == cap_id, 'xPts'].values[0] if cap_id in starters['id'].values else 0
        proj_pts = round(starters['xPts'].sum() + cap_xpts, 1)

        pitch_players_meta = {}
        for _, p in squad_df.iterrows():
            pid = int(p['id'])
            is_st = bool(p['Is_Starter'])
            sub_targets = []
            pool = bench if is_st else starters
            for _, cand in pool.iterrows():
                cid = int(cand['id'])
                new_st = [cid if x == pid else x for x in st.session_state.starter_ids] if is_st else [pid if x == cid else x for x in st.session_state.starter_ids]
                pc = df[df['id'].isin(new_st)]['Pos'].value_counts().to_dict()
                if pc.get('GKP', 0) == 1 and pc.get('DEF', 0) >= 3 and pc.get('MID', 0) >= 2 and pc.get('FWD', 0) >= 1:
                    sub_targets.append({'id': cid, 'name': f"{cand['web_name']} ({cand['Pos']} - {cand['Team']})"})

            max_bud = round(float(p['Price']) + st.session_state.bank_bal, 1)
            rem_teams = df[df['id'].isin([x for x in st.session_state.squad_ids if x != pid])]['Team'].value_counts().to_dict()
            ok_teams = [t for t in df['Team'].unique() if rem_teams.get(t, 0) < 3]
            repls = df[
                (df['Pos'] == p['Pos']) &
                (~df['id'].isin(st.session_state.squad_ids)) &
                (df['Price'] <= max_bud) &
                (df['Team'].isin(ok_teams))
            ].sort_values(by='xPts', ascending=False).head(30)
            tr_targets = [
                {'id': int(r['id']), 'name': f"{r['web_name']} ({r['Team']} • £{r['Price']}m • {r['Plan_Fix']} • {r['xPts']} pts)"}
                for _, r in repls.iterrows()
            ]

            pitch_players_meta[pid] = {
                'id': pid,
                'name': p['web_name'],
                'info': f"{p['Pos']} • {p['Team']} • £{p['Price']}m • GW{active_plan_gw}: {p['Plan_Fix']}",
                'is_starter': is_st,
                'subs': sub_targets,
                'transfers': tr_targets
            }

        pitch_json = json.dumps(pitch_players_meta)

        def render_clickable_row(pos_df):
            cards = ""
            for _, p in pos_df.iterrows():
                pid = int(p['id'])
                badge = ""
                if pid == cap_id:
                    badge = "<span style='background:#00ff87;color:#000;padding:1px 4px;border-radius:3px;font-weight:900;font-size:9px;margin-left:2px;'>C</span>"
                elif pid == vc_id:
                    badge = "<span style='background:#ffe659;color:#000;padding:1px 4px;border-radius:3px;font-weight:900;font-size:9px;margin-left:2px;'>VC</span>"

                cards += f"""
                <div onclick="openPlayerModal({pid})" style="cursor:pointer; flex: 1 1 0; max-width: 19.2%; min-width: 56px; background: rgba(255,255,255,0.97); color: #111; border-radius: 7px; text-align: center; box-shadow: 0 2px 5px rgba(0,0,0,0.4); overflow: hidden; margin: 2px; transition: transform 0.1s;">
                    <div style="background: #37003c; color: #00ff87; font-size: 9px; font-weight: 700; padding: 2px 1px; white-space: nowrap;">{p['Team']} £{p['Price']}</div>
                    <div style="font-size: 11px; font-weight: 800; padding: 3px 2px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis;">{p['web_name']}{badge}</div>
                    <div style="background: #e9ecef; font-size: 9px; font-weight: 700; color: #333; padding: 1px;">{p['Plan_Fix']}</div>
                    <div style="background: #00ff87; color: #000; font-size: 10px; font-weight: 900; padding: 2px;">{p['xPts']} pts</div>
                </div>
                """
            return f"<div style='display:flex; justify-content:center; align-items:stretch; width:100%; margin: 5px 0;'>{cards}</div>"

        gkp_html = render_clickable_row(starters[starters['Pos'] == 'GKP'])
        def_html = render_clickable_row(starters[starters['Pos'] == 'DEF'])
        mid_html = render_clickable_row(starters[starters['Pos'] == 'MID'])
        fwd_html = render_clickable_row(starters[starters['Pos'] == 'FWD'])
        bench_html = render_clickable_row(bench)

        st.markdown(f"<div style='text-align:center; font-size:13px; margin:4px 0;'>👆 Tap Any Player Card &nbsp;|&nbsp; Projected: <b>{proj_pts} xPts</b> &nbsp;|&nbsp; Bank: <b>£{st.session_state.bank_bal:.1f}m</b></div>", unsafe_allow_html=True)
        components.html(f"""
        <div style="font-family: -apple-system, BlinkMacSystemFont, sans-serif; width: 100%; box-sizing: border-box; position: relative;">
            <div style="background: linear-gradient(180deg, #1b7a3d 0%, #23964c 50%, #1b7a3d 100%); border: 2px solid rgba(255,255,255,0.45); border-radius: 12px; padding: 8px 3px; width: 100%; box-sizing: border-box;">
                {gkp_html}
                {def_html}
                {mid_html}
                {fwd_html}
            </div>
            <div style="background: #1a1a2e; border-radius: 10px; padding: 6px 3px; margin-top: 8px; border: 1px solid #333; width: 100%; box-sizing: border-box;">
                <div style="color: #a0a0b8; font-size: 10px; font-weight: 800; text-align: center; letter-spacing: 1px; margin-bottom: 3px;">SUBSTITUTES (BENCH) — TAP PLAYER</div>
                {bench_html}
            </div>

            <!-- POPUP MODAL OVERLAY ON PLAYER TAP -->
            <div id="playerModal" style="display:none; position:absolute; top:0; left:0; width:100%; height:100%; background:rgba(0,0,0,0.82); z-index:9999; justify-content:center; align-items:center; padding:10px; box-sizing:border-box; border-radius:12px;">
                <div style="background:#1a1a2e; border:2px solid #00ff87; border-radius:14px; width:100%; max-width:350px; padding:14px; color:#fff; box-shadow:0 8px 24px rgba(0,0,0,0.7);">
                    <div style="display:flex; justify-content:space-between; align-items:center; border-bottom:1px solid #333; padding-bottom:8px; margin-bottom:10px;">
                        <div>
                            <div id="mName" style="font-size:17px; font-weight:900; color:#00ff87;"></div>
                            <div id="mInfo" style="font-size:11px; color:#a0a0b8;"></div>
                        </div>
                        <button onclick="closeModal()" style="background:#ff2882; color:#fff; border:none; border-radius:6px; padding:4px 10px; font-weight:800; cursor:pointer;">✕</button>
                    </div>

                    <div id="mainBtns" style="display:grid; grid-template-columns:1fr 1fr; gap:8px;">
                        <button onclick="showSubList()" style="background:#37003c; color:#fff; border:1px solid #00ff87; padding:9px; border-radius:8px; font-weight:800; cursor:pointer;">🔄 Substitute</button>
                        <button onclick="showTrList()" style="background:#37003c; color:#fff; border:1px solid #00ff87; padding:9px; border-radius:8px; font-weight:800; cursor:pointer;">🔁 Transfer</button>
                        <button id="btnCap" onclick="doAction('cap')" style="background:#00ff87; color:#000; border:none; padding:9px; border-radius:8px; font-weight:900; cursor:pointer;">©️ Captain</button>
                        <button id="btnVc" onclick="doAction('vc')" style="background:#ffe659; color:#000; border:none; padding:9px; border-radius:8px; font-weight:900; cursor:pointer;">✌️ Vice-Cap</button>
                    </div>

                    <div id="subSection" style="display:none; margin-top:10px;">
                        <div style="font-size:11px; font-weight:700; color:#00ff87; margin-bottom:5px;">Select Player to Swap With:</div>
                        <div id="subOptions" style="display:flex; flex-direction:column; gap:5px; max-height:160px; overflow-y:auto;"></div>
                    </div>

                    <div id="trSection" style="display:none; margin-top:10px;">
                        <div style="font-size:11px; font-weight:700; color:#00ff87; margin-bottom:5px;">Select Replacement Player:</div>
                        <div id="trOptions" style="display:flex; flex-direction:column; gap:5px; max-height:175px; overflow-y:auto;"></div>
                    </div>
                </div>
            </div>
        </div>

        <script>
            const PDATA = {pitch_json};
            let currentPid = null;

            function openPlayerModal(pid) {{
                currentPid = pid;
                const p = PDATA[pid];
                document.getElementById("mName").innerText = p.name;
                document.getElementById("mInfo").innerText = p.info;
                document.getElementById("subSection").style.display = "none";
                document.getElementById("trSection").style.display = "none";
                document.getElementById("btnCap").style.display = p.is_starter ? "block" : "none";
                document.getElementById("btnVc").style.display = p.is_starter ? "block" : "none";
                document.getElementById("playerModal").style.display = "flex";
            }}

            function closeModal() {{
                document.getElementById("playerModal").style.display = "none";
            }}

            function showSubList() {{
                document.getElementById("trSection").style.display = "none";
                const box = document.getElementById("subOptions");
                const subs = PDATA[currentPid].subs;
                box.innerHTML = subs.map(s =>
                    `<button onclick="doAction('sub', ${{s.id}})" style="background:#121220; color:#fff; border:1px solid #444; padding:7px; border-radius:6px; text-align:left; font-size:12px; font-weight:700; cursor:pointer;">🔄 ${{s.name}}</button>`
                ).join("") || "<div style='font-size:12px;color:#aaa;'>No valid swap available</div>";
                document.getElementById("subSection").style.display = "block";
            }}

            function showTrList() {{
                document.getElementById("subSection").style.display = "none";
                const box = document.getElementById("trOptions");
                const trs = PDATA[currentPid].transfers;
                box.innerHTML = trs.map(t =>
                    `<button onclick="doAction('tr', ${{t.id}})" style="background:#121220; color:#fff; border:1px solid #444; padding:7px; border-radius:6px; text-align:left; font-size:11px; font-weight:700; cursor:pointer;">✅ ${{t.name}}</button>`
                ).join("") || "<div style='font-size:12px;color:#aaa;'>No affordable replacement</div>";
                document.getElementById("trSection").style.display = "block";
            }}

            function doAction(act, tid=null) {{
                const url = new URL(window.parent.location.href);
                url.searchParams.set("act", act);
                url.searchParams.set("pid", currentPid);
                if (tid !== null) url.searchParams.set("tid", tid);
                window.parent.location.href = url.toString();
            }}
        </script>
        """, height=460)
    else:
        st.info("💡 Uporer ghore tomar **FPL Team ID** bosiye **📥 Load Squad** chapo—pitch-e player card-e tap korei Substitute, Captain, Vice-Cap, ar Transfer korte parbe!")

# ==========================================
# TAB 2: ALL PLAYERS (SORTED MAX TO MIN VALUE)
# ==========================================
elif nav_choice == "📋 All Players":
    st.subheader(f"📋 All {len(df)} FPL Players — Value (Max to Min) & Live Search")
    st.caption("🟢 Green = High | 🟡 Yellow = Average | 🔴 Red = Low (Sorted Highest Price to Lowest Price)")

    db_df = df.sort_values(by=['Price', 'xPts'], ascending=[False, False])[
        ['web_name', 'Full_Name', 'Team', 'Pos', 'Plan_Fix', 'Price', 'Own_%', 'total_points', 'Form', 'xG_90', 'xA_90', 'CS_%', 'DefCon_90', 'xDefCon', 'xPts']
    ].copy()
    db_df.rename(columns={'Plan_Fix': 'NextFix'}, inplace=True)
    players_json = json.dumps(db_df.to_dict(orient='records'))
    teams_options = "".join([f"<option value='{t}'>{t}</option>" for t in sorted(df['Team'].dropna().unique().tolist())])

    components.html(f"""
    <div style="font-family: -apple-system, BlinkMacSystemFont, sans-serif; color: #fff;">
        <div style="display: grid; grid-template-columns: repeat(auto-fit, minmax(135px, 1fr)); gap: 8px; margin-bottom: 10px; background: #1a1a2e; padding: 10px; border-radius: 10px;">
            <div>
                <label style="font-size:11px; color:#00ff87; font-weight:700;">🔍 INSTANT SEARCH</label>
                <input id="pSearch" type="text" placeholder="Type name (no Enter)..." oninput="filterTable()"
                       style="width:100%; padding:8px; border-radius:6px; border:1px solid #444; background:#0f0f1a; color:#fff; font-size:13px; box-sizing:border-box; margin-top:3px;">
            </div>
            <div>
                <label style="font-size:11px; color:#00ff87; font-weight:700;">💰 MAX VALUE (£m)</label>
                <select id="pPrice" onchange="filterTable()" style="width:100%; padding:8px; border-radius:6px; border:1px solid #444; background:#0f0f1a; color:#fff; font-size:13px; margin-top:3px;">
                    <option value="16.0">All (Max £16.0m → Min)</option>
                    <option value="13.0">≤ £13.0m</option>
                    <option value="10.5">≤ £10.5m</option>
                    <option value="9.0">≤ £9.0m</option>
                    <option value="8.0">≤ £8.0m</option>
                    <option value="7.0">≤ £7.0m</option>
                    <option value="6.0">≤ £6.0m</option>
                    <option value="5.5">≤ £5.5m</option>
                    <option value="5.0">≤ £5.0m</option>
                    <option value="4.5">≤ £4.5m</option>
                </select>
            </div>
            <div>
                <label style="font-size:11px; color:#00ff87; font-weight:700;">🏃 POSITION</label>
                <select id="pPos" onchange="filterTable()" style="width:100%; padding:8px; border-radius:6px; border:1px solid #444; background:#0f0f1a; color:#fff; font-size:13px; margin-top:3px;">
                    <option value="ALL">All Positions</option>
                    <option value="GKP">GKP</option>
                    <option value="DEF">DEF</option>
                    <option value="MID">MID</option>
                    <option value="FWD">FWD</option>
                </select>
            </div>
            <div>
                <label style="font-size:11px; color:#00ff87; font-weight:700;">🛡️ TEAM</label>
                <select id="pTeam" onchange="filterTable()" style="width:100%; padding:8px; border-radius:6px; border:1px solid #444; background:#0f0f1a; color:#fff; font-size:13px; margin-top:3px;">
                    <option value="ALL">All Teams</option>
                    {teams_options}
                </select>
            </div>
        </div>
        <div id="pCount" style="font-size: 12px; color: #a0a0b8; margin-bottom: 6px;"></div>
        <div style="overflow-x: auto; max-height: 550px; border-radius: 10px; border: 1px solid #333;">
            <table style="width: 100%; border-collapse: collapse; font-size: 12px; text-align: center; background: #121220;">
                <thead style="position: sticky; top: 0; background: #37003c; color: #00ff87; z-index: 2;">
                    <tr>
                        <th style="padding: 9px 6px; text-align:left;">Player</th>
                        <th style="padding: 9px 5px;">Team</th>
                        <th style="padding: 9px 5px;">Pos</th>
                        <th style="padding: 9px 5px;">GW{active_plan_gw}</th>
                        <th style="padding: 9px 5px; color:#ffffff;">Price ▼</th>
                        <th style="padding: 9px 5px;">Own%</th>
                        <th style="padding: 9px 5px;">Pts</th>
                        <th style="padding: 9px 5px;">Form</th>
                        <th style="padding: 9px 5px;">xG/90</th>
                        <th style="padding: 9px 5px;">xA/90</th>
                        <th style="padding: 9px 5px;">CS%</th>
                        <th style="padding: 9px 5px;">xDefCon</th>
                        <th style="padding: 9px 5px;">xPts</th>
                    </tr>
                </thead>
                <tbody id="pBody"></tbody>
            </table>
        </div>
    </div>

    <script>
        const ALL_PLAYERS = {players_json};

        function badgeStyle(val, high, med) {{
            if (val >= high) return "background:#00ff87; color:#000000; font-weight:800;";
            if (val >= med)  return "background:#ffe659; color:#000000; font-weight:700;";
            return "background:#ff2882; color:#ffffff; font-weight:700;";
        }}

        function filterTable() {{
            const q = document.getElementById("pSearch").value.toLowerCase().trim();
            const maxP = parseFloat(document.getElementById("pPrice").value);
            const pos = document.getElementById("pPos").value;
            const team = document.getElementById("pTeam").value;

            const filtered = ALL_PLAYERS.filter(p => {{
                if (p.Price > maxP) return false;
                if (pos !== "ALL" && p.Pos !== pos) return false;
                if (team !== "ALL" && p.Team !== team) return false;
                if (q && !p.web_name.toLowerCase().includes(q) && !p.Full_Name.toLowerCase().includes(q)) return false;
                return true;
            }});

            document.getElementById("pCount").innerHTML = "Showing <b>" + filtered.length + "</b> of " + ALL_PLAYERS.length + " players (Sorted Max to Min Value)";

            const rows = filtered.map(p => `
                <tr style="border-bottom: 1px solid #26263a;">
                    <td style="padding: 7px 6px; text-align:left; font-weight:700; white-space:nowrap;">${{p.web_name}}</td>
                    <td style="padding: 7px 5px;">${{p.Team}}</td>
                    <td style="padding: 7px 5px;">${{p.Pos}}</td>
                    <td style="padding: 7px 5px; white-space:nowrap;">${{p.NextFix}}</td>
                    <td style="padding: 7px 5px; font-weight:800; color:#00ff87;">£${{p.Price.toFixed(1)}}m</td>
                    <td style="padding: 7px 5px;">${{p['Own_%']}}%</td>
                    <td style="padding: 7px 5px; font-weight:700;">${{p.total_points}}</td>
                    <td style="padding: 7px 5px; ${{badgeStyle(p.Form, 5.0, 3.0)}}">${{p.Form.toFixed(1)}}</td>
                    <td style="padding: 7px 5px; ${{badgeStyle(p.xG_90, 0.35, 0.15)}}">${{p.xG_90.toFixed(2)}}</td>
                    <td style="padding: 7px 5px; ${{badgeStyle(p.xA_90, 0.25, 0.10)}}">${{p.xA_90.toFixed(2)}}</td>
                    <td style="padding: 7px 5px; ${{badgeStyle(p['CS_%'], 35.0, 22.0)}}">${{p['CS_%'].toFixed(1)}}%</td>
                    <td style="padding: 7px 5px;">${{p.xDefCon.toFixed(2)}}</td>
                    <td style="padding: 7px 5px; font-weight:900; color:#ffffff;">${{p.xPts.toFixed(2)}}</td>
                </tr>
            `).join("");

            document.getElementById("pBody").innerHTML = rows;
        }}
        filterTable();
    </script>
    """, height=660)

# ==========================================
# TAB 3: PRICE CHANGES
# ==========================================
elif nav_choice == "💰 Price Changes":
    st.subheader("💰 Live Price Rise & Fall Predictions")
    c1, c2 = st.columns(2)
    with c1:
        st.write("🔥 **Top 15 Price Risers**")
        st.dataframe(df.sort_values(by='Net_Trans', ascending=False)[['web_name', 'Team', 'Pos', 'Price', 'Own_%', 'Net_Trans', 'Price_Trend']].head(15), use_container_width=True, hide_index=True)
    with c2:
        st.write("❄️ **Top 15 Price Fallers**")
        st.dataframe(df.sort_values(by='Net_Trans', ascending=True)[['web_name', 'Team', 'Pos', 'Price', 'Own_%', 'Net_Trans', 'Price_Trend']].head(15), use_container_width=True, hide_index=True)

# ==========================================
# TAB 4: COLOR-CODED FIXTURE TRACKER
# ==========================================
elif nav_choice == "🗓️ Fixtures":
    st.subheader(f"🗓️ Color-Coded Fixture Tracker (GW{next_gw} - GW{next_gw+4})")
    st.caption("🟢 Green = Easy (FDR 1-2) | 🟡 Yellow = Medium (FDR 3) | 🔴 Red = Hard (FDR 4-5)")
    target_gws = list(range(next_gw, next_gw + 5))
    tracker_rows = []
    for _, t in teams.iterrows():
        tid, tname = t['id'], t['short_name']
        row = {'Team': tname}
        tot_fdr, cnt = 0, 0
        for gw in target_gws:
            m_list = upcoming[(upcoming['event'] == gw) & ((upcoming['team_h'] == tid) | (upcoming['team_a'] == tid))]
            if len(m_list) == 0:
                row[f'GW{gw}'] = "BLANK [5]"; tot_fdr += 5
            else:
                s = []
                for _, m in m_list.iterrows():
                    opp = team_map[m['team_a']] if m['team_h'] == tid else team_map[m['team_h']]
                    ha = "H" if m['team_h'] == tid else "A"
                    fdr = m['team_h_difficulty'] if m['team_h'] == tid else m['team_a_difficulty']
                    s.append(f"{opp}({ha}) [{fdr}]"); tot_fdr += fdr; cnt += 1
                row[f'GW{gw}'] = " / ".join(s)
        row['Avg_FDR'] = round(tot_fdr / max(cnt, 1), 2)
        tracker_rows.append(row)

    fdr_df = pd.DataFrame(tracker_rows).sort_values(by='Avg_FDR')

    def color_fdr(val):
        s = str(val)
        if "[1]" in s or "[2]" in s:
            return "background-color: #00ff87; color: #000000; font-weight: bold;"
        elif "[3]" in s:
            return "background-color: #ffe659; color: #000000; font-weight: bold;"
        elif "[4]" in s or "[5]" in s or "BLANK" in s:
            return "background-color: #ff2882; color: #ffffff; font-weight: bold;"
        return ""

    gw_cols = [f'GW{gw}' for gw in target_gws]
    styled_fdr = fdr_df.style.map(color_fdr, subset=gw_cols).format({"Avg_FDR": "{:.2f}"})
    st.dataframe(styled_fdr, use_container_width=True, hide_index=True, height=740)
