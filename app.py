import streamlit as st
import requests
import pandas as pd
import numpy as np
from scipy.optimize import milp, LinearConstraint, Bounds

st.set_page_config(page_title="FPL AI Model & Planner", page_icon="⚽", layout="wide")

st.title("⚽ FPL AI Model & Transfer Planner")
st.caption("Live xG, Clean Sheet %, DefCon Points, Price Change Predictor & AI Squad Optimizer")

# --- INPUT SECTION ---
col1, col2, col3 = st.columns([2, 1, 1])
with col1:
    team_id = st.number_input("Enter FPL Team ID", min_value=1, value=116472, step=1)
with col2:
    free_transfers = st.selectbox("Free Transfers", [1, 2, 3, 4, 5], index=0)
with col3:
    st.write("")
    st.write("")
    run_btn = st.button("🚀 Generate AI Plan", use_container_width=True)

# --- LOAD & CACHE BASE DATA (Fast for all users) ---
@st.cache_data(ttl=3600)
def load_fpl_data():
    domain_gh = "raw" + "." + "githubusercontent" + "." + "com"
    repo_gh = "/vaastav/Fantasy-Premier-League/master/data/"
    
    for season in ["2026-27/", "2025-26/"]:
        try:
            base_url = "https://" + domain_gh + repo_gh + season
            players = pd.read_csv(base_url + "players_raw.csv")
            teams = pd.read_csv(base_url + "teams.csv")
            fixtures = pd.read_csv(base_url + "fixtures.csv")
            return players, teams, fixtures, season[:-1]
        except Exception:
            continue
    return None, None, None, None

players, teams, fixtures, season_str = load_fpl_data()

if players is None:
    st.error("⚠️ FPL Data load kora jacche na. Kichukkhon por abar try koro.")
    st.stop()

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

# Next GW Fixtures & xPts
upcoming = fixtures[fixtures['finished'] == False].copy()
next_gw = int(upcoming['event'].min()) if len(upcoming) > 0 else 1

next_gw_mult = {}
for _, t in teams.iterrows():
    tid = t['id']
    gw_m = upcoming[(upcoming['event'] == next_gw) & ((upcoming['team_h'] == tid) | (upcoming['team_a'] == tid))]
    if len(gw_m) == 0:
        next_gw_mult[tid] = 0.0
    else:
        mult = 0.0
        for _, m in gw_m.iterrows():
            diff = m['team_h_difficulty'] if m['team_h'] == tid else m['team_a_difficulty']
            mult += (1.35 - (diff * 0.12))
        next_gw_mult[tid] = mult

df['GW_Mult'] = df['team'].map(next_gw_mult).fillna(1.0)
df['Avail'] = np.where(df['status'] == 'a', 1.0, np.where(df['status'] == 'd', 0.65, 0.0))

goal_pts = df['Pos'].map({'GKP': 6, 'DEF': 6, 'MID': 5, 'FWD': 4})
cs_pts = df['Pos'].map({'GKP': 4, 'DEF': 4, 'MID': 1, 'FWD': 0})

base_xpts = 2.0 + (df['xG_90'] * goal_pts) + (df['xA_90'] * 3.0) + ((df['CS_%'] / 100.0) * cs_pts) + df['xDefCon']
df['xPts'] = (base_xpts * df['GW_Mult'] * df['Avail']).round(2)

# --- FETCH USER TEAM ---
fpl_base = "https://" + "fantasy" + "." + "premierleague" + "." + "com/api/"
headers = {"User-Agent": "Mozilla/5.0"}
my_ids, bank_bal, manager_name = [], 0.0, f"Team #{team_id}"

try:
    entry_res = requests.get(f"{fpl_base}entry/{int(team_id)}/", headers=headers, timeout=8).json()
    manager_name = f"{entry_res.get('name', 'Squad')} ({entry_res.get('player_first_name', '')} {entry_res.get('player_last_name', '')})"
    curr_event = entry_res.get('current_event') or max(next_gw - 1, 1)
    picks_res = requests.get(f"{fpl_base}entry/{int(team_id)}/event/{curr_event}/picks/", headers=headers, timeout=8).json()
    my_ids = [p['element'] for p in picks_res['picks']]
    bank_bal = picks_res['entry_history']['bank'] / 10.0
    st.success(f"✅ Manager: **{manager_name}** | Bank: **£{bank_bal}m** | Target: **GW {next_gw}**")
except Exception:
    st.warning(f"⚠️ Team #{team_id} load kora jayni (ID bhul hote pare ba FPL API busy). General Best AI Squad dekhano holo.")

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

# --- TABS FOR CLEAN MOBILE UI ---
tab1, tab2, tab3, tab4 = st.tabs(["🔄 AI Plan & Lineup", "📊 xG / CS / DefCon", "💰 Price Changes", "🗓️ Fixture Tracker"])

