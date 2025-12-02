from flask import Flask, render_template, request
import pandas as pd
import numpy as np
from io import BytesIO

app = Flask(__name__)

POSITIONS_LONG = [
    "Defence Left", "Defence Right", "Centre Midfield",
    "Wing Right", "Wing Left", "Attack", "Goalkeeper"
]
POSITIONS_ABBR = ["DL", "DR", "CM", "RW", "LW", "AT", "GK"]

POSITION_MAP_DEFAULT = {
    "DL": "Defence Left",
    "DR": "Defence Right",
    "CM": "Centre Midfield",
    "RW": "Wing Right",
    "LW": "Wing Left",
    "AT": "Attack",
    "GK": "Goalkeeper",
}

MATCH_LENGTH = 50
HALF_LENGTH = 25
PLAYERS_ON_PITCH = 7
EQUALITY_TOLERANCE = 0.05

def read_excel_template(file_storage) -> pd.DataFrame:
    try:
        data = BytesIO(file_storage.read())
        xls = pd.ExcelFile(data, engine="openpyxl")
        sheet_names = [s.lower() for s in xls.sheet_names]

        players_df = None
        mapping_df = None

        if "sheet1" in sheet_names:
            mapping_df = pd.read_excel(xls, sheet_name="Sheet1", engine="openpyxl")
        elif "mapping" in sheet_names:
            mapping_df = pd.read_excel(xls, sheet_name="Mapping", engine="openpyxl")

        abbr_to_long = POSITION_MAP_DEFAULT.copy()
        if mapping_df is not None and len(mapping_df.columns) >= 2:
            for _, row in mapping_df.iterrows():
                for abbr in POSITIONS_ABBR:
                    vals = [str(v).strip() for v in row.tolist() if pd.notna(v)]
                    if abbr in vals:
                        long = next((v for v in vals if v in POSITIONS_LONG), None)
                        if long:
                            abbr_to_long[abbr] = long

        candidate_sheet = None
        for s in xls.sheet_names:
            df = pd.read_excel(xls, sheet_name=s, engine="openpyxl")
            cols = [str(c).strip() for c in df.columns]
            if "Name" in cols and "Team" in cols:
                candidate_sheet = s
                break

        if candidate_sheet is None:
            raise ValueError("Could not find a sheet with 'Name' and 'Team' columns. Please use the provided template.")

        players_df = pd.read_excel(xls, sheet_name=candidate_sheet, engine="openpyxl")
        players_df.columns = [str(c).strip() for c in players_df.columns]

        final_cols = ["Name", "Team"] + POSITIONS_LONG
        out = pd.DataFrame()
        if not {"Name", "Team"}.issubset(set(players_df.columns)):
            raise ValueError("Missing 'Name' or 'Team' column in the Players sheet.")

        out["Name"] = players_df["Name"].astype(str).str.strip()
        out["Team"] = players_df["Team"].astype(str).str.strip()

        for long_pos in POSITIONS_LONG:
            abbr = next((k for k, v in abbr_to_long.items() if v == long_pos), None)
            value_series = None
            if long_pos in players_df.columns:
                value_series = players_df[long_pos]
            elif abbr and abbr in players_df.columns:
                value_series = players_df[abbr]
            else:
                raise ValueError(
                    f"Missing column for '{long_pos}'. Please include either '{long_pos}' or its abbreviation."
                )
            value_series = pd.to_numeric(value_series, errors="coerce")
            out[long_pos] = value_series.astype('Int64')

        for idx, row in out.iterrows():
            name = row["Name"]
            team = row["Team"]
            if not isinstance(team, str) or not team.strip():
                raise ValueError(f"Player '{name}' is missing a valid team assignment.")
            for pos in POSITIONS_LONG:
                val = row[pos]
                if pd.isna(val) or not isinstance(val, (int, np.integer, np.int64)):
                    raise ValueError(f"Player '{name}' has an invalid or missing rating for '{pos}'.")
                if not (1 <= val <= 5):
                    raise ValueError(f"Player '{name}' has a rating of {val} for '{pos}', which is outside the allowed range (1–5).")

        return out

    except Exception as e:
        raise ValueError(f"Template read error: {e}")

def choose_goalkeeper(players: pd.DataFrame) -> str:
    gk_sorted = players.sort_values(["Goalkeeper", "Attack", "Centre Midfield"], ascending=False)
    return gk_sorted.iloc[0]["Name"]

def greedy_assign_positions(players: pd.DataFrame) -> dict:
    assigned = {}
    remaining = players.copy()
    for pos in POSITIONS_LONG:
        if remaining.empty:
            break
        best = remaining.sort_values(by=pos, ascending=False).iloc[0]
        assigned[pos] = best["Name"]
        remaining = remaining[remaining["Name"] != best["Name"]]
    return assigned

def compute_equal_play_time(n_players: int) -> float:
    total_player_minutes = MATCH_LENGTH * PLAYERS_ON_PITCH
    return total_player_minutes / float(n_players)

def within_tolerance(actual: float, target: float, tol: float = EQUALITY_TOLERANCE) -> bool:
    return (actual >= target * (1 - tol)) and (actual <= target * (1 + tol))

