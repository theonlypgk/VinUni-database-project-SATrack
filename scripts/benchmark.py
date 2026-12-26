"""Activity 4: time the main queries with and without the secondary indexes.

Run once on the base data and once on the --scale 10 copy. Results and execution
plans go to docs/performance/. Indexes are always put back at the end.
"""
import re
import statistics
import time

from common import ROOT, root_connection

QUERIES = {
    "Latest dropped inquiries": "select inquiry_id, contact_id, inquired_on from inquiries "
                                "where status = 'dropped' order by inquired_on desc limit 25",
    "Open inquiries of one consultant": "select count(*) from inquiries "
                                        "where assigned_to = 3 and status in ('new', 'consulted')",
    "Contacts by name": "select contact_id, full_name from contacts where full_name like 'Nguyễn Minh%' "
                        "order by full_name limit 25",
    "Students by name": "select student_id, full_name from students where full_name like 'Trần%' "
                        "order by full_name limit 25",
    "One channel over one year": "select count(*), sum(status = 'enrolled') from inquiries "
                                 "where channel_id = 5 and inquired_on between '2025-01-01' and '2025-12-31'",
}
REPORTS = {
    "v_channel_conversion": "select * from v_channel_conversion",
    "v_inquiry_stats (month)": "select * from v_inquiry_stats where grain = 'month'",
    "v_channel_course_sales": "select * from v_channel_course_sales",
    "v_new_students_monthly": "select * from v_new_students_monthly",
    "v_class_roster": "select * from v_class_roster",
    "v_type_progress (one student)": "select * from v_type_progress where student_id = 5",
    "v_type_weakness (one student)": "select * from v_type_weakness where student_id = 5",
    "v_hall_of_fame": "select * from v_hall_of_fame order by latest_month desc, superscore desc",
}
INDEX_FILE = ROOT / "sql" / "02_views_indexes.sql"
CREATE = re.findall(r"^create index (\w+) on (\w+) (\(.*\));", INDEX_FILE.read_text(encoding="utf-8"), re.M)
# Foreign-key columns need an index at all times, so these stand in while ours are dropped
STAND_INS = [("inquiries", "tmp_consultant", "(assigned_to)"), ("inquiries", "tmp_channel", "(channel_id)")]


def median_ms(cur, sql, runs=15):
    times = []
    for _ in range(runs):
        start = time.perf_counter()
        cur.execute(sql)
        cur.fetchall()
        times.append((time.perf_counter() - start) * 1000)
    return statistics.median(times)


def plan(cur, sql):
    cur.execute("explain analyze " + sql)
    return cur.fetchone()[0]


def measure(cur, queries):
    return {name: (median_ms(cur, sql), plan(cur, sql)) for name, sql in queries.items()}


def rows_read(text):
    """Largest number of rows any single step of the plan produced."""
    return max(int(float(n)) for n in re.findall(r"actual time=\S+ rows=(\S+)", text))


def main():
    conn = root_connection()
    cur = conn.cursor()
    cur.execute("select count(*) from attempts")
    attempts = cur.fetchone()[0]
    with_index = measure(cur, QUERIES)
    reports = measure(cur, REPORTS)
    try:
        for table, name, columns in STAND_INS:
            cur.execute(f"create index {name} on {table} {columns}")
        for name, table, _ in CREATE:
            cur.execute(f"drop index {name} on {table}")
        without = measure(cur, QUERIES)
    finally:
        cur.execute("select index_name from information_schema.statistics where table_schema = 'satrack'")
        present = {r[0] for r in cur.fetchall()}
        for name, table, columns in CREATE:
            if name not in present:
                cur.execute(f"create index {name} on {table} {columns}")
        for table, name, _ in STAND_INS:
            if name in present:
                cur.execute(f"drop index {name} on {table}")

    lines = [f"# Performance with {attempts:,} attempts", "",
             "Median of 15 runs. Rows read is the largest step in the `explain analyze` plan.", "",
             "| Query | Without index (ms) | With index (ms) | Rows read without | Rows read with |",
             "|---|---:|---:|---:|---:|"]
    for name in QUERIES:
        (before, plan_before), (after, plan_after) = without[name], with_index[name]
        lines.append(f"| {name} | {before:.2f} | {after:.2f} | {rows_read(plan_before):,} | {rows_read(plan_after):,} |")
    lines += ["", "| Report view | Time (ms) |", "|---|---:|"]
    lines += [f"| `{name}` | {ms:.1f} |" for name, (ms, _) in reports.items()]
    lines += ["", "## Execution plans", ""]
    for name, sql in QUERIES.items():
        lines += [f"### {name}", "", "```sql", sql, "```", "", "Without the index:", "", "```",
                  without[name][1].rstrip(), "```", "", "With the index:", "", "```", with_index[name][1].rstrip(), "```", ""]
    folder = ROOT / "docs" / "performance"
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / ("base.md" if attempts < 100_000 else "scale_10.md")
    target.write_text("\n".join(lines), encoding="utf-8")
    print("\n".join(lines[: lines.index("## Execution plans")]))
    print("Wrote", target.relative_to(ROOT))
    conn.close()


if __name__ == "__main__":
    main()
