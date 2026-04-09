"""
Prepare weekly JSON data for Bitcoin Network Temporal Visualiser.
Generates a representative force-directed graph per week using real aggregate
statistics from panel_weekly_n30.csv, plus a global metrics summary.
"""
import json
import math
import random
import csv
import os

random.seed(42)

PANEL_CSV = "/home/user/workspace/panel_weekly_n30.csv"
OUT_DIR    = "/home/user/workspace/btc_viz/data"
os.makedirs(OUT_DIR, exist_ok=True)

# ── Period labels & colours ──────────────────────────────────────────────────
PERIOD_META = {
    "pre_early":    {"label": "Pre-Early",    "color": "#4a9eff"},
    "pre_baseline": {"label": "Pre-Baseline", "color": "#7ec8e3"},
    "pre_late":     {"label": "Pre-Late",     "color": "#a8dadc"},
    "post_etf":     {"label": "Post-ETF",     "color": "#f7931a"},
    "post_followup":{"label": "Post-Followup","color": "#ffb347"},
    "correction":   {"label": "Correction",   "color": "#e07b54"},
    "post_long":    {"label": "Post-Long",    "color": "#ff6b6b"},
}

def get_period_base(label):
    for key in PERIOD_META:
        if label.startswith(key):
            return key
    return "pre_early"

# ── Read panel CSV ────────────────────────────────────────────────────────────
rows = []
with open(PANEL_CSV) as f:
    reader = csv.DictReader(f)
    for row in reader:
        rows.append(row)

# ── Build synthetic but stats-faithful graph per window ──────────────────────
# Strategy: represent the network as a hub-and-spoke + peer cluster mix.
# Hub count ∝ max_in_degree (hub concentration)
# Spoke count ∝ n_nodes scaled down to ~150-300 visible nodes
# Clustering ∝ C_avg_local → more triangle clusters when high
# Edge thickness ∝ degree

