
import os

import pandas as pd
import plotly.express as px
import plotly.io as pio
import psycopg2
import streamlit as st
from dotenv import load_dotenv
import html
import math
import streamlit.components.v1 as components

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

/* Bar charts - normal state */
.stPlotlyChart .barlayer .point path {
    filter: none !important;
    transition: filter 0.3s ease;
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
                    color=PRIMARY,
                    opacity=0.95,
                    line=dict(
                        color=SECONDARY,
                        width=1.8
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

def display_glowing_bar_chart(fig, height=450):

    plot_html = pio.to_html(
        fig,
        full_html=False,
        include_plotlyjs="cdn",
        config={"responsive": True}
    )

    hover_script = """
    <script>
    (function () {

        function attachGlow() {

            const gd = document.querySelector(".js-plotly-plot");

            if (!gd || !gd.on || !gd._fullLayout) {
                setTimeout(attachGlow, 100);
                return;
            }

            if (gd.__glowAttached) return;
            gd.__glowAttached = true;

            function clearGlow() {
                gd.querySelectorAll(".barlayer .point path")
                    .forEach(function(path) {
                        path.style.filter = "";
                        path.style.stroke = "";
                        path.style.strokeWidth = "";
                    });
            }

            gd.on("plotly_hover", function(eventData) {

                clearGlow();

                const point = eventData.points[0];
                if (!point) return;

                const traces = gd.querySelectorAll(".barlayer .trace");
                const trace = traces[point.curveNumber];

                if (!trace) return;

                const bars = trace.querySelectorAll(".point");
                const bar = bars[point.pointNumber];

                if (!bar) return;

                const path = bar.querySelector("path");
                if (!path) return;

                path.style.transition =
                    "filter 0.25s ease, stroke 0.25s ease";

                path.style.stroke = "#C4B5FD";
                path.style.strokeWidth = "2.5px";

                path.style.filter =
                    "drop-shadow(0 0 5px rgba(139, 92, 246, 0.95)) " +
                    "drop-shadow(0 0 12px rgba(167, 139, 250, 0.85)) " +
                    "drop-shadow(0 0 22px rgba(196, 181, 253, 0.7))";
            });

            gd.on("plotly_unhover", clearGlow);
        }

        setTimeout(attachGlow, 100);

    })();
    </script>
    """

    chart_html = f"""
    <html>
    <body style="margin:0; background:#17152B;">
        {plot_html}
        {hover_script}
    </body>
    </html>
    """

    components.html(
        chart_html,
        height=height,
        scrolling=False
    )


def display_glowing_line_chart(fig, height=450):

    plot_html = pio.to_html(
        fig,
        full_html=False,
        include_plotlyjs="cdn",
        config={"responsive": True}
    )

    hover_script = """
    <script>
    (function () {

        function attachGlow() {

            const gd = document.querySelector(".js-plotly-plot");

            if (!gd || !gd.on || !gd._fullLayout) {
                setTimeout(attachGlow, 100);
                return;
            }

            if (gd.__lineGlowAttached) return;
            gd.__lineGlowAttached = true;

           function clearGlow() {

    gd.querySelectorAll(".scatterlayer .trace .js-line, .scatterlayer .point")
        .forEach(function(element) {
            element.style.filter = "";
        });
}

            function applyLineGlow() {

    const lines = gd.querySelectorAll(
        ".scatterlayer .trace .js-line"
    );

    lines.forEach(function(line) {
        line.style.filter =
            "drop-shadow(0 0 5px rgba(139, 92, 246, 1)) " +
            "drop-shadow(0 0 12px rgba(167, 139, 250, 0.9)) " +
            "drop-shadow(0 0 22px rgba(196, 181, 253, 0.8))";
    });
}

gd.addEventListener("mousemove", function(event) {

    const rect = gd.getBoundingClientRect();

    const mouseX = event.clientX - rect.left;
    const mouseY = event.clientY - rect.top;

    const plotArea = gd.querySelector(".nsewdrag");

    if (!plotArea) return;

    const plotRect = plotArea.getBoundingClientRect();

    const insidePlot =
        event.clientX >= plotRect.left &&
        event.clientX <= plotRect.right &&
        event.clientY >= plotRect.top &&
        event.clientY <= plotRect.bottom;

    if (insidePlot) {
        applyLineGlow();
    } else {
        clearGlow();
    }
});

gd.addEventListener("mouseleave", clearGlow);
        }

        setTimeout(attachGlow, 100);

    })();
    </script>
    """

    chart_html = f"""
    <html>
    <body style="margin:0; background:#17152B;">
        {plot_html}
        {hover_script}
    </body>
    </html>
    """

    components.html(
        chart_html,
        height=height,
        scrolling=False
    )




# Dashboard heading
st.title("📊 Game Bug Tracker Dashboard")
st.caption("Overview of games, testers and bug reports")


# Connect to PostgreSQL
def get_connection():

    app_db_user = os.getenv("APP_DB_USER")
    app_db_password = os.getenv("APP_DB_PASSWORD")

    if not app_db_user or not app_db_password:
        raise ValueError("APP_DB_USER or APP_DB_PASSWORD is missing from .env")

    return psycopg2.connect(
        host="localhost",
        database="indie_game_tracker_db",
        user=app_db_user,
        password=app_db_password,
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


        # Futuristic glossy donut chart
        chart_colors = {
            "low": ("#494263", "#8B5CF6"),
            "medium": ("#A78BFA", "#C4B5FD"),
            "high": ("#8B5CF6", "#C4B5FD"),
            "critical": ("#C4B5FD", "#A78BFA")
        }

        total_count = severity_data["Count"].sum()

        svg_segments = []
        svg_labels = []
        svg_legend = []
        gradient_defs = []

        cx, cy = 180, 185
        outer_radius = 135
        inner_radius = 78

        current_angle = -90

        for index, row in severity_data.iterrows():

            severity = str(row["Severity"])
            count = int(row["Count"])

            if count <= 0 or total_count <= 0:
                continue

            percentage = count / total_count
            sweep = percentage * 360

            start_angle = math.radians(current_angle)
            end_angle = math.radians(current_angle + sweep)

            large_arc = 1 if sweep > 180 else 0

            x1 = cx + outer_radius * math.cos(start_angle)
            y1 = cy + outer_radius * math.sin(start_angle)

            x2 = cx + outer_radius * math.cos(end_angle)
            y2 = cy + outer_radius * math.sin(end_angle)

            x3 = cx + inner_radius * math.cos(end_angle)
            y3 = cy + inner_radius * math.sin(end_angle)

            x4 = cx + inner_radius * math.cos(start_angle)
            y4 = cy + inner_radius * math.sin(start_angle)

            path = (
                f"M {x1:.2f} {y1:.2f} "
                f"A {outer_radius} {outer_radius} 0 "
                f"{large_arc} 1 {x2:.2f} {y2:.2f} "
                f"L {x3:.2f} {y3:.2f} "
                f"A {inner_radius} {inner_radius} 0 "
                f"{large_arc} 0 {x4:.2f} {y4:.2f} Z"
            )

            color_start, color_end = chart_colors[severity]

            gradient_id = f"gradient{index}"

            gradient_defs.append(
                f"""
                <linearGradient id="{gradient_id}"
                    x1="0%" y1="0%" x2="100%" y2="100%">
                    <stop offset="0%" stop-color="{color_end}"/>
                    <stop offset="50%" stop-color="{color_start}"/>
                    <stop offset="100%" stop-color="{color_end}"/>
                </linearGradient>
                """
            )

            percentage_text = f"{percentage * 100:.0f}%"

            mid_angle = math.radians(current_angle + sweep / 2)

            label_radius = (outer_radius + inner_radius) / 2

            label_x = cx + label_radius * math.cos(mid_angle)
            label_y = cy + label_radius * math.sin(mid_angle)

            tooltip = (
                f"{severity.title()}: {count} bug reports "
                f"({percentage_text})"
            )

            svg_segments.append(
                f"""
                <g class="segment">
                    <title>{html.escape(tooltip)}</title>

                    <path
                        d="{path}"
                        fill="url(#{gradient_id})"
                        stroke="#17152B"
                        stroke-width="2"
                        filter="url(#purpleGlow)"
                    />

                    <path
                        d="{path}"
                        fill="url(#gloss)"
                        opacity="0.30"
                        pointer-events="none"
                    />
                </g>
                """
            )

            svg_labels.append(
                f"""
                <text
                    x="{label_x:.2f}"
                    y="{label_y:.2f}"
                    text-anchor="middle"
                    dominant-baseline="middle"
                    class="percentage"
                >{percentage_text}</text>
                """
            )

            legend_y = 145 + index * 36

            svg_legend.append(
                f"""
                <g class="legend-item">
                    <circle
                        cx="365"
                        cy="{legend_y}"
                        r="7"
                        fill="{color_end}"
                    />
                    <text
                        x="382"
                        y="{legend_y + 5}"
                        class="legend-text"
                    >{html.escape(severity.title())} ({count})</text>
                </g>
                """
            )

            current_angle += sweep

        if total_count > 0:

            chart_content = "".join(svg_segments)
            label_content = "".join(svg_labels)

        else:

            chart_content = """
                <circle cx="180" cy="185" r="135"
                    fill="#302B50"/>
                <circle cx="180" cy="185" r="78"
                    fill="#17152B"/>
                <text x="180" y="190"
                    text-anchor="middle"
                    fill="#C4B5FD"
                    font-size="16">
                    No data
                </text>
            """

            label_content = ""

        chart_html = f"""
        <html>
        <head>
        <style>

            body {{
                margin: 0;
                background: #17152B;
                font-family: Arial, sans-serif;
            }}

            svg {{
                width: 100%;
                height: 380px;
            }}

            .segment {{
                cursor: pointer;
                transition: filter 0.25s ease;
            }}

            .segment:hover {{
                filter: brightness(1.3);
            }}

            .percentage {{
                fill: #F8FAFC;
                font-size: 15px;
                font-weight: bold;
                pointer-events: none;
            }}

            .legend-text {{
                fill: #F8FAFC;
                font-size: 14px;
            }}

        </style>
        </head>

        <body>

        <svg viewBox="0 0 510 370"
             xmlns="http://www.w3.org/2000/svg">

            <defs>

                {''.join(gradient_defs)}

                <linearGradient id="gloss"
                    x1="0%" y1="0%" x2="0%" y2="100%">

                    <stop offset="0%"
                        stop-color="#FFFFFF"
                        stop-opacity="0.45"/>

                    <stop offset="45%"
                        stop-color="#C4B5FD"
                        stop-opacity="0.12"/>

                    <stop offset="100%"
                        stop-color="#17152B"
                        stop-opacity="0.18"/>

                </linearGradient>

                <filter id="purpleGlow"
                    x="-40%" y="-40%"
                    width="180%" height="180%">

                    <feGaussianBlur
                        stdDeviation="5"
                        result="blur"/>

                    <feMerge>
                        <feMergeNode in="blur"/>
                        <feMergeNode in="SourceGraphic"/>
                    </feMerge>

                </filter>

            </defs>

            {chart_content}
            {label_content}
            {''.join(svg_legend)}

        </svg>

        </body>
        </html>
        """

        components.html(
            chart_html,
            height=390,
            scrolling=False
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

    display_glowing_bar_chart(style_chart(fig))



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

    display_glowing_bar_chart(style_chart(fig))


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

    display_glowing_line_chart(style_chart(fig))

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

    display_glowing_bar_chart(style_chart(fig))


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
