from __future__ import annotations

import os
from datetime import date
from pathlib import Path

import pandas as pd
import plotly.express as px
import streamlit as st

from data import ReportValidationError, load_report_bundle


st.set_page_config(
    page_title="RetailPulse | Analytics",
    page_icon="📊",
    layout="wide",
    initial_sidebar_state="expanded",
)

PALETTE = [
    "#65A8FF",
    "#34D4B5",
    "#F4BD62",
    "#B49AFF",
    "#F28B82",
    "#71C7EC",
    "#E49ACB",
    "#A6D989",
]
MUTED = "#93A4B8"
REPORT_DIR = Path(os.getenv("RETAILPULSE_REPORT_DIR", "../data/reports"))


def money(value: float | int | None, compact: bool = False) -> str:
    if value is None or pd.isna(value):
        return "—"
    value = float(value)
    if compact:
        if abs(value) >= 1_000_000:
            return f"€{value / 1_000_000:,.2f}M"
        if abs(value) >= 10_000:
            return f"€{value / 1_000:,.1f}K"
    return f"€{value:,.2f}"


def integer(value: float | int | None) -> str:
    if value is None or pd.isna(value):
        return "—"
    return f"{int(value):,}"


def percent(value: float | int | None, multiplier: float = 100.0) -> str:
    if value is None or pd.isna(value):
        return "—"
    return f"{float(value) * multiplier:,.1f}%"


def polish(fig, height: int = 360):
    fig.update_layout(
        template="plotly_dark",
        height=height,
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        font=dict(family="Inter, Segoe UI, sans-serif", color="#E5ECF5", size=12),
        margin=dict(l=12, r=12, t=48, b=14),
        legend=dict(
            orientation="h",
            yanchor="bottom",
            y=1.02,
            xanchor="right",
            x=1,
            bgcolor="rgba(0,0,0,0)",
        ),
        hoverlabel=dict(bgcolor="#172235", bordercolor="#33445B", font_color="#F4F7FB"),
    )
    fig.update_xaxes(showgrid=False, zeroline=False, linecolor="#314156")
    fig.update_yaxes(showgrid=True, gridcolor="rgba(130,150,175,0.14)", zeroline=False)
    return fig


@st.cache_data(ttl=45, show_spinner="Loading the latest RetailPulse report…")
def get_report_bundle(report_dir: str):
    return load_report_bundle(report_dir)


def make_daily_trend(frame: pd.DataFrame):
    daily = (
        frame.groupby("order_date", as_index=False)
        .agg(
            net_revenue=("net_revenue", "sum"),
            gross_profit=("gross_profit", "sum"),
            total_orders=("total_orders", "sum"),
            paid_orders=("paid_orders", "sum"),
            units_sold=("units_sold", "sum"),
        )
        .sort_values("order_date")
    )
    return daily


def apply_filters(
    frame: pd.DataFrame,
    selected_range: tuple[date, date],
    regions: list[str],
    channels: list[str],
) -> pd.DataFrame:
    start, end = selected_range
    selected = frame[
        frame["order_date"].dt.date.between(start, end)
    ].copy()
    if regions:
        selected = selected[selected["region"].isin(regions)]
    if channels:
        selected = selected[selected["channel"].isin(channels)]
    return selected


def chart_empty(message: str):
    st.info(message)


st.markdown(
    """
    <style>
      .block-container { padding-top: 1.6rem; padding-bottom: 2rem; }
      [data-testid="stMetric"] {
        background: linear-gradient(145deg, rgba(28,42,62,.78), rgba(17,27,42,.78));
        border: 1px solid rgba(135,160,190,.16);
        padding: 16px 18px;
        border-radius: 14px;
      }
      [data-testid="stMetricLabel"] { color: #A7B7CA; }
      [data-testid="stMetricValue"] { color: #F1F6FC; }
      div[data-testid="stTabs"] button { font-weight: 600; }
      .rp-kicker { color: #77AFFF; font-size: .78rem; text-transform: uppercase;
                   letter-spacing: .14em; font-weight: 700; }
      .rp-subtitle { color: #9BAEC3; margin-top: -.5rem; }
      .rp-panel-title { font-size: 1.02rem; font-weight: 650; color: #E8EEF7; }
      .rp-note { border: 1px solid rgba(119,175,255,.25); background: rgba(67,117,180,.10);
                 border-radius: 12px; padding: 12px 14px; color: #C8D6E6; }
    </style>
    """,
    unsafe_allow_html=True,
)

