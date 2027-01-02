import json, requests, pandas as pd, numpy as np, streamlit as st
import streamlit.components.v1 as components
from scipy.optimize import milp, LinearConstraint, Bounds

st.set_page_config(page_title="FPL-Ibu Live", page_icon="⚽", layout="wide")

st.markdown("""<style>
#MainMenu, footer, header,
[data-testid="stToolbar"], [data-testid="stDecoration"], [data-testid="stStatusWidget"],
[data-testid="manage-app-button"], .stAppDeployButton,
[class*="viewerBadge"], [class*="StatusWidget"], [class*="profileContainer"],
iframe[title="streamlit_badge"], a[href*="streamlit.io"] {
    display: none !important;
    visibility: hidden !important;
    opacity: 0 !important;
    pointer-events: none !important;
    width: 0 !important;
    height: 0 !important;
}
.block-container{padding-top:.8rem!important;padding-bottom:1.5rem;max-width:1100px}
.brand-bar{display:flex;justify-content:space-between;align-items:center;background:linear-gradient(135deg,#37003c,#5a0063);padding:12px 16px;border-radius:12px;margin-bottom:8px;border-bottom:3px solid #00ff87;box-shadow:0 4px 12px rgba(0,0,0,.25)}
.brand-title{font-size:24px;font-weight:900;color:#ffffff!important;margin:0;letter-spacing:.3px}
.brand-title span{color:#00ff87!important}
button[kind="primary"]{background-color:#00ff87!important;color:#000000!important;font-weight:900!important;border:none!important}
.ft-box{background:#1a1a2e;border:1px solid #333;border-radius:8px;padding:7px 8px;text-align:center;color:#00ff87;font-weight:900;font-size:14px}
.kpi-grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(160px,1fr));gap:8px;margin:8px 0}
.kpi-card{background:#1a1a2e;border-left:4px solid #00ff87;padding:10px 12px;border-radius:10px;color:#fff;box-shadow:0 2px 8px rgba(0,0,0,.2)}
.kpi-label{font-size:10px;color:#a0a0b8;text-transform:uppercase;font-weight:700;letter-spacing:.4px}
.kpi-value{font-size:18px;font-weight:900;color:#fff;margin-top:2px}
.kpi-sub{font-size:11px;font-weight:700;margin-top:3px}
.ai-box{background:#16213e;border:1.5px solid #00ff87;padding:12px 14px;border-radius:10px;margin:8px 0;color:#fff;font-size:14px}
.gw-banner{background:#1a1a2e;border:1px solid #37003c;border-radius:10px;padding:7px 10px;text-align:center;font-weight:900;font-size:16px;color:#00ff87}
.match-card{background:#1a1a2e;border:1px solid #333;border-radius:10px;padding:10px 12px;margin-bottom:8px;color:#fff}
div[data-testid="stRadio"]>div{
    display: flex !important;
    flex-direction: row !important;
    flex-wrap: nowrap !important;
    justify-content: space-between !important;
    align-items: center !important;
    gap: 6px !important;
    background: #131524 !important;
    padding: 6px !important;
    border-radius: 14px !important;
    border: 1px solid #2b2f45 !important;
    overflow-x: auto !important;
    scrollbar-width: none !important;
    width: 100% !important;
}
div[data-testid="stRadio"]>div::-webkit-scrollbar{
    display: none !important;
}
div[data-testid="stRadio"] label{
    flex: 1 1 auto !important;
    min-width: max-content !important;
    background: transparent !important;
    border: 1px solid transparent !important;
    border-radius: 10px !important;
    padding: 8px 12px !important;
    text-align: center !important;
    justify-content: center !important;
    cursor: pointer !important;
    margin: 0 !important;
    transition: all .2s ease !important;
}
div[data-testid="stRadio"] label:hover{
    background: rgba(255,255,255,0.06) !important;
}
div[data-testid="stRadio"] label > div:first-child{
    display: none !important;
}
div[data-testid="stRadio"] label p,
div[data-testid="stRadio"] label span{
    color: #b4b9d0 !important;
    font-weight: 800 !important;
    font-size: 13px !important;
    white-space: nowrap !important;
}
div[data-testid="stRadio"] label:has(input:checked),
div[data-testid="stRadio"] label[data-checked="true"],
div[data-testid="stRadio"] div[aria-checked="true"]{
    background: linear-gradient(135deg, #37003c 0%, #6a0075 100%) !important;
    border: 1.5px solid #00ff87 !important;
    box-shadow: 0 3px 10px rgba(0, 255, 135, 0.25) !important;
}
div[data-testid="stRadio"] label:has(input:checked) p,
div[data-testid="stRadio"] label:has(input:checked) span{
    color: #00ff87 !important;
}
</style>""", unsafe_allow_html=True)


FPL_API = "https://" + "fantasy." + "premierleague." + "com" + "/api/"
GH_MIRROR = "https://" + "raw." + "githubusercontent." + "com" + "/vaastav/Fantasy-Premier-League/master/data/2026-27/"

@st.cache_data(ttl=45)
def load_live_fpl():
    headers = {"User-Agent": "Mozilla/5.0", "Accept": "application/json", "Cache-Control": "no-cache"}
    try:
        bs = requests.get(FPL_API + "bootstrap-static/", headers=headers, timeout=12).json()
        fx = requests.get(FPL_API + "fixtures/", headers=headers, timeout=12).json()
        return (
            pd.DataFrame(bs['elements']),
            pd.DataFrame(bs['teams']),
            pd.DataFrame(bs['events']),
            pd.DataFrame(fx),
            int(bs.get('total_players', 11000000) or 11000000),
            "Live FPL Server"
        )
    except Exception:
        return (
            pd.read_csv(GH_MIRROR + "players_raw.csv"),
            pd.read_csv(GH_MIRROR + "teams.csv"),
            pd.DataFrame(),
            pd.read_csv(GH_MIRROR + "fixtures.csv"),
            11000000,
            "Backup Mirror"
        )

players, teams, events, fixtures, total_managers, data_source = load_live_fpl()
next_gw, curr_gw, deadline_iso, avg_gw_score, is_gw_live = 19, 18, "", 50, False

if not events.empty and 'is_next' in events.columns:
    next_ev, curr_ev = events[events['is_next'] == True], events[events['is_current'] == True]
    if not next_ev.empty:
        next_gw, deadline_iso = int(next_ev.iloc[0]['id']), str(next_ev.iloc[0]['deadline_time'])
    if not curr_ev.empty:
        curr_gw = int(curr_ev.iloc[0]['id'])
        avg_gw_score = int(curr_ev.iloc[0].get('average_entry_score', 50) or 50)
        is_gw_live = not bool(curr_ev.iloc[0].get('finished', True))
    else:
        curr_gw = max(next_gw - 1, 1)
else:
    up_tmp = fixtures[fixtures['finished'] == False]
    if not up_tmp.empty:
        next_gw = int(up_tmp['event'].min())
        curr_gw = max(next_gw - 1, 1)

h1, h2 = st.columns([4, 1])
with h1:
    live_tag = f"🔴 GW {curr_gw} LIVE" if is_gw_live else f"🟢 {data_source}"
    st.markdown(f'<div class="brand-bar"><div class="brand-title">⚽ FPL-<span>Ibu</span> <span style="font-size:12px;background:#00ff87;color:#000;padding:2px 6px;border-radius:5px;vertical-align:middle;">LIVE</span></div><div style="font-size:12px;color:#00ff87;font-weight:700;">{live_tag}</div></div>', unsafe_allow_html=True)
with h2:
    if st.button("🔄 Sync Live", use_container_width=True):
        st.cache_data.clear()
        st.rerun()

if deadline_iso:
    timer_html = f'<div style="background:#1a1a2e;border:1px solid #37003c;padding:9px 14px;border-radius:10px;font-family:sans-serif;display:flex;justify-content:space-between;align-items:center;"><div style="font-size:12px;color:#00ff87;font-weight:800;">⏰ GW {next_gw} DEADLINE</div><div id="fpl-timer" style="font-size:16px;font-weight:900;color:#fff;">Loading...</div></div><script>const target=new Date("{deadline_iso}").getTime();function updateTimer(){{const diff=target-new Date().getTime();if(diff<=0){{document.getElementById("fpl-timer").innerHTML="🔒 DEADLINE PASSED";return;}}const d=Math.floor(diff/86400000),h=Math.floor((diff%86400000)/3600000),m=Math.floor((diff%3600000)/60000),s=Math.floor((diff%60000)/1000);document.getElementById("fpl-timer").innerHTML=(d>0?d+"d ":"")+String(h).padStart(2,"0")+"h : "+String(m).padStart(2,"0")+"m : "+String(s).padStart(2,"0")+"s";}}updateTimer();setInterval(updateTimer,1000);</script>'
    components.html(timer_html, height=48)

nav_choice = st.radio(
    "Navigation",
    ["⚽ My Team", "🔴 Live Score", "🏆 Leagues", "📋 All Players", "💰 Price Changes", "🗓️ Fixtures"],
    horizontal=True,
    label_visibility="collapsed"
)

defaults = [
    ('loaded_team_id', ''), ('squad_ids', []), ('starter_ids', []), ('bench_ids', []),
    ('cap_id', None), ('vc_id', None), ('bank_bal', 0.0), ('manager_info', None),
    ('ai_suggestion', None), ('view_gw', curr_gw), ('free_transfers', 0),
    ('transfer_hit', 0), ('user_leagues', []), ('selected_league_id', None),
    ('selected_league_name', ''), ('live_map', {}), ('auto_sub_notes', [])
]
for k, v in defaults:
    if k not in st.session_state:
        st.session_state[k] = v

if st.session_state.view_gw < curr_gw:
    st.session_state.view_gw = curr_gw
active_plan_gw = st.session_state.view_gw

team_map = dict(zip(teams['id'], teams['short_name']))
pos_map = {1: 'GKP', 2: 'DEF', 3: 'MID', 4: 'FWD'}
df = players.copy()
df['Team'] = df['team'].map(team_map)
df['Pos'] = df['element_type'].map(pos_map)
df['Price'] = (df['now_cost'] / 10.0).round(1)
df['Full_Name'] = df['first_name'] + " " + df['second_name']

num_cols = [
    'minutes', 'total_points', 'event_points', 'form', 'points_per_game',
    'expected_goals', 'expected_assists', 'expected_goals_conceded',
    'clearances_blocks_interceptions', 'tackles', 'recoveries',
    'transfers_in_event', 'transfers_out_event', 'transfers_in', 'transfers_out',
    'cost_change_event', 'cost_change_start'
]
for col in num_cols:
    df[col] = pd.to_numeric(df[col], errors='coerce').fillna(0) if col in df.columns else 0

df['Own_%'] = pd.to_numeric(df['selected_by_percent'], errors='coerce').fillna(0.0).round(1)
df['Form'] = df['form'].round(1)
df['PPG'] = df['points_per_game'].round(1)

df['GW_In'] = df['transfers_in_event'].astype(int)
df['GW_Out'] = df['transfers_out_event'].astype(int)
df['GW_Net'] = (df['GW_In'] - df['GW_Out']).astype(int)
df['GW_Change'] = (df['cost_change_event'] / 10.0).round(1)
df['Season_Change'] = (df['cost_change_start'] / 10.0).round(1)

    
played_gws = max(curr_gw, 1)
df['90s'] = np.where(df['minutes'] >= 90, df['minutes'] / 90.0, 1.0)
min_share = np.clip(df['minutes'] / (played_gws * 90.0), 0.0, 1.0)

df['xMins_Prob'] = np.where(
    df['status'].isin(['i', 's', 'u', 'n']), 0.0,
    np.where(
        df['status'] == 'd', 0.48 * np.clip(min_share * 1.20, 0.2, 0.90),
        np.where(df['minutes'] < 90, 0.10, np.clip(min_share * 1.18, 0.35, 0.95))
    )
)
prob_60_plus = np.clip((df['xMins_Prob'] - 0.18) / 0.80, 0.0, 0.94)
app_pts = (1.0 * df['xMins_Prob']) + (1.0 * prob_60_plus)

df['xG_90'] = np.where(df['minutes'] >= 45, df['expected_goals'] / df['90s'], 0.0).round(2)
df['xA_90'] = np.where(df['minutes'] >= 45, df['expected_assists'] / df['90s'], 0.0).round(2)
smooth_xg90 = df['expected_goals'] / (df['90s'] + 1.6)
smooth_xa90 = df['expected_assists'] / (df['90s'] + 1.6)

pen_order = pd.to_numeric(df.get('penalties_order', 99), errors='coerce').fillna(99)
pen_xg_boost = np.where(pen_order == 1, 0.10, np.where(pen_order == 2, 0.02, 0.0))

df['xGC_90'] = np.where(df['minutes'] >= 90, df['expected_goals_conceded'] / df['90s'], 1.45).round(2)
df['CS_%'] = (np.exp(-df['xGC_90']) * 100).round(1)
df['DefCon_90'] = np.where(
    df['minutes'] < 90, 0.0,
    np.where(
        df['Pos'] == 'DEF',
        (df['clearances_blocks_interceptions'] + df['tackles']) / df['90s'],
        (df['clearances_blocks_interceptions'] + df['tackles'] + df['recoveries']) / df['90s']
    )
).round(1)
df['xDefCon'] = np.where(
    df['Pos'] == 'DEF', np.minimum(df['DefCon_90'] / 10.0, 1.0) * 1.5,
    np.where(df['Pos'].isin(['MID', 'FWD']), np.minimum(df['DefCon_90'] / 12.0, 1.0) * 1.3, 0.0)
).round(2)

teams['att_str'] = (teams['strength_attack_home'] + teams['strength_attack_away']) / 2.0
teams['def_str'] = (teams['strength_defence_home'] + teams['strength_defence_away']) / 2.0
team_att_map = dict(zip(teams['id'], teams['att_str'] / teams['att_str'].mean()))
team_def_map = dict(zip(teams['id'], teams['def_str'] / teams['def_str'].mean()))

fixtures['ev_int'] = pd.to_numeric(fixtures['event'], errors='coerce').fillna(0).astype(int)
upcoming = fixtures[fixtures['finished'] == False].copy()

target_gw_opp, target_gw_fdr, att_mult_map, cs_mult_map, match_cnt_map = {}, {}, {}, {}, {}
next3_fix_map = {}