def make_graph(row, prev_nodes=None):
    """
    Build a representative graph from aggregate stats.
    Returns {nodes: [...], edges: [...]}
    Nodes: ~200-250 representative entities
    - A few hubs (high degree)
    - Many spoke/leaf nodes
    - Some clustered peer groups (when C_avg_local is high)
    """
    n_nodes_real = int(row["n_nodes"])
    n_edges_real = int(row["n_edges_und"])
    C_local      = float(row["C_avg_local"])
    max_in_deg   = int(row["max_in_degree"])
    p95_in_deg   = float(row["p95_in_degree"])
    mean_out_deg = float(row["mean_out_degree"])
    post_etf     = int(row["PostETF"])
    period_base  = get_period_base(row["period_label"])
    period_color = PERIOD_META[period_base]["color"]

    # Scale: represent ~200 nodes
    DISPLAY_N = 200
    scale = DISPLAY_N / n_nodes_real

    # Determine hub count: roughly sqrt of display nodes, more hubs when centralised
    n_hubs = max(3, min(12, int(3 + (1 - C_local) * 10)))
    n_clusters = max(2, int(C_local * 20))  # more clusters = more clustering
    cluster_size = max(3, min(8, int(C_local * 30)))
    n_leaves = max(20, DISPLAY_N - n_hubs - n_clusters * cluster_size)

    nodes = []
    edges = []
    node_id = 0

    # ── Hubs ──────────────────────────────────────────────────────────────────
    hub_ids = []
    hub_degrees = []
    for h in range(n_hubs):
        # Hub degree: proportional to max_in_degree, scaled
        deg_factor = (n_hubs - h) / n_hubs  # first hub = biggest
        size = 18 + deg_factor * 30
        hub_deg = int(max_in_deg * scale * deg_factor * 2 + p95_in_deg)
        nodes.append({
            "id": node_id,
            "type": "hub",
            "size": round(size, 1),
            "degree": hub_deg,
            "color": "#f7931a" if post_etf else "#4a9eff",
            "label": f"Hub {h+1}",
            "x": 0, "y": 0  # placed by force layout in browser
        })
        hub_ids.append(node_id)
        hub_degrees.append(hub_deg)
        node_id += 1

    # ── Cluster nodes (high clustering → more triangles) ─────────────────────
    cluster_hub_ids = []
    for c in range(n_clusters):
        # Cluster has a small hub connecting cluster members
        c_hub_id = node_id
        nodes.append({
            "id": node_id,
            "type": "cluster_hub",
            "size": 8 + random.uniform(0, 4),
            "degree": cluster_size + 1,
            "color": "#a8ff78" if C_local > 0.2 else "#78ffd6",
            "label": None,
            "x": 0, "y": 0
        })
        cluster_hub_ids.append(node_id)
        node_id += 1

        member_ids = []
        for m in range(cluster_size):
            nodes.append({
                "id": node_id,
                "type": "cluster_member",
                "size": 5 + random.uniform(0, 2),
                "degree": 2 + random.randint(0, 2),
                "color": "#78ffd6" if C_local > 0.2 else "#4a9eff",
                "label": None,
                "x": 0, "y": 0
            })
            member_ids.append(node_id)
            node_id += 1

        # Intra-cluster edges (triangles)
        edges.append({"source": c_hub_id, "target": random.choice(hub_ids), "weight": 2})
        for m in member_ids:
            edges.append({"source": c_hub_id, "target": m, "weight": 1})
        # Add triangle edges proportional to C_local
        if C_local > 0.15 and len(member_ids) >= 2:
            n_triangles = int(C_local * len(member_ids) * 2)
            for _ in range(n_triangles):
                a, b = random.sample(member_ids, 2)
                edges.append({"source": a, "target": b, "weight": 1})

    # ── Leaf / spoke nodes ────────────────────────────────────────────────────
    leaf_n = DISPLAY_N - node_id
    leaf_n = max(10, min(leaf_n, 120))
    for l in range(leaf_n):
        nodes.append({
            "id": node_id,
            "type": "leaf",
            "size": 3 + random.uniform(0, 2),
            "degree": 1 + random.randint(0, 1),
            "color": "#555577",
            "label": None,
            "x": 0, "y": 0
        })
        # Connect to a hub (hub-and-spoke)
        target_hub = hub_ids[l % len(hub_ids)]
        edges.append({"source": node_id, "target": target_hub, "weight": 1})
        # Small fraction have peer connections (simulates non-hub activity)
        if random.random() < mean_out_deg * 0.1:
            peer = random.randint(0, node_id - 1)
            if peer != node_id:
                edges.append({"source": node_id, "target": peer, "weight": 1})
        node_id += 1

    # ── Hub-to-hub edges ─────────────────────────────────────────────────────
    for i, h1 in enumerate(hub_ids):
        for j, h2 in enumerate(hub_ids):
            if j > i:
                # More hub-to-hub connections when post-ETF (exchange routing)
                threshold = 0.5 if post_etf else 0.7
                if random.random() > threshold:
                    edges.append({"source": h1, "target": h2, "weight": 3})

    return {"nodes": nodes, "edges": edges}


# ── Compute week-over-week deltas ─────────────────────────────────────────────
def delta_str(curr, prev, key, pct=True, fmt=".1f"):
    if prev is None:
        return None
    c, p = float(curr[key]), float(prev[key])
    if pct:
        if p == 0:
            return None
        d = (c - p) / abs(p) * 100
        return f"{'+' if d >= 0 else ''}{d:.1f}%"
    else:
        d = c - p
        return f"{'+' if d >= 0 else ''}{d:{fmt}}"

# ── Build per-window JSON ─────────────────────────────────────────────────────
all_weeks = []
prev = None