header_left, header_right = st.columns([5, 1])
with header_left:
    st.markdown('<div class="rp-kicker">Retail intelligence workspace</div>', unsafe_allow_html=True)
    st.title("RetailPulse Analytics")
    st.markdown(
        '<div class="rp-subtitle">A 360° view of revenue, products, customers and regional performance.</div>',
        unsafe_allow_html=True,
    )
with header_right:
    if st.button("↻ Refresh data", use_container_width=True):
        st.cache_data.clear()
        st.rerun()

try:
    report, daily = get_report_bundle(str(REPORT_DIR))
except (FileNotFoundError, ReportValidationError) as exc:
    st.error(str(exc))
    st.info(
        "Start the RetailPulse Airflow pipeline first. The dashboard reads "
        "`data/reports/latest.json` and `data/reports/latest_daily_sales.csv`."
    )
    st.stop()
except Exception as exc:
    st.error(f"Unexpected error while loading the report: {exc}")
    st.stop()

summary = report["all_time_summary"]
segments = pd.DataFrame(report.get("customer_segments", []))
products = pd.DataFrame(report.get("top_products", []))
dataset_range = report.get("dataset_range", {})
report_version = int(report.get("report_version", 1))

# Date coverage is derived from the exported detail rather than assumed from
# the dataset metadata. This surfaces incomplete/legacy report exports.
data_start = daily["order_date"].min().date() if not daily.empty else None
data_end = daily["order_date"].max().date() if not daily.empty else None
expected_start = pd.to_datetime(dataset_range.get("start")).date() if dataset_range.get("start") else None
expected_end = pd.to_datetime(dataset_range.get("end")).date() if dataset_range.get("end") else None

if report_version < 2:
    st.warning(
        "This is a legacy report (version 1). Its sales detail was capped at 200 "
        "region/channel aggregates, so it covers only part of the 30-day dataset. "
        "The updated reporting task exports the complete history. Run the Airflow "
        "pipeline once after applying the dashboard patch, then press **Refresh data**."
    )
elif expected_start and data_start and data_start > expected_start:
    st.warning(
        f"The report metadata starts on {expected_start:%d %b %Y}, but sales detail "
        f"starts on {data_start:%d %b %Y}. The exported daily history may be incomplete."
    )

st.caption(
    f"Batch `{report.get('batch_id', 'unknown')}`  ·  "
    f"Dataset: {dataset_range.get('start', '—')} → {dataset_range.get('end', '—')}  ·  "
    f"Report generated: {report.get('generated_at_utc', 'unknown')} UTC"
)

# Global filters affect the daily sales detail. All-time cards and the product
# and customer sections remain all-time because those report tables are not
# sliced by date/region/channel.
with st.sidebar:
    st.markdown("## Report filters")
    st.caption("These filters apply to the exported daily sales detail.")
    if daily.empty:
        st.warning("No daily sales records are available.")
        selected_range = (date.today(), date.today())
        selected_regions = []
        selected_channels = []
    else:
        min_date, max_date = data_start, data_end
        selected_dates = st.date_input(
            "Sales date range",
            value=(min_date, max_date),
            min_value=min_date,
            max_value=max_date,
            format="DD/MM/YYYY",
        )
        if isinstance(selected_dates, tuple) and len(selected_dates) == 2:
            selected_range = (selected_dates[0], selected_dates[1])
        elif isinstance(selected_dates, date):
            selected_range = (selected_dates, selected_dates)
        else:
            selected_range = (min_date, max_date)

        all_regions = sorted(daily["region"].dropna().unique().tolist())
        all_channels = sorted(daily["channel"].dropna().unique().tolist())
        selected_regions = st.multiselect("Regions", all_regions, default=all_regions)
        selected_channels = st.multiselect("Channels", all_channels, default=all_channels)

    st.divider()
    st.markdown("### Data coverage")
    st.metric("Sales aggregate rows", integer(len(daily)))
    st.metric("Calendar dates", integer(daily["order_date"].nunique() if not daily.empty else 0))
    st.caption("The dataset is synthetic and contains no real customer information.")

filtered = apply_filters(daily, selected_range, selected_regions, selected_channels) if not daily.empty else daily.copy()