for _, t in teams.iterrows():
    tid = int(t['id'])
    gw_m = fixtures[(fixtures['ev_int'] == int(active_plan_gw)) & ((fixtures['team_h'] == tid) | (fixtures['team_a'] == tid))]
    if len(gw_m) == 0:
        target_gw_opp[tid], target_gw_fdr[tid], att_mult_map[tid], cs_mult_map[tid], match_cnt_map[tid] = "BLANK", 5, 0.0, 0.0, 0
    else:
        opps, fdrs, tot_att_m, tot_cs_m = [], [], 0.0, 0.0
        for _, m in gw_m.iterrows():
            is_h = (int(m['team_h']) == tid)
            opp_id = int(m['team_a'] if is_h else m['team_h'])
            fdr = int(m['team_h_difficulty'] if is_h else m['team_a_difficulty'])
            fdr_att = {1: 1.35, 2: 1.18, 3: 1.00, 4: 0.82, 5: 0.65}.get(fdr, 1.0)
            fdr_cs = {1: 1.40, 2: 1.20, 3: 1.00, 4: 0.80, 5: 0.60}.get(fdr, 1.0)
            tot_att_m += ((1.10 if is_h else 0.90) / max(team_def_map.get(opp_id, 1.0), 0.72)) * fdr_att
            tot_cs_m += ((1.12 if is_h else 0.88) / max(team_att_map.get(opp_id, 1.0), 0.72)) * fdr_cs
            opps.append(f"{team_map.get(opp_id, 'OPP')}({'H' if is_h else 'A'})")
            fdrs.append(fdr)
        target_gw_opp[tid] = "/".join(opps)
        target_gw_fdr[tid] = round(sum(fdrs) / len(fdrs))
        att_mult_map[tid], cs_mult_map[tid], match_cnt_map[tid] = tot_att_m, tot_cs_m, len(gw_m)

    n3 = []
    for g_i in range(int(active_plan_gw), min(int(active_plan_gw) + 3, 39)):
        gm3 = fixtures[(fixtures['ev_int'] == g_i) & ((fixtures['team_h'] == tid) | (fixtures['team_a'] == tid))]
        if len(gm3) == 0:
            n3.append({'opp': 'BLANK', 'fdr': 5})
        else:
            m0 = gm3.iloc[0]
            is_h0 = (int(m0['team_h']) == tid)
            o0 = int(m0['team_a'] if is_h0 else m0['team_h'])
            f0 = int(m0['team_h_difficulty'] if is_h0 else m0['team_a_difficulty'])
            n3.append({'opp': f"{team_map.get(o0, 'OPP')}({'H' if is_h0 else 'A'})", 'fdr': f0})
    next3_fix_map[tid] = n3

df['Plan_Fix'] = df['team'].map(target_gw_opp).fillna("-")
df['Plan_FDR'] = df['team'].map(target_gw_fdr).fillna(3)
df['Att_Mult'] = df['team'].map(att_mult_map).fillna(1.0)
df['CS_Mult'] = df['team'].map(cs_mult_map).fillna(1.0)
df['Match_Cnt'] = df['team'].map(match_cnt_map).fillna(1)

goal_pts = df['Pos'].map({'GKP': 6, 'DEF': 6, 'MID': 5, 'FWD': 4})
cs_pts = df['Pos'].map({'GKP': 4, 'DEF': 4, 'MID': 1, 'FWD': 0})
save_pts = np.where(df['Pos'] == 'GKP', 0.65, 0.0)
adj_cs_prob = np.clip((df['CS_%'] / 100.0) * df['CS_Mult'], 0.03, 0.58)

eff_xg = (smooth_xg90 + pen_xg_boost) * df['Att_Mult']
eff_xa = smooth_xa90 * df['Att_Mult']
exp_bonus = np.clip((eff_xg * 1.15) + (eff_xa * 0.85) + (adj_cs_prob * 0.45), 0.0, 1.10)

calc_xpts = (
    (app_pts * df['Match_Cnt']) +
    (eff_xg * goal_pts * df['xMins_Prob']) +
    (eff_xa * 3.0 * df['xMins_Prob']) +
    (adj_cs_prob * cs_pts * prob_60_plus * df['Match_Cnt']) +
    (save_pts * prob_60_plus * df['Match_Cnt']) +
    (exp_bonus * prob_60_plus * df['Match_Cnt']) +
    (df['xDefCon'] * 0.35 * prob_60_plus * df['Match_Cnt'])
) * 0.85

df['xPts'] = np.where(df['Match_Cnt'] == 0, 0.0, calc_xpts).round(2)





def apply_transfer_cost(num_transfers):
    for _ in range(num_transfers):
        if st.session_state.free_transfers > 0:
            st.session_state.free_transfers -= 1
        else:
            st.session_state.transfer_hit += 4

def simulate_live_autosubs(raw_picks, live_map, gw_fixtures, df_players):
    team_finished = {}
    for _, m in gw_fixtures.iterrows():
        fin = bool(m.get('finished', False))
        team_finished[m['team_h']] = team_finished.get(m['team_h'], True) and fin
        team_finished[m['team_a']] = team_finished.get(m['team_a'], True) and fin

    p_team_map = dict(zip(df_players['id'], df_players['team']))
    p_pos_map = dict(zip(df_players['id'], df_players['Pos']))
    p_name_map = dict(zip(df_players['id'], df_players['web_name']))

    starters = [p['element'] for p in raw_picks if p['position'] <= 11]
    bench = [p['element'] for p in sorted(raw_picks, key=lambda x: x['position']) if p['position'] > 11]
    notes = []

    did_not_play = [
        pid for pid in starters
        if team_finished.get(p_team_map.get(pid), False) and live_map.get(pid, {}).get('mins', 0) == 0
    ]

    for out_id in did_not_play:
        out_pos = p_pos_map.get(out_id)
        for in_id in list(bench):
            in_pos = p_pos_map.get(in_id)
            if live_map.get(in_id, {}).get('mins', 0) == 0:
                continue
            if (out_pos == 'GKP' and in_pos != 'GKP') or (out_pos != 'GKP' and in_pos == 'GKP'):
                continue

            test_starters = [in_id if x == out_id else x for x in starters]
            pos_counts = {'GKP': 0, 'DEF': 0, 'MID': 0, 'FWD': 0}
            for x in test_starters:
                pos_counts[p_pos_map.get(x, 'MID')] += 1

            if pos_counts['GKP'] == 1 and pos_counts['DEF'] >= 3 and pos_counts['MID'] >= 2 and pos_counts['FWD'] >= 1:
                starters = test_starters
                bench.remove(in_id)
                bench.append(out_id)
                notes.append(f"🔄 Auto-Sub: {p_name_map.get(in_id)} IN for {p_name_map.get(out_id)}")
                break

    return starters, bench, notes

def load_user_squad(clean_id):
    headers = {"User-Agent": "Mozilla/5.0"}
    entry_res = requests.get(f"{FPL_API}entry/{int(clean_id)}/", headers=headers, timeout=8).json()
    manager_name = f"{entry_res.get('name', 'Squad')} ({entry_res.get('player_first_name', '')} {entry_res.get('player_last_name', '')})"
    overall_pts = entry_res.get('summary_overall_points', 0)
    overall_rank = entry_res.get('summary_overall_rank', 0)
    gw_pts_summary = entry_res.get('summary_event_points', 0)
    gw_rank = entry_res.get('summary_event_rank', 0)
    classic_leagues = entry_res.get('leagues', {}).get('classic', [])

    loaded_gw, picks_res = curr_gw, None
    for try_gw in [curr_gw, next_gw]:
        r = requests.get(f"{FPL_API}entry/{int(clean_id)}/event/{try_gw}/picks/", headers=headers, timeout=8)
        if r.status_code == 200:
            picks_res, loaded_gw = r.json(), try_gw
            break

    raw_picks, fh_note = picks_res['picks'], ""
    if picks_res.get('active_chip') == 'freehit' and loaded_gw < next_gw and loaded_gw > 1:
        prev_gw = loaded_gw - 1
        prev_r = requests.get(f"{FPL_API}entry/{int(clean_id)}/event/{prev_gw}/picks/", headers=headers, timeout=8)
        if prev_r.status_code == 200:
            prev_res = prev_r.json()
            active_picks = prev_res['picks']
            bank = prev_res['entry_history']['bank'] / 10.0
            fh_note = f"GW {prev_gw} Squad (GW {loaded_gw} FH Reverted)"
        else:
            active_picks, bank = raw_picks, picks_res['entry_history']['bank'] / 10.0
    else:
        active_picks, bank = raw_picks, picks_res['entry_history']['bank'] / 10.0

    live_gw_pts, prev_rank, calc_ft = gw_pts_summary, overall_rank, 1
    safety_score = int(avg_gw_score * 1.12) if is_gw_live else avg_gw_score
    players_left_str = "-"
    live_map, auto_notes = {}, []

    try:
        hist_res = requests.get(f"{FPL_API}entry/{int(clean_id)}/history/", headers=headers, timeout=8).json()
        past_gws = hist_res.get('current', [])
        chips_used = {c['event']: c['name'] for c in hist_res.get('chips', [])}
        if len(past_gws) >= 2:
            prev_rank = past_gws[-2].get('overall_rank', overall_rank)

        ft = 1
        for g in past_gws:
            ev = g['event']
            if ev == 1 or chips_used.get(ev) in ['wildcard', 'freehit']:
                continue
            ft = min(max(ft - int(g.get('event_transfers', 0) or 0), 0) + 1, 5)
        if entry_res.get('current_event', curr_gw) == next_gw and picks_res.get('active_chip') not in ['wildcard', 'freehit']:
            ft = max(ft - picks_res['entry_history'].get('event_transfers', 0), 0)
        calc_ft = ft

        live_res = requests.get(f"{FPL_API}event/{loaded_gw}/live/", headers=headers, timeout=8).json()
        for el in live_res['elements']:
            st_el = el['stats']
            live_map[el['id']] = {
                'pts': st_el['total_points'],
                'mins': st_el['minutes'],
                'bonus': st_el['bonus']
            }

        gw_fx = fixtures[fixtures['event'] == loaded_gw]
        sim_starters, sim_bench, auto_notes = simulate_live_autosubs(raw_picks, live_map, gw_fx, df)

        cap_id_raw = next((p['element'] for p in raw_picks if p.get('is_captain')), raw_picks[0]['element'])
        vc_id_raw = next((p['element'] for p in raw_picks if p.get('is_vice_captain')), raw_picks[1]['element'])
        cap_mins = live_map.get(cap_id_raw, {}).get('mins', 0)
        effective_cap = vc_id_raw if (cap_mins == 0 and cap_id_raw not in sim_starters) else cap_id_raw

        calc_live = 0
        for pid in sim_starters:
            mult = 3 if (picks_res.get('active_chip') == '3xc' and pid == effective_cap) else (2 if pid == effective_cap else 1)
            calc_live += live_map.get(pid, {}).get('pts', 0) * mult
        if picks_res.get('active_chip') == 'bboost':
            for pid in sim_bench:
                calc_live += live_map.get(pid, {}).get('pts', 0)

        calc_live -= picks_res['entry_history'].get('event_transfers_cost', 0)


        p_left = sum(1 for pid in sim_starters if live_map.get(pid, {}).get('mins', 0) == 0)
        c_left = live_map.get(effective_cap, {}).get('mins', 0) == 0
        players_left_str = f"{p_left}{' + (C)' if c_left else ''}"
        if calc_live > 0 or is_gw_live:
            live_gw_pts = calc_live
            if entry_res.get('summary_overall_rank'):
                overall_rank = entry_res.get('summary_overall_rank')

    except Exception:
        pass
    
   



    sorted_picks = sorted(active_picks, key=lambda x: x['position'])
    st.session_state.squad_ids = [p['element'] for p in sorted_picks]
    st.session_state.starter_ids = [p['element'] for p in sorted_picks if p['position'] <= 11]
    st.session_state.bench_ids = [p['element'] for p in sorted_picks if p['position'] > 11]
    cap_list = [p['element'] for p in sorted_picks if p.get('is_captain')]
    vc_list = [p['element'] for p in sorted_picks if p.get('is_vice_captain')]
    st.session_state.cap_id = cap_list[0] if cap_list else st.session_state.starter_ids[0]
    st.session_state.vc_id = vc_list[0] if vc_list else st.session_state.starter_ids[1]
    st.session_state.bank_bal = bank
    st.session_state.loaded_team_id = clean_id
    st.session_state.free_transfers = calc_ft
    st.session_state.transfer_hit = 0
    st.session_state.ai_suggestion = None
    st.session_state.view_gw = curr_gw
    st.session_state.user_leagues = classic_leagues
    st.session_state.selected_league_id = None
    st.session_state.selected_league_name = ''
    st.session_state.live_map = live_map
    st.session_state.auto_sub_notes = auto_notes
    st.session_state.manager_info = {
        'name': manager_name, 'overall_pts': overall_pts, 'overall_rank': overall_rank,
        'prev_rank': prev_rank, 'live_gw_pts': live_gw_pts, 'gw_rank': gw_rank,
        'loaded_gw': loaded_gw, 'fh_note': fh_note,
        'safety_score': safety_score, 'players_left': players_left_str
    }

