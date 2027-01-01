import json
import streamlit as st
import streamlit.components.v1 as components
import requests
import pandas as pd
import numpy as np
from scipy.optimize import milp, LinearConstraint, Bounds

st.set_page_config(page_title="FPL AI Hub & Live Rank", page_icon="⚽", layout="wide")

# --- CUSTOM MODERN FPL STYLING ---
st.markdown("""
<style>
    .block-container { padding-top: 1rem; padding-bottom: 2rem; }
    .kpi-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(150px, 1fr)); gap: 10px; margin: 10px 0; }
    .kpi-card {
        background: #1a1a2e; border-left: 4px solid #00ff87;
        padding: 12px 14px; border-radius: 10px; color: #ffffff;
        box-shadow: 0 3px 8px rgba(0,0,0,0.2);
    }
    .kpi-label { font-size: 11px; color: #a0a0b8; text-transform: uppercase; letter-spacing: 0.5px; }
    .kpi-value { font-size: 18px; font-weight: 800; color: #ffffff; margin-top: 2px; }
    .kpi-sub { font-size: 12px; font-weight: 700; margin-top: 2px; }
    .transfer-box {
        background: #16213e; border: 1px solid #00ff87; padding: 12px 16px;
        border-radius: 10px; margin-bottom: 8px; color: #ffffff; font-size: 14px;
    }
</style>
""", unsafe_allow_html=True)

# --- 1. LOAD LIVE OFFICIAL FPL API DATA ---
@st.cache_data(ttl=300)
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

# --- 2. DETECT NEXT GW, CURRENT GW & DEADLINE ---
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

# --- HEADER & LIVE COUNTDOWN ---
st.title(f"⚽ FPL AI Hub & Live Rank — GW {next_gw}")
st.caption(f"🟢 {data_source} | All {len(players)} Players | Smart Free Hit Revert, Live Rank, Instant Search, xG, xA, CS%, DefCon & AI Optimizer")

if deadline_iso:
    components.html(f"""
    <div style="background: linear-gradient(135deg, #37003c 0%, #5a0063 60%, #00ff87 140%); padding: 14px 18px; border-radius: 12px; font-family: sans-serif; display: flex; justify-content: space-between; align-items: center; flex-wrap: wrap; box-shadow: 0 4px 12px rgba(0,0,0,0.25);">
        <div>
            <div style="font-size: 11px; color: #00ff87; font-weight: 800; letter-spacing: 1px;">NEXT DEADLINE</div>
            <div style="font-size: 18px; font-weight: 900; color: #ffffff;">GAMEWEEK {next_gw}</div>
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
    """, height=80)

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
    st.button(f"🚀 Load & Plan GW {next_gw}", use_container_width=True)

fpl_base = "https://" + "fantasy" + "." + "premierleague" + "." + "com/api/"
headers = {"User-Agent": "Mozilla/5.0"}
my_ids, bank_bal, manager_name = [], 0.0, ""
user_picks_raw = []
fh_reverted_note = ""