# ---------------------------------------------------------------------------
# Tabs
# ---------------------------------------------------------------------------
tab_overview, tab_sales, tab_products, tab_customers, tab_health = st.tabs(
    ["Overview", "Sales performance", "Products", "Customers", "Data health"]
)

with tab_overview:
    st.markdown("### Business snapshot")
    st.caption("All-time figures from the complete dbt marts, independent of the sidebar filters.")
    orders_all = int(summary.get("orders", 0))
    paid_all = int(summary.get("paid_orders", 0))
    net_all = float(summary.get("net_revenue_eur", 0) or 0)
    profit_all = float(summary.get("gross_profit_eur", 0) or 0)
    units_all = int(summary.get("units_sold", 0))
    paid_rate = paid_all / orders_all if orders_all else None
    margin_all = profit_all / net_all if net_all else None

    k1, k2, k3, k4, k5 = st.columns(5)
    k1.metric("Net revenue", money(net_all, compact=True))
    k2.metric("Gross profit", money(profit_all, compact=True))
    k3.metric("Orders", integer(orders_all))
    k4.metric("Paid orders", integer(paid_all))
    k5.metric("Units sold", integer(units_all))
    st.caption(f"Paid-order rate: {percent(paid_rate)}  ·  Gross margin: {percent(margin_all)}")

    st.markdown("")
    if report_version >= 2:
        refunded = int(summary.get("refunded_orders", 0) or 0)
        cancelled = int(summary.get("cancelled_orders", 0) or 0)
        r1, r2, r3 = st.columns(3)
        r1.metric("Refunded orders", integer(refunded), percent(refunded / orders_all if orders_all else None))
        r2.metric("Cancelled orders", integer(cancelled), percent(cancelled / orders_all if orders_all else None))
        r3.metric("Gross margin", percent(margin_all))
    else:
        st.caption(f"Gross margin: {percent(margin_all)}. Refund and cancellation KPIs will appear after the version 2 report refresh.")

    st.divider()
    st.markdown("### Sales detail in the selected window")
    if filtered.empty:
        chart_empty("No rows match the selected date, region and channel filters.")
    else:
        selected_net = float(filtered["net_revenue"].sum())
        selected_profit = float(filtered["gross_profit"].sum())
        selected_orders = int(filtered["total_orders"].sum())
        selected_paid = int(filtered["paid_orders"].sum())
        recent_aov = selected_net / selected_paid if selected_paid else None

        a, b, c, d = st.columns(4)
        a.metric("Filtered net revenue", money(selected_net, compact=True))
        b.metric("Filtered gross profit", money(selected_profit, compact=True))
        c.metric("Filtered orders", integer(selected_orders))
        d.metric("Filtered AOV", money(recent_aov))

        daily_trend = make_daily_trend(filtered)
        trend_fig = px.area(
            daily_trend,
            x="order_date",
            y="net_revenue",
            markers=True,
            color_discrete_sequence=[PALETTE[0]],
            title="Net revenue trend",
            labels={"order_date": "Order date", "net_revenue": "Net revenue (EUR)"},
        )
        trend_fig.update_traces(
            line=dict(width=3),
            fillcolor="rgba(101,168,255,0.13)",
            hovertemplate="%{x|%d %b %Y}<br>Net revenue: €%{y:,.2f}<extra></extra>",
        )
        trend_fig.update_yaxes(tickprefix="€", separatethousands=True)
        st.plotly_chart(polish(trend_fig, 340), use_container_width=True)

        left, right = st.columns(2)
        with left:
            region_data = (
                filtered.groupby("region", as_index=False)["net_revenue"]
                .sum()
                .sort_values("net_revenue", ascending=True)
            )
            fig = px.bar(
                region_data,
                x="net_revenue",
                y="region",
                orientation="h",
                title="Revenue by region",
                labels={"net_revenue": "Net revenue (EUR)", "region": ""},
                color="net_revenue",
                color_continuous_scale=["#29415D", PALETTE[0]],
            )
            fig.update_coloraxes(showscale=False)
            fig.update_xaxes(tickprefix="€")
            st.plotly_chart(polish(fig, 360), use_container_width=True)
        with right:
            channel_data = (
                filtered.groupby("channel", as_index=False)["net_revenue"]
                .sum()
                .sort_values("net_revenue", ascending=False)
            )
            fig = px.pie(
                channel_data,
                names="channel",
                values="net_revenue",
                hole=0.62,
                title="Revenue mix by channel",
                color_discrete_sequence=PALETTE,
            )
            fig.update_traces(
                textposition="inside",
                textinfo="percent+label",
                hovertemplate="%{label}<br>Net revenue: €%{value:,.2f}<extra></extra>",
            )
            st.plotly_chart(polish(fig, 360), use_container_width=True)