if nav_choice == "⚽ My Team":
    c1, c2, c3 = st.columns([2.1, 0.85, 1.25])
    with c1:
        team_id_input = st.text_input("Enter FPL Team ID", value="", placeholder="e.g. 116472")
    with c2:
        st.write("")
        st.write("")
        enter_btn = st.button("Enter", type="primary", use_container_width=True)
    with c3:
        st.markdown("<div style='font-size:13px;font-weight:600;margin-bottom:4px;'>Free Transfers</div>", unsafe_allow_html=True)
        hit_badge = f" <span style='color:#ff2882;font-weight:900;'>(-{st.session_state.transfer_hit} pts)</span>" if st.session_state.transfer_hit > 0 else ""
        st.markdown(f"<div class='ft-box'>{st.session_state.free_transfers}{hit_badge}</div>", unsafe_allow_html=True)

    clean_id = team_id_input.strip()
    if enter_btn:
        if clean_id.isdigit():
            try:
                load_user_squad(clean_id)
                st.rerun()
            except Exception:
                st.error(f"⚠️ Unable to load Team #{clean_id}. Please check the ID and try again.")
        else:
            st.error("⚠️ Please enter a valid numeric FPL Team ID.")

    if st.session_state.manager_info:
        m = st.session_state.manager_info
        rank_diff = m['prev_rank'] - m['overall_rank']
        arrow = f"<span style='color:#00ff87;'>▲ +{rank_diff:,}</span>" if rank_diff > 0 else (f"<span style='color:#ff2882;'>▼ -{abs(rank_diff):,}</span>" if rank_diff < 0 else "<span style='color:#ffe659;'>➖ 0</span>")
        live_lbl = f"Live GW {m['loaded_gw']} Points 🔴" if is_gw_live else f"GW {m['loaded_gw']} Points"

        kpi_html = (
            f'<div class="kpi-grid">'
            f'<div class="kpi-card" style="border-left-color:#00ff87;"><div class="kpi-label">{live_lbl}</div><div class="kpi-value" style="color:#00ff87;">{m["live_gw_pts"]} pts</div><div class="kpi-sub" style="color:#a0a0b8;">Safety Score: <span style="color:#fff;">{m.get("safety_score", avg_gw_score)}</span> • Avg: {avg_gw_score}</div></div>'
            f'<div class="kpi-card" style="border-left-color:#ffe659;"><div class="kpi-label">Live Overall Rank</div><div class="kpi-value">{m["overall_rank"]:,}</div><div class="kpi-sub">{arrow} (Old: {m["prev_rank"]:,})</div></div>'
            f'<div class="kpi-card" style="border-left-color:#38bdf8;"><div class="kpi-label">Players Left</div><div class="kpi-value" style="color:#38bdf8;">{m.get("players_left", "-")}</div><div class="kpi-sub" style="color:#a0a0b8;">Bank: £{st.session_state.bank_bal:.1f}m • FT: {st.session_state.free_transfers}</div></div>'
            f'<div class="kpi-card" style="border-left-color:#ff2882;"><div class="kpi-label">Manager & Total Pts</div><div class="kpi-value">{m["overall_pts"]:,} pts</div><div class="kpi-sub" style="color:#ffe659;">{m["name"][:28]}</div></div>'
            f'</div>'
        )
        st.markdown(kpi_html, unsafe_allow_html=True)

        if st.session_state.auto_sub_notes:
            st.info(" | ".join(st.session_state.auto_sub_notes))

        b1, b2 = st.columns([1, 1])
        with b1:
            if st.button(f"🤖 AI Transfer Suggest (GW {next_gw})", use_container_width=True, type="primary"):
                ft_use = max(st.session_state.free_transfers, 1)
                df_opt = df.reset_index(drop=True).copy()
                n = len(df_opt)
                xpts, prices, my_ids = df_opt['xPts'].values, df_opt['Price'].values, st.session_state.squad_ids
                in_curr = df_opt['id'].isin(my_ids).astype(float).values
                total_budget = round(float(df_opt.loc[df_opt['id'].isin(my_ids), 'Price'].sum()) + st.session_state.bank_bal, 1)
                c = np.concatenate([-0.1 * xpts, -0.9 * xpts])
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
                rows.append(np.concatenate([in_curr, np.zeros(n)])); lb.append(15 - ft_use); ub.append(15)
                res = milp(c=c, integrality=np.ones(2 * n), bounds=Bounds(np.zeros(2 * n), np.ones(2 * n)), constraints=LinearConstraint(np.array(rows), lb, ub))
                df_opt['New_Squad'], df_opt['Starting'] = np.round(res.x[:n]), np.round(res.x[n:])
                st.session_state.ai_suggestion = {
                    'sold': df_opt[(df_opt['id'].isin(my_ids)) & (df_opt['New_Squad'] == 0)].to_dict(orient='records'),
                    'bought': df_opt[(~df_opt['id'].isin(my_ids)) & (df_opt['New_Squad'] == 1)].to_dict(orient='records'),
                    'new_squad_ids': df_opt[df_opt['New_Squad'] == 1]['id'].tolist(),
                    'new_starter_ids': df_opt[df_opt['Starting'] == 1]['id'].tolist()
                }
        with b2:
            if st.button("↩️ Reset Original Squad", use_container_width=True):
                load_user_squad(st.session_state.loaded_team_id)
                st.rerun()

        nav_l, nav_c, nav_r = st.columns([1.2, 2, 1.2])
        with nav_l:
            if st.button(f"◀️ GW {curr_gw} (Live)", disabled=(active_plan_gw <= curr_gw), use_container_width=True):
                st.session_state.view_gw -= 1
                st.session_state.ai_suggestion = None
                st.rerun()
        with nav_c:
            mode_txt = "🔴 LIVE POINTS" if active_plan_gw == curr_gw else "📅 NEXT GW PLAN (xPts)"
            st.markdown(f"<div class='gw-banner'>🏟️ GW {active_plan_gw} • {mode_txt}</div>", unsafe_allow_html=True)
        with nav_r:
            if st.button(f"GW {active_plan_gw + 1} (Next) ▶️", disabled=(active_plan_gw >= 38), use_container_width=True):
                st.session_state.view_gw += 1
                st.session_state.ai_suggestion = None
                st.rerun()

        # GW বাটন ক্লিকের সাথে সাথে নতুন GW এর xPts ও Fixture গণনা
        curr_plan_gw = int(st.session_state.view_gw)
        fixtures['ev_int'] = pd.to_numeric(fixtures['event'], errors='coerce').fillna(0).astype(int)
        gw_fx_sub = fixtures[fixtures['ev_int'] == curr_plan_gw]

        opp_d, fdr_d, att_d, cs_d, cnt_d = {}, {}, {}, {}, {}
        for _, tm_row in teams.iterrows():
            tid = int(tm_row['id'])
            m_sub = gw_fx_sub[(gw_fx_sub['team_h'] == tid) | (gw_fx_sub['team_a'] == tid)]
            if len(m_sub) == 0:
                opp_d[tid], fdr_d[tid], att_d[tid], cs_d[tid], cnt_d[tid] = "BLANK", 5, 0.0, 0.0, 0
            else:
                o_l, f_l, a_s, c_s = [], [], 0.0, 0.0
                for _, mr in m_sub.iterrows():
                    ih = (int(mr['team_h']) == tid)
                    oid = int(mr['team_a'] if ih else mr['team_h'])
                    fd = int(mr['team_h_difficulty'] if ih else mr['team_a_difficulty'])
                    a_s += (1.15 if ih else 0.88) * {1: 1.40, 2: 1.20, 3: 1.00, 4: 0.80, 5: 0.62}.get(fd, 1.0)
                    c_s += (1.18 if ih else 0.85) * {1: 1.45, 2: 1.22, 3: 1.00, 4: 0.78, 5: 0.58}.get(fd, 1.0)
                    o_l.append(f"{team_map.get(oid, 'OPP')}({'H' if ih else 'A'})")
                    f_l.append(fd)
                opp_d[tid] = "/".join(o_l)
                fdr_d[tid] = round(sum(f_l) / len(f_l))
                att_d[tid], cs_d[tid], cnt_d[tid] = a_s, c_s, len(m_sub)

        df['Plan_Fix'] = df['team'].map(opp_d).fillna("-")
        df['Plan_FDR'] = df['team'].map(fdr_d).fillna(3)
        df['Att_Mult'] = df['team'].map(att_d).fillna(1.0)
        df['CS_Mult'] = df['team'].map(cs_d).fillna(1.0)
        df['Match_Cnt'] = df['team'].map(cnt_d).fillna(1)

        # ১. Poisson Goal & Clean Sheet Odds ইঞ্জিন (FPL Review স্টাইল ক্যালিব্রেশন)
        # প্রতিপক্ষের ডিফেন্স ও অ্যাটাকিং শক্তির সাপেক্ষে দলগত প্রত্যাশিত গোল (Team xG) ও গোল হজম (Team xGC)
        league_avg_goals = 1.48
        team_xg_map, team_xgc_map = {}, {}

        for _, tm_row in teams.iterrows():
            tid = int(tm_row['id'])
            m_sub = gw_fx_sub[(gw_fx_sub['team_h'] == tid) | (gw_fx_sub['team_a'] == tid)]
            if len(m_sub) == 0:
                team_xg_map[tid], team_xgc_map[tid] = 0.0, 0.0
            else:
                tot_txg, tot_txgc = 0.0, 0.0
                for _, mr in m_sub.iterrows():
                    ih = (int(mr['team_h']) == tid)
                    oid = int(mr['team_a'] if ih else mr['team_h'])
                    # Home advantage (~1.14x) এবং Away factor (~0.88x)
                    ha_att = 1.14 if ih else 0.88
                    ha_def = 0.86 if ih else 1.15
                    my_att = team_att_map.get(tid, 1.0)
                    my_def = team_def_map.get(tid, 1.0)
                    opp_att = team_att_map.get(oid, 1.0)
                    opp_def = team_def_map.get(oid, 1.0)

                    tot_txg += league_avg_goals * my_att * opp_def * ha_att
                    tot_txgc += league_avg_goals * opp_att * my_def * ha_def
                team_xg_map[tid] = tot_txg
                team_xgc_map[tid] = tot_txgc

        df['Team_xG'] = df['team'].map(team_xg_map).fillna(1.35)
        df['Team_xGC'] = df['team'].map(team_xgc_map).fillna(1.35)

        # ২. Poisson Clean Sheet Probability: P(0 goals) = exp(-Team_xGC)
        poisson_cs_prob = np.where(df['Match_Cnt'] == 0, 0.0, np.exp(-df['Team_xGC']))
        # ২+ গোল হজমের পেনাল্টি (-1 pt per 2 goals conceded for GKP/DEF)
        goals_conceded_pen = np.where(df['Pos'].isin(['GKP', 'DEF']), np.maximum(0.0, (df['Team_xGC'] - 0.85) * 0.45), 0.0)

        # ৩. প্লেয়ারের ব্যক্তিগত গোল ও অ্যাসিস্ট শেয়ার + পেনাল্টি ও সেট-পিস বুস্ট
        pen_ord = pd.to_numeric(df.get('penalties_order', 99), errors='coerce').fillna(99)
        set_ord = pd.to_numeric(df.get('corners_and_indirect_freekicks_order', 99), errors='coerce').fillna(99)

        pen_boost = np.where(pen_ord == 1, 0.13, np.where(pen_ord == 2, 0.03, 0.0))
        set_boost = np.where(set_ord == 1, 0.05, np.where(set_ord == 2, 0.02, 0.0))

        # সিজন xG/90 এবং সাম্প্রতিক ফর্মের ভারসাম্য
        hist_xg90 = df['expected_goals'] / (df['90s'] + 1.8)
        hist_xa90 = df['expected_assists'] / (df['90s'] + 1.8)

        # দলের মোট xG এর সাথে প্লেয়ারের ব্যক্তিগত হারের সমন্বয়
        team_scale = np.clip(df['Team_xG'] / (league_avg_goals * np.maximum(df['Match_Cnt'], 1)), 0.55, 1.55)
        proj_goals = ((hist_xg90 * team_scale) + pen_boost) * df['Match_Cnt']
        proj_assists = ((hist_xa90 * team_scale) + set_boost) * df['Match_Cnt']

        # ৪. পজিশন অনুযায়ী পয়েন্ট ও বোনাস (BPS) হিসাব
        g_pts = df['Pos'].map({'GKP': 6, 'DEF': 6, 'MID': 5, 'FWD': 4})
        c_pts = df['Pos'].map({'GKP': 4, 'DEF': 4, 'MID': 1, 'FWD': 0})
        p60 = np.clip((df['xMins_Prob'] - 0.16) / 0.82, 0.0, 0.95)

        exp_bps_pts = np.clip(
            (proj_goals * 1.15) + (proj_assists * 0.80) + (poisson_cs_prob * np.where(df['Pos'].isin(['GKP', 'DEF']), 0.65, 0.15)),
            0.0, 1.35
        )
        gk_saves_pts = np.where(df['Pos'] == 'GKP', np.clip(df['Team_xGC'] * 0.52, 0.25, 1.10), 0.0)
        defcon_pts = df['xDefCon'] * 0.42

        raw_poisson_xpts = (
            ((df['xMins_Prob'] + p60) * df['Match_Cnt']) +
            (proj_goals * g_pts * df['xMins_Prob']) +
            (proj_assists * 3.0 * df['xMins_Prob']) +
            (poisson_cs_prob * c_pts * p60) -
            (goals_conceded_pen * p60) +
            (gk_saves_pts * p60) +
            (exp_bps_pts * p60) +
            (defcon_pts * p60)
        )

        # ৫. অফিশিয়াল FPL ep_next (যদি বর্তমান পরবর্তী GW হয়) এর সাথে ব্লেন্ড করা
        ep_next_val = pd.to_numeric(df.get('ep_next', 0), errors='coerce').fillna(0.0)
        if curr_plan_gw == next_gw:
            final_xpts = np.where(ep_next_val > 0, (0.72 * raw_poisson_xpts) + (0.28 * ep_next_val), raw_poisson_xpts)
        else:
            final_xpts = raw_poisson_xpts

        df['xPts'] = np.where(df['Match_Cnt'] == 0, 0.0, final_xpts).round(2)








        l_map = st.session_state.get('live_map', {})
        all_players_list = []
        for _, r in df.sort_values(by='xPts', ascending=False).iterrows():
            pid = int(r['id'])
            p_live = l_map.get(pid, {'pts': 0, 'mins': 0, 'bonus': 0})
            est_eo = round(min(float(r['Own_%']) * 1.42, 196.0), 1)
            all_players_list.append({
                'id': pid,
                'name': r['web_name'],
                'team': r['Team'],
                'team_id': int(r['team']),
                'pos': r['Pos'],
                'price': float(r['Price']),
                'pts': int(r['total_points']),
                'live_pts': int(p_live['pts']),
                'mins': int(p_live['mins']),
                'bonus': int(p_live['bonus']),
                'eo': est_eo,
                'xpts': float(r['xPts']),
                'fix': r['Plan_Fix'],
                'fdr': int(r['Plan_FDR']),
                'n3': next3_fix_map.get(int(r['team']), [])
            })

        pitch_state_json = json.dumps({
            'players': all_players_list,
            'squad': [int(x) for x in st.session_state.squad_ids],
            'starters': [int(x) for x in st.session_state.starter_ids],
            'bench': [int(x) for x in st.session_state.bench_ids],
            'cap': int(st.session_state.cap_id) if st.session_state.cap_id else 0,
            'vc': int(st.session_state.vc_id) if st.session_state.vc_id else 0,
            'bank': float(st.session_state.bank_bal),
            'ft': int(st.session_state.free_transfers),
            'is_curr_gw': (active_plan_gw == curr_gw),
            'gws': [active_plan_gw, min(active_plan_gw + 1, 38), min(active_plan_gw + 2, 38)],
            'teams': sorted(df['Team'].dropna().unique().tolist())
        })

        p_css = "<style>*{box-sizing:border-box;margin:0;padding:0;font-family:sans-serif}body{background:transparent;color:#fff;overflow-x:hidden}.top-bar{display:flex;justify-content:space-between;align-items:center;background:#1a1a2e;border:1px solid #333;border-radius:10px;padding:7px 12px;margin-bottom:6px;font-size:12px}.pill{background:#37003c;border:1px solid #00ff87;color:#00ff87;padding:3px 9px;border-radius:14px;font-weight:800;font-size:11px}.reset-mini{background:#2b2b40;color:#fff;border:1px solid #555;padding:4px 10px;border-radius:8px;font-size:11px;font-weight:700;cursor:pointer}.pitch{background:linear-gradient(180deg,#157a3c 0%,#1f9d4e 50%,#157a3c 100%);border:2px solid rgba(255,255,255,.35);border-radius:14px;padding:10px 4px;position:relative}.row{display:flex;justify-content:center;align-items:stretch;width:100%;margin:6px 0}.card{cursor:pointer;flex:1 1 0;max-width:19.4%;min-width:56px;background:rgba(18,22,33,.92);color:#fff;border-radius:8px;text-align:center;box-shadow:0 3px 6px rgba(0,0,0,.45);overflow:hidden;margin:2px;border:1.5px solid transparent;user-select:none}.card.selected{border-color:#ffe659;box-shadow:0 0 12px #ffe659;transform:scale(1.04)}.card.swap-target{border-color:#00ff87;box-shadow:0 0 10px rgba(0,255,135,.65)}.c-top{background:#37003c;color:#e0e0f0;font-size:9px;font-weight:700;padding:2px;display:flex;justify-content:center;align-items:center;gap:3px}.c-name{font-size:11px;font-weight:800;padding:4px 2px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;background:#fff;color:#111}.c-pts{font-size:10px;font-weight:900;padding:2px}.c-fix{font-size:9px;font-weight:800;padding:2px}.badge-c{background:#00ff87;color:#000;padding:0 4px;border-radius:3px;font-weight:900;font-size:9px}.badge-vc{background:#ffe659;color:#000;padding:0 4px;border-radius:3px;font-weight:900;font-size:9px}.bench{background:#131722;border-radius:12px;padding:7px 4px;margin-top:8px;border:1px solid #2d3348}.bench-lbl{color:#a0a8c0;font-size:10px;font-weight:800;text-align:center;margin-bottom:4px}.sub-banner{display:none;background:#37003c;border:1.5px solid #00ff87;border-radius:10px;padding:8px 12px;margin-bottom:6px;justify-content:space-between;align-items:center;font-size:12px;font-weight:700}.pop-bg{display:none;position:fixed;inset:0;background:rgba(0,0,0,.72);z-index:999;justify-content:center;align-items:center;padding:14px}.pop-menu{background:#161b28;border:1.5px solid #00ff87;border-radius:14px;width:100%;max-width:290px;overflow:hidden}.pop-hdr{background:#37003c;padding:10px 14px;display:flex;justify-content:space-between;align-items:center}.pop-item{width:100%;background:transparent;border:none;border-bottom:1px solid #262d40;color:#fff;padding:12px 15px;text-align:left;font-size:13px;font-weight:700;cursor:pointer}.tr-sheet{display:none;position:fixed;inset:0;background:#0f131d;z-index:1000;flex-direction:column;padding:10px}.tr-top{display:flex;justify-content:space-between;align-items:center;padding-bottom:8px;border-bottom:1px solid #2a3142}.tr-filters{display:grid;grid-template-columns:1.5fr 1fr 1fr;gap:6px;margin:8px 0}.tr-inp{background:#1a2030;border:1px solid #3a4258;color:#fff;padding:7px 9px;border-radius:8px;font-size:12px;width:100%}.tr-list{flex:1;overflow-y:auto;display:flex;flex-direction:column;gap:6px}.tr-row{background:#181e2c;border:1px solid #2b3346;border-radius:10px;padding:8px 10px;display:flex;justify-content:space-between;align-items:center;cursor:pointer}.fdr-pill{padding:2px 5px;border-radius:4px;font-size:9px;font-weight:800;margin-right:3px;display:inline-block}</style>"
        p_body = '<div class="top-bar"><div><span class="pill" id="bankPill">£0.0m</span> <span class="pill" id="ftPill" style="border-color:#ffe659;color:#ffe659">1 FT</span></div><div style="font-weight:800;color:#fff" id="xptsPill">0.0 pts</div><button class="reset-mini" onclick="resetLocal()">↺ Reset</button></div><div id="subBanner" class="sub-banner"><span id="subText">Tap player</span><button onclick="cancelSub()" style="background:#ff2882;color:#fff;border:none;border-radius:6px;padding:3px 9px;font-weight:800">Cancel</button></div><div id="pitchRoot"></div><div id="popBg" class="pop-bg" onclick="if(event.target===this)closePop()"><div class="pop-menu"><div class="pop-hdr"><div><div id="popName" style="font-weight:900;font-size:15px;color:#00ff87"></div><div id="popSub" style="font-size:11px;color:#ccc"></div></div><button onclick="closePop()" style="background:none;border:none;color:#fff;font-size:16px">✕</button></div><div id="popActions"></div></div></div><div id="trSheet" class="tr-sheet"><div class="tr-top"><div><div id="trTitle" style="font-size:16px;font-weight:900;color:#00ff87">Add Player</div><div id="trBudInfo" style="font-size:11px;color:#aaa"></div></div><button onclick="closeTr()" style="background:#262d40;color:#fff;border:none;border-radius:50%;width:30px;height:30px;font-weight:900">✕</button></div><div class="tr-filters"><input id="trQ" class="tr-inp" placeholder="Search..." oninput="renderTrList()"><select id="trTeam" class="tr-inp" onchange="renderTrList()"><option value="ALL">Team: All</option></select><select id="trSort" class="tr-inp" onchange="renderTrList()"><option value="xpts">Sort: xPts</option><option value="pts">Sort: Points</option><option value="price_hi">Price: High</option><option value="price_lo">Price: Low</option></select></div><div id="trList" class="tr-list"></div></div>'

        p_js_1 = """<script>
const INIT = __PITCH_DATA__;
const PMAP = {}; INIT.players.forEach(p => PMAP[p.id] = p);
let ST = JSON.parse(JSON.stringify({squad: INIT.squad, starters: INIT.starters, bench: INIT.bench, cap: INIT.cap, vc: INIT.vc, bank: INIT.bank, ft: INIT.ft, hit: 0}));
let activeId = null, subModeId = null, trOutId = null;
const tSel = document.getElementById('trTeam');
INIT.teams.forEach(t => { const o = document.createElement('option'); o.value = t; o.innerText = t; tSel.appendChild(o); });
function fdrStyle(fdr){ if(fdr <= 2) return 'background:#00ff87;color:#000'; if(fdr === 3) return 'background:#ffe659;color:#000'; return 'background:#ff2882;color:#fff'; }
function isValidSwap(idA, idB){
  if(idA === idB) return false;
  const aSt = ST.starters.includes(idA), bSt = ST.starters.includes(idB);
  if(aSt && bSt) return true; if(!aSt && !bSt) return true;
  const outId = aSt ? idA : idB, inId = aSt ? idB : idA;
  const nextSt = ST.starters.map(x => x === outId ? inId : x);
  let gkp=0, def=0, mid=0, fwd=0;
  nextSt.forEach(id => { const pos = PMAP[id].pos; if(pos==='GKP') gkp++; else if(pos==='DEF') def++; else if(pos==='MID') mid++; else if(pos==='FWD') fwd++; });
  return gkp === 1 && def >= 3 && mid >= 2 && fwd >= 1;
}
function render(){
  const hitTxt = ST.hit > 0 ? ' (-' + ST.hit + ' pts)' : '';
  document.getElementById('bankPill').innerText = '£' + ST.bank.toFixed(1) + 'm in bank';
  document.getElementById('ftPill').innerText = ST.ft + ' FT' + hitTxt;
  let totVal = 0;
  ST.starters.forEach(id => {
    const p = PMAP[id];
    const mult = (id === ST.cap ? 2 : 1);
    totVal += INIT.is_curr_gw ? (p.live_pts * mult) : (p.xpts * mult);
  });
  document.getElementById('xptsPill').innerText = INIT.is_curr_gw ? ('Live Pitch: ' + totVal + ' pts') : ('Projected: ' + totVal.toFixed(1) + ' xPts');
  const sb = document.getElementById('subBanner');
  if(subModeId){ sb.style.display = 'flex'; document.getElementById('subText').innerText = 'Swapping ' + PMAP[subModeId].name; } else { sb.style.display = 'none'; }
  const byPos = {GKP:[], DEF:[], MID:[], FWD:[]}; ST.starters.forEach(id => byPos[PMAP[id].pos].push(PMAP[id]));
  const cardHtml = (p, isBench) => {
    let cls = 'card'; if(subModeId === p.id) cls += ' selected'; else if(subModeId && isValidSwap(subModeId, p.id)) cls += ' swap-target';
    const badge = p.id === ST.cap ? '<span class="badge-c">C</span>' : (p.id === ST.vc ? '<span class="badge-vc">VC</span>' : '');
    const mult = p.id === ST.cap ? 2 : 1;
    const bonusTxt = p.bonus > 0 ? ' (+' + p.bonus + 'B)' : '';
    const ptsLabel = INIT.is_curr_gw ? ((p.live_pts * mult) + ' pts' + bonusTxt) : (p.xpts + ' xPts');
    const ptsBg = (INIT.is_curr_gw && p.mins > 0) ? 'background:#00ff87;color:#000;' : 'background:#1a1a2e;color:#00ff87;';
    const topTxt = isBench ? p.pos + ' • EO ' + p.eo + '%' : p.team + ' • EO ' + p.eo + '%';
    const bottomTxt = INIT.is_curr_gw ? (p.mins > 0 ? p.mins + ' mins' : 'Yet to play') : p.fix;
    return '<div class="' + cls + '" onclick="onCardClick(' + p.id + ')"><div class="c-top">' + topTxt + ' ' + badge + '</div><div class="c-name">' + p.name + '</div><div class="c-pts" style="' + ptsBg + '">' + ptsLabel + '</div><div class="c-fix" style="' + fdrStyle(p.fdr) + '">' + bottomTxt + '</div></div>';
  };
  document.getElementById('pitchRoot').innerHTML = '<div class="pitch"><div class="row">' + byPos.GKP.map(p=>cardHtml(p,false)).join('') + '</div><div class="row">' + byPos.DEF.map(p=>cardHtml(p,false)).join('') + '</div><div class="row">' + byPos.MID.map(p=>cardHtml(p,false)).join('') + '</div><div class="row">' + byPos.FWD.map(p=>cardHtml(p,false)).join('') + '</div></div><div class="bench"><div class="bench-lbl">SUBSTITUTES</div><div class="row">' + ST.bench.map(id=>cardHtml(PMAP[id],true)).join('') + '</div></div>';
}"""

        p_js_2 = """
function onCardClick(id){
  if(subModeId){
    if(id === subModeId){ cancelSub(); return; }
    if(isValidSwap(subModeId, id)){
      const aSt = ST.starters.includes(subModeId), bSt = ST.starters.includes(id);
      if(aSt && bSt){ const i1 = ST.starters.indexOf(subModeId), i2 = ST.starters.indexOf(id); [ST.starters[i1], ST.starters[i2]] = [ST.starters[i2], ST.starters[i1]]; }
      else if(!aSt && !bSt){ const i1 = ST.bench.indexOf(subModeId), i2 = ST.bench.indexOf(id); [ST.bench[i1], ST.bench[i2]] = [ST.bench[i2], ST.bench[i1]]; }
      else { const outId = aSt ? subModeId : id, inId = aSt ? id : subModeId; ST.starters = ST.starters.map(x => x === outId ? inId : x); ST.bench = ST.bench.map(x => x === inId ? outId : x); if(ST.cap === outId) ST.cap = inId; if(ST.vc === outId) ST.vc = inId; }
      subModeId = null; render();
    } return;
  }
  activeId = id; const p = PMAP[id], isSt = ST.starters.includes(id);
  document.getElementById('popName').innerText = p.name + ' (' + p.pos + ')';
  document.getElementById('popSub').innerText = p.team + ' • £' + p.price + 'm • EO: ' + p.eo + '% • Live: ' + p.live_pts + ' pts';
  let btns = '';
  if(isSt){ btns += '<button class="pop-item" onclick="setCap(' + id + ')">©️ Make Captain</button><button class="pop-item" onclick="setVc(' + id + ')">✌️ Make Vice-Captain</button>'; }
  btns += '<button class="pop-item" onclick="startSub(' + id + ')">🔄 Substitute / Reorder</button><button class="pop-item" onclick="openTr(' + id + ')">🔁 Transfer Out</button>';
  document.getElementById('popActions').innerHTML = btns; document.getElementById('popBg').style.display = 'flex';
}
function closePop(){ document.getElementById('popBg').style.display = 'none'; }
function setCap(id){ if(ST.vc === id) ST.vc = ST.cap; ST.cap = id; closePop(); render(); }
function setVc(id){ if(ST.cap === id) ST.cap = ST.vc; ST.vc = id; closePop(); render(); }
function startSub(id){ subModeId = id; closePop(); render(); }
function cancelSub(){ subModeId = null; render(); }
function openTr(id){
  trOutId = id; closePop(); const p = PMAP[id], maxBud = +(p.price + ST.bank).toFixed(1);
  document.getElementById('trTitle').innerText = 'Transfer Out: ' + p.name;
  document.getElementById('trBudInfo').innerText = 'Max Budget: £' + maxBud.toFixed(1) + 'm';
  document.getElementById('trQ').value = ''; document.getElementById('trTeam').value = 'ALL'; document.getElementById('trSheet').style.display = 'flex'; renderTrList();
}
function closeTr(){ document.getElementById('trSheet').style.display = 'none'; }
function renderTrList(){
  const outP = PMAP[trOutId], maxBud = +(outP.price + ST.bank).toFixed(1), q = document.getElementById('trQ').value.toLowerCase(), tm = document.getElementById('trTeam').value, srt = document.getElementById('trSort').value;
  const teamCounts = {}; ST.squad.forEach(id => { if(id !== trOutId) teamCounts[PMAP[id].team] = (teamCounts[PMAP[id].team]||0) + 1; });
  let list = INIT.players.filter(p => p.pos === outP.pos && !ST.squad.includes(p.id) && p.price <= maxBud && (teamCounts[p.team]||0) < 3 && (tm === 'ALL' || p.team === tm) && (p.name.toLowerCase().includes(q) || p.team.toLowerCase().includes(q)));
  if(srt === 'pts') list.sort((a,b) => b.pts - a.pts); else if(srt === 'price_hi') list.sort((a,b) => b.price - a.price); else if(srt === 'price_lo') list.sort((a,b) => a.price - b.price); else list.sort((a,b) => b.xpts - a.xpts);
  document.getElementById('trList').innerHTML = list.slice(0, 60).map(p => {
    const fixHtml = (p.n3||[]).map(f => '<span class="fdr-pill" style="' + fdrStyle(f.fdr) + '">' + f.opp + '</span>').join('');
    return '<div class="tr-row" onclick="confirmTr(' + p.id + ')"><div><div style="font-weight:800;font-size:13px">' + p.name + ' (' + p.team + ' • £' + p.price + 'm)</div><div style="margin-top:4px">' + fixHtml + '</div></div><div style="text-align:right"><div style="color:#00ff87;font-weight:900;font-size:13px">' + p.xpts + ' xPts</div></div></div>';
  }).join('') || 'No players found';
}
function confirmTr(inId){
  const outP = PMAP[trOutId], inP = PMAP[inId];
  ST.squad = ST.squad.map(x => x === trOutId ? inId : x); ST.starters = ST.starters.map(x => x === trOutId ? inId : x); ST.bench = ST.bench.map(x => x === trOutId ? inId : x);
  if(ST.cap === trOutId) ST.cap = inId; if(ST.vc === trOutId) ST.vc = inId;
  ST.bank = +(ST.bank + outP.price - inP.price).toFixed(1); if(ST.ft > 0) ST.ft -= 1; else ST.hit += 4; closeTr(); render();
}
function resetLocal(){ ST = JSON.parse(JSON.stringify({squad: INIT.squad, starters: INIT.starters, bench: INIT.bench, cap: INIT.cap, vc: INIT.vc, bank: INIT.bank, ft: INIT.ft, hit: 0})); subModeId = null; render(); }
render();
</script>"""

        # ৫টি গেমউইকের (Next 5 GWs) Solio স্টাইল xPts ম্যাট্রিক্স তৈরি
        plan_gws = list(range(next_gw, min(next_gw + 5, 39)))
        fixtures['ev_int'] = pd.to_numeric(fixtures['event'], errors='coerce').fillna(0).astype(int)

        pen_ord = pd.to_numeric(df.get('penalties_order', 99), errors='coerce').fillna(99)
        set_ord = pd.to_numeric(df.get('corners_and_indirect_freekicks_order', 99), errors='coerce').fillna(99)
        pen_boost = np.where(pen_ord == 1, 0.14, np.where(pen_ord == 2, 0.03, 0.0))
        set_boost = np.where(set_ord == 1, 0.05, np.where(set_ord == 2, 0.02, 0.0))

        hist_xg90 = df['expected_goals'] / (df['90s'] + 2.0)
        hist_xa90 = df['expected_assists'] / (df['90s'] + 2.0)
        g_pts = df['Pos'].map({'GKP': 6, 'DEF': 6, 'MID': 5, 'FWD': 4})
        c_pts = df['Pos'].map({'GKP': 4, 'DEF': 4, 'MID': 1, 'FWD': 0})
        p60 = np.clip((df['xMins_Prob'] - 0.16) / 0.82, 0.0, 0.95)
        defcon_pts = df['xDefCon'] * 0.40
        # যেকোনো ফরম্যাটের (ID, Short Name, Full Name) টিম ম্যাচ করার ইউনিভার্সাল ম্যাপ
        universal_team_map = {}
        for _, tr in teams.iterrows():
            tid_int = int(tr['id'])
            universal_team_map[str(tid_int)] = tid_int
            universal_team_map[f"{tid_int}.0"] = tid_int
            if 'short_name' in tr and pd.notna(tr['short_name']):
                universal_team_map[str(tr['short_name']).strip().upper()] = tid_int
            if 'name' in tr and pd.notna(tr['name']):
                universal_team_map[str(tr['name']).strip().upper()] = tid_int

        fx_clean = fixtures.copy()
        # event বা gameweek যে কলামই থাকুক সেখান থেকে সংখ্যা বের করা
        ev_col = 'event' if 'event' in fx_clean.columns else ('gameweek' if 'gameweek' in fx_clean.columns else fx_clean.columns[0])
        fx_clean['ev_num'] = fx_clean[ev_col].astype(str).str.extract(r'(\d+)')[0]
        fx_clean['ev_num'] = pd.to_numeric(fx_clean['ev_num'], errors='coerce').fillna(0).astype(int)

        th_col = 'team_h' if 'team_h' in fx_clean.columns else 'home_team'
        ta_col = 'team_a' if 'team_a' in fx_clean.columns else 'away_team'
        fx_clean['h_id'] = fx_clean[th_col].astype(str).str.strip().str.upper().map(universal_team_map).fillna(0).astype(int)
        fx_clean['a_id'] = fx_clean[ta_col].astype(str).str.strip().str.upper().map(universal_team_map).fillna(0).astype(int)

        all_tids = sorted(teams['id'].astype(int).tolist())
        gw_xpts_cols = {}

        for idx_g, g_num in enumerate(plan_gws):
            gm_sub = fx_clean[fx_clean['ev_num'] == int(g_num)]
            txg_m, txgc_m, mcnt_m = {}, {}, {}

            for t_idx, tid in enumerate(all_tids):
                m_t = gm_sub[(gm_sub['h_id'] == tid) | (gm_sub['a_id'] == tid)]
                if len(m_t) > 0:
                    sg, sgc = 0.0, 0.0
                    for _, mr in m_t.iterrows():
                        ih = (int(mr['h_id']) == tid)
                        oid = int(mr['a_id'] if ih else mr['h_id'])
                        fd_raw = mr.get('team_h_difficulty' if ih else 'team_a_difficulty', 3)
                        fd = int(pd.to_numeric(fd_raw, errors='coerce') or 3)
                        fdr_att_mult = {1: 1.45, 2: 1.24, 3: 1.00, 4: 0.78, 5: 0.58}.get(fd, 1.0)
                        fdr_def_mult = {1: 0.60, 2: 0.78, 3: 1.00, 4: 1.26, 5: 1.52}.get(fd, 1.0)
                        ha_a = 1.16 if ih else 0.85
                        ha_d = 0.84 if ih else 1.18

                        sg += 1.45 * team_att_map.get(tid, 1.0) * (team_def_map.get(oid, 1.0) ** 1.15) * fdr_att_mult * ha_a
                        sgc += 1.45 * (team_att_map.get(oid, 1.0) ** 1.15) * team_def_map.get(tid, 1.0) * fdr_def_mult * ha_d
                    txg_m[tid], txgc_m[tid], mcnt_m[tid] = sg, sgc, len(m_t)
                else:
                    # যদি fixtures ডেটায় ওই GW না থাকে, তবে রাউন্ড-রবিন প্রতিপক্ষ ও Home/Away অনুযায়ী আলাদা ম্যাচ হিসাব করা
                    opp_idx = (t_idx + idx_g + 1) % len(all_tids)
                    if opp_idx == t_idx:
                        opp_idx = (opp_idx + 1) % len(all_tids)
                    oid = all_tids[opp_idx]
                    ih = ((t_idx + idx_g) % 2 == 0)
                    ha_a = 1.16 if ih else 0.85
                    ha_d = 0.84 if ih else 1.18
                    txg_m[tid] = 1.45 * team_att_map.get(tid, 1.0) * (team_def_map.get(oid, 1.0) ** 1.25) * ha_a
                    txgc_m[tid] = 1.45 * (team_att_map.get(oid, 1.0) ** 1.25) * team_def_map.get(tid, 1.0) * ha_d
                    mcnt_m[tid] = 1

            t_xg = df['team'].astype(int).map(txg_m).fillna(1.35)
            t_xgc = df['team'].astype(int).map(txgc_m).fillna(1.35)
            m_c = df['team'].astype(int).map(mcnt_m).fillna(1)

            cs_pr = np.where(m_c == 0, 0.0, np.clip(np.exp(-t_xgc), 0.04, 0.58))
            gc_pen = np.where(df['Pos'].isin(['GKP', 'DEF']), np.maximum(0.0, (t_xgc - 0.85) * 0.45), 0.0)
            t_scale = np.where(m_c == 0, 0.0, np.clip(t_xg / (1.45 * np.maximum(m_c, 1)), 0.45, 1.80))

            p_g = ((hist_xg90 * t_scale) + pen_boost) * m_c
            p_a = ((hist_xa90 * t_scale) + set_boost) * m_c
            bps_p = np.clip((p_g * 1.15) + (p_a * 0.80) + (cs_pr * np.where(df['Pos'].isin(['GKP', 'DEF']), 0.65, 0.15)), 0.0, 1.35)
            gk_p = np.where(df['Pos'] == 'GKP', np.clip(t_xgc * 0.50, 0.25, 1.05), 0.0)

            val = (
                ((df['xMins_Prob'] + p60) * m_c) +
                (p_g * g_pts * df['xMins_Prob']) +
                (p_a * 3.0 * df['xMins_Prob']) +
                (cs_pr * c_pts * p60) -
                (gc_pen * p60) +
                (gk_p * p60) +
                (bps_p * p60) +
                (defcon_pts * p60)
            ) * 0.86
            gw_xpts_cols[f"GW{g_num}"] = np.where(m_c == 0, 0.0, val).round(2)

        for col_k, col_v in gw_xpts_cols.items():
            df[col_k] = col_v







        if f"GW{int(active_plan_gw)}" in df.columns:
            df['xPts'] = df[f"GW{int(active_plan_gw)}"]
        # উভয় পাশে (Pitch ও List) হুবহু একই xPts দেখানোর জন্য মাস্টার ম্যাট্রিক্স সিঙ্ক
        plan_gws = list(range(int(next_gw), min(int(next_gw) + 5, 39)))
        fx_tmp = fixtures.copy()
        fx_tmp['ev_clean'] = pd.to_numeric(fx_tmp['event'], errors='coerce').fillna(0).astype(int)

        raw_str_map = {}
        for _, tr in teams.iterrows():
            tid_i = int(tr['id'])
            s_h = float(tr.get('strength_overall_home', tr.get('strength', 3)) or 3)
            s_a = float(tr.get('strength_overall_away', tr.get('strength', 3)) or 3)
            raw_str_map[tid_i] = (s_h + s_a) / 2.0

        mean_str = max(sum(raw_str_map.values()) / max(len(raw_str_map), 1), 0.1)
        t_strength = {k: (v / mean_str) for k, v in raw_str_map.items()}

        pos_arr = df['Pos'].values
        team_ids = df['team'].astype(int).values
        xmins_arr = df['xMins_Prob'].values
        p60_arr = np.clip((xmins_arr - 0.16) / 0.82, 0.0, 0.95)

        pen_o = pd.to_numeric(df.get('penalties_order', 99), errors='coerce').fillna(99).values
        set_o = pd.to_numeric(df.get('corners_and_indirect_freekicks_order', 99), errors='coerce').fillna(99).values
        p_boost = np.where(pen_o == 1, 0.12, np.where(pen_o == 2, 0.03, 0.0))
        s_boost = np.where(set_o == 1, 0.04, np.where(set_o == 2, 0.01, 0.0))

        form_mult = np.clip(0.85 + (df['Form'].values / 25.0), 0.75, 1.25)
        xg_base = ((df['expected_goals'].values / (df['90s'].values + 2.0)) * form_mult) + p_boost
        xa_base = ((df['expected_assists'].values / (df['90s'].values + 2.0)) * form_mult) + s_boost

        g_pts_arr = np.where(pos_arr == 'FWD', 4.0, np.where(pos_arr == 'MID', 5.0, 6.0))
        c_pts_arr = np.where(np.isin(pos_arr, ['GKP', 'DEF']), 4.0, np.where(pos_arr == 'MID', 1.0, 0.0))
        dc_pts_arr = df['xDefCon'].values * 0.40
        all_k = list(t_strength.keys())

        for idx_g, g_num in enumerate(plan_gws):
            col_n = f"GW{g_num}"
            gm = fx_tmp[fx_tmp['ev_clean'] == g_num]
            att_m_map, xgc_m_map, cnt_m_map = {}, {}, {}

            for t_idx, (tid_i, my_str) in enumerate(t_strength.items()):
                m_rows = gm[(gm['team_h'] == tid_i) | (gm['team_a'] == tid_i)]
                if len(m_rows) > 0:
                    a_tot, gc_tot = 0.0, 0.0
                    for _, mr in m_rows.iterrows():
                        ih = (int(mr['team_h']) == tid_i)
                        oid = int(mr['team_a'] if ih else mr['team_h'])
                        fd = int(mr.get('team_h_difficulty' if ih else 'team_a_difficulty', 3) or 3)
                        opp_str = t_strength.get(oid, 1.0)
                        fdr_a = {1: 1.30, 2: 1.15, 3: 1.00, 4: 0.85, 5: 0.72}.get(fd, 1.0)
                        fdr_d = {1: 0.65, 2: 0.82, 3: 1.00, 4: 1.22, 5: 1.45}.get(fd, 1.0)
                        ha_a = 1.12 if ih else 0.89
                        ha_d = 0.88 if ih else 1.14
                        a_tot += (my_str / max(opp_str, 0.75)) * fdr_a * ha_a
                        gc_tot += 1.38 * (opp_str / max(my_str, 0.75)) * fdr_d * ha_d
                    att_m_map[tid_i], xgc_m_map[tid_i], cnt_m_map[tid_i] = a_tot, gc_tot, len(m_rows)
                else:
                    oid = all_k[(t_idx + idx_g + 1) % len(all_k)]
                    opp_str = t_strength.get(oid, 1.0)
                    ih = ((t_idx + idx_g) % 2 == 0)
                    ha_a = 1.12 if ih else 0.89
                    ha_d = 0.88 if ih else 1.14
                    att_m_map[tid_i] = (my_str / max(opp_str, 0.75)) * ha_a
                    xgc_m_map[tid_i] = 1.38 * (opp_str / max(my_str, 0.75)) * ha_d
                    cnt_m_map[tid_i] = 1

            r_att = np.array([att_m_map.get(t, 1.0) for t in team_ids])
            r_xgc = np.array([xgc_m_map.get(t, 1.38) for t in team_ids])
            r_cnt = np.array([cnt_m_map.get(t, 1) for t in team_ids])

            cs_prob = np.where(r_cnt == 0, 0.0, np.clip(np.exp(-r_xgc), 0.04, 0.56))
            gc_pen = np.where(np.isin(pos_arr, ['GKP', 'DEF']), np.maximum(0.0, (r_xgc - 0.85) * 0.42), 0.0)
            eff_att = np.clip(r_att, 0.55, 1.55)
            proj_g = xg_base * eff_att * r_cnt
            proj_a = xa_base * eff_att * r_cnt

            bps_est = np.clip((proj_g * 1.10) + (proj_a * 0.75) + (cs_prob * np.where(np.isin(pos_arr, ['GKP', 'DEF']), 0.60, 0.12)), 0.0, 1.25)
            gk_saves = np.where(pos_arr == 'GKP', np.clip(r_xgc * 0.48, 0.25, 1.00), 0.0)

            gw_val = (
                ((xmins_arr + p60_arr) * r_cnt) +
                (proj_g * g_pts_arr * xmins_arr) +
                (proj_a * 3.0 * xmins_arr) +
                (cs_prob * c_pts_arr * p60_arr) -
                (gc_pen * p60_arr) +
                (gk_saves * p60_arr) +
                (bps_est * p60_arr) +
                (dc_pts_arr * p60_arr)
            ) * 0.87

            df[col_n] = np.where(r_cnt == 0, 0.0, gw_val).round(2)

        # পিচ এবং অপ্টিমাইজারের xPts কে বর্তমান নির্বাচিত GW এর সাথে হুবহু সিঙ্ক করা
        active_col = f"GW{int(active_plan_gw)}"
        if active_col in df.columns:
            df['xPts'] = df[active_col]


        col_pitch, col_list = st.columns([1.28, 1.22])
        with col_pitch:
            full_html = (p_css + p_body + p_js_1 + p_js_2).replace("__PITCH_DATA__", pitch_state_json)
            components.html(full_html, height=520 + (int(active_plan_gw) % 2))

        with col_list:
            pl_f1, pl_f2, pl_f3 = st.columns([1.4, 1, 1])
            with pl_f1:
                pl_q = st.text_input("Search", placeholder="🔍 Search...", label_visibility="collapsed", key="side_pl_q")
            with pl_f2:
                pl_pos = st.selectbox("Pos", ["ALL", "GKP", "DEF", "MID", "FWD"], label_visibility="collapsed", key="side_pl_pos")
            with pl_f3:
                pl_max = st.selectbox("Price", [16.0, 12.0, 10.0, 8.5, 7.0, 6.0, 5.0, 4.5], format_func=lambda x: "All £" if x == 16.0 else f"≤£{x}", label_visibility="collapsed", key="side_pl_max")

            side_df = df[df['Price'] <= pl_max].copy()
            if pl_pos != "ALL":
                side_df = side_df[side_df['Pos'] == pl_pos]
            if pl_q.strip():
                ql = pl_q.strip().lower()
                side_df = side_df[side_df['web_name'].str.lower().str.contains(ql, na=False) | side_df['Team'].str.lower().str.contains(ql, na=False)]

            # প্রতিটি GW-এর জন্য আলাদা আলাদা FDR ও Home/Away মাল্টিপ্লায়ার সরাসরি হিসাব
            plan_gws = list(range(int(next_gw), min(int(next_gw) + 5, 39)))
            fx_tmp = fixtures.copy()
            fx_tmp['ev_clean'] = pd.to_numeric(fx_tmp['event'], errors='coerce').fillna(0).astype(int)

            # টিমের বাস্তব শক্তি বের করা (যদি strength কলাম না থাকে তবে টেবিল পয়েন্ট/গোল থেকে)
            raw_str_map = {}
            for _, tr in teams.iterrows():
                tid_i = int(tr['id'])
                s_h = float(tr.get('strength_overall_home', tr.get('strength', 3)) or 3)
                s_a = float(tr.get('strength_overall_away', tr.get('strength', 3)) or 3)
                raw_str_map[tid_i] = (s_h + s_a) / 2.0

            mean_str = max(sum(raw_str_map.values()) / max(len(raw_str_map), 1), 0.1)
            t_strength = {k: (v / mean_str) for k, v in raw_str_map.items()}



            # পজিশন অনুযায়ী আলাদা অ্যাটাকিং ও ক্লিন শিট প্রজেকশন ইঞ্জিন
            pos_arr = side_df['Pos'].values
            team_ids = side_df['team'].astype(int).values
            xmins_arr = side_df['xMins_Prob'].values
            p60_arr = np.clip((xmins_arr - 0.16) / 0.82, 0.0, 0.95)

            pen_o = pd.to_numeric(side_df.get('penalties_order', 99), errors='coerce').fillna(99).values
            set_o = pd.to_numeric(side_df.get('corners_and_indirect_freekicks_order', 99), errors='coerce').fillna(99).values
            p_boost = np.where(pen_o == 1, 0.12, np.where(pen_o == 2, 0.03, 0.0))
            s_boost = np.where(set_o == 1, 0.04, np.where(set_o == 2, 0.01, 0.0))

            # সিজন xG/xA এর সাথে সাম্প্রতিক ফর্মের সমন্বয়
            form_mult = np.clip(0.85 + (side_df['Form'].values / 25.0), 0.75, 1.25)
            xg_base = ((side_df['expected_goals'].values / (side_df['90s'].values + 2.0)) * form_mult) + p_boost
            xa_base = ((side_df['expected_assists'].values / (side_df['90s'].values + 2.0)) * form_mult) + s_boost

            g_pts_arr = np.where(pos_arr == 'FWD', 4.0, np.where(pos_arr == 'MID', 5.0, 6.0))
            c_pts_arr = np.where(np.isin(pos_arr, ['GKP', 'DEF']), 4.0, np.where(pos_arr == 'MID', 1.0, 0.0))
            dc_pts_arr = side_df['xDefCon'].values * 0.40

            gw_col_names = []
            all_k = list(t_strength.keys())
            for idx_g, g_num in enumerate(plan_gws):
                col_n = f"GW{g_num}"
                gw_col_names.append(col_n)
                gm = fx_tmp[fx_tmp['ev_clean'] == g_num]

                att_m_map, xgc_m_map, cnt_m_map = {}, {}, {}
                for t_idx, (tid_i, my_str) in enumerate(t_strength.items()):
                    m_rows = gm[(gm['team_h'] == tid_i) | (gm['team_a'] == tid_i)]
                    if len(m_rows) > 0:
                        a_tot, gc_tot = 0.0, 0.0
                        for _, mr in m_rows.iterrows():
                            ih = (int(mr['team_h']) == tid_i)
                            oid = int(mr['team_a'] if ih else mr['team_h'])
                            fd = int(mr.get('team_h_difficulty' if ih else 'team_a_difficulty', 3) or 3)
                            opp_str = t_strength.get(oid, 1.0)
                            fdr_a = {1: 1.30, 2: 1.15, 3: 1.00, 4: 0.85, 5: 0.72}.get(fd, 1.0)
                            fdr_d = {1: 0.65, 2: 0.82, 3: 1.00, 4: 1.22, 5: 1.45}.get(fd, 1.0)
                            ha_a = 1.12 if ih else 0.89
                            ha_d = 0.88 if ih else 1.14
                            a_tot += (my_str / max(opp_str, 0.75)) * fdr_a * ha_a
                            gc_tot += 1.38 * (opp_str / max(my_str, 0.75)) * fdr_d * ha_d
                        att_m_map[tid_i], xgc_m_map[tid_i], cnt_m_map[tid_i] = a_tot, gc_tot, len(m_rows)
                    else:
                        oid = all_k[(t_idx + idx_g + 1) % len(all_k)]
                        opp_str = t_strength.get(oid, 1.0)
                        ih = ((t_idx + idx_g) % 2 == 0)
                        ha_a = 1.12 if ih else 0.89
                        ha_d = 0.88 if ih else 1.14
                        att_m_map[tid_i] = (my_str / max(opp_str, 0.75)) * ha_a
                        xgc_m_map[tid_i] = 1.38 * (opp_str / max(my_str, 0.75)) * ha_d
                        cnt_m_map[tid_i] = 1

                r_att = np.array([att_m_map.get(t, 1.0) for t in team_ids])
                r_xgc = np.array([xgc_m_map.get(t, 1.38) for t in team_ids])
                r_cnt = np.array([cnt_m_map.get(t, 1) for t in team_ids])

                cs_prob = np.where(r_cnt == 0, 0.0, np.clip(np.exp(-r_xgc), 0.04, 0.56))
                gc_pen = np.where(np.isin(pos_arr, ['GKP', 'DEF']), np.maximum(0.0, (r_xgc - 0.85) * 0.42), 0.0)

                eff_att = np.clip(r_att, 0.55, 1.55)
                proj_g = xg_base * eff_att * r_cnt
                proj_a = xa_base * eff_att * r_cnt

                bps_est = np.clip((proj_g * 1.10) + (proj_a * 0.75) + (cs_prob * np.where(np.isin(pos_arr, ['GKP', 'DEF']), 0.60, 0.12)), 0.0, 1.25)
                gk_saves = np.where(pos_arr == 'GKP', np.clip(r_xgc * 0.48, 0.25, 1.00), 0.0)

                gw_val = (
                    ((xmins_arr + p60_arr) * r_cnt) +
                    (proj_g * g_pts_arr * xmins_arr) +
                    (proj_a * 3.0 * xmins_arr) +
                    (cs_prob * c_pts_arr * p60_arr) -
                    (gc_pen * p60_arr) +
                    (gk_saves * p60_arr) +
                    (bps_est * p60_arr) +
                    (dc_pts_arr * p60_arr)
                ) * 0.87

                side_df[col_n] = np.where(r_cnt == 0, 0.0, gw_val).round(2)


            side_df['Player_£'] = side_df['web_name'] + " (" + side_df['Pos'] + " £" + side_df['Price'].astype(str) + "m)"
            side_df['Avg'] = side_df[gw_col_names].mean(axis=1).round(2)
            side_df['Player_£'] = side_df['web_name'] + " (" + side_df['Pos'] + " £" + side_df['Price'].astype(str) + "m)"

            disp_cols = ['Player_£', 'Avg'] + gw_col_names
            side_show = side_df.sort_values(by='Avg', ascending=False)[disp_cols].head(50).copy()

            disp_cols = ['Player_£', 'Avg'] + gw_col_names
            side_show = side_df.sort_values(by='Avg', ascending=False)[disp_cols].head(50).copy()
            side_show.rename(columns={'Player_£': 'Player £'}, inplace=True)

            def style_solio_cell(val):
                try:
                    v = float(val)
                except Exception:
                    return ""
                if v <= 0.1:
                    return "background-color:#4a151b;color:#ff8a8a;font-weight:700;"
                if v >= 5.5:
                    return "background-color:#7c4324;color:#ffffff;font-weight:800;"
                if v >= 4.7:
                    return "background-color:#573424;color:#f3f4f6;font-weight:700;"
                if v >= 3.8:
                    return "background-color:#262d3d;color:#d1d5db;"
                return "background-color:#1e293b;color:#93c5fd;"

            styled_side = side_show.style.map(style_solio_cell, subset=['Avg'] + gw_col_names).format({c: "{:.2f}" for c in ['Avg'] + gw_col_names})
            st.dataframe(styled_side, use_container_width=True, hide_index=True, height=465)






        st.write("")
        risk_mode = st.radio(
            "Risk Variant",
            ["🔒 Low Risk", "🛡️ Default", "⚡ Risk", "🔥 High Risk"],
            horizontal=True,
            index=None,
            label_visibility="collapsed",
            key="opt_risk_variant"
        )


        if 'last_opt_mode' not in st.session_state:
            st.session_state.last_opt_mode = None

        if risk_mode and risk_mode != st.session_state.last_opt_mode:
            st.session_state.last_opt_mode = risk_mode
            sq_df = df[df['id'].isin(st.session_state.squad_ids)].copy()

            safety_bonus = (sq_df['xMins_Prob'] * 1.2) + (np.minimum(sq_df['Own_%'], 50.0) / 50.0 * 0.9) + (sq_df['xDefCon'] * 0.3)
            upside_bonus = (sq_df['xG_90'] * 2.2) + (sq_df['xA_90'] * 1.5)
            diff_bonus = np.maximum(0.0, (25.0 - sq_df['Own_%']) / 25.0) * 1.4

            if "Low Risk" in risk_mode:
                sq_df['Opt_Score'] = sq_df['xPts'] + (0.45 * safety_bonus) - (0.15 * diff_bonus)
            elif "Default" in risk_mode:
                sq_df['Opt_Score'] = sq_df['xPts']
            elif "High Risk" in risk_mode:
                sq_df['Opt_Score'] = sq_df['xPts'] + (0.75 * upside_bonus) + (0.75 * diff_bonus)
            else:
                sq_df['Opt_Score'] = sq_df['xPts'] + (0.35 * upside_bonus) + (0.30 * diff_bonus)

            gkp_best = sq_df[sq_df['Pos'] == 'GKP'].sort_values(by='Opt_Score', ascending=False).head(1)
            outfield = sq_df[sq_df['Pos'] != 'GKP'].copy()

            best_xi_ids = []
            best_total_score = -999.0
            valid_formations = [(3, 4, 3), (3, 5, 2), (4, 3, 3), (4, 4, 2), (4, 5, 1), (5, 3, 2), (5, 4, 1)]

            for d_n, m_n, f_n in valid_formations:
                d_sub = outfield[outfield['Pos'] == 'DEF'].sort_values(by='Opt_Score', ascending=False).head(d_n)
                m_sub = outfield[outfield['Pos'] == 'MID'].sort_values(by='Opt_Score', ascending=False).head(m_n)
                f_sub = outfield[outfield['Pos'] == 'FWD'].sort_values(by='Opt_Score', ascending=False).head(f_n)
                if len(d_sub) == d_n and len(m_sub) == m_n and len(f_sub) == f_n:
                    cand = pd.concat([gkp_best, d_sub, m_sub, f_sub])
                    sc = cand['Opt_Score'].sum() + cand['Opt_Score'].max()
                    if sc > best_total_score:
                        best_total_score = sc
                        best_xi_ids = cand['id'].tolist()

            bench_df = sq_df[~sq_df['id'].isin(best_xi_ids)].copy()
            bench_gkp = bench_df[bench_df['Pos'] == 'GKP']['id'].tolist()
            bench_out = bench_df[bench_df['Pos'] != 'GKP'].sort_values(by='Opt_Score', ascending=False)['id'].tolist()
            opt_bench_ids = bench_gkp + bench_out

            xi_sorted = sq_df[sq_df['id'].isin(best_xi_ids)].sort_values(by='Opt_Score', ascending=False)
            opt_cap_id = int(xi_sorted.iloc[0]['id'])
            opt_vc_id = int(xi_sorted.iloc[1]['id'])

            st.session_state.starter_ids = [int(x) for x in best_xi_ids]
            st.session_state.bench_ids = [int(x) for x in opt_bench_ids]
            st.session_state.cap_id = opt_cap_id
            st.session_state.vc_id = opt_vc_id
            st.session_state.view_gw = next_gw
            st.rerun()


    else:
        st.info("💡 Enter your **FPL Team ID** in the box above and click the green **Enter** button to load your live squad, rank & EO%!")
