import streamlit as st
import streamlit.components.v1 as components
import requests
import pandas as pd
import numpy as np
from scipy.optimize import milp, LinearConstraint, Bounds

st.set_page_config(page_title="FPL AI Model & Planner", page_icon="⚽", layout="wide")

# --- LIVE OFFICIAL FPL API DATA (AUTO-REFRESH EVERY 10 MINS) ---
@st.cache_data(ttl=600)
def load_live_fpl():
    fpl_base = "https://" + "fantasy" + "." + "premierleague" + "." + "com/api/"
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
        "Accept": "application/json"
    }
    try:
        bs = requests.get(fpl_base + "bootstrap-static/", headers=headers, timeout=12).json()
        fx = requests.get(fpl_base + "fixtures/", headers=headers, timeout=12).json()
        return pd.DataFrame(bs['elements']), pd.DataFrame(bs['teams']), pd.DataFrame(bs['events']), pd.DataFrame(fx), "Official Live API"
    except Exception:
        # Fallback mirror only if official API temporarily rate-limits
        domain_gh = "raw" + "." + "githubusercontent" + "." + "com"
        base_url = "https://" + domain_gh + "/vaastav/Fantasy-Premier-League/master/data/2026-27/"
        players = pd.read_csv(base_url + "players_raw.csv")
        teams = pd.read_csv(base_url + "teams.csv")
        fixtures = pd.read_csv(base_url + "fixtures.csv")
        return players, teams, pd.DataFrame(), fixtures, "Backup Mirror"

players, teams, events, fixtures, data_source = load_live_fpl()

# --- DETECT NEXT GW & DEADLINE ---
next_gw = 19
deadline_iso = ""
last_played_gw = 18

if not events.empty and 'is_next' in events.columns:
    next_ev = events[events['is_next'] == True]
    curr_ev = events[events['is_current'] == True]
    if not next_ev.empty:
        next_gw = int(next_ev.iloc[0]['id'])
        deadline_iso = str(next_ev.iloc[0]['deadline_time'])
    if not curr_ev.empty:
        last_played_gw = int(curr_ev.iloc[0]['id'])
    else:
        last_played_gw = max(next_gw - 1, 1)
else:
    upcoming_tmp = fixtures[fixtures['finished'] == False]
    if not upcoming_tmp.empty:
        next_gw = int(upcoming_tmp['event'].min())
        last_played_gw = max(next_gw - 1, 1)

# --- HEADER & LIVE COUNTDOWN TIMER ---
st.title(f"⚽ FPL AI Model & GW {next_gw} Planner")
st.caption(f"Source: {data_source} | Live xG, Clean Sheet %, DefCon, Price Predictor & AI Optimizer")

if deadline_iso:
    components.html(f"""
    <div style="background: linear-gradient(90deg, #37003c, #00ff87); padding: 14px 20px; border-radius: 12px; color: white; font-family: sans-serif; display: flex; justify-content: space-between; align-items: center; flex-wrap: wrap;">
        <div style="font-size: 16px; font-weight: bold; color: #ffffff;">⏰ GW {next_gw} DEADLINE COUNTDOWN</div>
        <div id="fpl-timer" style="font-size: 22px; font-weight: 900; color: #37003c; background: #ffffff; padding: 6px 14px; border-radius: 8px; letter-spacing: 1px;">Loading...</div>
    </div>
    <script>
        const target = new Date("{deadline_iso}").getTime();
        function updateTimer() {{
            const now = new Date().getTime();
            const diff = target - now;
            if (diff <= 0) {{
                document.getElementById("fpl-timer").innerHTML = "🔒 DEADLINE PASSED";
                return;
            }}
            const d = Math.floor(diff / (1000 * 60 * 60 * 24));
            const h = Math.floor((diff % (1000 * 60 * 60 * 24)) / (1000 * 60 * 60));
            const m = Math.floor((diff % (1000 * 60 * 60)) / (1000 * 60));
            const s = Math.floor((diff % (1000 * 60)) / 1000);
            document.getElementById("fpl-timer").innerHTML =
                (d > 0 ? d + "d " : "") +
                String(h).padStart(2, '0') + "h : " +
                String(m).padStart(2, '0') + "m : " +
                String(s).padStart(2, '0') + "s";
        }}
        updateTimer();
        setInterval(updateTimer, 1000);
    </script>
    """, height=75)

