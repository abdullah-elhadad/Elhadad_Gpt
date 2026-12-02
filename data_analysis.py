"""Safe, bounded analysis of the latest CSV/Excel file uploaded in a chat."""

import hashlib
import json
import re
from pathlib import Path

import pandas as pd
from langchain_core.runnables import RunnableConfig
from langchain_core.tools import tool

UPLOAD_ROOT = Path("uploads")
MAX_ROWS = 100_000
MAX_COLUMNS = 200
SUPPORTED_SUFFIXES = {".csv", ".xlsx", ".xls"}

FILTER_PATTERN = (
    r"(?:where|filter)\s+['\"]?([\w .-]+?)['\"]?"
    r"\s*(==|=|>=|<=|>|<)\s*"
    r"['\"]?([^'\"]+?)['\"]?\s*$"
)

GROUP_PATTERN = (
    r"(?:group\s+by|group\s+on|حسب)\s+"
    r"['\"]?([\w .-]+?)['\"]?"
    r"(?:\s+(?:and|with|using|by)\s+(sum|mean|average|count))?\s*$"
)


def _thread_folder(thread_id: str) -> Path:
    key = hashlib.sha256(thread_id.encode("utf-8")).hexdigest()[:20]
    return UPLOAD_ROOT / key


def _latest_dataset(thread_id: str) -> Path | None:
    folder = _thread_folder(thread_id)
    if not folder.exists():
        return None

    files = [
        p
        for p in folder.iterdir()
        if p.is_file() and p.suffix.lower() in SUPPORTED_SUFFIXES
    ]
    return max(files, key=lambda p: p.stat().st_mtime) if files else None



def _load_frame(path: Path) -> dict[str, pd.DataFrame]:
    if path.suffix.lower() == ".csv":
        try:
            df = pd.read_csv(path)
        except UnicodeDecodeError:
            df = pd.read_csv(path, encoding="latin-1")
        frames = {path.stem: df}
    else:
        frames = pd.read_excel(path, sheet_name=None)

    for name, df in frames.items():
        if len(df) > MAX_ROWS or len(df.columns) > MAX_COLUMNS:
            raise ValueError(
                f"Sheet '{name}' exceeds the safety limit "
                f"({MAX_ROWS:,} rows / {MAX_COLUMNS} columns)."
            )

    return frames


def _select_frame(question: str, frames: dict[str, pd.DataFrame]):
    q = question.casefold()

    for name in frames:
        if name.casefold() in q:
            return frames[name]

    matches = [
        df for df in frames.values()
        if any(str(col).casefold() in q for col in df.columns)
    ]

    if len(matches) == 1:
        return matches[0]

    return next(iter(frames.values())) if len(frames) == 1 else None


def _markdown_table(df: pd.DataFrame, limit: int = 15) -> str:
    view = df.head(limit).copy()
    if view.empty:
        return "(No rows)"

    headers = [str(c).replace("|", "\\|") for c in view.columns]
    lines = [
        "| " + " | ".join(headers) + " |",
        "| " + " | ".join(["---"] * len(headers)) + " |",
    ]

    for _, row in view.iterrows():
        vals = []
        for value in row.tolist():
            value = "" if pd.isna(value) else str(value)
            vals.append(value.replace("|", "\\|").replace("\n", " ")[:120])
        lines.append("| " + " | ".join(vals) + " |")

    return "\n".join(lines)