for i, row in enumerate(rows):
    w_id = int(row["window_id"])
    period_base = get_period_base(row["period_label"])

    # Auto-generate insight
    C = float(row["C_avg_local"])
    n_nodes = int(row["n_nodes"])
    price = float(row["btc_price_avg"])
    hashrate = float(row["hashrate_avg"]) / 1e9  # EH/s approx (TH/s / 1e6)
    post_etf = int(row["PostETF"])

    if C > 0.3:
        insight = f"Correction-phase spike — clustering peaks at {C:.3f}, network is fragmented into peer clusters"
    elif C > 0.18:
        insight = f"Elevated peer activity — clustering at {C:.3f}, hub-and-spoke structure less dominant"
    elif C < 0.09:
        insight = f"Hub consolidation phase — clustering at {C:.3f}, large exchanges dominate routing"
    else:
        insight = f"Steady decline — clustering at {C:.3f}, consistent with mining industrialisation trend"

    if post_etf and w_id == 11:
        insight = "ETF approval week — institutional flows begin, no structural break detectable on-chain"

    week_data = {
        "window_id":    w_id,
        "period_label": row["period_label"],
        "period_base":  period_base,
        "period_color": PERIOD_META[period_base]["color"],
        "start_date":   row["start_date"],
        "end_date":     row["end_date"],
        "post_etf":     post_etf,
        "flag_anomaly": int(row["flag_anomaly"]),
        "flag_short":   int(row["flag_short_window"]),
        # Network metrics
        "n_nodes":        n_nodes,
        "n_edges":        int(row["n_edges_und"]),
        "C_avg_local":    round(C, 6),
        "C_transitivity": round(float(row["C_transitivity"]), 8),
        "C_weighted":     round(float(row["C_weighted"]), 6),
        "density":        round(float(row["density"]), 10),
        "mean_in_degree": round(float(row["mean_in_degree"]), 3),
        "mean_out_degree":round(float(row["mean_out_degree"]), 3),
        "max_in_degree":  int(row["max_in_degree"]),
        "max_out_degree": int(row["max_out_degree"]),
        "p95_in_degree":  float(row["p95_in_degree"]),
        # Macro
        "btc_price":   round(price, 2),
        "hashrate_ehs":round(float(row["hashrate_avg"]) / 1e6, 2),  # TH/s → EH/s
        "volatility":  round(float(row["volatility"]), 4),
        "volume_bn":   round(float(row["btc_volume_avg"]) / 1e9, 2),
        "sentiment":   float(row["sentiment"]),
        "inflation":   float(row["inflation"]),
        "etf_inflows": round(float(row["etf_inflows"]), 1),
        # Deltas
        "delta_nodes":   delta_str(row, prev, "n_nodes"),
        "delta_edges":   delta_str(row, prev, "n_edges_und"),
        "delta_C":       delta_str(row, prev, "C_avg_local", pct=False, fmt=".4f"),
        "delta_price":   delta_str(row, prev, "btc_price_avg"),
        # Auto insight
        "insight": insight,
        # Graph
        "graph": make_graph(row, prev)
    }
    all_weeks.append(week_data)
    prev = row

# Write individual week files
for w in all_weeks:
    path = os.path.join(OUT_DIR, f"week_{w['window_id']:02d}.json")
    with open(path, "w") as f:
        json.dump(w, f, separators=(",", ":"))

# Write summary (all weeks, no graph data = small)
summary = []
for w in all_weeks:
    s = {k: v for k, v in w.items() if k != "graph"}
    summary.append(s)

with open(os.path.join(OUT_DIR, "summary.json"), "w") as f:
    json.dump(summary, f, separators=(",", ":"))

# Write a compact sparkline dataset (just the series for charting)
series = {
    "window_ids":     [w["window_id"] for w in all_weeks],
    "start_dates":    [w["start_date"] for w in all_weeks],
    "C_avg_local":    [w["C_avg_local"] for w in all_weeks],
    "n_nodes":        [w["n_nodes"] for w in all_weeks],
    "n_edges":        [w["n_edges"] for w in all_weeks],
    "btc_price":      [w["btc_price"] for w in all_weeks],
    "hashrate_ehs":   [w["hashrate_ehs"] for w in all_weeks],
    "volatility":     [w["volatility"] for w in all_weeks],
    "etf_inflows":    [w["etf_inflows"] for w in all_weeks],
    "post_etf":       [w["post_etf"] for w in all_weeks],
}
with open(os.path.join(OUT_DIR, "series.json"), "w") as f:
    json.dump(series, f, separators=(",", ":"))

print(f"Done. {len(all_weeks)} weeks written to {OUT_DIR}/")
print(f"  summary.json  — {os.path.getsize(os.path.join(OUT_DIR, 'summary.json'))//1024} KB")
print(f"  series.json   — {os.path.getsize(os.path.join(OUT_DIR, 'series.json'))//1024} KB")
for w in all_weeks:
    p = os.path.join(OUT_DIR, f"week_{w['window_id']:02d}.json")
    print(f"  week_{w['window_id']:02d}.json  — {os.path.getsize(p)//1024} KB  nodes={len(w['graph']['nodes'])} edges={len(w['graph']['edges'])}")