# --- INPUT SECTION (BLANK BY DEFAULT) ---
col1, col2, col3 = st.columns([2, 1, 1])
with col1:
    team_id_input = st.text_input("Enter FPL Team ID", value="", placeholder="e.g. 116472")
with col2:
    free_transfers = st.selectbox("Free Transfers", [1, 2, 3, 4, 5], index=0)
with col3:
    st.write("")
    st.write("")
    run_btn = st.button(f"🚀 Plan GW {next_gw}", use_container_width=True)

# --- PROCESS METRICS ---
team_map = dict(zip(teams['id'], teams['short_name']))
pos_map = {1: 'GKP', 2: 'DEF', 3: 'MID', 4: 'FWD'}

df = players.copy()
df['Team'] = df['team'].map(team_map)
df['Pos'] = df['element_type'].map(pos_map)
df['Price'] = df['now_cost'] / 10.0

cols_to_num = ['minutes', 'expected_goals', 'expected_assists', 
               'expected_goals_conceded', 'clearances_blocks_interceptions', 
               'tackles', 'recoveries', 'transfers_in_event', 'transfers_out_event']
for col in cols_to_num:
    df[col] = pd.to_numeric(df[col], errors='coerce').fillna(0) if col in df.columns else 0
df['selected_by_percent'] = pd.to_numeric(df['selected_by_percent'], errors='coerce').fillna(0.1)

# xG, CS%, DefCon
df['90s'] = np.where(df['minutes'] >= 90, df['minutes'] / 90.0, 1.0)
active_mask = df['minutes'] >= 135

df['xG_90'] = np.where(active_mask, df['expected_goals'] / df['90s'], 0.0).round(2)
df['xA_90'] = np.where(active_mask, df['expected_assists'] / df['90s'], 0.0).round(2)
df['xGC_90'] = np.where(active_mask, df['expected_goals_conceded'] / df['90s'], 1.5).round(2)
df['CS_%'] = (np.exp(-df['xGC_90']) * 100).round(1)

df['DefCon_90'] = np.where(
    ~active_mask, 0.0,
    np.where(df['Pos'] == 'DEF',
             (df['clearances_blocks_interceptions'] + df['tackles']) / df['90s'],
             (df['clearances_blocks_interceptions'] + df['tackles'] + df['recoveries']) / df['90s'])
).round(1)

df['xDefCon'] = np.where(
    df['Pos'] == 'DEF', np.minimum(df['DefCon_90'] / 10.0, 1.0) * 2.0,
    np.where(df['Pos'].isin(['MID', 'FWD']), np.minimum(df['DefCon_90'] / 12.0, 1.0) * 2.0, 0.0)
).round(2)

# Price Changes
df['Net_Trans'] = (df['transfers_in_event'] - df['transfers_out_event']).astype(int)
df['Price_Delta'] = ((df['Net_Trans'] / (df['selected_by_percent'] * 100000)) * 100).round(1)
df['Price_Trend'] = np.where(df['Price_Delta'] >= 80, "🔥 High Rise",
                    np.where(df['Price_Delta'] >= 40, "📈 Rising",
                    np.where(df['Price_Delta'] <= -80, "❄️ High Fall",
                    np.where(df['Price_Delta'] <= -40, "📉 Falling", "➖ Stable"))))

# Next GW (GW 19) Fixtures & xPts
upcoming = fixtures[fixtures['finished'] == False].copy()

next_gw_mult = {}
next_gw_opp = {}
for _, t in teams.iterrows():
    tid = t['id']
    gw_m = upcoming[(upcoming['event'] == next_gw) & ((upcoming['team_h'] == tid) | (upcoming['team_a'] == tid))]
    if len(gw_m) == 0:
        next_gw_mult[tid] = 0.0
        next_gw_opp[tid] = "BLANK"
    else:
        mult = 0.0
        opps = []
        for _, m in gw_m.iterrows():
            is_h = (m['team_h'] == tid)
            opp = team_map[m['team_a']] if is_h else team_map[m['team_h']]
            diff = m['team_h_difficulty'] if is_h else m['team_a_difficulty']
            mult += (1.35 - (diff * 0.12))
            opps.append(f"{opp}({'H' if is_h else 'A'})")
        next_gw_mult[tid] = mult
        next_gw_opp[tid] = "/".join(opps)

