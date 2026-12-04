
import os

import pandas as pd
import plotly.express as px
import psycopg2
import streamlit as st
from dotenv import load_dotenv

load_dotenv()

# Page configuration
st.set_page_config(
    page_title="Bug Tracker Dashboard",
    page_icon="📊",
    layout="wide"
)

# Modern Purple theme colours
BG = "#17152B"
CARD = "#302B50"
PRIMARY = "#8B5CF6"
SECONDARY = "#C4B5FD"
TEXT = "#F8FAFC"

# Custom CSS
st.markdown("""
<style>
    
/* Main dashboard background */
.stApp {
    background:
        radial-gradient(
            ellipse at 15% 10%,
            rgba(139, 92, 246, 0.16),
            transparent 40%
        ),
        radial-gradient(
            ellipse at 85% 80%,
            rgba(196, 181, 253, 0.09),
            transparent 40%
        ),
        #17152B;

    color: #F8FAFC;
}

/* Sidebar */
[data-testid="stSidebar"] {
    background-color: #302B50;
}

/* Glowing KPI cards */
[data-testid="stMetric"] {
    background: #302B50;
    border: 1px solid #8B5CF6;
    border-radius: 16px;
    padding: 24px;

    box-shadow:
        0 0 8px rgba(139, 92, 246, 0.20),
        0 0 22px rgba(139, 92, 246, 0.12);

    transition: all 0.3s ease;
}

/* Card hover glow */
[data-testid="stMetric"]:hover {
    border: 1px solid #C4B5FD !important;

    box-shadow:
        0 0 15px #8B5CF6,
        0 0 35px #8B5CF6,
        0 0 50px rgba(196, 181, 253, 0.5) !important;

    transform: translateY(-4px);
}

/* KPI numbers */
[data-testid="stMetricValue"] {
    color: #F8FAFC;
    font-size: 2.2rem;
    font-weight: 700;
}

/* KPI labels */
[data-testid="stMetricLabel"] {
    color: #C4B5FD;
}

/* Headings */
h1, h2, h3, h4 {
    color: #C4B5FD;
}

/* General text */
p, label {
    color: #F8FAFC;
}

/* Buttons */
div.stButton > button {
    background-color: #8B5CF6;
    color: #F8FAFC;
    border: 1px solid #C4B5FD;
    border-radius: 10px;
    transition: all 0.3s ease;
}

div.stButton > button:hover {
    box-shadow: 0 0 16px rgba(139, 92, 246, 0.45);
    border-color: #C4B5FD;
    color: #F8FAFC;
}


/* Data tables */
[data-testid="stDataFrame"] {
    border: 1px solid #8B5CF6;
    border-radius: 12px;
    box-shadow: 0 0 12px rgba(139, 92, 246, 0.12);
}

/* Dividers */
hr {
    border-color: #302B50;
}

</style>
""", unsafe_allow_html=True)




# Plotly chart styling
def style_chart(fig):

    fig.update_layout(
        paper_bgcolor=BG,
        plot_bgcolor=CARD,

        font=dict(
            color=TEXT,
            family="sans-serif"
        ),

        title_font=dict(
            color=SECONDARY,
            size=20
        ),

        legend=dict(
            font=dict(color=TEXT),
            bgcolor=CARD
        ),

        xaxis=dict(
            color=TEXT,
            gridcolor=BG,
            zerolinecolor=BG,
            showline=True,
            linecolor=SECONDARY
        ),

        yaxis=dict(
            color=TEXT,
            gridcolor=BG,
            zerolinecolor=BG,
            showline=True,
            linecolor=SECONDARY
        ),

        margin=dict(l=30, r=30, t=60, b=30)
    )

    # Style each chart type separately
    for trace in fig.data:

        if trace.type == "pie":

            trace.update(
                marker=dict(
                    line=dict(
                        color=BG,
                        width=2
                    )
                )
            )

        elif trace.type == "bar":

            trace.update(
                marker=dict(
                    color="#8B5CF6",
                    line=dict(
                        color=SECONDARY,
                        width=1
                    )
                )
            )

        elif trace.type == "scatter":

            trace.update(
                line=dict(
                    color="#8B5CF6",
                    width=3
                ),
                marker=dict(
                    color=SECONDARY,
                    size=10,
                    line=dict(
                        color="#8B5CF6",
                        width=2
                    )
                )
            )

    return fig





