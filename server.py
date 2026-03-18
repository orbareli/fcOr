"""
server.py  —  FC26 Pack Opener Backend
Powered by OR-SQL.  http://localhost:8765
"""
import sys, os, json, random, datetime, socket
from http.server import HTTPServer, BaseHTTPRequestHandler
from urllib.parse import urlparse, parse_qs

#ORSQL_HOST = "localhost"
# אם המשתנה קיים ב-Railway הוא יקח אותו, אם לא (במחשב שלך) הוא יקח localhost
ORSQL_HOST = os.getenv("ORSQL_HOST", "localhost")
ORSQL_PORT = 5555

def run_sql(query):
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.connect((ORSQL_HOST, ORSQL_PORT))
        s.sendall(query.encode())
        s.shutdown(socket.SHUT_WR)
        chunks = []
        while True:
            chunk = s.recv(4096)
            if not chunk:
                break
            chunks.append(chunk)
        response = json.loads(b"".join(chunks).decode())
        if response["error"]:
            raise Exception(response["error"])
        return response["result"]

def rarity_score(rating):
    n = max(0.0, min(1.0, (rating - 60) / 39))
    return round(n ** 2 * 100, 2)

def rating_to_tier(rating, is_icon=False):
    if is_icon: return "icon"
    if rating >= 95: return "legendary"
    if rating >= 91: return "epic"
    if rating >= 87: return "elite"
    if rating >= 84: return "gold rare"
    if rating >= 80: return "gold"
    if rating >= 70: return "silver"
    return "bronze"

TIERS = ["bronze", "silver", "gold", "gold rare", "elite", "epic", "legendary", "icon"]

#                    bronze  silver  gold  gold rare  elite  epic   legendary  icon
PACK_ODDS = {
    "bronze":   [70.00, 27.00,  1.80,  1.00,  0.16,  0.03,  0.01,  0.00],
    "silver":   [30.00, 55.00, 12.00,  1.50,  1.00,  0.40,  0.10,  0.00],
    "gold":     [ 0.00, 22.00, 60.00, 12.50,  2.50,  2.00,  0.999,  0.001],
    "premium":  [ 0.00,  3.00, 48.50, 22.00, 20.50,  4.50,  1.49,  0.01],
    "epic":     [ 0.00,  0.00, 15.00, 17.99, 36.00, 27.00,  6.00,  0.01],
    "legendary":[ 0.00,  0.00,  0.00,  1.00,  9.00, 34.75, 54.75,  0.50],
    "toty":     [ 0.00,  0.00,  0.00,  0.00,  0.00, 44.75, 54.75,  0.50],
    "icon":     [ 0.00,  0.00,  0.00,  0.00,  0.00,  0.00, 15.00, 85.00],
}

PACK_SLOTS = {
    "guaranteed": [
        {"bronze":0,"silver":0,"gold":0,"gold rare":0,"elite":0,"epic":60,"legendary":40,"icon":0},
        {"bronze":0,"silver":0,"gold":24,"gold rare":36,"elite":30,"epic":8,"legendary":2,"icon":0},
        {"bronze":0,"silver":0,"gold":24,"gold rare":36,"elite":30,"epic":8,"legendary":2,"icon":0},
        {"bronze":0,"silver":0,"gold":24,"gold rare":36,"elite":30,"epic":8,"legendary":2,"icon":0},
        {"bronze":30,"silver":35,"gold":10,"gold rare":15,"elite":7,"epic":2.5,"legendary":0.5,"icon":0},
    ],
}

PACK_CONFIG = {
    "bronze":    {"count": 5,  "cost": 250},
    "silver":    {"count": 5,  "cost": 500},
    "gold":      {"count": 5,  "cost": 1200},
    "premium":   {"count": 5,  "cost": 2200},
    "epic":      {"count": 3,  "cost": 3500},
    "legendary": {"count": 2,  "cost": 6000},
    "guaranteed":{"count": 5,  "cost": 3000},
    "toty":      {"count": 3,  "cost": 9999},
    "icon":      {"count": 1,  "cost": 15000},
}

DUPLICATE_COINS = {
    "bronze":    50,
    "silver":    150,
    "gold":      400,
    "gold rare": 700,
    "elite":     900,
    "epic":      2000,
    "legendary": 5000,
    "icon":      12000,
}