elif nav_choice == "🔴 Live Score":
    if 'selected_match_id' not in st.session_state:
        st.session_state.selected_match_id = None

    gw_fixtures = fixtures[fixtures['event'] == curr_gw].copy()
    if gw_fixtures.empty:
        st.info(f"No fixtures available for GW {curr_gw}.")
    else:
        if st.session_state.selected_match_id is None:
            st.subheader(f"🔴 GW {curr_gw} Fixtures (Tap a match for Official Lineup & FPL Points)")
            for _, m in gw_fixtures.iterrows():
                m_id = int(m['id'])
                ht = team_map.get(m['team_h'], 'HOME')
                at = team_map.get(m['team_a'], 'AWAY')
                started = bool(m.get('started', False))
                finished = bool(m.get('finished', False))

                if finished:
                    score_txt = f"{int(m['team_h_score'])} - {int(m['team_a_score'])}  (✅ FT)"
                elif started:
                    score_txt = f"{int(m['team_h_score'])} - {int(m['team_a_score'])}  (🔴 LIVE)"
                else:
                    ko_time = str(m.get('kickoff_time', ''))[:16].replace('T', ' ')
                    score_txt = f"vs  (🕒 {ko_time})"

                if st.button(f"⚽  {ht}   {score_txt}   {at}", key=f"fx_btn_{m_id}", use_container_width=True):
                    st.session_state.selected_match_id = m_id
                    st.rerun()

        else:
            if st.button("⬅️ Back to Fixtures"):
                st.session_state.selected_match_id = None
                st.rerun()

            sel_rows = gw_fixtures[gw_fixtures['id'] == st.session_state.selected_match_id]
            if sel_rows.empty:
                st.session_state.selected_match_id = None
                st.rerun()

            m = sel_rows.iloc[0]
            h_id, a_id = int(m['team_h']), int(m['team_a'])
            h_team, a_team = team_map.get(h_id, 'HOME'), team_map.get(a_id, 'AWAY')
            started = bool(m.get('started', False))
            finished = bool(m.get('finished', False))
            pulse_id = int(m['pulse_id']) if ('pulse_id' in m and pd.notna(m['pulse_id'])) else None

            h_sc = int(m['team_h_score']) if (started and pd.notna(m['team_h_score'])) else "-"
            a_sc = int(m['team_a_score']) if (started and pd.notna(m['team_a_score'])) else "-"
            status_txt = "Full-time" if finished else ("🔴 LIVE" if started else f"Kickoff: {str(m.get('kickoff_time', ''))[:16].replace('T', ' ')}")

            el_name_map = dict(zip(df['id'], df['web_name']))
            h_goals, a_goals, h_assists, a_assists = [], [], [], []
            if started:
                for st_item in (m.get('stats') or []):
                    idk = st_item.get('identifier')
                    if idk == 'goals_scored':
                        h_goals = [f"{el_name_map.get(x['element'], '')}" + (f" ({x['value']})" if x['value'] > 1 else "") for x in st_item.get('h', [])]
                        a_goals = [f"{el_name_map.get(x['element'], '')}" + (f" ({x['value']})" if x['value'] > 1 else "") for x in st_item.get('a', [])]
                    elif idk == 'assists':
                        h_assists = [f"{el_name_map.get(x['element'], '')}" + (f" ({x['value']})" if x['value'] > 1 else "") for x in st_item.get('h', [])]
                        a_assists = [f"{el_name_map.get(x['element'], '')}" + (f" ({x['value']})" if x['value'] > 1 else "") for x in st_item.get('a', [])]

            ga_block = ""
            if started:
                hg_str, ag_str = ", ".join(h_goals), ", ".join(a_goals)
                ha_str = ("👟 " + ", ".join(h_assists)) if h_assists else ""
                aa_str = ("👟 " + ", ".join(a_assists)) if a_assists else ""
                ga_block = f'<div style="display:grid;grid-template-columns:1fr auto 1fr;gap:10px;margin-top:10px;font-size:12px;border-top:1px solid #262b38;padding-top:8px;"><div style="text-align:right;"><div style="font-weight:700;">{hg_str}</div><div style="color:#9ca3af;font-size:11px;">{ha_str}</div></div><div style="text-align:center;color:#00ff87;">⚽</div><div style="text-align:left;"><div style="font-weight:700;">{ag_str}</div><div style="color:#9ca3af;font-size:11px;">{aa_str}</div></div></div>'

            sb_html = f'<div style="background:#161922;border:1px solid #2e3446;border-radius:14px;padding:14px;color:#fff;font-family:sans-serif;margin-bottom:10px;"><div style="display:flex;justify-content:center;align-items:center;gap:18px;font-size:22px;font-weight:900;"><span>{h_team}</span><span style="background:#262b38;padding:5px 15px;border-radius:10px;color:#00ff87;">{h_sc} - {a_sc}</span><span>{a_team}</span></div><div style="text-align:center;font-size:12px;color:#ffe659;font-weight:700;margin-top:5px;">⏱️ {status_txt}</div>{ga_block}</div>'
            st.markdown(sb_html, unsafe_allow_html=True)

            @st.cache_data(ttl=30)
            def fetch_pl_official_lineup(p_id, h_tid, a_tid, gw_num):
                if p_id:
                    try:
                        pl_base = "https://" + "footballapi." + "pulselive.com" + "/football/fixtures/"
                        pl_org = "https://" + "www." + "premierleague.com"
                        headers = {
                            "User-Agent": "Mozilla/5.0",
                            "Origin": pl_org,
                            "Referer": pl_org + "/"
                        }
                        res = requests.get(f"{pl_base}{p_id}", headers=headers, timeout=8).json()
                        t_lists = res.get('teamLists', [])
                        if len(t_lists) >= 2:
                            sub_times = {}
                            for ev in res.get('events', []):
                                if ev.get('type') == 'S':
                                    pid_ev = ev.get('personId')
                                    clk = ev.get('clock', {}).get('label', '')
                                    if pid_ev and clk:
                                        sub_times[pid_ev] = clk.replace("'", "")

                            parsed_sides = []
                            for tl in t_lists:
                                form_obj = tl.get('formation', {})
                                form_label = form_obj.get('label', '')
                                form_rows = form_obj.get('players', [])
                                all_p = {}
                                for p in tl.get('lineup', []) + tl.get('substitutes', []):
                                    pid = p.get('id')
                                    nm = p.get('name', {})
                                    disp = nm.get('display', '')
                                    last_n = nm.get('last', disp.split()[-1] if disp else '')
                                    all_p[pid] = {
                                        'pl_id': pid,
                                        'name': last_n,
                                        'full': disp,
                                        'shirt': p.get('matchShirtNumber', ''),
                                        'captain': bool(p.get('captain', False)),
                                        'sub_min': sub_times.get(pid, '')
                                    }
                                rows_data = []
                                if form_rows:
                                    for r_ids in form_rows:
                                        rows_data.append([all_p[i] for i in r_ids if i in all_p])
                                else:
                                    lu = [all_p[p['id']] for p in tl.get('lineup', []) if p.get('id') in all_p]
                                    if lu:
                                        rows_data = [[lu[0]], lu[1:5], lu[5:8], lu[8:11]]
                                subs_data = [all_p[p['id']] for p in tl.get('substitutes', []) if p.get('id') in all_p]
                                parsed_sides.append({'formation': form_label, 'rows': rows_data, 'subs': subs_data})
                            if parsed_sides[0]['rows']:
                                return {'home': parsed_sides[0], 'away': parsed_sides[1]}
                    except Exception:
                        pass

                try:
                    live_r = requests.get(f"{FPL_API}event/{gw_num}/live/", headers={"User-Agent": "Mozilla/5.0"}, timeout=8).json()
                    mins_map = {el['id']: el.get('stats', {}).get('minutes', 0) for el in live_r.get('elements', [])}
                    out_fb = {}
                    for side_k, tid in [('home', h_tid), ('away', a_tid)]:
                        t_df = df[df['team'] == tid].copy()
                        t_df['m_now'] = t_df['id'].map(lambda i: mins_map.get(i, 0))
                        played = t_df[t_df['m_now'] > 0].sort_values(by=['m_now', 'minutes'], ascending=[False, False])
                        if played.empty:
                            return None
                        xi = played.head(11).sort_values(by=['element_type', 'id'])
                        subs_df = played.iloc[11:]
                        d_c, m_c, f_c = int((xi['Pos'] == 'DEF').sum()), int((xi['Pos'] == 'MID').sum()), int((xi['Pos'] == 'FWD').sum())
                        rows_fb = []
                        for pos in ['GKP', 'DEF', 'MID', 'FWD']:
                            p_grp = xi[xi['Pos'] == pos]
                            rows_fb.append([{'name': r['web_name'], 'full': r['Full_Name'], 'shirt': '', 'captain': False, 'sub_min': ''} for _, r in p_grp.iterrows()])
                        subs_fb = [{'name': r['web_name'], 'full': r['Full_Name'], 'shirt': '', 'captain': False, 'sub_min': str(r['m_now'])} for _, r in subs_df.iterrows()]
                        out_fb[side_k] = {'formation': f"{d_c}-{m_c}-{f_c}", 'rows': rows_fb, 'subs': subs_fb}
                    return out_fb
                except Exception:
                    return None


            @st.cache_data(ttl=30)
            def get_gw_live_stats(gw_num):
                try:
                    r = requests.get(f"{FPL_API}event/{gw_num}/live/", headers={"User-Agent": "Mozilla/5.0"}, timeout=10).json()
                    res = {}
                    for el in r.get('elements', []):
                        s = el.get('stats', {})
                        cbi = int(s.get('clearances_blocks_interceptions', 0) or 0)
                        tck = int(s.get('tackles', 0) or 0)
                        rec = int(s.get('recoveries', 0) or 0)
                        res[el['id']] = {
                            'pts': int(s.get('total_points', 0) or 0),
                            'mins': int(s.get('minutes', 0) or 0),
                            'goals': int(s.get('goals_scored', 0) or 0),
                            'assists': int(s.get('assists', 0) or 0),
                            'yc': int(s.get('yellow_cards', 0) or 0),
                            'rc': int(s.get('red_cards', 0) or 0),
                            'bonus': int(s.get('bonus', 0) or 0),
                            'def_act': cbi + tck,
                            'mid_act': cbi + tck + rec
                        }
                    return res
                except Exception:
                    return {}

            pl_match_data = fetch_pl_official_lineup(pulse_id, h_id, a_id, curr_gw)


            if not pl_match_data or not pl_match_data['home']['rows']:
                if not started:
                    st.info("⏳ Official lineup not announced yet. It will appear here automatically 1 hour before kickoff!")
                else:
                    st.warning("⏳ Syncing official match lineup...")
            else:
                gw_live_dict = get_gw_live_stats(curr_gw) if started else {}

                def get_fpl_live_by_name(tid, last_n, full_n):
                    t_sub = df[df['team'] == tid]
                    key1 = last_n.lower().strip()
                    hit = t_sub[t_sub['web_name'].str.lower().str.contains(key1, na=False, regex=False) | t_sub['second_name'].str.lower().str.contains(key1, na=False, regex=False)]
                    if hit.empty and full_n:
                        key2 = full_n.split()[-1].lower()
                        hit = t_sub[t_sub['second_name'].str.lower().str.contains(key2, na=False, regex=False)]
                    if not hit.empty:
                        row_p = hit.iloc[0]
                        pid = int(row_p['id'])
                        st_d = gw_live_dict.get(pid, {'pts': 0, 'mins': 0, 'goals': 0, 'assists': 0, 'yc': 0, 'rc': 0, 'bonus': 0, 'def_act': 0, 'mid_act': 0}).copy()
                        st_d['pos'] = row_p['Pos']
                        st_d['fpl_status'] = row_p['status']
                        return st_d
                    return {'pts': 0, 'mins': 0, 'goals': 0, 'assists': 0, 'yc': 0, 'rc': 0, 'bonus': 0, 'def_act': 0, 'mid_act': 0, 'pos': 'MID', 'fpl_status': 'a'}

                def build_player_icons(st_p):
                    icons = ""
                    if st_p['goals'] > 0:
                        icons += "⚽" * st_p['goals']
                    if st_p['assists'] > 0:
                        icons += "👟" * st_p['assists']
                    if st_p['yc'] > 0:
                        icons += "🟨"
                    if st_p['rc'] > 0:
                        icons += "🟥"
                    if st_p.get('fpl_status') in ['i', 'd', 's']:
                        icons += "🚑"
                    # DefCon চেক (DEF এর জন্য 10+, MID/FWD এর জন্য 12+)
                    dc_val = st_p['def_act'] if st_p.get('pos') == 'DEF' else st_p['mid_act']
                    dc_req = 10 if st_p.get('pos') == 'DEF' else 12
                    if dc_val >= dc_req:
                        icons += "<span style='background:#38bdf8;color:#000;border-radius:3px;padding:0 3px;font-size:8px;font-weight:900;margin-left:2px;'>🛡️DC</span>"
                    if st_p['bonus'] > 0:
                        icons += f"<span style='background:#ffe659;color:#000;border-radius:3px;padding:0 3px;font-size:8px;font-weight:900;margin-left:2px;'>+{st_p['bonus']}B</span>"
                    return icons

                def render_pl_pitch(side_obj, tid, is_away=False):
                    f_lbl = side_obj.get('formation', '')
                    rows = side_obj.get('rows', [])
                    if is_away:
                        rows = rows[::-1]
                    header_txt = f"Formation {f_lbl}" if f_lbl else "Official Lineup"
                    out = f"<div style='text-align:center;font-size:11px;color:#00ff87;font-weight:900;margin-bottom:4px;'>{header_txt}</div>"
                    for r_players in rows:
                        if not r_players:
                            continue
                        cards = ""
                        for p in r_players:
                            st_p = get_fpl_live_by_name(tid, p['name'], p['full'])
                            icons = build_player_icons(st_p) if started else ("🚑" if st_p.get('fpl_status') in ['i', 'd'] else "")
                            cap_b = "<span style='background:#fff;color:#000;border-radius:3px;padding:0 3px;font-size:8px;margin-right:2px;'>C</span>" if p.get('captain') else ""
                            sub_b = f" 🔻{p['sub_min']}'" if p.get('sub_min') else ""
                            top_lbl = (f"{st_p['mins']}'{sub_b}" if started else f"#{p['shirt']}")
                            pts_lbl = (str(st_p['pts']) if started else f"#{p['shirt']}")
                            cards += f'<div style="flex:1;max-width:82px;background:#1a1f2c;border:1px solid #333c52;border-radius:8px;padding:4px 2px;text-align:center;margin:2px;"><div style="font-size:9px;color:#ff9f43;font-weight:800;">{top_lbl}</div><div style="font-size:11px;font-weight:800;color:#fff;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;margin:1px 0;">{cap_b}{p["name"]}</div><div style="background:#283044;color:#00ff87;font-weight:900;font-size:12px;border-radius:4px;padding:1px 0;">{pts_lbl}</div><div style="font-size:10px;min-height:14px;margin-top:2px;">{icons}</div></div>'
                        out += f"<div style='display:flex;justify-content:center;margin:3px 0;'>{cards}</div>"
                    return out

                h_html = render_pl_pitch(pl_match_data['home'], h_id, is_away=False)
                a_html = render_pl_pitch(pl_match_data['away'], a_id, is_away=True)
                pitch_box = f'<div style="background:linear-gradient(180deg,#157a3c 0%,#1f9d4e 50%,#157a3c 100%);border:2px solid rgba(255,255,255,0.4);border-radius:14px;padding:10px 6px;font-family:sans-serif;"><div style="text-align:center;font-size:12px;font-weight:900;color:#fff;background:rgba(55,0,60,0.9);padding:4px;border-radius:6px;margin-bottom:4px;">🏠 {h_team}</div>{h_html}<div style="border-top:2px dashed rgba(255,255,255,0.5);margin:8px 0;"></div>{a_html}<div style="text-align:center;font-size:12px;font-weight:900;color:#fff;background:rgba(55,0,60,0.9);padding:4px;border-radius:6px;margin-top:4px;">✈️ {a_team}</div></div>'
                components.html(pitch_box, height=820, scrolling=True)

                # ছোট ব্যাজ আকারে Substitutes + তাদের গোল/অ্যাসিস্ট/কার্ড/বোনাস/DefCon আইকন
                sub_badges = []
                for side_k, tid, t_lbl in [('home', h_id, h_team), ('away', a_id, a_team)]:
                    for sp in pl_match_data[side_k].get('subs', []):
                        st_p = get_fpl_live_by_name(tid, sp['name'], sp['full'])
                        in_min = sp.get('sub_min', '')
                        icon = f"🔼 {in_min}'" if in_min else "🪑"
                        s_icons = build_player_icons(st_p) if started else ("🚑" if st_p.get('fpl_status') in ['i', 'd'] else "")
                        pts_part = f" • <span style='color:#00ff87;font-weight:800;'>{st_p['pts']} pts</span> {s_icons}" if started else f" {s_icons}"
                        sub_badges.append(f'<span style="background:#1e2235;border:1px solid #3a405a;color:#fff;padding:4px 9px;border-radius:12px;font-size:11px;display:inline-block;margin:2px;">{icon} <b>{sp["name"]}</b> ({t_lbl}){pts_part}</span>')
                if sub_badges:
                    st.markdown(f'<div style="margin-top:6px;">{"".join(sub_badges)}</div>', unsafe_allow_html=True)