with tab_sales:
    st.markdown("### Sales performance")
    st.caption("Daily/region/channel aggregates from `mart_daily_sales`; filters are applied from the sidebar.")
    if filtered.empty:
        chart_empty("No rows match the current filters.")
    else:
        daily_trend = make_daily_trend(filtered)
        net_total = float(filtered["net_revenue"].sum())
        profit_total = float(filtered["gross_profit"].sum())
        order_total = int(filtered["total_orders"].sum())
        paid_total = int(filtered["paid_orders"].sum())
        refund_total = (
            int(filtered["refunded_orders"].fillna(0).sum())
            if filtered["refunded_orders"].notna().any()
            else None
        )

        a, b, c, d, e = st.columns(5)
        a.metric("Net revenue", money(net_total, compact=True))
        b.metric("Gross profit", money(profit_total, compact=True))
        c.metric("Orders", integer(order_total))
        d.metric("Paid orders", integer(paid_total))
        e.metric("Refunded orders", integer(refund_total))

        trend = px.line(
            daily_trend,
            x="order_date",
            y=["net_revenue", "gross_profit"],
            markers=True,
            title="Revenue and gross profit by day",
            labels={"order_date": "Order date", "value": "EUR", "variable": "Measure"},
            color_discrete_sequence=[PALETTE[0], PALETTE[1]],
        )
        trend.update_yaxes(tickprefix="€", separatethousands=True)
        st.plotly_chart(polish(trend, 380), use_container_width=True)

        left, right = st.columns(2)
        with left:
            channel = (
                filtered.groupby("channel", as_index=False)
                .agg(net_revenue=("net_revenue", "sum"), orders=("total_orders", "sum"))
                .sort_values("net_revenue", ascending=False)
            )
            fig = px.bar(
                channel,
                x="channel",
                y="net_revenue",
                color="channel",
                text="net_revenue",
                title="Channel comparison",
                labels={"channel": "Channel", "net_revenue": "Net revenue (EUR)"},
                color_discrete_sequence=PALETTE,
            )
            fig.update_traces(texttemplate="€%{text:,.0f}", textposition="outside", cliponaxis=False)
            fig.update_yaxes(tickprefix="€")
            st.plotly_chart(polish(fig, 350), use_container_width=True)
        with right:
            region = (
                filtered.groupby("region", as_index=False)
                .agg(
                    net_revenue=("net_revenue", "sum"),
                    gross_profit=("gross_profit", "sum"),
                    total_orders=("total_orders", "sum"),
                )
                .sort_values("net_revenue", ascending=True)
            )
            fig = px.bar(
                region,
                x="net_revenue",
                y="region",
                orientation="h",
                title="Regional revenue ranking",
                labels={"net_revenue": "Net revenue (EUR)", "region": ""},
                color="gross_profit",
                color_continuous_scale=["#F28B82", "#F4BD62", "#34D4B5"],
            )
            fig.update_xaxes(tickprefix="€")
            st.plotly_chart(polish(fig, 350), use_container_width=True)

        detail = filtered.copy()
        detail["order_date"] = detail["order_date"].dt.strftime("%Y-%m-%d")
        detail = detail.rename(
            columns={
                "order_date": "Order date",
                "region": "Region",
                "channel": "Channel",
                "total_orders": "Orders",
                "paid_orders": "Paid orders",
                "refunded_orders": "Refunded orders",
                "cancelled_orders": "Cancelled orders",
                "units_sold": "Units sold",
                "gross_revenue": "Gross revenue (€)",
                "discount_amount": "Discounts (€)",
                "net_revenue": "Net revenue (€)",
                "cost_of_goods_sold": "Cost of goods (€)",
                "gross_profit": "Gross profit (€)",
                "average_order_value": "Average order value (€)",
            }
        )
        st.markdown("#### Regional/channel detail")
        st.dataframe(detail, use_container_width=True, hide_index=True)

