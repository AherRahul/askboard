"""The 35 chart types (plan 04 sections 3.2, 3.13, 4.5 and 4.17).

One entry per type: its picker text, its DATA slots, the check messages, the empty-preview hint, the
initial config the editor starts from, the preview row limit and the query mode. The web app reads all of
it from `GET /charts/types`, so the picker, the slots, the waiting hint and the server checks share one
source. The CUSTOMIZE controls are drawing settings and live with the web renderers.

A slot says where it lives in the config (`key`):

- `x`, `series`, `size` and named keys such as `scatterPointColumn` hold one column name;
- `y` holds a list of measures; `y.0` and `y.1` are the first and second entry (Gauge and Bullet:
  value, then target);
- list keys such as `dimensions`, `pivotRows`, `rawColumns` hold several columns.

`kind` is what the slot offers ("dimension" lists every column, "metric" adds the aggregation menu),
`needs` is the column kind our checks ask for (`number` or `date`), and `role` marks a slot read in a
special way by the query (`max`: the freshness column's latest value).
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any

CATEGORIES = (
    "Evolution",
    "Distribution",
    "Correlation",
    "Flow",
    "KPI",
    "Map",
    "Part of a Whole",
    "Ranking",
    "Other",
)

# Types that always read rows as they are (4.11); Table follows its own QUERY MODE, and Scatter and Bubble
# read raw rows when EACH POINT is empty.
RAW_TYPES = frozenset({"ridgeline", "beeswarm", "hexbin", "geo_bubble", "geo_density", "geo_flow", "parallel"})


@dataclass(frozen=True)
class Slot:
    key: str
    label: str
    kind: str  # dimension | metric
    required: bool = False
    multiple: bool = False
    message: str | None = None  # the missing_slot message
    noun: str = ""  # used in the waiting hint: "Add the <noun> field."
    needs: str | None = None  # number | date
    role: str | None = None  # max: read as MAX(column)
    aria: str = ""  # "Add dimension to <aria>"
    placeholder: str = ""
    helper: str = ""
    helper_filled: str = ""
    max_items: int | None = None
    mode: str | None = None  # Table: shown only in this query mode (aggregate | raw)
    shown_after: str | None = None  # shown once this slot is filled (Gauge and Bullet targets)

    @property
    def path(self) -> str:
        """The config path reported in `issues[].path` (`y.0` reports as `y`)."""
        return self.key.split(".")[0]


@dataclass(frozen=True)
class ChartType:
    key: str
    name: str
    category: str
    description: str
    row_limit: int
    batch: str
    slots: tuple[Slot, ...]
    hint: str
    initial: dict[str, Any] = field(default_factory=dict)
    featured: bool = False
    query_mode: str = "aggregate"  # aggregate | raw | table | scatter
    day_grain: bool = False  # Calendar heatmap: the date is always grouped by day, no TIME GRAIN row
    min_measures: int = 0  # Parallel coordinates draws from two
    extra_messages: dict[str, str] = field(default_factory=dict)

    def slot(self, key: str) -> Slot | None:
        return next((s for s in self.slots if s.key == key), None)


def _dim(key: str, label: str, **kw: Any) -> Slot:
    kw.setdefault("placeholder", "Add dimension")
    kw.setdefault("aria", label.title().replace(" (Optional)", " (optional)"))
    return Slot(key=key, label=label, kind="dimension", **kw)


def _met(key: str, label: str, **kw: Any) -> Slot:
    kw.setdefault("placeholder", "Add metric")
    kw.setdefault("aria", label.title().replace(" (Optional)", " (optional)"))
    return Slot(key=key, label=label, kind="metric", **kw)


def _required(name: str, type_name: str) -> str:
    return f"{name} is required for a {type_name} chart."


def _x_y_series(
    type_name: str,
    x_name: str,
    x_noun: str,
    y_noun: str,
    *,
    y_label: str = "Y METRICS",
    y_multiple: bool = True,
    y_message: str = "Values",
    max_items: int | None = None,
) -> tuple[Slot, ...]:
    return (
        _dim("x", "X AXIS", required=True, message=_required(x_name, type_name), noun=x_noun),
        _met(
            "y",
            y_label,
            required=True,
            multiple=y_multiple,
            message=_required(y_message, type_name),
            noun=y_noun,
            max_items=max_items,
        ),
        _dim("series", "SERIES"),
    )


def _pie_slots(type_name: str) -> tuple[Slot, ...]:
    return (
        _dim("x", "CATEGORY", required=True, message=_required("Category", type_name), noun="category"),
        _dim("pieHierarchy", "HIERARCHY", multiple=True),
        _dim("pieSmallMultiple", "SMALL MULTIPLE"),
        _met("y", "VALUE", required=True, message=_required("Value", type_name), noun="value"),
    )


def _pivot_slots(type_name: str) -> tuple[Slot, ...]:
    return (
        _dim("pivotRows", "ROWS", multiple=True, noun="row"),
        _dim("pivotColumns", "COLUMNS", multiple=True),
        _met("y", "VALUES", required=True, multiple=True, message=_required("Values", type_name), noun="value"),
    )


def _scatter_slots(type_name: str, *, bubble: bool) -> tuple[Slot, ...]:
    size = (
        _met(
            "size",
            "BUBBLE SIZE",
            required=True,
            message=_required("Bubble size", type_name),
            noun="bubble size",
            needs="number",
        )
        if bubble
        else _met("size", "POINT SIZE (OPTIONAL)", needs="number")
    )
    return (
        _dim(
            "scatterPointColumn",
            "EACH POINT (OPTIONAL)",
            helper="Leave empty to plot every row, or choose a field such as product to get one point per value.",
            helper_filled="One point per value; the measures below are aggregated for each one.",
        ),
        _met("x", "X AXIS", required=True, message=_required("X", type_name), noun="X", needs="number"),
        _met("y", "Y AXIS", required=True, message=_required("Y", type_name), noun="Y", needs="number"),
        size,
        _dim("series", "COLOUR BY (OPTIONAL)"),
    )


TARGET_HELPER = "Without a target column, set a fixed target in Customize."

TYPES: tuple[ChartType, ...] = (
    # --- Evolution ---------------------------------------------------------------------------------------------
    ChartType(
        "line",
        "Line",
        "Evolution",
        "How a value moves over time, with optional trend line, moving average, forecast and confidence band",
        1000,
        "A",
        _x_y_series("Line", "X axis", "X axis", "Y metric"),
        "Add an X axis field and a Y metric.",
        {
            "showGrid": True,
            "legendPosition": "bottom",
            "tooltipEnabled": True,
            "lineInterpolation": "monotone",
            "nullValueMode": "gap",
        },
        featured=True,
    ),
    ChartType(
        "slope",
        "Slope",
        "Evolution",
        "Many items compared between two periods: which went up, which went down and which overtook another",
        1000,
        "B",
        _x_y_series("Slope", "Periods", "period", "value"),
        "Add a period field and one or more values.",
        {
            "slopeScale": "raw",
            "slopeLabelMode": "auto",
            "slopeEmphasis": "none",
            "slopeLabelWidth": 150,
            "tooltipEnabled": True,
            "legendPosition": "none",
        },
    ),
    ChartType(
        "bump",
        "Bump",
        "Evolution",
        "How rankings shift over time, for when the order matters more than the raw numbers",
        1000,
        "B",
        _x_y_series("Bump", "Time", "time", "value"),
        "Add a time field and one or more values.",
        {
            "bumpRankBy": "highest",
            "bumpTopN": 8,
            "bumpShowEndLabels": True,
            "bumpPointSize": 8,
            "showGrid": True,
            "tooltipEnabled": True,
            "legendPosition": "none",
        },
    ),
    ChartType(
        "stream",
        "Stream",
        "Evolution",
        "Stacked layers flowing around a centre line, showing how a mix changes over time",
        1000,
        "B",
        _x_y_series("Stream", "Time", "time", "value"),
        "Add a time field and one or more values.",
        {
            "streamOffset": "wiggle",
            "streamOrder": "inside-out",
            "streamCurve": "basis",
            "streamFillOpacity": 0.85,
            "streamBorderWidth": 2,
            "showGrid": True,
            "tooltipEnabled": True,
            "legendPosition": "bottom",
        },
    ),
    ChartType(
        "control",
        "Control chart",
        "Evolution",
        "Tell ordinary variation from a real shift: the mean, \u00b13\u03c3 limits and the rule breaks "
        "that flag a change",
        1000,
        "B",
        (
            _dim("x", "X AXIS", required=True, message="Time is required for a Control chart.", noun="time"),
            _met(
                "y",
                "Y METRICS",
                required=True,
                message="Measure is required for a Control chart.",
                noun="measure",
                needs="number",
            ),
            _dim("series", "SERIES"),
        ),
        "Add the time and measure fields.",
        {
            "controlSigmaMethod": "moving-range",
            "controlRules": [1, 2, 3, 4],
            "controlBands": [1, 2, 3],
            "controlPointSize": 8,
            "showGrid": True,
            "tooltipEnabled": True,
            "legendPosition": "none",
        },
    ),
    ChartType(
        "calendar_heatmap",
        "Calendar heatmap",
        "Evolution",
        "One square per day across the calendar, to spot busy days, slow days and weekly rhythms",
        10000,
        "B",
        (
            _dim("x", "DATE", required=True, message=_required("Date", "Calendar heatmap"), noun="date", needs="date"),
            _met(
                "y",
                "DAILY VALUE",
                required=True,
                message=_required("Daily value", "Calendar heatmap"),
                noun="metric",
                helper="One square per day. The metric menu sets how the records of a day are combined.",
            ),
        ),
        "Pick a date column and a metric to fill the calendar.",
        {
            "calendarWeekStart": "monday",
            "calendarCellGap": 3,
            "calendarShowLegend": True,
            "calendarShowMonths": True,
            "calendarShowWeekdays": True,
            "tooltipEnabled": True,
            "legendPosition": "none",
        },
        day_grain=True,
    ),
    ChartType(
        "cohort",
        "Cohort retention",
        "Evolution",
        "A retention triangle: how many in each cohort returned, period after period",
        2000,
        "B",
        (
            # Labelled by what the chart reads (plan 9 #15 e), not as plain COLUMNS and ROWS.
            _dim("x", "COHORT", required=True, message=_required("Cohort", "Cohort retention"), noun="cohort"),
            _dim(
                "series",
                "PERIODS SINCE",
                required=True,
                message=_required("Periods since", "Cohort retention"),
                noun="periods-since",
                needs="number",
            ),
            _met("y", "VALUE", required=True, message=_required("Value", "Cohort retention"), noun="value"),
        ),
        "Add a cohort, a periods-since field and a value.",
        {
            "cohortMode": "rate",
            "cohortScale": "absolute",
            "cohortTriangle": True,
            "cohortShowAverages": True,
            "cohortLabelWidth": 110,
            "tooltipEnabled": True,
            "legendPosition": "none",
        },
    ),
    # --- Distribution ----------------------------------------------------------------------------------------
    ChartType(
        "ridgeline",
        "Ridgeline",
        "Distribution",
        "Distribution curves stacked one per category and drawn against the same scale",
        5000,
        "C",
        (
            _dim("x", "CATEGORY", required=True, message=_required("Category", "Ridgeline"), noun="category"),
            _met("y", "VALUES", required=True, message=_required("Value", "Ridgeline"), noun="value", needs="number"),
        ),
        "Add the category and value fields.",
        {
            "ridgelineOverlap": 1.6,
            "ridgelineSort": "median",
            "ridgelineSortDir": "desc",
            "ridgelineFillOpacity": 0.85,
            "ridgelineLabelWidth": 120,
            "tooltipEnabled": True,
            "legendPosition": "none",
        },
        query_mode="raw",
    ),
    ChartType(
        "beeswarm",
        "Beeswarm",
        "Distribution",
        "Each data point drawn on its own and nudged aside so that no point covers another",
        5000,
        "C",
        (
            _dim("x", "CATEGORY"),
            _met(
                "y",
                "VALUES",
                required=True,
                message=_required("Value", "Beeswarm"),
                noun="numeric value",
                needs="number",
            ),
        ),
        "Add a numeric value field.",
        {
            "beeswarmPointSize": 6,
            "beeswarmSpacing": 6,
            "showGrid": True,
            "tooltipEnabled": True,
            "legendPosition": "none",
        },
        query_mode="raw",
    ),
    # --- Correlation -----------------------------------------------------------------------------------------
    ChartType(
        "scatter",
        "Scatter",
        "Correlation",
        "One measure plotted against another, with the points split into four quadrants from leaders to laggards",
        2000,
        "A",
        _scatter_slots("Scatter", bubble=False),
        "Add the X and Y measures.",
        {"quadrantMode": "average", "scatterLabels": "auto", "showGrid": True, "tooltipEnabled": True},
        query_mode="scatter",
    ),
    ChartType(
        "bubble",
        "Bubble",
        "Correlation",
        "Like a scatter, but the size of each bubble shows a third measure, for example revenue or headcount",
        500,
        "A",
        _scatter_slots("Bubble", bubble=True),
        "Add measures for X, Y and bubble size.",
        {"quadrantMode": "average", "scatterLabels": "auto", "showGrid": True, "tooltipEnabled": True},
        query_mode="scatter",
    ),
    ChartType(
        "hexbin",
        "Hexbin",
        "Correlation",
        "Points grouped into hexagons shaded by how many fall inside, so tens of thousands of points stay readable",
        10000,
        "C",
        (
            _met("x", "X AXIS", required=True, message=_required("X", "Hexbin"), noun="X", needs="number"),
            _met("y", "Y AXIS", required=True, message=_required("Y", "Hexbin"), noun="Y", needs="number"),
            _met("size", "POINT SIZE", needs="number"),
            _dim("series", "GROUP BY"),
        ),
        "Add the X and Y numeric fields.",
        {
            "hexbinRadius": 12,
            "hexbinScale": "sqrt",
            "hexbinMinCount": 1,
            "hexbinShowLegend": True,
            "showGrid": True,
            "tooltipEnabled": True,
            "legendPosition": "none",
        },
        query_mode="raw",
    ),
    ChartType(
        "parallel",
        "Parallel coordinates",
        "Correlation",
        "Each item drawn as one line across several measures, to find the ones that stand out",
        2000,
        "C",
        (
            _dim("x", "X AXIS"),
            _met(
                "y",
                "Y METRICS",
                required=True,
                multiple=True,
                message=_required("Measures", "Parallel coordinates"),
                noun="numeric measure",
                needs="number",
            ),
            _dim("series", "SERIES"),
        ),
        "Add at least two numeric measures.",
        {"showGrid": False, "tooltipEnabled": True, "legendPosition": "bottom"},
        query_mode="raw",
        min_measures=2,
        extra_messages={"too_few": "Add at least two measures for a Parallel coordinates chart."},
    ),
    # --- Flow ----------------------------------------------------------------------------------------------------
    ChartType(
        "funnel",
        "Funnel",
        "Flow",
        "A sequence of steps and how many are lost from each step to the next",
        30,
        "A",
        (
            _dim("x", "STAGE (OPTIONAL)"),
            _met(
                "y",
                "STAGES, ONE MEASURE EACH",
                required=True,
                multiple=True,
                message="Value (or one measure per stage) is required for a Funnel chart.",
                noun="value",
                helper="Leave empty and each measure becomes a stage, in the order you add them, or choose a "
                "field whose values are the stages.",
                helper_filled="The values of the stage field become the stages, sorted from largest to smallest.",
            ),
        ),
        "Add one measure plus a stage field, or a separate measure for each stage.",
        {"funnelAlign": "center", "funnelShowConversion": True, "tooltipEnabled": True},
    ),
    ChartType(
        "chord",
        "Chord",
        "Flow",
        "Two-way flows among one group of items, drawn as ribbons around a circle",
        2000,
        "C",
        (
            _dim("x", "SOURCE", required=True, message=_required("From", "Chord"), noun="from"),
            _dim("series", "TARGET", required=True, message=_required("To", "Chord"), noun="to"),
            _met("y", "VALUE", required=True, message=_required("Value", "Chord"), noun="value"),
        ),
        "Add the from, to and value fields.",
        {
            "chordPadAngle": 0.03,
            "chordInnerRadius": 0.9,
            "chordRibbonOpacity": 0.6,
            "chordShowLabels": True,
            "chordSort": "traffic",
            "tooltipEnabled": True,
            "legendPosition": "none",
        },
    ),
    # --- KPI -------------------------------------------------------------------------------------------------------
    ChartType(
        "big_number",
        "Big Number",
        "KPI",
        "A single key figure shown with its trend, progress to target and status",
        500,
        "A",
        (
            _met("y", "METRIC", required=True, message=_required("Metric", "Big Number"), noun="metric"),
            _dim("x", "TREND DIMENSION"),
            _met("secondaryMetric", "SECONDARY COMPARISON"),
            _dim("freshnessColumn", "FRESHNESS COLUMN", role="max"),
        ),
        "Add a metric, either a field or a formula.",
        {
            "bigNumberLayout": "standard",
            "bigNumberAlignment": "left",
            "bigNumberShowDelta": True,
            "bigNumberComparisonMode": "previous_period",
            "bigNumberDeltaFormat": "percent",
            "bigNumberPositiveIsGood": True,
            "bigNumberShowSparkline": True,
            "bigNumberSparklineType": "area",
            "bigNumberSparklineSmooth": True,
            "bigNumberShowSparklineTooltip": True,
        },
        featured=True,
    ),
    ChartType(
        "gauge",
        "Gauge",
        "KPI",
        "A dial showing one value on a scale and how close it has come to its target",
        10,
        "A",
        (
            _met("y.0", "VALUE", required=True, message=_required("Value, then target", "Gauge"), noun="value"),
            _met("y.1", "TARGET (OPTIONAL)", shown_after="y.0", aria="Target (optional)", helper=TARGET_HELPER),
        ),
        "Add the value field.",
        {"gaugeLabelMode": "both", "gaugeShowTarget": True, "gaugeNeedleEnabled": False, "tooltipEnabled": True},
    ),
    ChartType(
        "bullet",
        "Bullet",
        "KPI",
        "A compact bar per category comparing the actual value with its target, with optional ranges behind it",
        60,
        "B",
        (
            _dim("x", "CATEGORY (OPTIONAL)"),
            _met("y.0", "VALUE", required=True, message=_required("Value, then target", "Bullet"), noun="value"),
            _met("y.1", "TARGET (OPTIONAL)", shown_after="y.0", aria="Target (optional)", helper=TARGET_HELPER),
        ),
        "Add the value field.",
        {"bulletShowLabels": True, "tooltipEnabled": True},
    ),
    # --- Map -------------------------------------------------------------------------------------------------------
    ChartType(
        "geo",
        "Filled map",
        "Map",
        "Countries or states shaded by a value, showing which areas score high and which score low",
        600,
        "A",
        (
            _dim(
                "x",
                "REGION (COUNTRY NAME OR CODE)",
                required=True,
                message=_required("Region", "Filled map"),
                noun="region",
                aria="Region (country name or code)",
                helper='Use a name ("Maharashtra", "Germany") or a code ("MH", "DE"). '
                "Pick which map to draw in Customize.",
            ),
            _met("y", "VALUE", required=True, message=_required("Value", "Filled map"), noun="value"),
        ),
        "Add a region column and a value.",
        {
            "geoMap": "world",
            "geoColorScheme": "blue",
            "geoColorMode": "continuous",
            "geoScale": "linear",
            "geoSteps": 5,
            "geoLabels": "none",
            "geoShowLegend": True,
            "geoShowBorders": True,
            "geoZoomControls": True,
            "tooltipEnabled": True,
            "legendPosition": "none",
        },
    ),
    ChartType(
        "geo_bubble",
        "Bubble map",
        "Map",
        "Circles placed by location and sized by a value, for things like stores, customers or incidents",
        5000,
        "B",
        (
            _met(
                "x",
                "LATITUDE",
                required=True,
                message=_required("Latitude, region or pincode", "Bubble map"),
                noun="latitude",
                needs="number",
            ),
            _met(
                "series",
                "LONGITUDE",
                required=True,
                message=_required("Longitude", "Bubble map"),
                noun="longitude",
                needs="number",
            ),
            _met("y", "SIZE (OPTIONAL)", needs="number"),
            _dim(
                "geoBubbleLabelColumn",
                "NAME (OPTIONAL)",
                helper="Each row is drawn as one bubble. Leave size empty to draw them all the same size.",
            ),
        ),
        "Add the latitude and longitude columns.",
        {
            "geoMap": "world",
            "geoBubbleLocation": "coordinates",
            "geoBubbleOpacity": 0.55,
            "geoBubbleMinRadius": 4,
            "geoBubbleMaxRadius": 26,
            "geoColorScheme": "blue",
            "geoShowLegend": True,
            "geoShowBorders": True,
            "geoZoomControls": True,
            "tooltipEnabled": True,
            "legendPosition": "none",
        },
        query_mode="raw",
    ),
    ChartType(
        "geo_density",
        "Density map",
        "Map",
        "A heat layer over the map that glows brighter where points crowd together or carry more weight",
        10000,
        "C",
        (
            _met(
                "x",
                "LATITUDE",
                required=True,
                message=_required("Latitude, or pincode", "Density map"),
                noun="latitude",
                needs="number",
            ),
            _met(
                "series",
                "LONGITUDE",
                required=True,
                message=_required("Longitude", "Density map"),
                noun="longitude",
                needs="number",
            ),
            _met(
                "y",
                "WEIGHT (OPTIONAL)",
                needs="number",
                helper="Each row is one point. Leave weight empty to count every point equally, or add one so "
                "heavier points glow brighter.",
            ),
        ),
        "Add the latitude and longitude columns.",
        {
            "geoMap": "world",
            "geoColorScheme": "warm",
            "geoDensityLocation": "coordinates",
            "geoDensityRadius": 24,
            "geoDensityOpacity": 0.85,
            "geoDensityBlur": True,
            "geoShowLegend": True,
            "geoShowBorders": True,
            "geoZoomControls": True,
            "legendPosition": "none",
        },
        query_mode="raw",
    ),
    ChartType(
        "geo_flow",
        "Flow map",
        "Map",
        "Curved lines from start to end points, wider where more moves along them: shipments, trips, transfers",
        5000,
        "C",
        (
            _met(
                "x",
                "FROM: LATITUDE",
                required=True,
                message=_required("From: latitude, region or pincode", "Flow map"),
                noun="start latitude",
                needs="number",
            ),
            _met(
                "series",
                "FROM: LONGITUDE",
                required=True,
                message=_required("From: longitude, or To: region or pincode", "Flow map"),
                noun="start longitude",
                needs="number",
            ),
            _met(
                "geoFlowToLatColumn",
                "TO: LATITUDE",
                required=True,
                message=_required("To: latitude", "Flow map"),
                noun="end latitude",
                needs="number",
            ),
            _met(
                "geoFlowToLonColumn",
                "TO: LONGITUDE",
                required=True,
                message=_required("To: longitude", "Flow map"),
                noun="end longitude",
                needs="number",
            ),
            _met(
                "y",
                "VALUE (OPTIONAL)",
                needs="number",
                helper="Rows that share a start and an end combine into a single line. With no value field, the "
                "line width counts the rows.",
            ),
        ),
        "Add start and end latitude and longitude columns for each flow.",
        {
            "geoMap": "world",
            "geoFlowLocation": "coordinates",
            "geoFlowOpacity": 0.6,
            "geoFlowMinWidth": 1,
            "geoFlowMaxWidth": 7,
            "geoFlowCurve": "curved",
            "geoFlowCurvature": 0.2,
            "geoFlowMax": 150,
            "geoFlowShowEndpoints": True,
            "geoColorScheme": "blue",
            "geoShowLegend": True,
            "geoShowBorders": True,
            "geoZoomControls": True,
            "tooltipEnabled": True,
            "legendPosition": "none",
        },
        query_mode="raw",
    ),
    # --- Part of a Whole ---------------------------------------------------------------------------------------
    ChartType(
        "pie",
        "Pie",
        "Part of a Whole",
        "Slices of a total, with donut and rose styles, drill-down and a combined Other slice",
        200,
        "A",
        _pie_slots("Pie"),
        "Add the category and value fields.",
        {
            "pieLabelMode": "name_percent",
            "pieLabelPosition": "outside",
            "pieSortBy": "value",
            "pieSortDir": "desc",
            "pieShowTooltipPercent": True,
            "legendPosition": "bottom",
            "tooltipEnabled": True,
        },
        featured=True,
    ),
    ChartType(
        "pie_3d",
        "Pie (3D)",
        "Part of a Whole",
        "A raised 3D pie or donut showing shares of a total, with pulled-out slices and tilt",
        60,
        "C",
        _pie_slots("Pie (3D)"),
        "Add the category and value fields.",
        {
            "pieLabelMode": "name_percent",
            "pieSortBy": "value",
            "pieSortDir": "desc",
            "pie3dDepth": 1,
            "pie3dMaterial": "glossy",
            "pie3dCameraPreset": "isometric",
            "pie3dShowFloorGrid": False,
            "legendPosition": "bottom",
            "tooltipEnabled": True,
        },
        featured=True,
    ),
    ChartType(
        "waterfall",
        "Waterfall",
        "Part of a Whole",
        "A walk from a starting value to a final total, with one bar for each increase or decrease",
        60,
        "A",
        (
            _dim("x", "CATEGORY", required=True, message=_required("Category", "Waterfall"), noun="category"),
            _met("y", "VALUE", required=True, message=_required("Change", "Waterfall"), noun="change"),
        ),
        "Add the category and change fields.",
        {
            "showDataLabels": True,
            "waterfallShowTotal": True,
            "waterfallConnectors": True,
            "showGrid": True,
            "tooltipEnabled": True,
        },
    ),
    ChartType(
        "waffle",
        "Waffle",
        "Part of a Whole",
        "Shares of a total as a grid of 100 squares, easier to count than pie slices",
        200,
        "B",
        (
            _dim("x", "CATEGORY", required=True, message=_required("Category", "Waffle"), noun="category"),
            _met("y", "VALUE", required=True, message=_required("Value", "Waffle"), noun="value"),
        ),
        "Add the category and value fields.",
        {
            "waffleRows": 10,
            "waffleColumns": 10,
            "waffleShape": "square",
            "waffleGap": 2,
            "waffleRadius": 2,
            "waffleDirection": "column",
            "waffleShowCaption": True,
            "legendPosition": "bottom",
            "tooltipEnabled": True,
        },
    ),
    ChartType(
        "circle_pack",
        "Circle packing",
        "Part of a Whole",
        "Circles inside circles, sized by value, to show how groups nest within each other",
        2000,
        "C",
        (
            _dim("x", "GROUP", required=True, message=_required("Group", "Circle packing"), noun="group"),
            _dim("series", "PARENT / LEVEL 2", aria="Parent / Level 2"),
            _met("y", "VALUE", required=True, message=_required("Value", "Circle packing"), noun="value"),
        ),
        "Add the group and value fields.",
        {
            "circlePackPadding": 4,
            "circlePackShowLabels": True,
            "circlePackLabelThreshold": 14,
            "tooltipEnabled": True,
            "legendPosition": "none",
        },
    ),
    ChartType(
        "marimekko",
        "Marimekko",
        "Part of a Whole",
        "Columns whose width shows their share of the total and whose segments show the mix inside each",
        2000,
        "B",
        (
            _dim("x", "COLUMNS", required=True, message=_required("Category", "Marimekko"), noun="category"),
            _dim("series", "ROWS", required=True, message=_required("Break down by", "Marimekko"), noun="breakdown"),
            _met("y", "VALUE", required=True, message=_required("Value", "Marimekko"), noun="value"),
        ),
        "Add the category, breakdown and value fields.",
        {
            "marimekkoGap": 2,
            "marimekkoShowPercentAxis": True,
            "marimekkoLabelMinWidth": 48,
            "tooltipEnabled": True,
            "legendPosition": "bottom",
        },
    ),
    # --- Ranking ---------------------------------------------------------------------------------------------------
    ChartType(
        "bar",
        "Bar",
        "Ranking",
        "Categories side by side as plain, grouped or stacked bars, or as Pareto, lollipop, dumbbell and range "
        "variants",
        500,
        "A",
        _x_y_series("Bar", "Category", "X axis", "Y metric"),
        "Add an X axis field and a Y metric.",
        {"showGrid": True, "barWidth": 0.7, "barRadius": 4, "legendPosition": "bottom", "tooltipEnabled": True},
        featured=True,
    ),
    ChartType(
        "bar_3d",
        "Bar (3D)",
        "Ranking",
        "Bars in three dimensions that you can rotate, with each series set back in depth",
        300,
        "C",
        _x_y_series("Bar (3D)", "Category", "X axis", "Y metric"),
        "Add an X axis field and a Y metric.",
        {
            "bar3dSeriesLayout": "depth",
            "bar3dShape": "box",
            "bar3dMaterial": "matte",
            "bar3dGap": 0.25,
            "bar3dHeightScale": "linear",
            "bar3dColorMode": "series",
            "bar3dCameraPreset": "isometric",
            "bar3dShowFloorGrid": True,
            "bar3dShowCategoryLabels": True,
            "bar3dShowSeriesLabels": True,
            "tooltipEnabled": True,
        },
        featured=True,
    ),
    ChartType(
        "dot_plot",
        "Dot plot",
        "Ranking",
        "Dots instead of bars to rank many categories, with room for up to three series",
        1000,
        "B",
        _x_y_series("Dot plot", "Category", "category", "value", max_items=3),
        "Add a category and one or more values.",
        {
            "showGrid": True,
            "dotPlotSort": "value",
            "dotPlotSortDir": "desc",
            "dotPlotConnector": True,
            "dotPlotDotSize": 9,
            "dotPlotReference": "none",
            "legendPosition": "bottom",
            "tooltipEnabled": True,
        },
    ),
    ChartType(
        "tornado",
        "Tornado",
        "Ranking",
        "Bars running left or right of a baseline, largest first, to show the direction and size of each "
        "driver's effect",
        500,
        "B",
        (
            _dim("x", "DRIVER", required=True, message=_required("Driver", "Tornado"), noun="driver"),
            _met("y", "VALUE", required=True, message=_required("Value", "Tornado"), noun="value"),
        ),
        "Add the driver and value fields.",
        {
            "showGrid": True,
            "tornadoBaseline": "zero",
            "tornadoSort": "descending",
            "tornadoSymmetric": True,
            "tornadoBarSize": 18,
            "barRadius": 4,
            "tooltipEnabled": True,
            "legendPosition": "none",
        },
    ),
    # --- Other -----------------------------------------------------------------------------------------------------
    ChartType(
        "table",
        "Table",
        "Other",
        "A data grid you can sort and search, with drill-down and conditional formatting",
        2000,
        "A",
        (
            _dim("dimensions", "DIMENSIONS", multiple=True, mode="aggregate", noun="dimension"),
            _met("y", "METRICS", multiple=True, mode="aggregate", noun="metric"),
            _dim("rawColumns", "COLUMNS", multiple=True, mode="raw", placeholder="Add column", noun="column"),
            _dim("drillthroughColumns", "DETAIL COLUMNS", multiple=True, placeholder="Add detail column"),
        ),
        "Add the dimension and metric fields.",
        {
            "queryMode": "aggregate",
            "showSummaryRow": True,
            "showGrid": True,
            "tableSearchEnabled": True,
            "tablePageSize": 25,
            "tableDensity": "comfortable",
        },
        featured=True,
        query_mode="table",
        extra_messages={
            "table_aggregate": "Add a dimension or a metric for a Table chart.",
            "table_raw": "Add a column for a Table chart.",
        },
    ),
    ChartType(
        "pivot",
        "Pivot",
        "Other",
        "Rows crossed with columns, with subtotals, percentage shares and table calculations",
        5000,
        "A",
        _pivot_slots("Pivot"),
        "Add the row and value fields.",
        {
            "pivotShowRowTotals": True,
            "pivotShowColumnTotals": True,
            "pivotShowGrandTotal": True,
            "pivotShowSubtotals": True,
            "pivotExpandableRows": True,
            "pivotFreezeHeaders": True,
            "pivotSortBy": "name",
            "pivotSortDir": "asc",
            "pivotValueDisplay": "raw",
            "showGrid": True,
        },
        featured=True,
    ),
    ChartType(
        "pivot_3d",
        "Pivot cube",
        "Other",
        "Pivot tables on the faces of a cube, one value per face; drag to rotate it and select a cell to see it "
        "on every face",
        2000,
        "C",
        _pivot_slots("Pivot cube"),
        "Add the row and value fields.",
        {"pivot3dCubeAngle": "tilted", "pivotHeatmap": True, "pivotSortBy": "name", "pivotSortDir": "asc"},
        featured=True,
    ),
)

BY_KEY: dict[str, ChartType] = {t.key: t for t in TYPES}
KEYS: tuple[str, ...] = tuple(BY_KEY)


def get(key: str) -> ChartType | None:
    return BY_KEY.get(key)


def is_raw(chart_type: ChartType, config: dict[str, Any]) -> bool:
    """Whether this config reads rows as they are, without GROUP BY."""
    if chart_type.query_mode == "raw":
        return True
    if chart_type.query_mode == "table":
        return config.get("queryMode") == "raw"
    if chart_type.query_mode == "scatter":
        return not config.get("scatterPointColumn")
    return False


def as_json() -> list[dict[str, Any]]:
    """The registry as the web app reads it (`GET /charts/types`), in picker order."""
    out = []
    for t in TYPES:
        entry = asdict(t)
        entry["slots"] = [{**asdict(s), "path": s.path} for s in t.slots]
        out.append(entry)
    return out