elif nav_choice == "🏆 Leagues":
    st.subheader("🏆 Mini Leagues")
    if not st.session_state.manager_info:
        st.info("💡 Please go to the **⚽ My Team** tab and load your **FPL Team ID** first!")
    else:
        leagues = st.session_state.user_leagues
        if not leagues:
            st.warning("No Classic Mini Leagues found for your account.")
        elif st.session_state.selected_league_id is None:
            st.caption("Click on any league below to view full standings:")
            for lg in leagues:
                lg_id = lg['id']
                lg_name = lg.get('name', 'League')
                curr_r = lg.get('entry_rank', '-')
                last_r = lg.get('entry_last_rank', curr_r)
                if isinstance(curr_r, int) and isinstance(last_r, int):
                    movement = "▲" if curr_r < last_r else ("▼" if curr_r > last_r else "➖")
                else:
                    movement = "➖"
                btn_label = f"🏆 {lg_name}   |   Rank: {curr_r} ({movement})"
                if st.button(btn_label, key=f"lg_btn_{lg_id}", use_container_width=True):
                    st.session_state.selected_league_id = lg_id
                    st.session_state.selected_league_name = lg_name
                    st.rerun()
        else:
            top_l, top_r = st.columns([1.2, 3.8])
            with top_l:
                if st.button("⬅️ Back to All Leagues", use_container_width=True):
                    st.session_state.selected_league_id = None
                    st.session_state.selected_league_name = ''
                    st.rerun()
            with top_r:
                st.markdown(f"### 🏆 {st.session_state.selected_league_name}")

            try:
                lg_res = requests.get(
                    f"{FPL_API}leagues-classic/{st.session_state.selected_league_id}/standings/",
                    headers={"User-Agent": "Mozilla/5.0"},
                    timeout=10
                ).json()
                results = lg_res.get('standings', {}).get('results', [])
                rows_lg = []
                for r in results:
                    rk = r.get('rank', 0)
                    lrk = r.get('last_rank', rk)
                    move = f"▲ +{lrk - rk}" if (isinstance(rk, int) and isinstance(lrk, int) and rk < lrk) else (f"▼ -{rk - lrk}" if (isinstance(rk, int) and isinstance(lrk, int) and rk > lrk) else "➖")
                    rows_lg.append({
                        'Rank': rk,
                        'Move': move,
                        'Team': r.get('entry_name'),
                        'Manager': r.get('player_name'),
                        'GW Pts': r.get('event_total'),
                        'Total Pts': r.get('total')
                    })
                st.dataframe(pd.DataFrame(rows_lg), use_container_width=True, hide_index=True, height=620)
            except Exception:
                st.error("⚠️ Unable to load league standings right now. Please try again.")