clean_id = team_id_input.strip()
if clean_id:
    if clean_id.isdigit():
        try:
            entry_res = requests.get(f"{fpl_base}entry/{int(clean_id)}/", headers=headers, timeout=8).json()
            manager_name = f"{entry_res.get('name', 'Squad')} ({entry_res.get('player_first_name', '')} {entry_res.get('player_last_name', '')})"
            overall_pts = entry_res.get('summary_overall_points', 0)
            overall_rank = entry_res.get('summary_overall_rank', 0)
            gw_pts_summary = entry_res.get('summary_event_points', 0)
            gw_rank = entry_res.get('summary_event_rank', 0)

            # Fetch latest active picks (GW 19 after deadline, GW 18 before deadline)
            loaded_gw = curr_gw
            picks_res = None
            for try_gw in [next_gw, curr_gw]:
                r = requests.get(f"{fpl_base}entry/{int(clean_id)}/event/{try_gw}/picks/", headers=headers, timeout=8)
                if r.status_code == 200:
                    picks_res = r.json()
                    user_picks_raw = picks_res['picks']
                    my_ids = [p['element'] for p in user_picks_raw]
                    bank_bal = picks_res['entry_history']['bank'] / 10.0
                    loaded_gw = try_gw
                    break

            # --- SMART FREE HIT CHECK & AUTO-REVERT TO PREVIOUS GW SQUAD ---
            active_chip = picks_res.get('active_chip') if picks_res else None
            if active_chip == 'freehit' and loaded_gw < next_gw and loaded_gw > 1:
                prev_gw = loaded_gw - 1
                prev_r = requests.get(f"{fpl_base}entry/{int(clean_id)}/event/{prev_gw}/picks/", headers=headers, timeout=8)
                if prev_r.status_code == 200:
                    prev_picks_res = prev_r.json()
                    my_ids = [p['element'] for p in prev_picks_res['picks']]
                    bank_bal = prev_picks_res['entry_history']['bank'] / 10.0
                    fh_reverted_note = f"GW {prev_gw} Squad (GW {loaded_gw} Free Hit Reverted)"
                    st.info(f"🃏 **Free Hit Detected in GW {loaded_gw}!** FPL-er rule onujayi GW {next_gw}-er jonno automatic **GW {prev_gw}-er squad & £{bank_bal}m bank** load kora hoyeche.")

            # Live GW Points & Live Rank Calculation
            live_gw_pts = gw_pts_summary
            prev_rank = overall_rank
            try:
                live_res = requests.get(f"{fpl_base}event/{loaded_gw}/live/", headers=headers, timeout=8).json()
                live_pts_map = {el['id']: el['stats']['total_points'] for el in live_res['elements']}
                hit_cost = picks_res['entry_history'].get('event_transfers_cost', 0)
                calc_live = sum(live_pts_map.get(p['element'], 0) * p['multiplier'] for p in user_picks_raw) - hit_cost
                if calc_live > 0 or loaded_gw == next_gw:
                    live_gw_pts = calc_live

                hist_res = requests.get(f"{fpl_base}entry/{int(clean_id)}/history/", headers=headers, timeout=8).json()
                past_gws = hist_res.get('current', [])
                if len(past_gws) >= 2:
                    prev_rank = past_gws[-2].get('overall_rank', overall_rank)
            except Exception:
                pass

            rank_diff = prev_rank - overall_rank
            if rank_diff > 0:
                arrow = f"<span style='color:#00ff87;'>▲ +{rank_diff:,} (Green Arrow)</span>"
            elif rank_diff < 0:
                arrow = f"<span style='color:#ff2882;'>▼ -{abs(rank_diff):,} (Red Arrow)</span>"
            else:
                arrow = "<span style='color:#ffe659;'>➖ 0 (No Change)</span>"

            squad_badge_text = fh_reverted_note if fh_reverted_note else f"GW {loaded_gw} Base Squad"

            # LIVE RANK & KPI DASHBOARD
            st.markdown(f"""
            <div class="kpi-grid">
                <div class="kpi-card">
                    <div class="kpi-label">Manager</div>
                    <div class="kpi-value" style="font-size:15px;">{manager_name}</div>
                    <div class="kpi-sub" style="color:#00ff87;">Bank: £{bank_bal}m</div>
                </div>
                <div class="kpi-card">
                    <div class="kpi-label">Live Overall Rank</div>
                    <div class="kpi-value">{overall_rank:,}</div>
                    <div class="kpi-sub">{arrow}</div>
                </div>
                <div class="kpi-card">
                    <div class="kpi-label">GW {loaded_gw} Live Points</div>
                    <div class="kpi-value">{live_gw_pts} pts <span style="font-size:12px;color:#a0a0b8;">(Avg: {avg_gw_score})</span></div>
                    <div class="kpi-sub" style="color:#00ff87;">GW Rank: {gw_rank:,}</div>
                </div>
                <div class="kpi-card">
                    <div class="kpi-label">Total Season Points</div>
                    <div class="kpi-value">{overall_pts:,}</div>
                    <div class="kpi-sub" style="color:#ffe659;">{squad_badge_text}</div>
                </div>
            </div>
            """, unsafe_allow_html=True)

            # GW 19 TRANSFER SYNC (Before deadline, FPL hides GW 19 transfers in public API)
            if loaded_gw < next_gw and len(my_ids) == 15:
                with st.expander(f"⚡ Sync Your GW {next_gw} Transfers (Tap here if you already made transfers on FPL)"):
                    st.caption(f"FPL official API deadline-er aage unpublished GW {next_gw} transfer public kore na. Tumi already transfer kore thakle niche select koro:")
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
                            st.success(f"✅ Synced! GW {next_gw} Squad & Bank (£{bank_bal}m) updated.")
                        else:
                            st.warning("⚠️ Jotojon Sell korecho, thik totojon Buy select koro.")
        except Exception:
            st.warning(f"⚠️ Team #{clean_id} load kora jayni (ID check koro). General Best GW {next_gw} Squad dekhano holo.")
    else:
        st.error("⚠️ Sudhu numeric FPL Team ID dao (jemon: 116472).")
else:
    st.info(f"💡 Uporer ghore tomar **FPL Team ID** dile **Live Rank** ebong **GW {next_gw}**-er personal plan dekhabe.")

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