df[f'GW{next_gw}_Fix'] = df['team'].map(next_gw_opp).fillna("-")
df['GW_Mult'] = df['team'].map(next_gw_mult).fillna(1.0)
df['Avail'] = np.where(df['status'] == 'a', 1.0, np.where(df['status'] == 'd', 0.65, 0.0))

goal_pts = df['Pos'].map({'GKP': 6, 'DEF': 6, 'MID': 5, 'FWD': 4})
cs_pts = df['Pos'].map({'GKP': 4, 'DEF': 4, 'MID': 1, 'FWD': 0})

base_xpts = 2.0 + (df['xG_90'] * goal_pts) + (df['xA_90'] * 3.0) + ((df['CS_%'] / 100.0) * cs_pts) + df['xDefCon']
df['xPts'] = (base_xpts * df['GW_Mult'] * df['Avail']).round(2)

# --- FETCH USER TEAM ---
fpl_base = "https://" + "fantasy" + "." + "premierleague" + "." + "com/api/"
headers = {"User-Agent": "Mozilla/5.0"}
my_ids, bank_bal, manager_name = [], 0.0, ""

clean_id = team_id_input.strip()
if clean_id:
    if clean_id.isdigit():
        try:
            entry_res = requests.get(f"{fpl_base}entry/{int(clean_id)}/", headers=headers, timeout=8).json()
            manager_name = f"{entry_res.get('name', 'Squad')} ({entry_res.get('player_first_name', '')} {entry_res.get('player_last_name', '')})"
            # Latest available picks (GW 18 base squad to plan GW 19)
            fetch_gw = entry_res.get('current_event') or last_played_gw
            picks_res = requests.get(f"{fpl_base}entry/{int(clean_id)}/event/{fetch_gw}/picks/", headers=headers, timeout=8).json()
            my_ids = [p['element'] for p in picks_res['picks']]
            bank_bal = picks_res['entry_history']['bank'] / 10.0
            st.success(f"✅ Manager: **{manager_name}** | Base Squad: **GW {fetch_gw}** | Bank: **£{bank_bal}m** ➡️ Planning **GW {next_gw}**")
        except Exception:
            st.warning(f"⚠️ Team #{clean_id} load kora jayni (ID bhul hote pare ba API busy). General Best GW {next_gw} Squad dekhano holo.")
    else:
        st.error("⚠️ Doya kore sudhu numeric FPL Team ID dao (jemon: 116472).")
else:
    st.info(f"💡 Uporer ghore tomar **FPL Team ID** dile **GW {next_gw}**-er personal transfer plan dekhabe. Niche General Best AI Squad dekhano holo:")

# --- OPTIMIZER ---
df_opt = df.reset_index(drop=True).copy()
n = len(df_opt)
xpts = df_opt['xPts'].values
prices = df_opt['Price'].values

has_user_team = (len(my_ids) == 15)
if has_user_team:
    in_curr = df_opt['id'].isin(my_ids).astype(float).values
    total_budget = round(float(df_opt.loc[df_opt['id'].isin(my_ids), 'Price'].sum()) + bank_bal, 1)
else:
    in_curr = np.zeros(n)
    total_budget = 100.0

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

if has_user_team:
    rows.append(np.concatenate([in_curr, np.zeros(n)])); lb.append(15 - free_transfers); ub.append(15)

res = milp(c=c, integrality=integrality, bounds=bounds, constraints=LinearConstraint(np.array(rows), lb, ub))
df_opt['New_Squad'] = np.round(res.x[:n])
df_opt['Starting'] = np.round(res.x[n:])

# --- TABS ---
tab1, tab2, tab3, tab4 = st.tabs([f"🔄 GW {next_gw} AI Plan", "📊 xG / CS / DefCon", "💰 Price Changes", "🗓️ Fixture Tracker"])