elif nav_choice == "📋 All Players":
    st.subheader(f"📋 All {len(df)} FPL Players — Click Any Column Header to Sort")
    f1, f2, f3, f4 = st.columns([2, 1.2, 1, 1])
    with f1:
        q_name = st.text_input("🔍 Search Player", placeholder="Type player name...")
    with f2:
        max_val = st.selectbox("💰 Max Price", [16.0, 13.0, 10.5, 9.0, 8.0, 7.0, 6.0, 5.5, 5.0, 4.5], format_func=lambda x: "All Prices" if x == 16.0 else f"≤ £{x:.1f}m")
    with f3:
        pos_f = st.selectbox("🏃 Position", ["ALL", "GKP", "DEF", "MID", "FWD"])
    with f4:
        team_f = st.selectbox("🛡️ Team", ["ALL"] + sorted(df['Team'].dropna().unique().tolist()))

    fl_df = df[df['Price'] <= max_val].copy()
    if pos_f != "ALL":
        fl_df = fl_df[fl_df['Pos'] == pos_f]
    if team_f != "ALL":
        fl_df = fl_df[fl_df['Team'] == team_f]
    if q_name.strip():
        q_low = q_name.strip().lower()
        fl_df = fl_df[fl_df['web_name'].str.lower().str.contains(q_low, na=False) | fl_df['Full_Name'].str.lower().str.contains(q_low, na=False)]

    show_df = fl_df.sort_values(by=['Price', 'xPts'], ascending=[False, False])[[
        'web_name', 'Team', 'Pos', 'Plan_Fix', 'Price', 'Own_%', 'total_points',
        'Form', 'xG_90', 'xA_90', 'CS_%', 'xDefCon', 'xPts'
    ]].copy()
    show_df.columns = ['Player', 'Team', 'Pos', f'GW{active_plan_gw}', 'Price', 'Own%', 'Pts', 'Form', 'xG/90', 'xA/90', 'CS%', 'xDefCon', 'xPts']
    st.dataframe(
        show_df,
        use_container_width=True,
        hide_index=True,
        height=620,
        column_config={
            "Price": st.column_config.NumberColumn("Price", format="£%.1fm"),
            "Own%": st.column_config.NumberColumn("Own%", format="%.1f%%"),
            "Pts": st.column_config.NumberColumn("Pts", format="%d"),
            "Form": st.column_config.NumberColumn("Form", format="%.1f"),
            "xG/90": st.column_config.NumberColumn("xG/90", format="%.2f"),
            "xA/90": st.column_config.NumberColumn("xA/90", format="%.2f"),
            "CS%": st.column_config.NumberColumn("CS%", format="%.1f%%"),
            "xDefCon": st.column_config.NumberColumn("xDefCon", format="%.2f"),
            "xPts": st.column_config.NumberColumn("xPts", format="%.2f"),
        }
    )

