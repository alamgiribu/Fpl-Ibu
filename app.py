import streamlit as st
import streamlit.components.v1 as components
import requests
import pandas as pd
import numpy as np
from scipy.optimize import milp, LinearConstraint, Bounds

st.set_page_config(page_title="FPL AI Hub & Planner", page_icon="⚽", layout="wide")

# --- CUSTOM FPL CSS FOR MODERN MOBILE-FRIENDLY DESIGN ---
st.markdown("""
<style>
    .block-container { padding-top: 1.2rem; padding-bottom: 2rem; }
    .metric-card {
        background: #1e1e2f; border-left: 4px solid #00ff87;
        padding: 12px 15px; border-radius: 10px; color: white; margin-bottom: 10px;
    }
    .metric-title { font-size: 12px; color: #a0a0b8; text-transform: uppercase; }
    .metric-val { font-size: 20px; font-weight: 800; color: #ffffff; }
    .transfer-box {
        background: #16213e; border: 1px solid #00ff87; padding: 12px 16px;
        border-radius: 10px; margin-bottom: 8px; color: #ffffff; font-size: 15px;
    }
</style>
""", unsafe_allow_html=True)

# --- 1. LOAD LIVE OFFICIAL FPL API DATA ---
@st.cache_data(ttl=600)
def load_live_fpl():
    fpl_base = "https://" + "fantasy" + "." + "premierleague" + "." + "com/api/"
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
        "Accept": "application/json"
    }
    try:
        bs = requests.get(fpl_base + "bootstrap-static/", headers=headers, timeout=12).json()
        fx = requests.get(fpl_base + "fixtures/", headers=headers, timeout=12).json()
        return pd.DataFrame(bs['elements']), pd.DataFrame(bs['teams']), pd.DataFrame(bs['events']), pd.DataFrame(fx), "Official FPL Live API"
    except Exception:
        domain_gh = "raw" + "." + "githubusercontent" + "." + "com"
        base_url = "https://" + domain_gh + "/vaastav/Fantasy-Premier-League/master/data/2026-27/"
        return pd.read_csv(base_url + "players_raw.csv"), pd.read_csv(base_url + "teams.csv"), pd.DataFrame(), pd.read_csv(base_url + "fixtures.csv"), "Backup Mirror"

players, teams, events, fixtures, data_source = load_live_fpl()

# --- 2. DETECT NEXT GW & DEADLINE ---
next_gw, last_played_gw, deadline_iso = 19, 18, ""
if not events.empty and 'is_next' in events.columns:
    next_ev = events[events['is_next'] == True]
    curr_ev = events[events['is_current'] == True]
    if not next_ev.empty:
        next_gw = int(next_ev.iloc[0]['id'])
        deadline_iso = str(next_ev.iloc[0]['deadline_time'])
    last_played_gw = int(curr_ev.iloc[0]['id']) if not curr_ev.empty else max(next_gw - 1, 1)
else:
    up_tmp = fixtures[fixtures['finished'] == False]
    if not up_tmp.empty:
        next_gw = int(up_tmp['event'].min())
        last_played_gw = max(next_gw - 1, 1)

# --- HEADER & LIVE COUNTDOWN ---
st.title(f"⚽ FPL AI Hub — GW {next_gw}")
st.caption(f"🟢 {data_source} | All {len(players)} Players | xG, CS%, DefCon & AI Optimizer")

if deadline_iso:
    components.html(f"""
    <div style="background: linear-gradient(135deg, #37003c 0%, #5a0063 60%, #00ff87 140%); padding: 14px 18px; border-radius: 12px; font-family: sans-serif; display: flex; justify-content: space-between; align-items: center; flex-wrap: wrap; box-shadow: 0 4px 12px rgba(0,0,0,0.2);">
        <div>
            <div style="font-size: 12px; color: #00ff87; font-weight: 700; letter-spacing: 1px;">NEXT DEADLINE</div>
            <div style="font-size: 18px; font-weight: 800; color: #ffffff;">GAMEWEEK {next_gw}</div>
        </div>
        <div id="fpl-timer" style="font-size: 20px; font-weight: 900; color: #37003c; background: #ffffff; padding: 8px 14px; border-radius: 8px; font-variant-numeric: tabular-nums;">Loading...</div>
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
    """, height=82)