with tab1:
    if has_user_team:
        st.subheader(f"AI Transfer Recommendation for GW {next_gw}")
        sold = df_opt[(df_opt['id'].isin(my_ids)) & (df_opt['New_Squad'] == 0)]
        bought = df_opt[(~df_opt['id'].isin(my_ids)) & (df_opt['New_Squad'] == 1)]
        if len(sold) == 0:
            st.success(f"✅ Tomar squad GW {next_gw}-er jonno already optimal! Transfer save (roll) kora best.")
        else:
            for (_, s_row), (_, b_row) in zip(sold.iterrows(), bought.iterrows()):
                gain = round(b_row['xPts'] - s_row['xPts'], 2)
                st.write(f"❌ **SELL:** {s_row['web_name']} ({s_row['Team']}, £{s_row['Price']}m, {s_row[f'GW{next_gw}_Fix']}) ➡️ ✅ **BUY:** {b_row['web_name']} ({b_row['Team']}, £{b_row['Price']}m, {b_row[f'GW{next_gw}_Fix']}) | **+{gain} xPts**")

    best_squad = df_opt[df_opt['New_Squad'] == 1].copy()
    best_squad['Role'] = np.where(best_squad['Starting'] == 1, '⭐ START', '🪑 BENCH')
    starters = best_squad[best_squad['Starting'] == 1].sort_values(by='xPts', ascending=False)
    cap_name, vc_name = starters.iloc[0]['web_name'], starters.iloc[1]['web_name']

    best_squad['Player'] = np.where(best_squad['web_name'] == cap_name, best_squad['web_name'] + ' (C)',
                           np.where(best_squad['web_name'] == vc_name, best_squad['web_name'] + ' (VC)', best_squad['web_name']))
    best_squad['Pos_Ord'] = best_squad['Pos'].map({'GKP': 1, 'DEF': 2, 'MID': 3, 'FWD': 4})
    best_squad = best_squad.sort_values(by=['Role', 'Pos_Ord', 'xPts'], ascending=[True, True, False])

    proj_pts = round(starters['xPts'].sum() + starters.iloc[0]['xPts'], 1)
    st.subheader(f"🏆 Optimal GW {next_gw} Lineup & Captaincy (Projected: {proj_pts} xPts)")
    st.dataframe(best_squad[['Role', 'Pos', 'Player', 'Team', f'GW{next_gw}_Fix', 'Price', 'xG_90', 'CS_%', 'xDefCon', 'xPts']], use_container_width=True, hide_index=True)

with tab2:
    st.subheader(f"📊 Player Metrics for GW {next_gw} (xG, CS%, DefCon)")
    pos_filter = st.selectbox("Filter Position", ["ALL", "GKP", "DEF", "MID", "FWD"])
    filtered_df = df if pos_filter == "ALL" else df[df['Pos'] == pos_filter]
    st.dataframe(
        filtered_df.sort_values(by='xPts', ascending=False)[['web_name', 'Team', 'Pos', f'GW{next_gw}_Fix', 'Price', 'xG_90', 'xA_90', 'CS_%', 'DefCon_90', 'xDefCon', 'xPts']].head(30),
        use_container_width=True, hide_index=True
    )

with tab3:
    st.subheader("💰 Live Price Rise & Fall Predictions")
    c1, c2 = st.columns(2)
    with c1:
        st.write("🔥 **Top Price Risers**")
        st.dataframe(df.sort_values(by='Net_Trans', ascending=False)[['web_name', 'Team', 'Price', 'Net_Trans', 'Price_Trend']].head(10), use_container_width=True, hide_index=True)
    with c2:
        st.write("❄️ **Top Price Fallers**")
        st.dataframe(df.sort_values(by='Net_Trans', ascending=True)[['web_name', 'Team', 'Price', 'Net_Trans', 'Price_Trend']].head(10), use_container_width=True, hide_index=True)

with tab4:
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
                row[f'GW{gw}'] = "BLANK (5)"; tot_fdr += 5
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
    st.dataframe(styled_fdr, use_container_width=True, hide_index=True)