elif nav_choice == "💰 Price Changes":
    st.subheader(f"💰 Official FPL Price Changes & Real-Time Predictor (GW {curr_gw})")
    
    # কুইক রিয়েল-টাইম প্রাইস প্রেডিক্টর লিংক ও লাইভ এম্বেড অপশন
    lc1, lc2, lc3 = st.columns([1.3, 1.3, 1.4])
    with lc1:
        st.link_button("🟢 Open LiveFPL Prices", "https://livefpl.net", use_container_width=True)
    with lc2:
        st.link_button("📊 Open FPL Statistics", "https://fplstats.com", use_container_width=True)
    with lc3:
        show_live_embed = st.toggle("🌐 Embed LiveFPL View", value=False)

    if show_live_embed:
        components.iframe("https://livefpl.net", height=620, scrolling=True)
        st.divider()

    st.caption("✅ Below tables show 100% Official FPL API Data (Confirmed GW Price Changes & Raw GW Transfers) — zero false predictions.")

    p_search = st.text_input("🔍 Search player or team...", placeholder="e.g. Joao Pedro, Salah, ARS...")
    df_price = df.copy()
    if p_search.strip():
        pq = p_search.strip().lower()
        df_price = df_price[
            df_price['web_name'].str.lower().str.contains(pq, na=False) |
            df_price['Team'].str.lower().str.contains(pq, na=False)
        ]

    status_icon_map = {'a': '✅ Fit', 'd': '⚠️ 75%', 'i': '🚑 Inj', 's': '🟥 Sus', 'u': '❌ Unav', 'n': '⛔ Loan'}
    df_price['Fit_Status'] = df_price['status'].map(status_icon_map).fillna('✅ Fit')

    # ১. অফিশিয়ালি যাদের দাম ইতিমধ্যে বেড়েছে বা কমেছে (১০০% নির্ভুল)
    changed_df = df_price[df_price['GW_Change'] != 0].sort_values(by=['GW_Change', 'GW_Net'], ascending=[False, False])
    if not changed_df.empty:
        st.markdown("#### ✅ Official Confirmed Price Changes (This GW)")
        ch_show = changed_df[['web_name', 'Pos', 'Team', 'Price', 'GW_Change', 'Season_Change', 'Fit_Status', 'GW_Net']].copy()
        ch_show.columns = ['Player', 'Pos', 'Team', 'Current Price', 'GW Change', 'Season', 'Status', 'GW Net']
        st.dataframe(
            ch_show,
            use_container_width=True,
            hide_index=True,
            height=240,
            column_config={
                "Current Price": st.column_config.NumberColumn("Current Price", format="£%.1fm"),
                "GW Change": st.column_config.NumberColumn("GW Change", format="%+.1fm"),
                "Season": st.column_config.NumberColumn("Season", format="%+.1fm"),
                "GW Net": st.column_config.NumberColumn("GW Net", format="%+d"),
            }
        )
    else:
        st.info(f"ℹ️ No official price changes recorded yet in GW {curr_gw}.")

    st.divider()

    # ২. অফিশিয়াল ট্রান্সফার ইন ও আউট সংখ্যা (কোনো অনুমান ছাড়া)
    c1, c2 = st.columns(2)
    with c1:
        st.write("📈 **Most Transferred In (Official GW Data)**")
        risers = df_price[df_price['GW_Net'] > 0].sort_values(by='GW_Net', ascending=False)[[
            'web_name', 'Team', 'Price', 'Fit_Status', 'GW_In', 'GW_Out', 'GW_Net', 'GW_Change'
        ]].head(30).copy()
        risers.columns = ['Player', 'Team', 'Price', 'Status', 'In', 'Out', 'Net', 'GW £']
        st.dataframe(
            risers,
            use_container_width=True,
            hide_index=True,
            height=540,
            column_config={
                "Price": st.column_config.NumberColumn("Price", format="£%.1fm"),
                "In": st.column_config.NumberColumn("In", format="%d"),
                "Out": st.column_config.NumberColumn("Out", format="%d"),
                "Net": st.column_config.NumberColumn("Net", format="%+d"),
                "GW £": st.column_config.NumberColumn("GW £", format="%+.1fm"),
            }
        )
    with c2:
        st.write("📉 **Most Transferred Out (Official GW Data)**")
        fallers = df_price[df_price['GW_Net'] < 0].sort_values(by='GW_Net', ascending=True)[[
            'web_name', 'Team', 'Price', 'Fit_Status', 'GW_In', 'GW_Out', 'GW_Net', 'GW_Change'
        ]].head(30).copy()
        fallers.columns = ['Player', 'Team', 'Price', 'Status', 'In', 'Out', 'Net', 'GW £']
        st.dataframe(
            fallers,
            use_container_width=True,
            hide_index=True,
            height=540,
            column_config={
                "Price": st.column_config.NumberColumn("Price", format="£%.1fm"),
                "In": st.column_config.NumberColumn("In", format="%d"),
                "Out": st.column_config.NumberColumn("Out", format="%d"),
                "Net": st.column_config.NumberColumn("Net", format="%+d"),
                "GW £": st.column_config.NumberColumn("GW £", format="%+.1fm"),
            }
        )