@tool
def analyze_uploaded_data(question: str, config: RunnableConfig) -> str:
    """Analyze the latest CSV or Excel file uploaded in this conversation. Supports overview, preview, missing values, numeric statistics, and simple group-by requests. Use for dataset questions; do not guess data."""
    thread_id = config["configurable"]["thread_id"]

    path = _latest_dataset(thread_id)
    if path is None:
        return (
            "No CSV or Excel file was found for this conversation. "
            "Upload a CSV, XLSX, or XLS file first."
        )

    try:

        frames = _load_frame(path)
        df = _select_frame(question, frames)
    except Exception as exc:
        return f"Could not read dataset: {exc}"

    if df is None:
        return "Multiple sheets found. Please specify the worksheet name."

    q = question.lower()

    if df.empty:
        return (
            f"File: {path.name}\n"
            f"The dataset has no rows. "
            f"Columns: {', '.join(map(str, df.columns))}"
        )

    if any(term in q for term in ["missing", "null", "na values", "القيم المفقودة", "الناقصة"]):
        missing = df.isna().sum().rename("missing_count").to_frame()
        missing["missing_percent"] = (df.isna().mean() * 100).round(2)
        return (
            f"**File:** {path.name}\n"
            f"**Shape:** {len(df)} rows × {len(df.columns)} columns\n\n"
            f"{_markdown_table(missing.reset_index(names='column'), 200)}"
        )

    filter_match = re.search(FILTER_PATTERN, question, re.I)
    if filter_match:
        col, op, raw_value = [part.strip() for part in filter_match.groups()]

        if col not in df.columns:
            return (
                f"Column '{col}' was not found. "
                f"Available columns: {', '.join(map(str, df.columns))}"
            )

        series = df[col]
        value = raw_value.strip().strip("'\"")

        try:
            numeric_value = float(value)
            numeric_series = pd.to_numeric(series, errors="coerce")
            comparisons = {
                "=": numeric_series == numeric_value,
                "==": numeric_series == numeric_value,
                ">": numeric_series > numeric_value,
                "<": numeric_series < numeric_value,
                ">=": numeric_series >= numeric_value,
                "<=": numeric_series <= numeric_value,
            }
            mask = comparisons[op]
        except ValueError:
            if op not in {"=", "=="}:
                return "Text columns currently support equality filters only."
            mask = series.astype(str).str.casefold() == value.casefold()

        filtered = df.loc[mask]
        return (
            f"**Filtered rows — {col} {op} {value}**\n\n"
            f"Rows matched: {len(filtered)} of {len(df)}\n\n"
            f"{_markdown_table(filtered, 30)}"
        )

    match = re.search(GROUP_PATTERN, question, re.I)
    if match:
        col = match.group(1).strip().strip("'\"")

        if col not in df.columns:
            return (
                f"Column '{col}' was not found. "
                f"Available columns: {', '.join(map(str, df.columns))}"
            )

        agg = (match.group(2) or "count").lower()
        numeric = df.select_dtypes(include="number").columns.tolist()

        if agg in {"sum", "mean", "average"}:
            if not numeric:
                return "There are no numeric columns to aggregate."
            fn = "mean" if agg == "average" else agg
            result = df.groupby(col, dropna=False)[numeric].agg(fn).reset_index()
        else:
            result = df.groupby(col, dropna=False).size().reset_index(name="count")

        return f"**Group-by result — {col} ({agg})**\n\n{_markdown_table(result, 30)}"

    if any(term in q for term in ["describe", "statistics", "stats", "distribution", "إحصائيات", "وصف البيانات"]):
        desc = df.describe(include="all").transpose().reset_index(names="column")
        return (
            f"**Descriptive statistics — {path.name}**\n\n"
            f"{_markdown_table(desc, 100)}"
        )

    if any(term in q for term in ["chart", "plot", "graph", "visualize", "رسم", "ارسم", "مخطط", "بياني"]):
        categorical = df.select_dtypes(exclude="number").columns.tolist()
        numeric = df.select_dtypes(include="number").columns.tolist()

        if not numeric:
            return "I could not create a chart because the dataset has no numeric columns."

        if categorical:
            category = categorical[0]
            metric = numeric[0]

            chart_data = (
                df.groupby(category, dropna=False)[metric]
                .mean()
                .sort_values(ascending=False)
                .head(8)
            )

            labels = [str(x).replace('"', "'")[:18] for x in chart_data.index.tolist()]
            values = [round(float(x), 2) for x in chart_data.tolist()]
            low = min(0, min(values))
            high = max(1, max(values))

            label_text = ", ".join('"' + x + '"' for x in labels)
            value_text = ", ".join(map(str, values))

            diagram = (
                "```mermaid\n"
                "xychart-beta\n"
                f"    x-axis [{label_text}]\n"
                f'    y-axis "{metric}" {low} --> {high}\n'
                f"    bar [{value_text}]\n"
                "```"
            )
            return (
                f"**Chart — average {metric} by {category}**\n\n"
                f"{diagram}\n\n"
                f"{_markdown_table(chart_data.reset_index(), 8)}"
            )

        metric = numeric[0]
        values = [round(float(x), 2) for x in df[metric].dropna().head(12).tolist()]
        labels = [str(i + 1) for i in range(len(values))]
        low, high = min(0, min(values)), max(1, max(values))

        diagram = (
            "```mermaid\n"
            "xychart-beta\n"
            f"    x-axis [{', '.join(labels)}]\n"
            f'    y-axis "{metric}" {low} --> {high}\n'
            f"    line [{', '.join(map(str, values))}]\n"
            "```"
        )
        return f"**Chart — {metric} (first {len(values)} values)**\n\n{diagram}"

    
    if any(term in q for term in ["preview", "sample", "first rows", "show rows", "اعرض", "معاينة"]):
        return f"**Preview — {path.name}**\n\n{_markdown_table(df, 15)}"

   
    missing_total = int(df.isna().sum().sum())
    numeric = df.select_dtypes(include="number")
    numeric_names = ", ".join(map(str, numeric.columns)) if len(numeric.columns) else "None"

    lines = [
        f"**Dataset overview — {path.name}**",
        f"- Rows: {len(df):,}",
        f"- Columns: {len(df.columns)}",
        f"- Missing cells: {missing_total:,}",
        f"- Duplicate rows: {int(df.duplicated().sum()):,}",
        f"- Numeric columns: {numeric_names}",
        f"- Columns: {', '.join(map(str, df.columns))}",
        "",
        "**Preview**",
        _markdown_table(df, 8),
    ]

    if len(numeric.columns):
        summary = numeric.describe().round(2).transpose().reset_index(names="column")
        lines += ["", "**Numeric summary**", _markdown_table(summary, 30)]

    return "\n".join(lines)