# --- 3. PROCESS ALL PLAYERS METRICS ---
team_map = dict(zip(teams['id'], teams['short_name']))
pos_map = {1: 'GKP', 2: 'DEF', 3: 'MID', 4: 'FWD'}

df = players.copy()
df['Team'] = df['team'].map(team_map)
df['Pos'] = df['element_type'].map(pos_map)
df['Price'] = (df['now_cost'] / 10.0).round(1)
df['Full_Name'] = df['first_name'] + " " + df['second_name']

num_cols = ['minutes', 'total_points', 'form', 'points_per_game', 'expected_goals', 'expected_assists',
            'expected_goals_conceded', 'clearances_blocks_interceptions', 'tackles', 'recoveries',
            'transfers_in_event', 'transfers_out_event', 'bonus', 'bps', 'ict_index']
for col in num_cols:
    df[col] = pd.to_numeric(df[col], errors='coerce').fillna(0) if col in df.columns else 0
df['Own_%'] = pd.to_numeric(df['selected_by_percent'], errors='coerce').fillna(0.0)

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

# Price Changes
df['Net_Trans'] = (df['transfers_in_event'] - df['transfers_out_event']).astype(int)
df['Price_Delta'] = ((df['Net_Trans'] / (np.maximum(df['Own_%'], 0.1) * 100000)) * 100).round(1)
df['Price_Trend'] = np.where(df['Price_Delta'] >= 80, "🔥 High Rise",
                    np.where(df['Price_Delta'] >= 40, "📈 Rising",
                    np.where(df['Price_Delta'] <= -80, "❄️ High Fall",
                    np.where(df['Price_Delta'] <= -40, "📉 Falling", "➖ Stable"))))

# Next GW Fixtures & xPts
upcoming = fixtures[fixtures['finished'] == False].copy()
next_gw_mult, next_gw_opp = {}, {}
for _, t in teams.iterrows():
    tid = t['id']
    gw_m = upcoming[(upcoming['event'] == next_gw) & ((upcoming['team_h'] == tid) | (upcoming['team_a'] == tid))]
    if len(gw_m) == 0:
        next_gw_mult[tid], next_gw_opp[tid] = 0.0, "BLANK"
    else:
        mult, opps = 0.0, []
        for _, m in gw_m.iterrows():
            is_h = (m['team_h'] == tid)
            opp = team_map[m['team_a']] if is_h else team_map[m['team_h']]
            diff = m['team_h_difficulty'] if is_h else m['team_a_difficulty']
            mult += (1.35 - (diff * 0.12))
            opps.append(f"{opp}({'H' if is_h else 'A'})")
        next_gw_mult[tid], next_gw_opp[tid] = mult, "/".join(opps)

df[f'GW{next_gw}'] = df['team'].map(next_gw_opp).fillna("-")
df['GW_Mult'] = df['team'].map(next_gw_mult).fillna(1.0)
df['Avail'] = np.where(df['status'] == 'a', 1.0, np.where(df['status'] == 'd', 0.65, 0.0))

goal_pts = df['Pos'].map({'GKP': 6, 'DEF': 6, 'MID': 5, 'FWD': 4})
cs_pts = df['Pos'].map({'GKP': 4, 'DEF': 4, 'MID': 1, 'FWD': 0})
base_xpts = 2.0 + (df['xG_90'] * goal_pts) + (df['xA_90'] * 3.0) + ((df['CS_%'] / 100.0) * cs_pts) + df['xDefCon']
df['xPts'] = (base_xpts * df['GW_Mult'] * df['Avail']).round(2)

# --- 4. INPUT SECTION (BLANK BY DEFAULT) ---
c1, c2, c3 = st.columns([2, 1, 1])
with c1:
    team_id_input = st.text_input("Enter FPL Team ID", value="", placeholder="e.g. 116472")
with c2:
    free_transfers = st.selectbox("Free Transfers", [1, 2, 3, 4, 5], index=0)