def pick_tier_from_list(pack_type):
    odds = PACK_ODDS[pack_type]
    roll = random.uniform(0, 100)
    cum = 0
    for tier, chance in zip(TIERS, odds):
        cum += chance
        if roll <= cum:
            return tier
    return TIERS[-1]

def pick_tier_from_dict(odds_dict):
    roll = random.uniform(0, 100)
    cum = 0
    for tier in TIERS:
        cum += odds_dict.get(tier, 0)
        if roll <= cum:
            return tier
    return TIERS[-1]

def pick_player_from_tier(players_by_tier, tier):
    pool = players_by_tier.get(tier, [])
    if not pool:
        for fallback in reversed(TIERS):
            if players_by_tier.get(fallback):
                pool = players_by_tier[fallback]
                break
    if not pool:
        return None
    weights = [1.0 / (p["rarity_score"] + 1) for p in pool]
    total = sum(weights)
    roll = random.uniform(0, total)
    cum = 0
    for player, w in zip(pool, weights):
        cum += w
        if roll <= cum:
            return player
    return pool[-1]

def generate_pack_players(pack_type, all_players, count):
    players_by_tier = {t: [] for t in TIERS}
    for p in all_players:
        is_icon = str(p.get("is_icon", "0")) in ("1", "True", "true")
        tier = rating_to_tier(int(p["rating"]), is_icon=is_icon)
        pc = dict(p)
        pc["rarity_score"] = rarity_score(int(p["rating"])) * (1.5 if is_icon else 1.0)
        pc["rarity"] = tier
        players_by_tier[tier].append(pc)

    results = []
    if pack_type in PACK_SLOTS:
        for slot_odds in PACK_SLOTS[pack_type]:
            tier   = pick_tier_from_dict(slot_odds)
            player = pick_player_from_tier(players_by_tier, tier)
            if player:
                p = dict(player)
                p["pull_chance"] = round(slot_odds.get(tier, 0), 4)
                results.append(p)
    else:
        for _ in range(count):
            tier   = pick_tier_from_list(pack_type)
            player = pick_player_from_tier(players_by_tier, tier)
            if player:
                p = dict(player)
                tier_pct = PACK_ODDS[pack_type][TIERS.index(tier)]
                pool = players_by_tier.get(tier, [])
                weights = [1.0 / (x["rarity_score"] + 1) for x in pool]
                total_w = sum(weights)
                my_w    = 1.0 / (p["rarity_score"] + 1)
                within  = (my_w / total_w * 100) if total_w else 0
                p["pull_chance"] = round((tier_pct / 100) * (within / 100) * 100, 4)
                results.append(p)
    return results