with tab_products:
    st.markdown("### Product performance")
    st.caption("The report publishes the top 10 products by all-time net revenue, not the entire product catalogue.")
    if products.empty:
        chart_empty("No product performance rows were included in latest.json.")
    else:
        for column in ("units_sold", "net_revenue", "gross_profit", "revenue_share"):
            products[column] = pd.to_numeric(products[column], errors="coerce")
        products["gross_margin"] = products.apply(
            lambda row: row["gross_profit"] / row["net_revenue"] if row["net_revenue"] else None,
            axis=1,
        )
        p1, p2, p3 = st.columns(3)
        p1.metric("Products ranked", integer(len(products)))
        p2.metric("Revenue represented", money(products["net_revenue"].sum(), compact=True))
        p3.metric("Top-10 revenue share", percent(products["revenue_share"].sum()))

        left, right = st.columns([1.5, 1])
        with left:
            ranked = products.sort_values("net_revenue", ascending=True)
            fig = px.bar(
                ranked,
                x="net_revenue",
                y="product_name",
                orientation="h",
                color="category",
                title="Top products by net revenue",
                labels={"net_revenue": "Net revenue (EUR)", "product_name": ""},
                color_discrete_sequence=PALETTE,
            )
            fig.update_xaxes(tickprefix="€")
            st.plotly_chart(polish(fig, 430), use_container_width=True)
        with right:
            categories = (
                products.groupby("category", as_index=False)["net_revenue"]
                .sum()
                .sort_values("net_revenue", ascending=False)
            )
            fig = px.pie(
                categories,
                names="category",
                values="net_revenue",
                hole=0.60,
                title="Top-10 revenue by category",
                color_discrete_sequence=PALETTE,
            )
            fig.update_traces(textposition="inside", textinfo="percent+label")
            st.plotly_chart(polish(fig, 430), use_container_width=True)

        product_view = products[
            ["product_name", "product_id", "category", "units_sold", "net_revenue", "gross_profit", "gross_margin", "revenue_share"]
        ].copy()
        product_view["gross_margin"] = product_view["gross_margin"].map(lambda x: percent(x))
        product_view["revenue_share"] = product_view["revenue_share"].map(lambda x: percent(x))
        product_view = product_view.rename(
            columns={
                "product_name": "Product",
                "product_id": "Product ID",
                "category": "Category",
                "units_sold": "Units sold",
                "net_revenue": "Net revenue (€)",
                "gross_profit": "Gross profit (€)",
                "gross_margin": "Gross margin",
                "revenue_share": "All-time revenue share",
            }
        )
        st.dataframe(product_view, use_container_width=True, hide_index=True)

with tab_customers:
    st.markdown("### Customer segments")
    st.caption("Segment metrics are calculated across the full customer lifetime value mart.")
    if segments.empty:
        chart_empty("No customer segment rows were included in latest.json.")
    else:
        for column in ("customers", "total_orders", "net_revenue", "average_lifetime_value", "repeat_customer_rate"):
            segments[column] = pd.to_numeric(segments[column], errors="coerce")
        total_customers = int(segments["customers"].sum())
        total_segment_orders = int(segments["total_orders"].sum())
        segment_revenue = float(segments["net_revenue"].sum())

        s1, s2, s3 = st.columns(3)
        s1.metric("Customers", integer(total_customers))
        s2.metric("Orders across segments", integer(total_segment_orders))
        s3.metric("Segment net revenue", money(segment_revenue, compact=True))

        left, right = st.columns(2)
        with left:
            fig = px.bar(
                segments.sort_values("net_revenue", ascending=True),
                x="net_revenue",
                y="customer_segment",
                orientation="h",
                color="customer_segment",
                title="Net revenue by customer segment",
                labels={"net_revenue": "Net revenue (EUR)", "customer_segment": ""},
                color_discrete_sequence=PALETTE,
            )
            fig.update_xaxes(tickprefix="€")
            st.plotly_chart(polish(fig, 360), use_container_width=True)
        with right:
            fig = px.bar(
                segments.sort_values("average_lifetime_value", ascending=False),
                x="customer_segment",
                y="average_lifetime_value",
                color="customer_segment",
                title="Average customer lifetime value",
                labels={"average_lifetime_value": "Average LTV (EUR)", "customer_segment": ""},
                color_discrete_sequence=PALETTE,
            )
            fig.update_yaxes(tickprefix="€")
            st.plotly_chart(polish(fig, 360), use_container_width=True)

        segment_view = segments.rename(
            columns={
                "customer_segment": "Segment",
                "customers": "Customers",
                "total_orders": "Orders",
                "net_revenue": "Net revenue (€)",
                "average_lifetime_value": "Average LTV (€)",
                "repeat_customer_rate": "Repeat customer rate",
            }
        ).copy()
        segment_view["Repeat customer rate"] = segment_view["Repeat customer rate"].map(percent)
        st.dataframe(segment_view, use_container_width=True, hide_index=True)