with tab1:
    if has_user_team:
        st.subheader(f"AI Transfer Recommendation (GW {next_gw})")
        sold = df_opt[(df_opt['id'].isin(my_ids)) & (df_opt['New_Squad'] == 0)]
        bought = df_opt[(~df_opt['id'].isin(my_ids)) & (df_opt['New_Squad'] == 1)]
        if len(sold) == 0:
            st.info("✅ Tomar team already optimal! Ei GW-te transfer save (roll) kora best.")
        else:
            for (_, s_row), (_, b_row) in zip(sold.iterrows(), bought.iterrows()):
                gain = round(b_row['xPts'] - s_row['xPts'], 2)
                st.write(f"❌ **SELL:** {s_row['web_name']} ({s_row['Team']}, £{s_row['Price']}m) ➡️ ✅ **BUY:** {b_row['web_name']} ({b_row['Team']}, £{b_row['Price']}m) | **+{gain} xPts**")

    best_squad = df_opt[df_opt['New_Squad'] == 1].copy()
    best_squad['Role'] = np.where(best_squad['Starting'] == 1, '⭐ START', '🪑 BENCH')
    starters = best_squad[best_squad['Starting'] == 1].sort_values(by='xPts', ascending=False)
    cap_name, vc_name = starters.iloc[0]['web_name'], starters.iloc[1]['web_name']

    best_squad['Player'] = np.where(best_squad['web_name'] == cap_name, best_squad['web_name'] + ' (C)',
                           np.where(best_squad['web_name'] == vc_name, best_squad['web_name'] + ' (VC)', best_squad['web_name']))
    best_squad['Pos_Ord'] = best_squad['Pos'].map({'GKP': 1, 'DEF': 2, 'MID': 3, 'FWD': 4})
    best_squad = best_squad.sort_values(by=['Role', 'Pos_Ord', 'xPts'], ascending=[True, True, False])

    proj_pts = round(starters['xPts'].sum() + starters.iloc[0]['xPts'], 1)
    st.subheader(f"🏆 Optimal Starting XI & Bench (Projected: {proj_pts} xPts)")
    st.dataframe(best_squad[['Role', 'Pos', 'Player', 'Team', 'Price', 'xG_90', 'CS_%', 'xDefCon', 'xPts']], use_container_width=True, hide_index=True)

with tab2:
    st.subheader("📊 Player Expected Metrics (xG, CS%, DefCon)")
    pos_filter = st.selectbox("Filter Position", ["ALL", "GKP", "DEF", "MID", "FWD"])
    filtered_df = df if pos_filter == "ALL" else df[df['Pos'] == pos_filter]
    st.dataframe(
        filtered_df.sort_values(by='xPts', ascending=False)[['web_name', 'Team', 'Pos', 'Price', 'xG_90', 'xA_90', 'CS_%', 'DefCon_90', 'xDefCon', 'xPts']].head(30),
        use_container_width=True, hide_index=True
    )

with tab3:
    st.subheader("💰 Price Rise & Fall Predictions")
    c1, c2 = st.columns(2)
    with c1:
        st.write("🔥 **Top Price Risers**")
        st.dataframe(df.sort_values(by='Net_Trans', ascending=False)[['web_name', 'Team', 'Price', 'Net_Trans', 'Price_Trend']].head(10), use_container_width=True, hide_index=True)
    with c2:
        st.write("❄️ **Top Price Fallers**")
        st.dataframe(df.sort_values(by='Net_Trans', ascending=True)[['web_name', 'Team', 'Price', 'Net_Trans', 'Price_Trend']].head(10), use_container_width=True, hide_index=True)

with tab4:
    st.subheader(f"🗓️ Next 5 GW Fixture Tracker (GW{next_gw} - GW{next_gw+4})")
    target_gws = list(range(next_gw, next_gw + 5))
    tracker_rows = []
    for _, t in teams.iterrows():
        tid, tname = t['id'], t['short_name']
        row = {'Team': tname}
        tot_fdr, cnt = 0, 0
        for gw in target_gws:
            m_list = upcoming[(upcoming['event'] == gw) & ((upcoming['team_h'] == tid) | (upcoming['team_a'] == tid))]
            if len(m_list) == 0:
                row[f'GW{gw}'] = "BLANK"; tot_fdr += 5
            else:
                s = []
                for _, m in m_list.iterrows():
                    opp = team_map[m['team_a']] if m['team_h'] == tid else team_map[m['team_h']]
                    ha = "H" if m['team_h'] == tid else "A"
                    fdr = m['team_h_difficulty'] if m['team_h'] == tid else m['team_a_difficulty']
                    s.append(f"{opp}({ha})-{fdr}"); tot_fdr += fdr; cnt += 1
                row[f'GW{gw}'] = "/".join(s)
        row['Avg_FDR'] = round(tot_fdr / max(cnt, 1), 2)
        tracker_rows.append(row)
    st.dataframe(pd.DataFrame(tracker_rows).sort_values(by='Avg_FDR'), use_container_width=True, hide_index=True)