with c3:
    st.write("")
    st.write("")
    st.button(f"🚀 Plan GW {next_gw}", use_container_width=True)

fpl_base = "https://" + "fantasy" + "." + "premierleague" + "." + "com/api/"
headers = {"User-Agent": "Mozilla/5.0"}
my_ids, bank_bal, manager_name = [], 0.0, ""

clean_id = team_id_input.strip()
if clean_id:
    if clean_id.isdigit():
        try:
            entry_res = requests.get(f"{fpl_base}entry/{int(clean_id)}/", headers=headers, timeout=8).json()
            manager_name = f"{entry_res.get('name', 'Squad')} ({entry_res.get('player_first_name', '')} {entry_res.get('player_last_name', '')})"
            # Try next_gw first (works right after deadline), else fallback to last_played_gw (GW 18)
            loaded_gw = last_played_gw
            for try_gw in [next_gw, last_played_gw]:
                r = requests.get(f"{fpl_base}entry/{int(clean_id)}/event/{try_gw}/picks/", headers=headers, timeout=8)
                if r.status_code == 200:
                    picks_res = r.json()
                    my_ids = [p['element'] for p in picks_res['picks']]
                    bank_bal = picks_res['entry_history']['bank'] / 10.0
                    loaded_gw = try_gw
                    break
            if len(my_ids) == 15:
                k1, k2, k3 = st.columns(3)
                k1.markdown(f"<div class='metric-card'><div class='metric-title'>Manager</div><div class='metric-val'>{manager_name}</div></div>", unsafe_allow_html=True)
                k2.markdown(f"<div class='metric-card'><div class='metric-title'>Loaded Squad</div><div class='metric-val'>GW {loaded_gw} Base Squad</div></div>", unsafe_allow_html=True)
                k3.markdown(f"<div class='metric-card'><div class='metric-title'>Bank Balance</div><div class='metric-val'>£{bank_bal}m</div></div>", unsafe_allow_html=True)

                # --- GW 18 -> GW 19 MANUAL TRANSFER SYNC (Because FPL hides GW19 transfers before deadline) ---
                if loaded_gw < next_gw:
                    with st.expander(f"⚡ Already made GW {next_gw} transfers on FPL? Sync them here (Optional)"):
                        st.caption(f"FPL API privacy rule-er karone GW {next_gw} deadline-er aage hidden transfer public hoy na. Tumi already transfer kore thakle ekhane select koro:")
                        curr_squad_df = df[df['id'].isin(my_ids)].copy()
                        curr_squad_df['Label'] = curr_squad_df['web_name'] + " (" + curr_squad_df['Team'] + " - £" + curr_squad_df['Price'].astype(str) + "m)"
                        other_df = df[~df['id'].isin(my_ids)].sort_values(by='xPts', ascending=False).copy()
                        other_df['Label'] = other_df['web_name'] + " (" + other_df['Team'] + " - £" + other_df['Price'].astype(str) + "m)"

                        sc1, sc2 = st.columns(2)
                        with sc1:
                            sold_labels = st.multiselect("Players You Sold:", curr_squad_df['Label'].tolist())
                        with sc2:
                            bought_labels = st.multiselect("Players You Bought:", other_df['Label'].tolist())

                        if sold_labels or bought_labels:
                            sold_ids = curr_squad_df[curr_squad_df['Label'].isin(sold_labels)]['id'].tolist()
                            bought_ids = other_df[other_df['Label'].isin(bought_labels)]['id'].tolist()
                            if len(sold_ids) == len(bought_ids):
                                my_ids = [i for i in my_ids if i not in sold_ids] + bought_ids
                                price_diff = df[df['id'].isin(sold_ids)]['Price'].sum() - df[df['id'].isin(bought_ids)]['Price'].sum()
                                bank_bal = round(bank_bal + price_diff, 1)
                                st.success(f"✅ Synced! Updated GW {next_gw} Squad & Bank (£{bank_bal}m)")
                            else:
                                st.warning("⚠️ Jotojon Sell korecho, thik totojon Buy select koro.")
        except Exception:
            st.warning(f"⚠️ Team #{clean_id} load kora jayni. Niche General Best GW {next_gw} Squad dekhano holo.")
    else:
        st.error("⚠️ Sudhu numeric FPL Team ID dao (jemon: 116472).")