# Dashboard heading
st.title("📊 Game Bug Tracker Dashboard")
st.caption("Overview of games, testers and bug reports")


# Connect to PostgreSQL
def get_connection():

    db_password = os.getenv("DB_PASSWORD")

    if not db_password:
        raise ValueError("DB_PASSWORD is missing from .env")

    return psycopg2.connect(
        host="localhost",
        database="indie_game_tracker_db",
        user="postgres",
        password=db_password,
        port=5432
    )


# Load dashboard data
@st.cache_data(ttl=60)
def load_data():

    connection = get_connection()

    try:

        games = pd.read_sql_query(
            "SELECT game_id, title, genre FROM games",
            connection
        )

        testers = pd.read_sql_query(
            "SELECT tester_id, tester_name, platform FROM testers",
            connection
        )

        bugs = pd.read_sql_query("""
            SELECT
                b.bug_id,
                g.title AS game,
                t.tester_name AS tester,
                b.game_version,
                b.title AS bug_title,
                b.severity,
                b.status,
                b.reported_at,
                b.resolved_at
            FROM bug_reports b
            JOIN games g ON b.game_id = g.game_id
            JOIN testers t ON b.tester_id = t.tester_id
            ORDER BY b.reported_at DESC
        """, connection)

        return games, testers, bugs

    finally:
        connection.close()


# Load database records
try:

    games, testers, bugs = load_data()

except Exception as error:

    st.error(f"Could not load dashboard data: {error}")
    st.info("Make sure PostgreSQL is running and your .env file is configured.")
    st.stop()


# Sidebar filters
st.sidebar.header("Dashboard Filters")

game_options = ["All Games"] + sorted(games["title"].tolist())

selected_game = st.sidebar.selectbox(
    "Select Game",
    game_options
)

severity_options = [
    "All Severities",
    "low",
    "medium",
    "high",
    "critical"
]

selected_severity = st.sidebar.selectbox(
    "Select Severity",
    severity_options
)

status_options = [
    "All Statuses",
    "open",
    "in_progress",
    "resolved"
]

selected_status = st.sidebar.selectbox(
    "Select Status",
    status_options
)

if st.sidebar.button("Refresh Dashboard"):

    st.cache_data.clear()
    st.rerun()


# Apply filters
filtered_bugs = bugs.copy()

if selected_game != "All Games":

    filtered_bugs = filtered_bugs[
        filtered_bugs["game"] == selected_game
    ]

if selected_severity != "All Severities":

    filtered_bugs = filtered_bugs[
        filtered_bugs["severity"] == selected_severity
    ]

if selected_status != "All Statuses":

    filtered_bugs = filtered_bugs[
        filtered_bugs["status"] == selected_status
    ]


# KPI cards
st.subheader("Key Statistics")

total_games = len(games)
total_testers = len(testers)
total_bugs = len(filtered_bugs)

open_bugs = len(
    filtered_bugs[filtered_bugs["status"] == "open"]
)

critical_bugs = len(
    filtered_bugs[filtered_bugs["severity"] == "critical"]
)

resolved_bugs = len(
    filtered_bugs[filtered_bugs["status"] == "resolved"]
)

col1, col2, col3 = st.columns(3)

col1.metric("🎮 Total Games", total_games)
col2.metric("👥 Total Testers", total_testers)
col3.metric("🐛 Bug Reports", total_bugs)

col4, col5, col6 = st.columns(3)

col4.metric("🔴 Open Bugs", open_bugs)
col5.metric("🚨 Critical Bugs", critical_bugs)
col6.metric("✅ Resolved Bugs", resolved_bugs)