# --- HELPER: RENDER FPL PITCH VIEW ---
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
            <div style="background: rgba(255,255,255,0.96); color: #111; border-radius: 8px; width: 92px; text-align: center; box-shadow: 0 3px 6px rgba(0,0,0,0.35); overflow: hidden; margin: 4px;">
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
        <div style="background: linear-gradient(180deg, #1b7a3d 0%, #23964c 50%, #1b7a3d 100%); border: 2px solid rgba(255,255,255,0.5); border-radius: 14px; padding: 12px 6px;">
            {gkp_html}
            {def_html}
            {mid_html}
            {fwd_html}
        </div>
        <div style="background: #1a1a2e; border-radius: 12px; padding: 8px; margin-top: 10px; border: 1px solid #333;">
            <div style="color: #a0a0b8; font-size: 11px; font-weight: 800; text-align: center; letter-spacing: 1px; margin-bottom: 4px;">SUBSTITUTES (BENCH)</div>
            {bench_html}
        </div>
    </div>
    """, height=560)

# --- 6. NAVIGATION TABS ---
tab1, tab2, tab3, tab4 = st.tabs([f"⚽ GW {next_gw} Pitch & Plan", "📋 All Players (Live Search)", "💰 Price Changes", "🗓️ Fixture Tracker"])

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
    st.subheader(f"📋 All {len(df)} FPL Players — Instant Live Search & Value Filter")
    st.caption("🟢 Green = Top / High | 🟡 Yellow = Average | 🔴 Red = Low (Type player name without pressing Enter)")

    db_df = df.sort_values(by='xPts', ascending=False)[
        ['web_name', 'Full_Name', 'Team', 'Pos', f'GW{next_gw}', 'Price', 'Own_%', 'total_points', 'Form', 'xG_90', 'xA_90', 'CS_%', 'DefCon_90', 'xDefCon', 'xPts']
    ].copy()
    db_df.rename(columns={f'GW{next_gw}': 'NextFix'}, inplace=True)
    players_json = json.dumps(db_df.to_dict(orient='records'))
    teams_options = "".join([f"<option value='{t}'>{t}</option>" for t in sorted(df['Team'].dropna().unique().tolist())])

    components.html(f"""
    <div style="font-family: -apple-system, BlinkMacSystemFont, sans-serif; color: #fff;">
        <div style="display: grid; grid-template-columns: repeat(auto-fit, minmax(140px, 1fr)); gap: 8px; margin-bottom: 10px; background: #1a1a2e; padding: 12px; border-radius: 10px;">
            <div>
                <label style="font-size:11px; color:#00ff87; font-weight:700;">🔍 INSTANT SEARCH</label>
                <input id="pSearch" type="text" placeholder="Type name (no Enter)..." oninput="filterTable()"
                       style="width:100%; padding:8px; border-radius:6px; border:1px solid #444; background:#0f0f1a; color:#fff; font-size:13px; box-sizing:border-box; margin-top:3px;">
            </div>
            <div>
                <label style="font-size:11px; color:#00ff87; font-weight:700;">💰 MAX VALUE (£m)</label>
                <select id="pPrice" onchange="filterTable()" style="width:100%; padding:8px; border-radius:6px; border:1px solid #444; background:#0f0f1a; color:#fff; font-size:13px; margin-top:3px;">
                    <option value="16.0">All Prices (≤ £16.0m)</option>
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
        <div style="overflow-x: auto; max-height: 540px; border-radius: 10px; border: 1px solid #333;">
            <table style="width: 100%; border-collapse: collapse; font-size: 12px; text-align: center; background: #121220;">
                <thead style="position: sticky; top: 0; background: #37003c; color: #00ff87; z-index: 2;">
                    <tr>
                        <th style="padding: 9px 6px; text-align:left;">Player</th>
                        <th style="padding: 9px 5px;">Team</th>
                        <th style="padding: 9px 5px;">Pos</th>
                        <th style="padding: 9px 5px;">GW{next_gw}</th>
                        <th style="padding: 9px 5px;">Price</th>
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

            document.getElementById("pCount").innerHTML = "Showing <b>" + filtered.length + "</b> of " + ALL_PLAYERS.length + " players";

            const rows = filtered.map(p => `
                <tr style="border-bottom: 1px solid #26263a;">
                    <td style="padding: 7px 6px; text-align:left; font-weight:700; white-space:nowrap;">${{p.web_name}}</td>
                    <td style="padding: 7px 5px;">${{p.Team}}</td>
                    <td style="padding: 7px 5px;">${{p.Pos}}</td>
                    <td style="padding: 7px 5px; white-space:nowrap;">${{p.NextFix}}</td>
                    <td style="padding: 7px 5px; font-weight:700;">£${{p.Price.toFixed(1)}}m</td>
                    <td style="padding: 7px 5px;">${{p['Own_%']}}%</td>
                    <td style="padding: 7px 5px; font-weight:700;">${{p.total_points}}</td>
                    <td style="padding: 7px 5px; ${{badgeStyle(p.Form, 5.0, 3.0)}}">${{p.Form.toFixed(1)}}</td>
                    <td style="padding: 7px 5px; ${{badgeStyle(p.xG_90, 0.35, 0.15)}}">${{p.xG_90.toFixed(2)}}</td>
                    <td style="padding: 7px 5px; ${{badgeStyle(p.xA_90, 0.25, 0.10)}}">${{p.xA_90.toFixed(2)}}</td>
                    <td style="padding: 7px 5px; ${{badgeStyle(p['CS_%'], 35.0, 22.0)}}">${{p['CS_%'].toFixed(1)}}%</td>
                    <td style="padding: 7px 5px;">${{p.xDefCon.toFixed(2)}}</td>
                    <td style="padding: 7px 5px; font-weight:900; color:#00ff87;">${{p.xPts.toFixed(2)}}</td>
                </tr>
            `).join("");

            document.getElementById("pBody").innerHTML = rows;
        }}
        filterTable();
    </script>
    """, height=660)

with tab3:
    st.subheader("💰 Live Price Rise & Fall Predictions")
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