def plan_team(players: pd.DataFrame):
    n_players = len(players)
    if n_players < PLAYERS_ON_PITCH:
        raise ValueError(f"Team has only {n_players} players. Need at least {PLAYERS_ON_PITCH}.")

    gk_name = choose_goalkeeper(players)
    all_names = list(players["Name"].tolist())
    outfield_names = [n for n in all_names if n != gk_name]
    n_outfield = len(outfield_names)
    
    outfield_positions = [p for p in POSITIONS_LONG if p != "Goalkeeper"]
    n_outfield_positions = len(outfield_positions)
    
    total_outfield_minutes = MATCH_LENGTH * n_outfield_positions
    target_minutes_per_outfield = total_outfield_minutes / n_outfield
    
    minutes_played = {name: 0.0 for name in all_names}
    minutes_played[gk_name] = MATCH_LENGTH
    
    outfield_df = players[players["Name"] != gk_name].copy()
    
    def get_player_rating(player_name, position):
        row = players[players["Name"] == player_name]
        if len(row) > 0:
            return row[position].values[0]
        return 0
    
    def get_best_lineup(available_players, positions_to_fill):
        lineup = {}
        used = set()
        for pos in positions_to_fill:
            candidates = available_players[~available_players["Name"].isin(used)]
            if candidates.empty:
                break
            candidates_sorted = candidates.sort_values(by=[pos], ascending=False)
            best = candidates_sorted.iloc[0]["Name"]
            lineup[pos] = best
            used.add(best)
        return lineup
    
    starting_outfield = get_best_lineup(outfield_df, outfield_positions)
    first_half_assign = starting_outfield.copy()
    first_half_assign["Goalkeeper"] = gk_name
    
    current_positions = starting_outfield.copy()
    current_on_pitch = set(starting_outfield.values())
    current_bench = set(outfield_names) - current_on_pitch
    
    if len(current_bench) == 0:
        for name in outfield_names:
            minutes_played[name] = MATCH_LENGTH
        second_half_assign = first_half_assign.copy()
        per_player_minutes = {name: int(round(minutes_played[name])) for name in all_names}
        return first_half_assign, [], second_half_assign, per_player_minutes
    
    MAX_SUBS_PER_HALF = 3
    first_half_sub_times = [8, 16, 24][:MAX_SUBS_PER_HALF]
    second_half_sub_times = [33, 41, 49][:MAX_SUBS_PER_HALF]
    sub_times = first_half_sub_times + second_half_sub_times
    
    events = []
    last_time = 0
    
    for sub_time in sub_times:
        duration = sub_time - last_time
        for name in current_on_pitch:
            minutes_played[name] += duration
        
        remaining_needed = {}
        for name in outfield_names:
            remaining_needed[name] = target_minutes_per_outfield - minutes_played[name]
        
        on_pitch_sorted = sorted(
            current_on_pitch,
            key=lambda n: remaining_needed[n]
        )
        
        bench_sorted = sorted(
            current_bench,
            key=lambda n: -remaining_needed[n]
        )
        
        players_off = []
        players_on = []
        positions_assigned = []
        
        for bench_player in bench_sorted:
            bench_need = remaining_needed[bench_player]
            
            if bench_need <= 0:
                continue
            
            for pitch_player in on_pitch_sorted:
                if pitch_player in players_off:
                    continue
                
                pitch_need = remaining_needed[pitch_player]
                
                if bench_need > pitch_need + 1:
                    position_taking = None
                    for pos, player in current_positions.items():
                        if player == pitch_player:
                            position_taking = pos
                            break
                    
                    players_off.append(pitch_player)
                    players_on.append(bench_player)
                    positions_assigned.append(position_taking)
                    
                    if position_taking:
                        current_positions[position_taking] = bench_player
                    break
        
        if players_off and players_on:
            events.append({
                "minute": sub_time,
                "off": players_off.copy(),
                "on": players_on.copy(),
                "positions": positions_assigned.copy()
            })
            
            for p in players_off:
                current_on_pitch.discard(p)
                current_bench.add(p)
            for p in players_on:
                current_bench.discard(p)
                current_on_pitch.add(p)
        
        last_time = sub_time
    
    final_duration = MATCH_LENGTH - last_time
    for name in current_on_pitch:
        minutes_played[name] += final_duration
    
    subs_schedule = [e for e in events if e["off"] and e["on"]]
    
    second_half_assign = current_positions.copy()
    second_half_assign["Goalkeeper"] = gk_name
    
    per_player_minutes = {name: int(round(minutes_played[name])) for name in all_names}

    return first_half_assign, subs_schedule, second_half_assign, per_player_minutes

@app.route("/", methods=["GET", "POST"])
def index():
    error = None
    results = None
    positions = POSITIONS_LONG

    if request.method == "POST":
        try:
            file = request.files.get("file")
            if file is None or file.filename == "":
                raise ValueError("Please choose an Excel file to upload.")

            df = read_excel_template(file)

            results = {}
            for team_name, team_df in df.groupby("Team"):
                if len(team_df) < PLAYERS_ON_PITCH:
                    raise ValueError(f"Team '{team_name}' has only {len(team_df)} players. Need at least {PLAYERS_ON_PITCH}.")
                start, subs, second, minutes = plan_team(team_df)
                results[team_name] = {
                    "starting": start,
                    "subs": subs,
                    "second_half": second,
                    "minutes": minutes
                }

        except Exception as e:
            error = str(e)

    return render_template("index.html", error=error, results=results, positions=positions)

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, debug=False)