PLAYERS_DATA = [
    ("K. Mbappe",           "Real Madrid",  "France",       "ST",  97, 98, 94, 82),
    ("E. Haaland",          "Man City",     "Norway",       "ST",  96, 94, 97, 72),
    ("Vinicius Jr.",         "Real Madrid",  "Brazil",       "LW",  96, 97, 88, 85),
    ("Mohamed Salah",       "Liverpool",    "Egypt",        "RW",  95, 95, 90, 83),
    ("J. Bellingham",       "Real Madrid",  "England",      "CAM", 95, 78, 87, 88),
    ("Pedri",               "Barcelona",    "Spain",        "CM",  94, 76, 79, 92),
    ("T. Alexander-Arnold", "Real Madrid",  "England",      "RB",  93, 84, 78, 93),
    ("Lautaro Martinez",    "Inter Milan",  "Argentina",    "ST",  93, 84, 91, 75),
    ("R. Leao",             "AC Milan",     "Portugal",     "LW",  93, 96, 85, 79),
    ("Bukayo Saka",         "Arsenal",      "England",      "RW",  92, 90, 85, 84),
    ("Phil Foden",          "Man City",     "England",      "CAM", 91, 82, 83, 86),
    ("A. Becker",           "Liverpool",    "Brazil",       "GK",  91, 50, 20, 78),
    ("W. Saliba",           "Arsenal",      "France",       "CB",  90, 82, 55, 76),
    ("Federico Valverde",   "Real Madrid",  "Uruguay",      "CM",  89, 88, 82, 85),
    ("Gavi",                "Barcelona",    "Spain",        "CM",  89, 78, 72, 88),
    ("C. Palmer",           "Chelsea",      "England",      "CAM", 89, 79, 84, 87),
    ("A. Garnacho",         "Man Utd",      "Argentina",    "LW",  88, 94, 82, 75),
    ("Bruno Fernandes",     "Man Utd",      "Portugal",     "CAM", 88, 74, 82, 88),
    ("K. De Bruyne",        "Man City",     "Belgium",      "CM",  88, 76, 83, 94),
    ("M. Mudryk",           "Chelsea",      "Ukraine",      "LW",  87, 96, 80, 76),
    ("K. Kvaratskhelia",    "PSG",          "Georgia",      "LW",  87, 88, 83, 80),
    ("M. ter Stegen",       "Barcelona",    "Germany",      "GK",  87, 48, 18, 72),
    ("Rodri",               "Man City",     "Spain",        "CDM", 87, 60, 74, 88),
    ("Kim Min-jae",         "Bayern",       "South Korea",  "CB",  87, 82, 56, 70),
    ("Dani Carvajal",       "Real Madrid",  "Spain",        "RB",  86, 78, 68, 80),
    ("M. Acerbi",           "Inter Milan",  "Italy",        "CB",  84, 72, 52, 74),
    ("Theo Hernandez",      "AC Milan",     "France",       "LB",  84, 93, 74, 76),
    ("Diogo Jota",          "Liverpool",    "Portugal",     "ST",  84, 86, 83, 76),
    ("M. Rashford",         "Man Utd",      "England",      "LW",  83, 94, 79, 75),
    ("N. Barella",          "Inter Milan",  "Italy",        "CM",  83, 80, 76, 83),
    ("Ferran Torres",       "Barcelona",    "Spain",        "RW",  82, 84, 80, 76),
    ("A. Onana",            "Man Utd",      "Cameroon",     "GK",  82, 46, 16, 70),
    ("K. Koulibaly",        "Al Hilal",     "Senegal",      "CB",  81, 78, 58, 66),
    ("James Maddison",      "Spurs",        "England",      "CAM", 81, 72, 79, 84),
    ("J. Doucoure",         "Everton",      "France",       "CM",  80, 82, 73, 76),
    ("C. Gallagher",        "Atletico",     "England",      "CM",  79, 80, 72, 78),
    ("A. Danjuma",          "Villarreal",   "Netherlands",  "LW",  78, 92, 76, 68),
    ("P. Guimaraes",        "Newcastle",    "Brazil",       "CDM", 76, 74, 68, 80),
    ("Z. Andersen",         "Aston Villa",  "Denmark",      "CB",  75, 70, 50, 66),
    ("H. Traore",           "Marseille",    "Ivory Coast",  "RW",  74, 90, 70, 65),
    ("L. Torreira",         "Galatasaray",  "Uruguay",      "CDM", 73, 64, 65, 75),
    ("Tom Davies",          "Sheffield",    "England",      "CM",  68, 72, 58, 68),
    ("D. Ward",             "Leicester",    "Wales",        "GK",  64, 44, 14, 58),
    ("Ben Osborn",          "Nottm Forest", "England",      "LB",  63, 70, 54, 64),
    ("C. Helik",            "Millwall",     "Poland",       "CB",  62, 68, 48, 60),
    ("S. Naismith",         "Hearts",       "Scotland",     "ST",  61, 65, 60, 55),
]

# ── ICON PLAYERS ─────────────────────────────────────────────────────────────
# name, nation, pos, rating, pace, shoot, pass
ICONS_DATA = [
    ("Pelé",          "Brazil",      "ST",  99, 92, 98, 84),
    ("Maradona",      "Argentina",   "CAM", 99, 90, 94, 95),
    ("Ronaldo R9",    "Brazil",      "ST",  98, 96, 97, 78),
    ("Zidane",        "France",      "CAM", 98, 76, 85, 97),
    ("Ronaldinho",    "Brazil",      "CAM", 97, 84, 90, 93),
    ("Cruyff",        "Netherlands", "CAM", 97, 88, 86, 96),
    ("Maldini",       "Italy",       "CB",  97, 82, 62, 84),
    ("Gullit",        "Netherlands", "CAM", 97, 88, 90, 87),
    ("Zico",          "Brazil",      "CAM", 96, 80, 90, 94),
    ("Beckham",       "England",     "CM",  96, 74, 82, 97),
    ("Xavi",          "Spain",       "CM",  96, 74, 76, 98),
    ("Iniesta",       "Spain",       "CM",  96, 80, 78, 97),
    ("Del Piero",     "Italy",       "CAM", 96, 80, 92, 88),
    ("Cantona",       "France",      "ST",  95, 76, 91, 85),
    ("G. Bale",       "Wales",       "LW",  95, 95, 88, 78),
    ("Rivaldo",       "Brazil",      "CAM", 95, 82, 91, 88),
    ("Shevchenko",    "Ukraine",     "ST",  95, 90, 93, 74),
    ("Nedved",        "Czech Rep.",  "CM",  94, 84, 86, 90),
    ("Kaka",          "Brazil",      "CAM", 94, 82, 86, 90),
    ("Roberto Carlos","Brazil",      "LB",  94, 95, 80, 82),
]

