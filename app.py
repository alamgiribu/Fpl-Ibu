import json, requests, pandas as pd, numpy as np, streamlit as st
import streamlit.components.v1 as components
from scipy.optimize import milp, LinearConstraint, Bounds

st.set_page_config(page_title="FPL-Ibu", page_icon="⚽", layout="wide")

st.markdown("""<style>
.block-container{padding-top:.7rem;padding-bottom:1.5rem;max-width:1100px}
.brand-bar{display:flex;justify-content:space-between;align-items:center;background:linear-gradient(135deg,#37003c,#4b0052);padding:11px 16px;border-radius:12px;margin-bottom:8px;border-bottom:3px solid #00ff87}
.brand-title{font-size:23px;font-weight:900;color:#fff;margin:0}
.brand-title span{color:#00ff87}
button[kind="primary"]{background-color:#00ff87!important;color:#000!important;font-weight:900!important;border:none!important}
.ft-box{background:#1a1a2e;border:1px solid #333;border-radius:8px;padding:7px 8px;text-align:center;color:#00ff87;font-weight:900;font-size:14px}
.kpi-grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(140px,1fr));gap:8px;margin:8px 0}
.kpi-card{background:#1a1a2e;border-left:4px solid #00ff87;padding:9px 11px;border-radius:10px;color:#fff}
.kpi-label{font-size:10px;color:#a0a0b8;text-transform:uppercase}
.kpi-value{font-size:16px;font-weight:800;color:#fff;margin-top:2px}
.kpi-sub{font-size:11px;font-weight:700;margin-top:2px}
.ai-box{background:#16213e;border:1.5px solid #00ff87;padding:12px 14px;border-radius:10px;margin:8px 0;color:#fff;font-size:14px}
.gw-banner{background:#1a1a2e;border:1px solid #37003c;border-radius:10px;padding:7px 10px;text-align:center;font-weight:900;font-size:16px;color:#00ff87}
.match-card{background:#1a1a2e;border:1px solid #333;border-radius:10px;padding:10px 12px;margin-bottom:8px;color:#fff}
div[data-testid="stRadio"]>div{display:grid;grid-template-columns:repeat(3,1fr);gap:6px;width:100%}
div[data-testid="stRadio"] label{background:#1a1a2e;border:1px solid #333;border-radius:10px;padding:8px 4px;text-align:center;justify-content:center;font-weight:700;font-size:12px;cursor:pointer;margin:0!important}
div[data-testid="stRadio"] label[data-checked="true"],div[data-testid="stRadio"] div[aria-checked="true"]{background:#37003c!important;border-color:#00ff87!important;color:#00ff87!important}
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
    st.markdown(f'<div class="brand-bar"><div class="brand-title">⚽ FPL-<span>Ibu</span></div><div style="font-size:12px;color:#00ff87;font-weight:700;">{live_tag}</div></div>', unsafe_allow_html=True)
with h2:
    if st.button("🔄 Sync Live", use_container_width=True):
        st.cache_data.clear()
        st.rerun()

if deadline_iso:
    components.html(f"""<div style="background:#1a1a2e;border:1px solid #37003c;padding:9px 14px;border-radius:10px;font-family:sans-serif;display:flex;justify-content:space-between;align-items:center;"><div style="font-size:12px;color:#00ff87;font-weight:800;">⏰ GW {next_gw} DEADLINE</div><div id="fpl-timer" style="font-size:16px;font-weight:900;color:#fff;">Loading...</div></div><script>const target=new Date("{deadline_iso}").getTime();function updateTimer(){{const diff=target-new Date().getTime();if(diff<=0){{document.getElementById("fpl-timer").innerHTML="🔒 DEADLINE PASSED";return;}}const d=Math.floor(diff/86400000),h=Math.floor((diff%86400000)/3600000),m=Math.floor((diff%3600000)/60000),s=Math.floor((diff%60000)/1000);document.getElementById("fpl-timer").innerHTML=(d>0?d+"d ":"")+String(h).padStart(2,'0')+"h : "+String(m).padStart(2,'0')+"m : "+String(s).padStart(2,'0')+"s";}}updateTimer();setInterval(updateTimer,1000);</script>""", height=48)

nav_choice = st.radio(
    "Navigation",
    ["⚽ Pitch & AI", "🔴 Live Score", "🏆 Leagues", "📋 All Players", "💰 Price Changes", "🗓️ Fixtures"],
    horizontal=True,
    label_visibility="collapsed"
)

defaults = [
    ('loaded_team_id', ''), ('squad_ids', []), ('starter_ids', []), ('bench_ids', []),
    ('cap_id', None), ('vc_id', None), ('bank_bal', 0.0), ('manager_info', None),
    ('ai_suggestion', None), ('view_gw', next_gw), ('free_transfers', 0),
    ('transfer_hit', 0), ('user_leagues', []), ('selected_league_id', None),
    ('selected_league_name', ''), ('last_qp', '')
]
for k, v in defaults:
    if k not in st.session_state:
        st.session_state[k] = v

if st.session_state.view_gw < next_gw:
    st.session_state.view_gw = next_gw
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
played_gws = max(curr_gw, 1)
df['90s'] = np.where(df['minutes'] >= 90, df['minutes'] / 90.0, 1.0)
min_share = np.clip(df['minutes'] / (played_gws * 90.0), 0.0, 1.0)
df['xMins_Prob'] = np.where(
    df['status'].isin(['i', 's', 'u', 'n']), 0.0,
    np.where(
        df['status'] == 'd', 0.55 * np.clip(min_share * 1.25, 0.2, 0.95),
        np.where(df['minutes'] < 90, 0.15, np.clip(min_share * 1.22, 0.35, 0.98))
    )
)

df['xG_90'] = np.where(df['minutes'] >= 45, df['expected_goals'] / df['90s'], 0.0).round(2)
df['xA_90'] = np.where(df['minutes'] >= 45, df['expected_assists'] / df['90s'], 0.0).round(2)
smooth_xg90 = df['expected_goals'] / (df['90s'] + 1.4)
smooth_xa90 = df['expected_assists'] / (df['90s'] + 1.4)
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
    df['Pos'] == 'DEF', np.minimum(df['DefCon_90'] / 10.0, 1.0) * 1.6,
    np.where(df['Pos'].isin(['MID', 'FWD']), np.minimum(df['DefCon_90'] / 12.0, 1.0) * 1.4, 0.0)
).round(2)

# Accurate Live FPL Price Change Delta & Probability Model
df['GW_Net'] = (df['transfers_in_event'] - df['transfers_out_event']).astype(int)
df['Total_In'] = df['transfers_in'].astype(int)
df['Total_Out'] = df['transfers_out'].astype(int)
df['Total_Net'] = (df['Total_In'] - df['Total_Out']).astype(int)

active_owners = np.maximum((df['Own_%'] / 100.0) * total_managers, 15000.0)
rise_threshold = np.where(df['GW_Net'] >= 0, np.maximum(active_owners * 0.095, 38000.0), np.maximum(active_owners * 0.085, 34000.0))
raw_target_pct = (df['GW_Net'] / rise_threshold) * 100.0
event_shift = df['cost_change_event'] * 100.0
adj_target_pct = raw_target_pct - event_shift
df['Target_Pct'] = adj_target_pct.round(1)
abs_t = np.abs(adj_target_pct)
prob_tonight = 100.0 / (1.0 + np.exp(-0.085 * (abs_t - 92.0)))
df['Prob_%'] = np.where(
    (df['status'] == 'u') | (np.abs(df['cost_change_event']) >= 3),
    0,
    np.clip(np.round(prob_tonight), 1, 99).astype(int)
)
df['Price_Trend'] = np.where(
    adj_target_pct >= 95, "🔥 High Rise",
    np.where(adj_target_pct >= 55, "📈 Rising",
             np.where(adj_target_pct <= -95, "❄️ High Fall",
                      np.where(adj_target_pct <= -55, "📉 Falling", "➖ Stable")))
)

teams['att_str'] = (teams['strength_attack_home'] + teams['strength_attack_away']) / 2.0
teams['def_str'] = (teams['strength_defence_home'] + teams['strength_defence_away']) / 2.0
team_att_map = dict(zip(teams['id'], teams['att_str'] / teams['att_str'].mean()))
team_def_map = dict(zip(teams['id'], teams['def_str'] / teams['def_str'].mean()))

upcoming = fixtures[fixtures['finished'] == False].copy()
target_gw_opp, target_gw_fdr, att_mult_map, cs_mult_map, match_cnt_map = {}, {}, {}, {}, {}
for _, t in teams.iterrows():
    tid = t['id']
    gw_m = upcoming[(upcoming['event'] == active_plan_gw) & ((upcoming['team_h'] == tid) | (upcoming['team_a'] == tid))]
    if len(gw_m) == 0:
        target_gw_opp[tid], target_gw_fdr[tid], att_mult_map[tid], cs_mult_map[tid], match_cnt_map[tid] = "BLANK", 5, 0.0, 0.0, 0
    else:
        opps, fdrs, tot_att_m, tot_cs_m = [], [], 0.0, 0.0
        for _, m in gw_m.iterrows():
            is_h = (m['team_h'] == tid)
            opp_id = m['team_a'] if is_h else m['team_h']
            fdr = int(m['team_h_difficulty'] if is_h else m['team_a_difficulty'])
            tot_att_m += (1.08 if is_h else 0.93) / max(team_def_map.get(opp_id, 1.0), 0.75)
            tot_cs_m += (1.10 if is_h else 0.90) / max(team_att_map.get(opp_id, 1.0), 0.75)
            opps.append(f"{team_map[opp_id]}({'H' if is_h else 'A'})")
            fdrs.append(fdr)
        target_gw_opp[tid] = "/".join(opps)
        target_gw_fdr[tid] = round(sum(fdrs) / len(fdrs))
        att_mult_map[tid], cs_mult_map[tid], match_cnt_map[tid] = tot_att_m, tot_cs_m, len(gw_m)

df['Plan_Fix'] = df['team'].map(target_gw_opp).fillna("-")
df['Plan_FDR'] = df['team'].map(target_gw_fdr).fillna(3)
df['Att_Mult'] = df['team'].map(att_mult_map).fillna(1.0)
df['CS_Mult'] = df['team'].map(cs_mult_map).fillna(1.0)
df['Match_Cnt'] = df['team'].map(match_cnt_map).fillna(1)

goal_pts = df['Pos'].map({'GKP': 6, 'DEF': 6, 'MID': 5, 'FWD': 4})
cs_pts = df['Pos'].map({'GKP': 4, 'DEF': 4, 'MID': 1, 'FWD': 0})
adj_cs_prob = np.clip((df['CS_%'] / 100.0) * df['CS_Mult'], 0.03, 0.62)
raw_xpts = (
    1.85 * df['Match_Cnt'] +
    smooth_xg90 * goal_pts * df['Att_Mult'] +
    smooth_xa90 * 3.0 * df['Att_Mult'] +
    adj_cs_prob * cs_pts +
    np.clip((smooth_xg90 * 1.4 + smooth_xa90 * 1.1 + adj_cs_prob * 0.6) * df['Match_Cnt'], 0.0, 1.35) +
    df['xDefCon'] * 0.55 * df['Match_Cnt']
) * df['xMins_Prob']
form_anchor = (df['PPG'] * 0.6 + df['Form'] * 0.4) * df['xMins_Prob'] * df['Match_Cnt']
df['xPts'] = np.where(df['Match_Cnt'] == 0, 0.0, (0.75 * raw_xpts + 0.25 * form_anchor)).round(2)
def apply_transfer_cost(num_transfers):
    for _ in range(num_transfers):
        if st.session_state.free_transfers > 0:
            st.session_state.free_transfers -= 1
        else:
            st.session_state.transfer_hit += 4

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
    for try_gw in [next_gw, curr_gw]:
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
    try:
        hist_res = requests.get(f"{FPL_API}entry/{int(clean_id)}/history/", headers=headers, timeout=8).json()
        past_gws = hist_res.get('current', [])
        chips_used = {c['event']: c['name'] for c in hist_res.get('chips', [])}
        if len(past_gws) >= 2:
            prev_rank = past_gws[-2].get('overall_rank', overall_rank)

        ft = 1
        for g in past_gws:
            ev = g['event']
            if ev == 1:
                continue
            if chips_used.get(ev) in ['wildcard', 'freehit']:
                continue
            ft = min(max(ft - int(g.get('event_transfers', 0) or 0), 0) + 1, 5)
        if entry_res.get('current_event', curr_gw) == next_gw and picks_res.get('active_chip') not in ['wildcard', 'freehit']:
            ft = max(ft - picks_res['entry_history'].get('event_transfers', 0), 0)
        calc_ft = ft

        live_res = requests.get(f"{FPL_API}event/{loaded_gw}/live/", headers=headers, timeout=8).json()
        live_pts_map = {el['id']: el['stats']['total_points'] for el in live_res['elements']}
        calc_live = sum(live_pts_map.get(p['element'], 0) * p['multiplier'] for p in raw_picks) - picks_res['entry_history'].get('event_transfers_cost', 0)
        if calc_live > 0 or is_gw_live:
            live_gw_pts = calc_live
            if is_gw_live and overall_rank > 0:
                overall_rank = max(1, int(overall_rank * (1 - (live_gw_pts - avg_gw_score) * 0.008)))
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
    st.session_state.view_gw = next_gw
    st.session_state.user_leagues = classic_leagues
    st.session_state.selected_league_id = None
    st.session_state.selected_league_name = ''
    st.session_state.manager_info = {
        'name': manager_name, 'overall_pts': overall_pts, 'overall_rank': overall_rank,
        'prev_rank': prev_rank, 'live_gw_pts': live_gw_pts, 'gw_rank': gw_rank,
        'loaded_gw': loaded_gw, 'fh_note': fh_note
    }

def execute_sub(pid, tid):
    if pid not in st.session_state.squad_ids or tid not in st.session_state.squad_ids or pid == tid:
        return False, "Invalid player selection."
    starters_now = st.session_state.starter_ids[:]
    bench_now = st.session_state.bench_ids[:]
    pid_is_starter = pid in starters_now
    tid_is_starter = tid in starters_now

    if pid_is_starter and tid_is_starter:
        i1, i2 = starters_now.index(pid), starters_now.index(tid)
        starters_now[i1], starters_now[i2] = starters_now[i2], starters_now[i1]
    elif (not pid_is_starter) and (not tid_is_starter):
        i1, i2 = bench_now.index(pid), bench_now.index(tid)
        bench_now[i1], bench_now[i2] = bench_now[i2], bench_now[i1]
    else:
        outgoing, incoming = (pid, tid) if pid_is_starter else (tid, pid)
        starters_now = [incoming if x == outgoing else x for x in starters_now]
        bench_now = [outgoing if x == incoming else x for x in bench_now]

        pos_counts = df[df['id'].isin(starters_now)]['Pos'].value_counts().to_dict()
        if not (pos_counts.get('GKP', 0) == 1 and pos_counts.get('DEF', 0) >= 3
                and pos_counts.get('MID', 0) >= 2 and pos_counts.get('FWD', 0) >= 1):
            return False, "Invalid formation! You must have 1 GKP, at least 3 DEF, 2 MID, and 1 FWD."

        if st.session_state.cap_id == outgoing:
            st.session_state.cap_id = incoming
        if st.session_state.vc_id == outgoing:
            st.session_state.vc_id = incoming

    st.session_state.starter_ids = starters_now
    st.session_state.bench_ids = bench_now
    return True, "Substitution completed!"

def execute_transfer(pid, tid):
    if pid not in st.session_state.squad_ids or tid in st.session_state.squad_ids:
        return False, "Player is already in your squad or invalid."
    old_row = df[df['id'] == pid].iloc[0]
    new_row = df[df['id'] == tid].iloc[0]
    if old_row['Pos'] != new_row['Pos']:
        return False, "Transfer must be between players of the same position."
    old_p, new_p = float(old_row['Price']), float(new_row['Price'])
    if round(old_p + st.session_state.bank_bal, 1) < new_p:
        return False, "Insufficient budget for this transfer."

    rem_teams = df[df['id'].isin([x for x in st.session_state.squad_ids if x != pid])]['Team'].value_counts().to_dict()
    if rem_teams.get(new_row['Team'], 0) >= 3:
        return False, f"Maximum 3 players allowed from {new_row['Team']}."

    st.session_state.squad_ids = [tid if x == pid else x for x in st.session_state.squad_ids]
    st.session_state.starter_ids = [tid if x == pid else x for x in st.session_state.starter_ids]
    st.session_state.bench_ids = [tid if x == pid else x for x in st.session_state.bench_ids]
    if st.session_state.cap_id == pid:
        st.session_state.cap_id = tid
    if st.session_state.vc_id == pid:
        st.session_state.vc_id = tid
    st.session_state.bank_bal = round(st.session_state.bank_bal + old_p - new_p, 1)
    apply_transfer_cost(1)
    return True, f"Transferred {old_row['web_name']} out for {new_row['web_name']}!"
qp = st.query_params
if "act" in qp and "pid" in qp and st.session_state.squad_ids:
    act_str = f"{qp.get('act')}:{qp.get('pid')}:{qp.get('tid', '0')}:{qp.get('ts', '')}"
    if act_str != st.session_state.last_qp:
        st.session_state.last_qp = act_str
        act, pid, tid = qp.get("act"), int(qp.get("pid", 0)), int(qp.get("tid", 0))
        st.query_params.clear()
        if act == "cap" and pid in st.session_state.squad_ids:
            if st.session_state.vc_id == pid:
                st.session_state.vc_id = st.session_state.cap_id
            st.session_state.cap_id = pid
            st.rerun()
        elif act == "vc" and pid in st.session_state.squad_ids:
            if st.session_state.cap_id == pid:
                st.session_state.cap_id = st.session_state.vc_id
            st.session_state.vc_id = pid
            st.rerun()
        elif act == "sub" and tid > 0:
            execute_sub(pid, tid)
            st.rerun()
        elif act == "tr" and tid > 0:
            execute_transfer(pid, tid)
            st.rerun()

if nav_choice == "⚽ Pitch & AI":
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
        sq_label = m['fh_note'] if m['fh_note'] else f"GW {m['loaded_gw']} Squad"
        live_lbl = f"GW {m['loaded_gw']} Live Points 🔴" if is_gw_live else f"GW {m['loaded_gw']} Points"
        st.markdown(f"""<div class="kpi-grid"><div class="kpi-card"><div class="kpi-label">Manager</div><div class="kpi-value" style="font-size:14px;">{m['name']}</div><div class="kpi-sub" style="color:#00ff87;">Bank: £{st.session_state.bank_bal:.1f}m • FT: {st.session_state.free_transfers}</div></div><div class="kpi-card"><div class="kpi-label">Overall Rank {'🔴' if is_gw_live else ''}</div><div class="kpi-value">{m['overall_rank']:,}</div><div class="kpi-sub">{arrow} vs prev GW</div></div><div class="kpi-card"><div class="kpi-label">{live_lbl}</div><div class="kpi-value">{m['live_gw_pts']} pts <span style="font-size:11px;color:#a0a0b8;">(Avg {avg_gw_score})</span></div><div class="kpi-sub" style="color:#00ff87;">GW Rank: {m['gw_rank']:,}</div></div><div class="kpi-card"><div class="kpi-label">Season Points</div><div class="kpi-value">{m['overall_pts']:,}</div><div class="kpi-sub" style="color:#ffe659;">{sq_label}</div></div></div>""", unsafe_allow_html=True)

        b1, b2 = st.columns([1, 1])
        with b1:
            if st.button(f"🤖 AI Transfer Suggest (GW {active_plan_gw})", use_container_width=True, type="primary"):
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

        if st.session_state.ai_suggestion is not None:
            sug = st.session_state.ai_suggestion
            if len(sug['sold']) == 0:
                st.success(f"✅ Your squad is already optimal for GW {active_plan_gw} based on live projections!")
            else:
                st.markdown(f"<div class='ai-box'><b>🤖 AI Transfer Suggestion (GW {active_plan_gw}):</b><br><br>", unsafe_allow_html=True)
                for s_p, b_p in zip(sug['sold'], sug['bought']):
                    st.write(f"❌ **SELL:** {s_p['web_name']} ({s_p['Team']}, £{s_p['Price']}m | {s_p['xPts']} xPts) ➡️ ✅ **BUY:** {b_p['web_name']} ({b_p['Team']}, £{b_p['Price']}m | {b_p['xPts']} xPts) | **+{round(b_p['xPts'] - s_p['xPts'], 2)} xPts**")
                st.markdown("</div>", unsafe_allow_html=True)
                cy, cn = st.columns(2)
                with cy:
                    if st.button("✅ Confirm AI Transfer", use_container_width=True, type="primary"):
                        n_tr = len(sug['sold'])
                        st.session_state.squad_ids = sug['new_squad_ids']
                        st.session_state.starter_ids = sug['new_starter_ids']
                        st.session_state.bench_ids = [x for x in st.session_state.squad_ids if x not in st.session_state.starter_ids]
                        st.session_state.bank_bal = round(st.session_state.bank_bal + sum(p['Price'] for p in sug['sold']) - sum(p['Price'] for p in sug['bought']), 1)
                        apply_transfer_cost(n_tr)
                        if st.session_state.cap_id not in st.session_state.starter_ids:
                            st.session_state.cap_id = st.session_state.starter_ids[0]
                        if st.session_state.vc_id not in st.session_state.starter_ids:
                            st.session_state.vc_id = st.session_state.starter_ids[1]
                        st.session_state.ai_suggestion = None
                        st.rerun()
                with cn:
                    if st.button("❌ Cancel", use_container_width=True):
                        st.session_state.ai_suggestion = None
                        st.rerun()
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

        starters = df[df['id'].isin(st.session_state.starter_ids)].copy()
        bench_order_map = {pid: idx for idx, pid in enumerate(st.session_state.bench_ids)}
        bench = df[df['id'].isin(st.session_state.bench_ids)].copy()
        bench['B_Ord'] = bench['id'].map(bench_order_map).fillna(99)
        bench = bench.sort_values(by='B_Ord')

        cap_id, vc_id = st.session_state.cap_id, st.session_state.vc_id
        cap_xpts = starters.loc[starters['id'] == cap_id, 'xPts'].values[0] if cap_id in starters['id'].values else 0
        proj_pts = round(starters['xPts'].sum() + cap_xpts, 1)

        pitch_meta = {}
        all_squad_df = pd.concat([starters, bench])
        for _, p in all_squad_df.iterrows():
            pid = int(p['id'])
            is_st = pid in st.session_state.starter_ids
            subs = []
            for _, cand in all_squad_df.iterrows():
                cid = int(cand['id'])
                if cid == pid:
                    continue
                if is_st and cid in st.session_state.starter_ids:
                    subs.append({'id': cid, 'name': f"Swap XI ↔ {cand['web_name']} ({cand['Pos']} • {cand['Team']})"})
                elif (not is_st) and cid in st.session_state.bench_ids:
                    subs.append({'id': cid, 'name': f"Bench Order ↔ {cand['web_name']} ({cand['Pos']} • {cand['Team']})"})
                else:
                    new_st = (
                        [cid if x == pid else x for x in st.session_state.starter_ids]
                        if is_st else
                        [pid if x == cid else x for x in st.session_state.starter_ids]
                    )
                    pc = df[df['id'].isin(new_st)]['Pos'].value_counts().to_dict()
                    if (pc.get('GKP', 0) == 1 and pc.get('DEF', 0) >= 3
                            and pc.get('MID', 0) >= 2 and pc.get('FWD', 0) >= 1):
                        subs.append({'id': cid, 'name': f"Swap ↔ {cand['web_name']} ({cand['Pos']} • {cand['Team']})"})

            max_bud = round(float(p['Price']) + st.session_state.bank_bal, 1)
            rem_teams = df[df['id'].isin([x for x in st.session_state.squad_ids if x != pid])]['Team'].value_counts().to_dict()
            ok_teams = [t for t in df['Team'].unique() if rem_teams.get(t, 0) < 3]
            repls = df[
                (df['Pos'] == p['Pos']) &
                (~df['id'].isin(st.session_state.squad_ids)) &
                (df['Price'] <= max_bud) &
                (df['Team'].isin(ok_teams))
            ].sort_values(by='xPts', ascending=False)
            trs = [
                {'id': int(r['id']), 'name': f"{r['web_name']} ({r['Team']} • £{r['Price']}m • {r['Plan_Fix']} • {r['xPts']} pts)"}
                for _, r in repls.iterrows()
            ]
            pitch_meta[str(pid)] = {
                'id': pid, 'name': p['web_name'],
                'info': f"{p['Pos']} • {p['Team']} • £{p['Price']}m • {p['Plan_Fix']} • {p['xPts']} xPts",
                'is_starter': is_st, 'subs': subs, 'transfers': trs
            }

        def to_cards(sub_df):
            return [
                {
                    'id': int(r['id']), 'team': r['Team'], 'price': float(r['Price']),
                    'name': r['web_name'], 'fix': r['Plan_Fix'], 'fdr': int(r['Plan_FDR']),
                    'xpts': float(r['xPts']), 'is_cap': int(r['id']) == cap_id, 'is_vc': int(r['id']) == vc_id
                }
                for _, r in sub_df.iterrows()
            ]

        pitch_data = json.dumps({
            'meta': pitch_meta,
            'rows': {
                'GKP': to_cards(starters[starters['Pos'] == 'GKP']),
                'DEF': to_cards(starters[starters['Pos'] == 'DEF']),
                'MID': to_cards(starters[starters['Pos'] == 'MID']),
                'FWD': to_cards(starters[starters['Pos'] == 'FWD']),
                'BENCH': to_cards(bench)
            }
        })
        st.markdown(f"<div style='text-align:center;font-size:13px;margin:4px 0;'>👆 Tap Any Player Card on the Pitch &nbsp;•&nbsp; Projected: <b>{proj_pts} xPts</b> &nbsp;•&nbsp; Bank: <b>£{st.session_state.bank_bal:.1f}m</b></div>", unsafe_allow_html=True)

        components.html(f"""<!DOCTYPE html><html><head><meta charset="utf-8"><style>
body{{margin:0;padding:0;font-family:sans-serif;background:transparent}}
.pitch{{background:linear-gradient(180deg,#1b7a3d,#23964c,#1b7a3d);border:2px solid rgba(255,255,255,.45);border-radius:12px;padding:8px 3px}}
.bench{{background:#1a1a2e;border-radius:10px;padding:6px 3px;margin-top:8px;border:1px solid #333}}
.row{{display:flex;justify-content:center;align-items:stretch;width:100%;margin:5px 0}}
.card{{cursor:pointer;flex:1 1 0;max-width:19.2%;min-width:55px;background:rgba(255,255,255,.97);color:#111;border-radius:7px;text-align:center;box-shadow:0 2px 5px rgba(0,0,0,.4);overflow:hidden;margin:2px;user-select:none}}
.c-top{{background:#37003c;color:#fff;font-size:9px;font-weight:700;padding:2px 1px;white-space:nowrap}}
.c-name{{font-size:11px;font-weight:800;padding:3px 2px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}}
.c-fix{{font-size:9px;font-weight:800;padding:2px}}
.c-pts{{background:#1a1a2e;color:#00ff87;font-size:10px;font-weight:900;padding:2px}}
.badge-c{{background:#00ff87;color:#000;padding:1px 4px;border-radius:3px;font-weight:900;font-size:9px;margin-left:2px}}
.badge-vc{{background:#ffe659;color:#000;padding:1px 4px;border-radius:3px;font-weight:900;font-size:9px;margin-left:2px}}
.modal-bg{{display:none;position:fixed;top:0;left:0;width:100%;height:100%;background:rgba(0,0,0,.85);z-index:9999;justify-content:center;align-items:center;padding:10px;box-sizing:border-box}}
.modal-box{{background:#1a1a2e;border:2px solid #00ff87;border-radius:14px;width:100%;max-width:340px;padding:14px;color:#fff}}
.btn-grid{{display:grid;grid-template-columns:1fr 1fr;gap:8px}}
.m-btn{{padding:9px;border-radius:8px;font-weight:800;cursor:pointer;font-size:13px}}
.opt-btn{{background:#121220;color:#fff;border:1px solid #444;padding:7px;border-radius:6px;text-align:left;font-size:12px;font-weight:700;cursor:pointer;width:100%}}
</style></head><body><div id="root"></div>
<div id="pModal" class="modal-bg"><div class="modal-box">
<div style="display:flex;justify-content:space-between;align-items:center;border-bottom:1px solid #333;padding-bottom:8px;margin-bottom:10px;">
<div><div id="mName" style="font-size:17px;font-weight:900;color:#00ff87;"></div><div id="mInfo" style="font-size:11px;color:#a0a0b8;"></div></div>
<button onclick="closeM()" style="background:#ff2882;color:#fff;border:none;border-radius:6px;padding:4px 10px;font-weight:800;cursor:pointer;">✕</button></div>
<div class="btn-grid">
<button onclick="showBox('sub')" class="m-btn" style="background:#37003c;color:#fff;border:1px solid #00ff87;">🔄 Substitute</button>
<button onclick="showBox('tr')" class="m-btn" style="background:#37003c;color:#fff;border:1px solid #00ff87;">🔁 Transfer</button>
<button id="bCap" onclick="sendAct('cap',0)" class="m-btn" style="background:#00ff87;color:#000;border:none;">©️ Captain</button>
<button id="bVc" onclick="sendAct('vc',0)" class="m-btn" style="background:#ffe659;color:#000;border:none;">✌️ Vice-Cap</button></div>
<div id="listBox" style="display:none;margin-top:10px;">
<input id="trSearch" type="text" placeholder="Type player name..." oninput="filterTr()" style="display:none;width:100%;padding:7px;margin-bottom:6px;border-radius:6px;border:1px solid #00ff87;background:#0f0f1a;color:#fff;font-size:12px;box-sizing:border-box;">
<div id="optList" style="display:flex;flex-direction:column;gap:5px;max-height:185px;overflow-y:auto;"></div></div></div></div>
<script>
const PL={pitch_data};const PM=PL.meta,r=PL.rows;let curId=null;
function rc(p){{const b=p.is_cap?'<span class="badge-c">C</span>':(p.is_vc?'<span class="badge-vc">VC</span>':''),bg=p.fdr<=2?'#00ff87':(p.fdr===3?'#ffe659':'#ff2882'),fg=p.fdr<=3?'#000':'#fff';return '<div class="card" onclick="openM('+p.id+')"><div class="c-top">'+p.team+' £'+p.price+'</div><div class="c-name">'+p.name+b+'</div><div class="c-fix" style="background:'+bg+';color:'+fg+';">'+p.fix+'</div><div class="c-pts">'+p.xpts+' xPts</div></div>';}}
document.getElementById("root").innerHTML='<div class="pitch"><div class="row">'+r.GKP.map(rc).join("")+'</div><div class="row">'+r.DEF.map(rc).join("")+'</div><div class="row">'+r.MID.map(rc).join("")+'</div><div class="row">'+r.FWD.map(rc).join("")+'</div></div><div class="bench"><div style="color:#a0a0b8;font-size:10px;font-weight:800;text-align:center;margin-bottom:3px;">SUBSTITUTES (BENCH ORDER)</div><div class="row">'+r.BENCH.map(rc).join("")+'</div></div>';
function openM(id){{curId=id;const p=PM[id];document.getElementById("mName").innerText=p.name;document.getElementById("mInfo").innerText=p.info;document.getElementById("listBox").style.display="none";document.getElementById("pModal").style.display="flex";}}
function closeM(){{document.getElementById("pModal").style.display="none";}}
function showBox(m){{const box=document.getElementById("optList"),sr=document.getElementById("trSearch");document.getElementById("listBox").style.display="block";if(m==="sub"){{sr.style.display="none";box.innerHTML=PM[curId].subs.map(s=>'<button class="opt-btn" onclick="sendAct(\\'sub\\','+s.id+')">🔄 '+s.name+'</button>').join("")||"<div style='font-size:12px;color:#aaa;'>No valid swap</div>";}}else{{sr.style.display="block";sr.value="";filterTr();}}}}
function filterTr(){{const q=document.getElementById("trSearch").value.toLowerCase(),trs=PM[curId].transfers.filter(t=>t.name.toLowerCase().includes(q)).slice(0,40);document.getElementById("optList").innerHTML=trs.map(t=>'<button class="opt-btn" onclick="sendAct(\\'tr\\','+t.id+')">✅ '+t.name+'</button>').join("")||"<div style='font-size:12px;color:#aaa;'>No player found</div>";}}
function sendAct(a,tid){{
  closeM();
  try {{
    const targetWin = window.top || window.parent;
    const u = new URL(targetWin.location.href);
    u.searchParams.set("act", a);
    u.searchParams.set("pid", curId);
    u.searchParams.set("tid", tid);
    u.searchParams.set("ts", Date.now());
    targetWin.location.assign(u.toString());
  }} catch(e) {{
    const u = new URL(document.referrer || window.location.href);
    u.searchParams.set("act", a);
    u.searchParams.set("pid", curId);
    u.searchParams.set("tid", tid);
    u.searchParams.set("ts", Date.now());
    window.open(u.toString(), "_top");
  }}
}}
</script></body></html>""", height=455)

        with st.expander("🛠️ Quick Squad Actions (Substitute, Transfer & Captaincy)", expanded=True):
            qa1, qa2 = st.columns(2)
            squad_df = df[df['id'].isin(st.session_state.squad_ids)].copy()
            squad_df['Role'] = np.where(squad_df['id'].isin(st.session_state.starter_ids), "XI", "Bench")
            squad_labels = {
                int(r['id']): f"[{r['Role']}] {r['web_name']} ({r['Pos']} • {r['Team']} • £{r['Price']}m)"
                for _, r in squad_df.iterrows()
            }

            with qa1:
                st.markdown("**🔄 Make Substitution / Bench Order**")
                sub_p1 = st.selectbox("Select Player 1:", list(squad_labels.keys()), format_func=lambda x: squad_labels[x], key="sub_p1")
                valid_sub_ids = [s['id'] for s in pitch_meta[str(sub_p1)]['subs']]
                if valid_sub_ids:
                    sub_p2 = st.selectbox("Swap With Player 2:", valid_sub_ids, format_func=lambda x: squad_labels.get(x, str(x)), key="sub_p2")
                    if st.button("✅ Confirm Substitution", use_container_width=True, key="btn_sub_confirm"):
                        ok, msg = execute_sub(sub_p1, sub_p2)
                        if ok:
                            st.rerun()
                        else:
                            st.error(msg)
                else:
                    st.info("No valid substitution options for this player.")

            with qa2:
                st.markdown("**🔁 Make Player Transfer**")
                tr_out = st.selectbox("Transfer Out:", list(squad_labels.keys()), format_func=lambda x: squad_labels[x], key="tr_out")
                avail_trs = pitch_meta[str(tr_out)]['transfers']
                if avail_trs:
                    tr_map = {t['id']: t['name'] for t in avail_trs}
                    tr_in = st.selectbox("Transfer In:", list(tr_map.keys()), format_func=lambda x: tr_map[x], key="tr_in")
                    if st.button("✅ Confirm Transfer", use_container_width=True, type="primary", key="btn_tr_confirm"):
                        ok, msg = execute_transfer(tr_out, tr_in)
                        if ok:
                            st.rerun()
                        else:
                            st.error(msg)
                else:
                    st.info("No affordable replacements available.")

            st.divider()
            cap_col1, cap_col2, cap_col3 = st.columns([1.4, 1.4, 1.2])
            starter_labels = {
                int(r['id']): f"{r['web_name']} ({r['Pos']} • {r['Plan_Fix']})"
                for _, r in starters.iterrows()
            }
            with cap_col1:
                new_cap = st.selectbox(
                    "©️ Captain:",
                    list(starter_labels.keys()),
                    index=list(starter_labels.keys()).index(st.session_state.cap_id) if st.session_state.cap_id in starter_labels else 0,
                    format_func=lambda x: starter_labels[x],
                    key="sel_cap"
                )
            with cap_col2:
                new_vc = st.selectbox(
                    "✌️ Vice-Captain:",
                    list(starter_labels.keys()),
                    index=list(starter_labels.keys()).index(st.session_state.vc_id) if st.session_state.vc_id in starter_labels else 1,
                    format_func=lambda x: starter_labels[x],
                    key="sel_vc"
                )
            with cap_col3:
                st.write("")
                st.write("")
                if st.button("💾 Save Captaincy", use_container_width=True, key="btn_save_cap"):
                    if new_cap == new_vc:
                        st.error("Captain and Vice-Captain cannot be the same player.")
                    else:
                        st.session_state.cap_id = new_cap
                        st.session_state.vc_id = new_vc
                        st.rerun()
    else:
        st.info("💡 Enter your **FPL Team ID** in the box above and click the green **Enter** button to load your squad!")
elif nav_choice == "🔴 Live Score":
    st.subheader(f"🔴 GW {curr_gw} Live Match Center & Bonus Points")
    gw_fixtures = fixtures[fixtures['event'] == curr_gw].copy()
    if gw_fixtures.empty:
        st.info(f"No match data available for GW {curr_gw} yet.")
    else:
        el_name_map = dict(zip(df['id'], df['web_name']))
        for _, m in gw_fixtures.iterrows():
            h_team = team_map.get(m['team_h'], 'HOME')
            a_team = team_map.get(m['team_a'], 'AWAY')
            h_sc = int(m['team_h_score']) if pd.notna(m['team_h_score']) else "-"
            a_sc = int(m['team_a_score']) if pd.notna(m['team_a_score']) else "-"
            status = "✅ FT" if m.get('finished') else ("🔴 LIVE" if m.get('started') else f"🕒 {str(m.get('kickoff_time', ''))[:16].replace('T', ' ')}")
            stats_lines = []
            for st_item in (m.get('stats') or []):
                id_key = st_item.get('identifier')
                if id_key in ['goals_scored', 'assists', 'bonus', 'red_cards']:
                    label = {'goals_scored': '⚽ Goals', 'assists': '🅰️ Assists', 'bonus': '⭐ Bonus', 'red_cards': '🟥 Red'}[id_key]
                    h_list = [f"{el_name_map.get(x['element'], '')}({x['value']})" for x in st_item.get('h', [])]
                    a_list = [f"{el_name_map.get(x['element'], '')}({x['value']})" for x in st_item.get('a', [])]
                    if h_list or a_list:
                        stats_lines.append(f"<b>{label}:</b> {', '.join(h_list + a_list)}")
            stats_html = "<br>".join(stats_lines) if stats_lines else "<span style='color:#a0a0b8;'>Match stats will update after kickoff</span>"
            st.markdown(f"""<div class="match-card"><div style="display:flex;justify-content:space-between;align-items:center;font-size:16px;font-weight:900;"><span>{h_team} <span style="color:#00ff87;">{h_sc} - {a_sc}</span> {a_team}</span><span style="font-size:12px;color:#ffe659;">{status}</span></div><div style="font-size:12px;margin-top:6px;line-height:1.5;">{stats_html}</div></div>""", unsafe_allow_html=True)

elif nav_choice == "🏆 Leagues":
    st.subheader("🏆 Mini Leagues")
    if not st.session_state.manager_info:
        st.info("💡 Please go to the **⚽ Pitch & AI** tab and load your **FPL Team ID** first!")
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
    st.subheader(f"📋 All {len(df)} FPL Players — Click Any Column Header to Sort (High ↔ Low)")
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
    st.caption(f"Showing **{len(show_df)}** players • Tap any column header (Price, xG/90, xA/90, Pts, xPts, etc.) to toggle High → Low or Low → High.")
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
    st.subheader("💰 Live Price Change Predictions & Total Transfers")
    st.caption("Click any column header to sort. Prob % reflects likelihood of tonight's price change based on live FPL net transfer momentum.")
    c1, c2 = st.columns(2)
    with c1:
        st.write("🔥 **Top 20 Price Risers**")
        risers = df.sort_values(by=['Target_Pct', 'GW_Net'], ascending=[False, False])[[
            'web_name', 'Team', 'Price', 'Own_%', 'Total_In', 'Total_Out', 'GW_Net', 'Prob_%', 'Price_Trend'
        ]].head(20).copy()
        risers.columns = ['Player', 'Team', 'Price', 'Own%', 'Total In', 'Total Out', 'GW Net', 'Prob %', 'Status']
        st.dataframe(
            risers,
            use_container_width=True,
            hide_index=True,
            height=580,
            column_config={
                "Price": st.column_config.NumberColumn("Price", format="£%.1fm"),
                "Own%": st.column_config.NumberColumn("Own%", format="%.1f%%"),
                "Total In": st.column_config.NumberColumn("Total In", format="%d"),
                "Total Out": st.column_config.NumberColumn("Total Out", format="%d"),
                "GW Net": st.column_config.NumberColumn("GW Net", format="%+d"),
                "Prob %": st.column_config.NumberColumn("Prob %", format="%d%%"),
            }
        )
    with c2:
        st.write("❄️ **Top 20 Price Fallers**")
        fallers = df.sort_values(by=['Target_Pct', 'GW_Net'], ascending=[True, True])[[
            'web_name', 'Team', 'Price', 'Own_%', 'Total_In', 'Total_Out', 'GW_Net', 'Prob_%', 'Price_Trend'
        ]].head(20).copy()
        fallers.columns = ['Player', 'Team', 'Price', 'Own%', 'Total In', 'Total Out', 'GW Net', 'Prob %', 'Status']
        st.dataframe(
            fallers,
            use_container_width=True,
            hide_index=True,
            height=580,
            column_config={
                "Price": st.column_config.NumberColumn("Price", format="£%.1fm"),
                "Own%": st.column_config.NumberColumn("Own%", format="%.1f%%"),
                "Total In": st.column_config.NumberColumn("Total In", format="%d"),
                "Total Out": st.column_config.NumberColumn("Total Out", format="%d"),
                "GW Net": st.column_config.NumberColumn("GW Net", format="%+d"),
                "Prob %": st.column_config.NumberColumn("Prob %", format="%d%%"),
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
                row[f'GW{gw}'] = "BLANK [5]"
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