st.divider()


# Bug Report Analytics
st.subheader("Bug Report Analytics")

left, right = st.columns(2)

with left:

    st.markdown("#### Bugs by Severity")

    severity_data = (
        filtered_bugs["severity"]
        .value_counts()
        .reindex(
            ["low", "medium", "high", "critical"],
            fill_value=0
        )
        .rename_axis("Severity")
        .reset_index(name="Count")
    )

    if not severity_data.empty:

        fig = px.pie(
            severity_data,
            names="Severity",
            values="Count",
            hole=0.4,
            color_discrete_sequence=[
                PRIMARY,
                SECONDARY,
                CARD
            ]
        )

        st.plotly_chart(
            style_chart(fig),
            use_container_width=True
        )

    else:

        st.info("No bug reports for these filters.")


with right:

    st.markdown("#### Bugs by Status")

    status_data = (
        filtered_bugs["status"]
        .value_counts()
        .reindex(
            ["open", "in_progress", "resolved"],
            fill_value=0
        )
        .rename_axis("Status")
        .reset_index(name="Count")
    )

    fig = px.bar(
        status_data,
        x="Status",
        y="Count",
        color_discrete_sequence=[PRIMARY],
        text="Count"
    )

    st.plotly_chart(
        style_chart(fig),
        use_container_width=True
    )


st.divider()


# Bug Reports by Tester
st.subheader("Bug Reports by Tester")

tester_data = (
    filtered_bugs.groupby("tester")
    .size()
    .reset_index(name="Bug Reports")
    .sort_values("Bug Reports", ascending=False)
)

if not tester_data.empty:

    fig = px.bar(
        tester_data,
        x="tester",
        y="Bug Reports",
        color_discrete_sequence=[PRIMARY],
        text="Bug Reports",
        title="Number of Bugs Reported by Each Tester"
    )

    st.plotly_chart(
        style_chart(fig),
        use_container_width=True
    )

else:

    st.info("No tester data available for these filters.")


# Bug Reports Over Time
st.subheader("Bug Reports Over Time")

if not filtered_bugs.empty:

    filtered_bugs["reported_at"] = pd.to_datetime(
        filtered_bugs["reported_at"]
    )

    trend_data = (
        filtered_bugs
        .groupby(filtered_bugs["reported_at"].dt.date)
        .size()
        .reset_index(name="Bug Reports")
    )

    trend_data.columns = ["Date", "Bug Reports"]

    fig = px.line(
        trend_data,
        x="Date",
        y="Bug Reports",
        markers=True,
        title="Daily Bug Report Trend"
    )

    fig.update_traces(
        line=dict(color=PRIMARY, width=3),
        marker=dict(color=SECONDARY, size=9)
    )

    st.plotly_chart(
        style_chart(fig),
        use_container_width=True
    )

else:

    st.info("No bug reports available for these filters.")


# Game-wise Bug Comparison
st.subheader("Games with the Most Bug Reports")

game_data = (
    filtered_bugs.groupby("game")
    .size()
    .reset_index(name="Bug Reports")
    .sort_values("Bug Reports", ascending=False)
)

if not game_data.empty:

    fig = px.bar(
        game_data,
        x="game",
        y="Bug Reports",
        color_discrete_sequence=[PRIMARY],
        text="Bug Reports"
    )

    st.plotly_chart(
        style_chart(fig),
        use_container_width=True
    )

else:

    st.info("No game data available for these filters.")


# Recent Bug Reports
st.divider()

st.subheader("Recent Bug Reports")

if not filtered_bugs.empty:

    recent_bugs = filtered_bugs[
        [
            "bug_id",
            "game",
            "bug_title",
            "tester",
            "severity",
            "status",
            "reported_at"
        ]
    ].head(10)

    st.dataframe(
        recent_bugs,
        use_container_width=True,
        hide_index=True
    )

else:

    st.info("No bug reports match the selected filters.")


st.caption("Dashboard data is retrieved from PostgreSQL.")