def rows_to_list(result):
    if not isinstance(result, list):
        return []
    out = []
    for row in result:
        clean = {}
        for k, v in row.items():
            if isinstance(v, bytes):
                v = v.decode("utf-8", errors="ignore").rstrip("\x00").strip()
            elif isinstance(v, str):
                v = v.strip()
            clean[k] = v
        out.append(clean)
    return out

def enrich(p):
    rating = int(p.get("rating", 60))
    is_icon = str(p.get("is_icon", "0")) in ("1", "True", "true")
    p["rarity"]       = rating_to_tier(rating, is_icon=is_icon)
    p["rarity_score"] = rarity_score(rating) * (1.5 if is_icon else 1.0)
    return p

def setup_db():
    try:
        run_sql("SELECT * FROM players")
        print("[DB] Tables already exist, skipping setup.")
    except Exception as e:
        print(f"[DB] Creating tables and seeding players... ({e})")
        # is_icon column: 0 = normal player, 1 = icon
        run_sql("CREATE TABLE players (name TEXT(50), club TEXT(50), nation TEXT(30), pos TEXT(5), rating INTEGER, pace INTEGER, shoot INTEGER, pass INTEGER, is_icon INTEGER)")
        for p in PLAYERS_DATA:
            run_sql(f'INSERT INTO players (name, club, nation, pos, rating, pace, shoot, pass, is_icon) VALUES ("{p[0]}", "{p[1]}", "{p[2]}", "{p[3]}", {p[4]}, {p[5]}, {p[6]}, {p[7]}, 0)')
        for ic in ICONS_DATA:
            run_sql(f'INSERT INTO players (name, club, nation, pos, rating, pace, shoot, pass, is_icon) VALUES ("{ic[0]}", "Icons", "{ic[1]}", "{ic[2]}", {ic[3]}, {ic[4]}, {ic[5]}, {ic[6]}, 1)')
        run_sql("CREATE TABLE club_players (player_id INTEGER, added_at TEXT(30))")
        run_sql("CREATE TABLE pack_history (pack_type TEXT(20), coins_spent INTEGER, opened_at TEXT(30))")
        run_sql("CREATE TABLE coins (amount INTEGER)")
        run_sql("INSERT INTO coins (amount) VALUES (5000)")
        print(f"[DB] Seeded {len(PLAYERS_DATA)} players + {len(ICONS_DATA)} icons.")

    try:
        coin_rows = rows_to_list(run_sql("SELECT * FROM coins"))
        if not coin_rows:
            print("[DB] Coins row missing — inserting 5000 starting coins.")
            run_sql("INSERT INTO coins (amount) VALUES (5000)")
    except:
        pass

    print("[DB] Ready.")