else:
    st.info(f"💡 Uporer ghore tomar **FPL Team ID** dile **GW {next_gw}**-er personal plan dekhabe. Niche General Best AI Squad dekhano holo:")

# --- 5. AI OPTIMIZER ---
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

# --- FUNCTION TO RENDER FPL PITCH VIEW ---
def render_fpl_pitch(squad_df, title_text):
    starters = squad_df[squad_df['Starting'] == 1].sort_values(by='xPts', ascending=False)
    bench = squad_df[squad_df['Starting'] == 0].copy()
    bench['Pos_Ord'] = bench['Pos'].map({'GKP': 1, 'DEF': 2, 'MID': 3, 'FWD': 4})
    bench = bench.sort_values(by=['Pos_Ord', 'xPts'], ascending=[True, False])

    cap_id = starters.iloc[0]['id']
    vc_id = starters.iloc[1]['id']
    proj_pts = round(starters['xPts'].sum() + starters.iloc[0]['xPts'], 1)

    def make_row_html(pos_df):
        cards = ""
        for _, p in pos_df.iterrows():
            badge = ""
            if p['id'] == cap_id:
                badge = "<span style='background:#00ff87;color:#000;padding:1px 5px;border-radius:4px;font-weight:900;font-size:10px;margin-left:3px;'>C</span>"
            elif p['id'] == vc_id:
                badge = "<span style='background:#ffe659;color:#000;padding:1px 5px;border-radius:4px;font-weight:900;font-size:10px;margin-left:3px;'>VC</span>"

            cards += f"""
            <div style="background: rgba(255,255,255,0.95); color: #111; border-radius: 8px; width: 92px; text-align: center; box-shadow: 0 3px 6px rgba(0,0,0,0.3); overflow: hidden; margin: 4px;">
                <div style="background: #37003c; color: #00ff87; font-size: 10px; font-weight: 700; padding: 2px 4px;">{p['Team']} • £{p['Price']}m</div>
                <div style="font-size: 12px; font-weight: 800; padding: 4px 2px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis;">{p['web_name']}{badge}</div>
                <div style="background: #e9ecef; font-size: 10px; font-weight: 700; color: #333; padding: 2px;">{p[f'GW{next_gw}']}</div>
                <div style="background: #00ff87; color: #000; font-size: 11px; font-weight: 900; padding: 2px;">{p['xPts']} xPts</div>
            </div>
            """
        return f"<div style='display:flex; justify-content:center; flex-wrap:wrap; margin: 6px 0;'>{cards}</div>"

    gkp_html = make_row_html(starters[starters['Pos'] == 'GKP'])
    def_html = make_row_html(starters[starters['Pos'] == 'DEF'])
    mid_html = make_row_html(starters[starters['Pos'] == 'MID'])
    fwd_html = make_row_html(starters[starters['Pos'] == 'FWD'])
    bench_html = make_row_html(bench)

    st.subheader(f"{title_text} (Projected: {proj_pts} xPts)")
    components.html(f"""
    <div style="font-family: sans-serif;">
        <div style="background: linear-gradient(180deg, #1b7a3d 0%, #23964c 50%, #1b7a3d 100%); border: 2px solid rgba(255,255,255,0.5); border-radius: 14px; padding: 12px 6px; position: relative;">
            {gkp_html}
            {def_html}
            {mid_html}
            {fwd_html}
        </div>
        <div style="background: #1e1e2f; border-radius: 12px; padding: 8px; margin-top: 10px; border: 1px solid #333;">
            <div style="color: #a0a0b8; font-size: 11px; font-weight: 800; text-align: center; letter-spacing: 1px; margin-bottom: 4px;">SUBSTITUTES (BENCH)</div>
            {bench_html}
        </div>
    </div>
    """, height=560)

# --- 6. NAVIGATION TABS ---
tab1, tab2, tab3, tab4 = st.tabs([f"⚽ GW {next_gw} Pitch & Plan", "📋 All Players Database", "💰 Price Changes", "🗓️ Fixture Tracker"])