with tab_health:
    st.markdown("### Report health and lineage")
    st.caption("Checks refer to the published report files, not a live database query.")
    sales_rows = len(daily)
    duplicate_keys = int(daily.duplicated(["order_date", "region", "channel"]).sum())
    required_columns = [
        "order_date", "region", "channel", "total_orders", "paid_orders", "units_sold",
        "gross_revenue", "discount_amount", "net_revenue", "cost_of_goods_sold",
        "gross_profit", "average_order_value",
    ]
    required_null_cells = int(daily[required_columns].isna().sum().sum())
    segment_revenue = float(segments["net_revenue"].sum()) if not segments.empty else 0.0
    summary_revenue = float(summary.get("net_revenue_eur", 0) or 0)
    revenue_reconciles = abs(segment_revenue - summary_revenue) <= 0.02 if not segments.empty else False
    full_range = bool(
        expected_start and expected_end and data_start and data_end
        and data_start <= expected_start and data_end >= expected_end
    )

    checks = [
        ("Report files loaded", True, "latest.json and latest_daily_sales.csv are readable"),
        ("Required sales fields are complete", required_null_cells == 0, f"{required_null_cells:,} missing required cells"),
        ("Sales row keys are unique", duplicate_keys == 0, f"{duplicate_keys:,} duplicate date/region/channel keys"),
        ("Customer revenue reconciles", revenue_reconciles, f"Segment sum {money(segment_revenue)} vs summary {money(summary_revenue)}"),
        ("Full dataset date coverage", full_range, f"Export coverage {data_start} → {data_end}; metadata {expected_start} → {expected_end}"),
        ("Report schema version 2", report_version >= 2, f"Current report version: {report_version}"),
    ]
    for label, passed, detail in checks:
        status = "PASS" if passed else "CHECK"
        icon = "✅" if passed else "⚠️"
        st.markdown(f"{icon} **{label}** — {status}  \n<small>{detail}</small>", unsafe_allow_html=True)

    st.divider()
    h1, h2, h3, h4 = st.columns(4)
    h1.metric("Sales rows", integer(sales_rows))
    h2.metric("Dates covered", integer(daily["order_date"].nunique()))
    h3.metric("Regions", integer(daily["region"].nunique()))
    h4.metric("Channels", integer(daily["channel"].nunique()))

    meta_left, meta_right = st.columns(2)
    with meta_left:
        st.markdown("#### Report metadata")
        st.write(
            {
                "project": report.get("project"),
                "report_version": report_version,
                "batch_id": report.get("batch_id"),
                "generated_at_utc": report.get("generated_at_utc"),
                "dataset_range": dataset_range,
            }
        )
    with meta_right:
        st.markdown("#### Definitions")
        st.markdown(
            """
            - **Net revenue and gross profit:** captured-payment amounts from the marts.
            - **Paid orders:** orders with captured payments.
            - **Average order value:** net revenue divided by paid orders for the selected slice.
            - **Product table:** top 10 products by all-time net revenue.
            - **Customer metrics:** all-time segment/lifetime values.
            """
        )

    st.divider()
    st.markdown("#### Download current report files")
    c1, c2 = st.columns(2)
    report_json_path = REPORT_DIR / "latest.json"
    report_csv_path = REPORT_DIR / "latest_daily_sales.csv"
    with c1:
        st.download_button(
            "Download latest.json",
            data=report_json_path.read_bytes(),
            file_name="latest.json",
            mime="application/json",
            use_container_width=True,
        )
    with c2:
        st.download_button(
            "Download latest_daily_sales.csv",
            data=report_csv_path.read_bytes(),
            file_name="latest_daily_sales.csv",
            mime="text/csv",
            use_container_width=True,
        )

st.markdown(
    """
    <div style="margin-top:2rem;padding-top:1rem;border-top:1px solid rgba(140,160,185,.18);
                color:#8395AA;font-size:.78rem;">
      RETAILPULSE · Local analytics dashboard · Synthetic portfolio dataset · EUR
    </div>
    """,
    unsafe_allow_html=True,
)
