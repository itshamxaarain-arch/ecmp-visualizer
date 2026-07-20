"""
ECMP Flow-Hashing Visualizer
----------------------------
An interactive demonstration of how Equal-Cost Multi-Path (ECMP) routing
distributes network flows across multiple equal-cost paths using
5-tuple hashing -- the same mechanism used in real routers (and in the
Mininet/Linux implementation this app accompanies).

Run locally:
    pip install streamlit pandas
    streamlit run app.py

Deploy for free:
    1. Push this folder to a public GitHub repo
    2. Go to https://share.streamlit.io -> "New app"
    3. Point it at app.py in your repo -> Deploy
"""

import hashlib
import random
import string

import pandas as pd
import streamlit as st

st.set_page_config(page_title="ECMP Flow-Hashing Visualizer", layout="wide")

# ---------------------------------------------------------------------------
# Core ECMP hashing logic (mirrors the real controller/kernel behavior)
# ---------------------------------------------------------------------------

def flow_hash(five_tuple, use_l4_ports=True):
    """Deterministic hash of a flow's identifying fields -> same flow
    always maps to the same path, matching real ECMP behavior."""
    src_ip, dst_ip, src_port, dst_port, proto = five_tuple
    if use_l4_ports:
        key = f"{src_ip}|{dst_ip}|{src_port}|{dst_port}|{proto}"
    else:
        # IP-only hashing (older / simpler ECMP policy): every flow between
        # the same two hosts collapses onto the SAME path, regardless of port
        key = f"{src_ip}|{dst_ip}|{proto}"
    digest = hashlib.md5(key.encode()).hexdigest()
    return int(digest, 16)


def random_ip(base):
    return f"{base}.{random.randint(1, 254)}"


def generate_flows(num_flows, num_unique_hosts=4):
    """Generate a batch of synthetic flows between two subnets, similar to
    what gen_flows.py produced against the real Mininet topology."""
    flows = []
    for i in range(num_flows):
        src_ip = f"10.0.1.{random.randint(1, num_unique_hosts)}"
        dst_ip = f"10.0.2.{random.randint(1, num_unique_hosts)}"
        src_port = random.randint(1024, 65535)
        dst_port = 5555  # matches flow_server.py's listening port
        proto = 6  # TCP
        flows.append((src_ip, dst_ip, src_port, dst_port, proto))
    return flows


# ---------------------------------------------------------------------------
# Sidebar controls
# ---------------------------------------------------------------------------

st.sidebar.title("ECMP Simulation Settings")

num_paths = st.sidebar.slider("Number of equal-cost paths", min_value=2, max_value=8, value=4)
num_flows = st.sidebar.slider("Number of flows to generate", min_value=5, max_value=2000, value=100, step=5)
use_l4_ports = st.sidebar.toggle(
    "Hash on L4 ports too (fib_multipath_hash_policy = 1)",
    value=True,
    help="OFF = hash on IP addresses only, matching Linux's default policy. "
         "All flows between the same two hosts collapse onto ONE path. "
         "ON = also hash on TCP/UDP ports, spreading different connections "
         "between the same two hosts across different paths -- this is the "
         "policy enabled in topology.py for the Mininet project."
)
seed = st.sidebar.number_input("Random seed (for reproducibility)", value=42, step=1)

if st.sidebar.button("🔀 Regenerate flows"):
    st.session_state["regen"] = st.session_state.get("regen", 0) + 1

random.seed(seed + st.session_state.get("regen", 0))

# ---------------------------------------------------------------------------
# Main content
# ---------------------------------------------------------------------------

st.title("🔀 ECMP Flow-Hashing Visualizer")
st.markdown(
    "This is an interactive companion to the ECMP (Equal-Cost Multi-Path) "
    "routing project. It simulates the same 5-tuple hashing mechanism used "
    "in the real Mininet/Linux implementation, so you can explore how flow "
    "count and hash policy affect load distribution across paths -- without "
    "needing to run the actual network."
)

with st.expander("ℹ️ How this relates to the real project"):
    st.markdown(
        """
The full project runs on **Mininet**, using Linux's native multipath
routing (`ip route ... nexthop ... weight 1`). The kernel picks a path for
each flow by hashing its identifying fields -- exactly what's simulated
here.

- **This app**: pure-Python simulation of that hashing logic, for fast
  interactive exploration of *how* the distribution behaves as flow count
  and hash policy change.
- **The real project**: an actual running network (Mininet + real Linux
  routing) proving the mechanism works end-to-end, with real packets and
  real interface counters.

Both are part of the same submission -- this app is the "why does this
work" visual companion to the "it actually works" Mininet demo.
"""
    )

flows = generate_flows(num_flows)
rows = []
counts = [0] * num_paths
for src_ip, dst_ip, src_port, dst_port, proto in flows:
    h = flow_hash((src_ip, dst_ip, src_port, dst_port, proto), use_l4_ports)
    path_idx = h % num_paths
    counts[path_idx] += 1
    rows.append({
        "Source IP": src_ip,
        "Dest IP": dst_ip,
        "Source Port": src_port,
        "Dest Port": dst_port,
        "Assigned Path": f"Path {path_idx + 1}",
    })

df = pd.DataFrame(rows)
dist_df = pd.DataFrame({
    "Path": [f"Path {i + 1}" for i in range(num_paths)],
    "Flow Count": counts,
})
dist_df["Share (%)"] = (dist_df["Flow Count"] / num_flows * 100).round(1)

col1, col2 = st.columns([2, 1])

with col1:
    st.subheader("Traffic distribution across paths")
    st.bar_chart(dist_df.set_index("Path")["Flow Count"])

with col2:
    st.subheader("Summary")
    ideal = 100 / num_paths
    max_share = dist_df["Share (%)"].max()
    min_share = dist_df["Share (%)"].min()
    st.metric("Ideal even share", f"{ideal:.1f}%")
    st.metric("Most-loaded path", f"{max_share:.1f}%")
    st.metric("Least-loaded path", f"{min_share:.1f}%")
    imbalance = max_share - ideal
    if not use_l4_ports:
        st.warning(
            "L4-port hashing is OFF. If multiple flows share the same "
            "src/dst IP pair, they will ALL collapse onto the same path "
            "-- try toggling this on to see the difference."
        )
    elif imbalance > ideal * 0.5:
        st.info(
            "Noticeable imbalance at this flow count -- this is the "
            "well-known 'flow polarization' effect. Try increasing the "
            "number of flows to see it even out."
        )
    else:
        st.success("Distribution is reasonably balanced across all paths.")

st.subheader("Distribution table")
st.dataframe(dist_df, use_container_width=True, hide_index=True)

st.subheader("Sample of individual flows and their assigned path")
st.dataframe(df.head(50), use_container_width=True, hide_index=True)
if num_flows > 50:
    st.caption(f"Showing first 50 of {num_flows} generated flows.")

st.divider()
st.caption(
    "Companion visualizer for the ECMP Routing course project. "
    "See the project README and report for the full Mininet-based "
    "implementation and measured results."
)