class FC26Handler(BaseHTTPRequestHandler):

    def log_message(self, fmt, *args):
        print(f"[{datetime.datetime.now().strftime('%H:%M:%S')}] {fmt % args}")

    def send_json(self, data, status=200):
        body = json.dumps(data).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, DELETE, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.end_headers()
        self.wfile.write(body)

    def do_OPTIONS(self):
        self.send_response(200)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, DELETE, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.end_headers()

    def do_GET(self):
        parsed = urlparse(self.path)
        path, qs = parsed.path, parse_qs(parsed.query)

        if path == "/" or path == "/index.html":
            try:
                html_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "index.html")
                with open(html_path, "rb") as f:
                    content = f.read()
                self.send_response(200)
                self.send_header("Content-Type", "text/html")
                self.send_header("Content-Length", str(len(content)))
                self.end_headers()
                self.wfile.write(content)
            except Exception as e:
                self.send_json({"error": f"index.html not found: {e}"}, 404)
            return

        try:
            if path == "/players":
                players  = [enrich(p) for p in rows_to_list(run_sql("SELECT * FROM players"))]
                search   = qs.get("search", [""])[0].lower()
                pos      = qs.get("pos", [""])[0]
                min_r    = int(qs.get("min_rating", ["0"])[0])
                sort     = qs.get("sort", ["rating"])[0]
                if search: players = [p for p in players if search in p.get("name","").lower()]
                if pos:    players = [p for p in players if p.get("pos","") == pos]
                if min_r:  players = [p for p in players if int(p.get("rating",0)) >= min_r]
                players.sort(key=lambda p: p.get("name","") if sort=="name" else -int(p.get("rating",0)))
                club_ids = {int(r["player_id"]) for r in rows_to_list(run_sql("SELECT * FROM club_players"))}
                for p in players:
                    p["owned"] = int(p["id"]) in club_ids
                self.send_json({"players": players, "total": len(players)})

            elif path == "/club":
                club_rows    = rows_to_list(run_sql("SELECT * FROM club_players"))
                all_p        = {int(p["id"]): enrich(p) for p in rows_to_list(run_sql("SELECT * FROM players"))}
                club_players = []
                for row in club_rows:
                    pid = int(row["player_id"])
                    if pid in all_p:
                        p = dict(all_p[pid]); p["owned"] = True
                        club_players.append(p)
                club_players.sort(key=lambda p: -int(p.get("rating",0)))
                avg  = round(sum(int(p["rating"]) for p in club_players) / len(club_players)) if club_players else 0
                best = max((int(p["rating"]) for p in club_players), default=0)
                self.send_json({"players": club_players, "count": len(club_players), "avg_rating": avg, "best_rating": best})

            elif path == "/coins":
                rows = rows_to_list(run_sql("SELECT * FROM coins"))
                self.send_json({"coins": int(rows[0]["amount"]) if rows else 5000})

            elif path == "/history":
                self.send_json({"history": rows_to_list(run_sql("SELECT * FROM pack_history"))})

            elif path == "/odds_table":
                self.send_json({"tiers": TIERS, "packs": PACK_ODDS, "slots": {k: "slot-based" for k in PACK_SLOTS}})

            elif path == "/battle/squads":
                # Get 5 random players from club for user
                club_rows    = rows_to_list(run_sql("SELECT * FROM club_players"))
                all_p        = {int(p["id"]): enrich(p) for p in rows_to_list(run_sql("SELECT * FROM players"))}
                club_players = []
                for row in club_rows:
                    pid = int(row["player_id"])
                    if pid in all_p:
                        club_players.append(dict(all_p[pid]))

                if len(club_players) < 5:
                    self.send_json({"error": "Need at least 5 players in club"}); return

                my_squad = random.sample(club_players, 5)

                # AI gets 5 random players from entire player pool
                all_players = [enrich(p) for p in rows_to_list(run_sql("SELECT * FROM players"))]
                ai_squad    = random.sample(all_players, 5)

                self.send_json({"my_squad": my_squad, "ai_squad": ai_squad})

            else:
                self.send_json({"error": "Not found"}, 404)

        except Exception as e:
            import traceback; traceback.print_exc()
            self.send_json({"error": str(e)}, 500)

    def do_POST(self):
        parsed = urlparse(self.path)
        path   = parsed.path
        length = int(self.headers.get("Content-Length", 0))
        body   = json.loads(self.rfile.read(length)) if length else {}
        try:
            if path == "/pack/open":
                pack_type = body.get("pack_type", "bronze")

                if pack_type not in PACK_CONFIG:
                    self.send_json({"ok": False, "message": f"Unknown pack type: {pack_type}"}); return

                cfg   = PACK_CONFIG[pack_type]
                cost  = cfg["cost"]
                count = cfg["count"]

                # Check coins
                coin_rows     = rows_to_list(run_sql("SELECT * FROM coins"))
                current_coins = int(coin_rows[0]["amount"]) if coin_rows else 0
                if current_coins < cost:
                    self.send_json({"ok": False, "message": f"Need {cost:,} coins, you have {current_coins:,}"}); return

                # Deduct pack cost
                new_coins = current_coins - cost
                if coin_rows:
                    coin_id = int(coin_rows[0]["id"])
                    run_sql(f"DELETE FROM coins WHERE id = {coin_id}")
                run_sql(f"INSERT INTO coins (amount) VALUES ({new_coins})")

                # Log history
                now = datetime.datetime.now().isoformat()[:19]
                run_sql(f'INSERT INTO pack_history (pack_type, coins_spent, opened_at) VALUES ("{pack_type}", {cost}, "{now}")')

                # Generate players using rarity algorithm
                all_players = [enrich(p) for p in rows_to_list(run_sql("SELECT * FROM players"))]
                club_ids    = {int(r["player_id"]) for r in rows_to_list(run_sql("SELECT * FROM club_players"))}
                selected    = generate_pack_players(pack_type, all_players, count)

                # ── DUPLICATE DETECTION ──────────────────────────────────────
                # If player already owned → mark as duplicate, assign coin value
                duplicate_coins_total = 0
                for p in selected:
                    pid = int(p["id"])
                    if pid in club_ids:
                        coins_back       = DUPLICATE_COINS.get(p.get("rarity", "bronze"), 50)
                        p["owned"]       = True
                        p["duplicate"]   = True
                        p["coins_back"]  = coins_back
                        duplicate_coins_total += coins_back
                    else:
                        p["owned"]      = False
                        p["duplicate"]  = False
                        p["coins_back"] = 0

                # Add duplicate coins back to wallet
                if duplicate_coins_total > 0:
                    coin_rows2 = rows_to_list(run_sql("SELECT * FROM coins"))
                    cur2 = int(coin_rows2[0]["amount"]) if coin_rows2 else new_coins
                    cid2 = int(coin_rows2[0]["id"])     if coin_rows2 else None
                    if cid2:
                        run_sql(f"DELETE FROM coins WHERE id = {cid2}")
                    new_coins = cur2 + duplicate_coins_total
                    run_sql(f"INSERT INTO coins (amount) VALUES ({new_coins})")
                # ─────────────────────────────────────────────────────────────

                self.send_json({"ok": True, "coins": new_coins, "players": selected, "duplicate_coins": duplicate_coins_total})

            elif path == "/club/add_many":
                ids   = body.get("player_ids", [])
                added = 0
                now   = datetime.datetime.now().isoformat()[:19]
                for pid in ids:
                    if not rows_to_list(run_sql(f"SELECT * FROM club_players WHERE player_id = {int(pid)}")):
                        run_sql(f'INSERT INTO club_players (player_id, added_at) VALUES ({int(pid)}, "{now}")')
                        added += 1
                self.send_json({"ok": True, "added": added})

            elif path == "/coins/add":
                amount    = int(body.get("amount", 1000))
                coin_rows = rows_to_list(run_sql("SELECT * FROM coins"))
                if coin_rows:
                    current = int(coin_rows[0]["amount"])
                    coin_id = int(coin_rows[0]["id"])
                    run_sql(f"DELETE FROM coins WHERE id = {coin_id}")
                else:
                    current = 0
                run_sql(f"INSERT INTO coins (amount) VALUES ({current + amount})")
                self.send_json({"ok": True, "coins": current + amount})

            else:
                self.send_json({"error": "Not found"}, 404)

        except Exception as e:
            import traceback; traceback.print_exc()
            self.send_json({"error": str(e)}, 500)

    def do_DELETE(self):
        path = urlparse(self.path).path
        try:
            if path.startswith("/club/"):
                pid  = int(path.split("/")[-1])
                rows = rows_to_list(run_sql(f"SELECT * FROM club_players WHERE player_id = {pid}"))
                if rows:
                    run_sql(f"DELETE FROM club_players WHERE id = {int(rows[0]['id'])}")
                    self.send_json({"ok": True})
                else:
                    self.send_json({"ok": False, "message": "Not in club"})
            else:
                self.send_json({"error": "Not found"}, 404)
        except Exception as e:
            self.send_json({"error": str(e)}, 500)


if __name__ == "__main__":
    import os
    print("=" * 55)
    print("  FC26 Pack Opener  —  OR-SQL Backend")
    print("=" * 55)
    print()
    print("  Step 1: make sure your OR-SQL server is running:")
    print("    python3 C:\\Users\\or\\Desktop\\or-sql\\db\\server.py")
    print()
    setup_db()
    port = int(os.environ.get("PORT", 8765))
    server = HTTPServer(("0.0.0.0", port), FC26Handler)
    #server = HTTPServer(("localhost", 8765), FC26Handler)
    print(f"Server started on port {port}")
    #print(f"[SERVER] http://localhost:8765  <-- open this in browser")
    print(f"[Ctrl+C to stop]\n")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n[SERVER] Stopped.")