with tab1:
    if has_user_team:
        st.subheader(f"🔄 AI Transfer Plan for GW {next_gw}")
        sold = df_opt[(df_opt['id'].isin(my_ids)) & (df_opt['New_Squad'] == 0)]
        bought = df_opt[(~df_opt['id'].isin(my_ids)) & (df_opt['New_Squad'] == 1)]
        if len(sold) == 0:
            st.success(f"✅ Tomar squad GW {next_gw}-er jonno already optimal! Transfer save (roll) kora best.")
        else:
            for (_, s_row), (_, b_row) in zip(sold.iterrows(), bought.iterrows()):
                gain = round(b_row['xPts'] - s_row['xPts'], 2)
                st.markdown(f"""
                <div class="transfer-box">
                    ❌ <b>SELL:</b> {s_row['web_name']} ({s_row['Team']}, £{s_row['Price']}m, {s_row[f'GW{next_gw}']}) &nbsp;➡️&nbsp;
                    ✅ <b>BUY:</b> {b_row['web_name']} ({b_row['Team']}, £{b_row['Price']}m, {b_row[f'GW{next_gw}']}) &nbsp;|&nbsp;
                    <span style="color:#00ff87; font-weight:800;">+{gain} xPts</span>
                </div>
                """, unsafe_allow_html=True)

    best_squad = df_opt[df_opt['New_Squad'] == 1].copy()
    render_fpl_pitch(best_squad, f"🏆 Optimal GW {next_gw} Lineup")

with tab2:
    st.subheader(f"📋 All FPL Players Data ({len(df)} Players)")
    f1, f2, f3, f4 = st.columns([2, 1, 1, 1])
    with f1:
        search_q = st.text_input("🔍 Search Player Name", placeholder="e.g. Salah, Haaland, Palmer...")
    with f2:
        pos_filter = st.selectbox("Position", ["ALL", "GKP", "DEF", "MID", "FWD"])
    with f3:
        team_filter = st.selectbox("Team", ["ALL"] + sorted(df['Team'].dropna().unique().tolist()))
    with f4:
        max_price = st.number_input("Max Price (£m)", min_value=3.5, max_value=16.0, value=16.0, step=0.5)

    view_df = df.copy()
    if search_q.strip():
        view_df = view_df[view_df['Full_Name'].str.contains(search_q.strip(), case=False, na=False) | view_df['web_name'].str.contains(search_q.strip(), case=False, na=False)]
    if pos_filter != "ALL":
        view_df = view_df[view_df['Pos'] == pos_filter]
    if team_filter != "ALL":
        view_df = view_df[view_df['Team'] == team_filter]
    view_df = view_df[view_df['Price'] <= max_price].sort_values(by='xPts', ascending=False)

    st.caption(f"Showing **{len(view_df)}** players (Sorted by GW {next_gw} Expected Points)")
    display_cols = ['web_name', 'Team', 'Pos', f'GW{next_gw}', 'Price', 'Own_%', 'total_points', 'form', 'minutes', 'xG_90', 'xA_90', 'CS_%', 'DefCon_90', 'xDefCon', 'Price_Trend', 'xPts']
    st.dataframe(view_df[display_cols], use_container_width=True, hide_index=True, height=520)

with tab3:
    st.subheader("💰 Live Price Rise & Fall Predictions (All Players)")
    c1, c2 = st.columns(2)
    with c1:
        st.write("🔥 **Top 15 Price Risers**")
        st.dataframe(df.sort_values(by='Net_Trans', ascending=False)[['web_name', 'Team', 'Pos', 'Price', 'Own_%', 'Net_Trans', 'Price_Trend']].head(15), use_container_width=True, hide_index=True)
    with c2:
        st.write("❄️ **Top 15 Price Fallers**")
        st.dataframe(df.sort_values(by='Net_Trans', ascending=True)[['web_name', 'Team', 'Pos', 'Price', 'Own_%', 'Net_Trans', 'Price_Trend']].head(15), use_container_width=True, hide_index=True)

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