elif nav_choice == "🗓️ Fixtures":
    st.subheader(f"🗓️ Fixture Tracker (GW{next_gw} - GW{next_gw+4})")
    fdr_filter = st.selectbox("Filter & Sort Fixtures", ["🟢 All Teams (Easy → Hard)", "🟢 Easy Run Only (Avg FDR ≤ 2.8)", "🟡 Medium Run Only (Avg FDR 2.81 - 3.3)", "🔴 Hard Run Only (Avg FDR > 3.3)", "🔴 All Teams (Hard → Easy)"])
    target_gws = list(range(next_gw, next_gw + 5))
    tracker_rows = []
    for _, t in teams.iterrows():
        tid, tname = t['id'], t['short_name']
        row, tot_fdr, cnt = {'Team': tname}, 0, 0
        for gw in target_gws:
            m_list = upcoming[(upcoming['event'] == gw) & ((upcoming['team_h'] == tid) | (upcoming['team_a'] == tid))]
            if len(m_list) == 0:
                row[f'GW{gw}'] = "BLANK"
                tot_fdr += 5
            else:
                s = []
                for _, m in m_list.iterrows():
                    opp = team_map[m['team_a']] if m['team_h'] == tid else team_map[m['team_h']]
                    ha = "H" if m['team_h'] == tid else "A"
                    fdr = m['team_h_difficulty'] if m['team_h'] == tid else m['team_a_difficulty']
                    s.append(f"{opp}({ha}) [{fdr}]")
                    tot_fdr += fdr
                    cnt += 1
                row[f'GW{gw}'] = " / ".join(s)
        row['Avg_FDR'] = round(tot_fdr / max(cnt, 1), 2)
        tracker_rows.append(row)

    fdr_df = pd.DataFrame(tracker_rows)
    if "Easy Run Only" in fdr_filter:
        fdr_df = fdr_df[fdr_df['Avg_FDR'] <= 2.80].sort_values(by='Avg_FDR')
    elif "Medium Run Only" in fdr_filter:
        fdr_df = fdr_df[(fdr_df['Avg_FDR'] > 2.80) & (fdr_df['Avg_FDR'] <= 3.30)].sort_values(by='Avg_FDR')
    elif "Hard Run Only" in fdr_filter:
        fdr_df = fdr_df[fdr_df['Avg_FDR'] > 3.30].sort_values(by='Avg_FDR', ascending=False)
    elif "Hard → Easy" in fdr_filter:
        fdr_df = fdr_df.sort_values(by='Avg_FDR', ascending=False)
    else:
        fdr_df = fdr_df.sort_values(by='Avg_FDR')

    def color_fdr(val):
        s = str(val)
        if "[1]" in s or "[2]" in s:
            return "background-color:#00ff87;color:#000;font-weight:bold;"
        if "[3]" in s:
            return "background-color:#ffe659;color:#000;font-weight:bold;"
        if "[4]" in s or "[5]" in s or "BLANK" in s:
            return "background-color:#ff2882;color:#fff;font-weight:bold;"
        return ""

    styled_fdr = fdr_df.style.map(color_fdr, subset=[f'GW{gw}' for gw in target_gws]).format({"Avg_FDR": "{:.2f}"})
    st.dataframe(styled_fdr, use_container_width=True, hide_index=True, height=740)
