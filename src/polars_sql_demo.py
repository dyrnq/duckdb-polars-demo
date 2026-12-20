"""Polars 自带的 SQL：2.2 补上了一大片，但还不是 DuckDB 的 SQL。

Polars 一直有个 `pl.SQLContext` —— 一套能写 `SELECT` 的 SQL 方言。
**2.2 给它补了一大块**：DML（INSERT / UPDATE / DELETE）、视图、宏、查询参数、
`COPY TO`、窗口 frame 的偏移、PIVOT、UNNEST WITH ORDINALITY、
`PERCENTILE_CONT`、正则函数……

但补的**不是 DuckDB 的那套**。这个 demo 把两边的 SQL 表面摆在一起，
一条一条点名 —— 能对上的对上，对不上的把原文报错打出来：

| 能力 | DuckDB | Polars 2.2 |
| --- | --- | --- |
| 改表（INSERT/UPDATE/DELETE） | 支持，在事务里 | **支持**（2.2 新增），但**无约束、无事务** |
| 主键 / 唯一 / 非空约束 | 报错拦住 | **语法照收，约束不生效**（重复键插得进去） |
| 窗口 frame 偏移 | ROWS / RANGE / GROUPS 全支持 | **RANGE 带数字偏移支持**（2.2 新增） |
| 窗口 frame 续 | ROWS 带 FOLLOWING、GROUPS 带偏移 | **仍不支持** |
| PIVOT | 支持 | **支持**（2.2 新增，标准 `PIVOT (...) FOR ... IN (...)` 写法） |
| UNPIVOT | 支持（两种语法） | **不支持** —— 语法能过，一执行就报错 |
| MERGE INTO | 支持 | 不支持（只支持 catalog 表，SQLContext 不算） |
| 事务 / RETURNING / ON CONFLICT | 支持 | **全部不支持**（报错原文见场景 7） |
| 视图 / 宏 / 参数 / COPY | 支持 | **2.2 新增支持** |

用法：
    uv run python src/polars_sql_demo.py
"""

from __future__ import annotations

import duckdb
import polars as pl

import common

# 一张小表：排序键 x 里有并列值 —— frame 的口径差别全靠它才看得出来。
SMALL = pl.DataFrame(
    {
        "g": ["a", "a", "a", "a", "b", "b", "b"],
        "x": [1, 2, 2, 3, 2, 2, 5],
        "ord": [1, 2, 3, 4, 5, 6, 7],
        "v": [10.0, 20.0, 30.0, 40.0, 50.0, 60.0, 70.0],
    }
)

# 窗口 frame 清单：每一条都在 DuckDB 上跑一遍，再在 Polars SQL 上跑一遍，逐值对账。
FRAMES = [
    "",
    "ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW",
    "RANGE BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW",
    "GROUPS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW",
    "ROWS BETWEEN 1 PRECEDING AND CURRENT ROW",
    "RANGE BETWEEN 1 PRECEDING AND CURRENT ROW",
    "GROUPS BETWEEN 1 PRECEDING AND CURRENT ROW",
    "ROWS BETWEEN 1 PRECEDING AND 1 FOLLOWING",
    "RANGE BETWEEN 1 PRECEDING AND 1 FOLLOWING",
    "GROUPS BETWEEN 1 PRECEDING AND 1 FOLLOWING",
    "ROWS BETWEEN 2 PRECEDING AND 1 FOLLOWING",
    "RANGE BETWEEN 2 PRECEDING AND 1 FOLLOWING",
    "ROWS BETWEEN CURRENT ROW AND UNBOUNDED FOLLOWING",
    "RANGE BETWEEN CURRENT ROW AND UNBOUNDED FOLLOWING",
    "ROWS BETWEEN 1 PRECEDING AND 1 PRECEDING",
    "RANGE BETWEEN CURRENT ROW AND CURRENT ROW",
]


def section(title: str) -> None:
    print(f"\n{'=' * 74}\n{title}\n{'=' * 74}")


def attempt(label: str, fn, show_result: bool = True) -> str:
    """跑一条语句，把结果或报错原文打出来 —— 报错原文是证据，不加工。

    DML 语句返回的是执行计划（LazyFrame），打印出来一屏噪声，
    所以那几处只说「能跑」，结果另用查询核对。
    """
    try:
        val = fn()
        if show_result:
            print(f"  {label:<42} ✅ {val}")
        else:
            print(f"  {label:<42} ✅ 能跑")
        return "ok"
    except Exception as exc:  # noqa: BLE001
        detail = f"{type(exc).__name__}: {str(exc).splitlines()[0]}"
        print(f"  {label:<42} ❌ {detail}")
        return "err"


def ctx_with(frame: pl.DataFrame, name: str = "w") -> pl.SQLContext:
    """建一个 SQLContext，把一张表注册进去。"""
    ctx = pl.SQLContext()
    ctx.register(name, frame)
    return ctx


# ---------------------------------------------------------------- 1. SQLContext


def scenario_context() -> None:
    section("场景 1 · `SQLContext` 是什么 —— 表建得出来，但活在一个 Python 对象里")

    ctx = pl.SQLContext()
    ctx.register("df", pl.DataFrame({"a": [1, 2]}))
    ctx.execute("create table t as select 1 as x")
    tables = ctx.execute("show tables").collect().to_dicts()
    print(f"  ctx.register('df', ...) + create table t -> show tables: {tables}")
    print("  → 表**真建得出来**（不是回个字符串而已）。")

    print("\n  全局 `pl.sql()` 每次都是新上下文：")
    pl.sql("create table g as select 1 as x")
    try:
        pl.sql("select * from g").collect()
        print("    第二次还能看见 g（不是新上下文）")
    except Exception as exc:  # noqa: BLE001
        print(f"    建完再查 g -> {type(exc).__name__}: {str(exc).splitlines()[0]}")
    print("  → 想让表活下来，必须自己攥着一个 `SQLContext` 对象。")

    print("\n  2.2 起，context 里也能建**视图**了：")
    ctx2 = pl.SQLContext()
    ctx2.register("w", SMALL)
    ctx2.execute("create view v as select x, v from w where x > 1")
    print(
        f"    create view v -> 查 v 得 {ctx2.execute('select count(*) from v', eager=True).rows()}"
    )
    ctx2.execute("drop view v")
    try:
        ctx2.execute("select * from v", eager=True)
        print("    drop 之后还能查（没 drop 掉）")
    except Exception as exc:  # noqa: BLE001
        print(f"    drop view v 之后再查 -> {type(exc).__name__}: {str(exc).splitlines()[0]}")


# ---------------------------------------------------------------- 2. DML


def scenario_dml(con: duckdb.DuckDBPyConnection) -> None:
    section("场景 2 · DML：INSERT / UPDATE / DELETE 真能改表了 —— 但没有约束，也没有事务")

    ctx = ctx_with(SMALL.clone(), "w")
    print("  2.2 起这些语句在 `SQLContext` 里能跑：")
    attempt("DELETE FROM w WHERE x = 2", lambda: ctx.execute("delete from w where x = 2"), False)
    left = ctx.execute("select count(*) from w", eager=True).rows()[0][0]
    print(f"    删完行数：{left}（原来 7 行）")
    attempt(
        "INSERT INTO w VALUES ('z',9,9,99.0)",
        lambda: ctx.execute("insert into w values ('z',9,9,99.0)"),
        False,
    )
    print(f"    插完行数：{ctx.execute('select count(*) from w', eager=True).rows()[0][0]}")
    attempt(
        "UPDATE w SET v = 0 WHERE x = 1",
        lambda: ctx.execute("update w set v = 0 where x = 1"),
        False,
    )
    print(f"    改完 x=1 的 v：{ctx.execute('select v from w where x = 1', eager=True).rows()}")

    print("\n  但 DuckDB 有的那几样，它一样都没有：")
    attempt("BEGIN", lambda: ctx.execute("begin"))
    attempt("ROLLBACK", lambda: ctx.execute("rollback"))
    attempt(
        "INSERT ... RETURNING", lambda: ctx.execute("insert into w values (1,1,1,1.0) returning x")
    )
    attempt("DELETE ... RETURNING", lambda: ctx.execute("delete from w where x = 9 returning x"))
    attempt(
        "INSERT ... ON CONFLICT",
        lambda: ctx.execute("insert into w values (1,1,1,1.0) on conflict do nothing"),
    )
    attempt(
        "UPDATE ... FROM", lambda: ctx.execute("update w set v = 0 from w as s where w.x = s.x")
    )
    attempt(
        "DELETE FROM (子查询)", lambda: ctx.execute("delete from (select * from w where x = 9)")
    )

    print("\n  没有主键约束的后果 —— 重复键照插，不报错：")
    ctx3 = ctx_with(SMALL.clone(), "w")
    ctx3.execute("insert into w values ('dup',1,1,1.0)")
    ctx3.execute("insert into w values ('dup',1,1,1.0)")
    dup = ctx3.execute("select count(*) from w where x = 1", eager=True).rows()[0][0]
    print(f"    插两行 x=1 之后，表里 x=1 的行数 = {dup}")
    print("  → DuckDB 那边同样的插入会被主键直接拒掉（`Constraint Error: Duplicate key`）。")
    print(
        "    这就是「能改表」和「DuckDB 那套 DML」之间的差距：**Polars 这边没有任何东西替你把关**。"
    )

    # 更狠的一层：约束的语法照收，但约束根本不生效。
    print("\n  再狠一层 —— **主键的语法照收，可约束根本不生效**：")
    pk = pl.SQLContext()
    attempt(
        "CREATE TABLE pk (id INTEGER PRIMARY KEY)",
        lambda: pk.execute("create table pk (id integer primary key)"),
        False,
    )
    pk.execute("insert into pk values (1)")
    attempt("再插一次 id=1", lambda: pk.execute("insert into pk values (1)"), False)
    pk_rows = pk.execute("select count(*) from pk", eager=True).rows()[0][0]
    print(f"    表里一共 {pk_rows} 行 —— 重复的 id=1 **插进去了**。")
    uniq = pl.SQLContext()
    uniq.execute("create table u (id integer unique)")
    uniq.execute("insert into u values (1)")
    uniq.execute("insert into u values (1)")
    n_uniq = uniq.execute("select count(*) from u", eager=True).rows()[0][0]
    print(f"    {'UNIQUE':<10} 表里 {n_uniq} 行 —— 约束**没有拦住任何一行**。")

    notnull = pl.SQLContext()
    notnull.execute("create table nn (id integer not null)")
    notnull.execute("insert into nn values (1)")
    notnull.execute("insert into nn values (null)")
    n_nn = notnull.execute("select count(*) from nn", eager=True).rows()[0][0]
    print(f"    {'NOT NULL':<10} 表里 {n_nn} 行 —— 约束**没有拦住任何一行**。")

    print("\n  DuckDB 侧同样三件事，当场报错：")
    con.execute("create table pk_duck (id integer primary key)")
    con.execute("insert into pk_duck values (1)")
    try:
        con.execute("insert into pk_duck values (1)")
    except Exception as exc:  # noqa: BLE001
        print(f"    {'PRIMARY KEY':<10} {type(exc).__name__}: {str(exc).splitlines()[0]}")
    con.execute("create table nn_duck (id integer not null)")
    try:
        con.execute("insert into nn_duck values (null)")
    except Exception as exc:  # noqa: BLE001
        print(f"    {'NOT NULL':<10} {type(exc).__name__}: {str(exc).splitlines()[0]}")

    print("\n  还有一条：Python 那边原来的 DataFrame 一个字节都没动 ——")
    print("    被改的是 context 里那张表，不是你手里那个对象。")


# ---------------------------------------------------------------- 3. 窗口 frame


def scenario_frames(con: duckdb.DuckDBPyConnection) -> None:
    section("场景 3 · 窗口 frame：RANGE 带数字偏移现在能写了（逐条跟 DuckDB 对账）")

    ctx = ctx_with(SMALL)
    print("  同一份数据、同一个 frame 列表，两边各跑一遍，逐值比：\n")
    same = 0
    for frame in FRAMES:
        sql = f"SELECT sum(v) OVER (ORDER BY x {frame}) AS s FROM w ORDER BY x, ord"
        try:
            polars_vals = [r[0] for r in ctx.execute(sql, eager=True).rows()]
            polars_txt = str([int(v) if v is not None else None for v in polars_vals])
        except Exception as exc:  # noqa: BLE001
            polars_txt = f"{type(exc).__name__}: {str(exc).splitlines()[0][:60]}"
        try:
            duck_vals = [r[0] for r in con.sql(sql).fetchall()]
            duck_txt = str([int(v) if v is not None else None for v in duck_vals])
        except Exception as exc:  # noqa: BLE001
            duck_txt = f"{type(exc).__name__}: {str(exc).splitlines()[0][:60]}"
        if polars_txt == duck_txt:
            same += 1
            mark = "✅ 一致"
        elif polars_txt.startswith(("SQLInterfaceError", "BinderException")):
            mark = "❌ Polars 不支持"
        else:
            mark = "⚠️  值不一样"
        label = frame or "(默认 frame)"
        print(f"  {label:<52} {mark}")
        if mark != "✅ 一致":
            print(f"      duckdb  : {duck_txt}")
            print(f"      polars : {polars_txt}")
    print(f"\n  → {len(FRAMES)} 条 frame 里，{same} 条两边完全一致。")

    print("\n  规律（看上面的表就能读出来）：")
    print("    · **RANGE 带数字偏移**（1 PRECEDING / 1 FOLLOWING）—— 2.2 补上了，两边逐值一致；")
    print("    · **ROWS 带 FOLLOWING** —— Polars 还是不支持；")
    print("    · **GROUPS 带偏移** —— Polars 还是不支持（UNBOUNDED 那种可以）；")
    print(
        "    · RANGE 带偏移只能配**一个**排序键 —— DuckDB 也是这个限制，两边都报错，只是原文不同。"
    )

    print("\n  排序列上的两条硬限制（Polars 侧的报错原文）：")
    attempt(
        "RANGE 偏移 + 两个排序键",
        lambda: ctx.execute(
            "select sum(v) over (order by x, ord range between 1 preceding and current row) from w",
            eager=True,
        ).rows(),
    )
    attempt(
        "RANGE + INTERVAL 偏移",
        lambda: ctx.execute(
            "select sum(v) over (order by x range between interval 1 day preceding "
            "and current row) from w",
            eager=True,
        ).rows(),
    )

    print("\n  EXCLUDE 子句（把窗口里的某些行踢掉）—— 两边都没有：")
    attempt(
        "EXCLUDE CURRENT ROW",
        lambda: ctx.execute(
            "select sum(v) over (order by x rows between 1 preceding and 1 following "
            "exclude current row) from w",
            eager=True,
        ).rows(),
    )


# ---------------------------------------------------------------- 4. 对象


def scenario_objects() -> None:
    section("场景 4 · 宏、参数、COPY —— 2.2 新增的三样")

    ctx = ctx_with(SMALL)
    print("  ① 宏（带参数的 SQL 函数）：")
    attempt("CREATE MACRO m(x) AS x * 2", lambda: ctx.execute("create macro m(x) as x * 2"), False)
    print(f"     调宏 -> {ctx.execute('select m(21)', eager=True).rows()}")

    print("\n  ② 查询参数（值当字面量用，不拼进 SQL 文本）：")
    attempt("select $1", lambda: ctx.execute("select $1 as v", params=[42], eager=True).rows())
    attempt(
        "select $p（命名参数）",
        lambda: ctx.execute("select $p as v", params={"p": 42}, eager=True).rows(),
    )
    try:
        ctx.execute("select $1 as v", eager=True)
        print("     不给参数也能跑（不符合预期）")
    except Exception as exc:  # noqa: BLE001
        print(f"     不给参数 -> {type(exc).__name__}: {str(exc).splitlines()[0]}")

    print("\n  ③ COPY TO（把查询结果写成文件）：")
    import tempfile
    from pathlib import Path

    out = Path(tempfile.mkdtemp(prefix="polars_sql_demo_")) / "out.csv"
    attempt(
        "COPY (SELECT ...) TO csv",
        lambda: ctx.execute(f"copy (select * from w) to '{out}' (format csv)", eager=True),
        False,
    )
    print(f"     写出来了：{out.exists()}，{out.stat().st_size if out.exists() else 0} 字节")
    if out.exists():
        print(f"     文件头：{out.read_text(encoding='utf-8').splitlines()[0]}")
    print("     → 2.2 也有 COPY TO 了（2.1 是 `statement type is not supported`）。")


# ---------------------------------------------------------------- 5. 函数


def scenario_functions() -> None:
    section("场景 5 · 函数：正则和分位数补上了几个")

    ctx = ctx_with(SMALL)
    print("  ① 正则三兄弟（2.2 新增）：")
    attempt(
        "regexp_substr",
        lambda: ctx.execute("select regexp_substr('ORD-2024-001', '[0-9]{4}')", eager=True).rows(),
    )
    attempt(
        "regexp_matches",
        lambda: ctx.execute("select regexp_matches('ORD-2024-001', '[0-9]{4}')", eager=True).rows(),
    )
    attempt(
        "regexp_replace",
        lambda: ctx.execute(
            "select regexp_replace('ORD-2024-001', '[0-9]{4}', 'XXXX')", eager=True
        ).rows(),
    )

    print("\n  ② 分位数（2.2 新增）：")
    attempt(
        "percentile_cont(0.5)",
        lambda: ctx.execute(
            "select percentile_cont(0.5) within group (order by x) from w", eager=True
        ).rows(),
    )
    attempt(
        "percentile_disc(0.5)",
        lambda: ctx.execute(
            "select percentile_disc(0.5) within group (order by x) from w", eager=True
        ).rows(),
    )

    print("\n  ③ 字符串函数的返回类型变过（2.1 是 UInt32，2.2 是 Int64）：")
    for expr in ("length('abc')", "strpos('abc','b')", "position('b' in 'abc')"):
        attempt(expr, lambda expr=expr: ctx.execute(f"select {expr}", eager=True).dtypes)


# ---------------------------------------------------------------- 6. 形状


def scenario_shapes(con: duckdb.DuckDBPyConnection) -> None:
    section("场景 6 · 形状转换：PIVOT / UNNEST WITH ORDINALITY / POSITIONAL JOIN")

    ctx = ctx_with(SMALL)
    print("  ① PIVOT（2.2 新增；2.1 是 `not yet implemented`）：")
    attempt(
        "PIVOT (sum(v) FOR g IN ('a','b'))",
        lambda: ctx.execute("select * from w pivot (sum(v) for g in ('a','b'))", eager=True).rows()[
            :3
        ],
    )

    # 跟 DuckDB 对一遍 —— 两边都把「没有的组合」填 NULL，不是 Polars pivot() 的 0。
    # DuckDB 的 PIVOT 不保证行序（见 pivot_demo 场景 1），所以按键排完再比内容。
    def _norm(rows: list[tuple]) -> list[tuple]:
        return sorted(
            (
                r[0],
                r[1],
                None if r[2] is None else float(r[2]),
                None if r[3] is None else float(r[3]),
            )
            for r in rows
        )

    duck_raw = con.sql("SELECT * FROM w PIVOT (sum(v) FOR g IN ('a', 'b'))").fetchall()
    pol_raw = ctx.execute("select * from w pivot (sum(v) for g in ('a','b'))", eager=True).rows()
    duck_pivot = _norm(duck_raw)
    pol_pivot = _norm(pol_raw)
    print(f"      duckdb  : {duck_pivot}")
    print(f"      polars : {pol_pivot}")
    print(f"      逐值一致（按键排完再比）：{'✅' if duck_pivot == pol_pivot else '❌'}")
    print("      → **Polars 的 SQL PIVOT 跟 DuckDB 一致**（缺的组合填 NULL）；")
    print("        但 DataFrame 的 `pivot()` 填的是 0 —— 同一套数据，两种结果。")

    print("\n  ② UNNEST WITH ORDINALITY（2.2 新增）：")
    attempt(
        "UNNEST([10,20]) WITH ORDINALITY",
        lambda: ctx.execute(
            "select * from unnest([10,20]) with ordinality as o(a, b)", eager=True
        ).rows(),
    )

    print("\n  ③ POSITIONAL JOIN（2.2 新增；按位置拼，不按键）：")
    attempt(
        "w POSITIONAL JOIN w2",
        lambda: ctx.execute("select * from w positional join w as w2", eager=True).rows()[:2],
    )

    print("\n  ④ LATERAL（2.2 新增；2.1 是 `LATERAL clause is not supported`）：")
    attempt(
        "FROM w AS a, LATERAL (...) AS b",
        lambda: ctx.execute(
            "select a.x from w as a, lateral (select 1 as z) as b", eager=True
        ).rows()[:3],
    )

    print("\n  ⑤ UNPIVOT —— **语法能过，一执行就炸**（两种写法都炸，报错原文还不一样）：")
    attempt(
        "UNPIVOT (v FOR name IN (x))",
        lambda: ctx.execute("select * from w unpivot (v for name in (x))", eager=True).rows(),
    )
    attempt(
        "UNPIVOT (v FOR g IN ('a','b'))",
        lambda: ctx.execute("select * from w unpivot (v for g in ('a','b'))", eager=True).rows(),
    )


# ---------------------------------------------------------------- 7. 还是没有的


def scenario_missing(con: duckdb.DuckDBPyConnection) -> None:
    section("场景 7 · 还是没有的（逐条点名，报错原文在这儿）")

    ctx = ctx_with(SMALL)
    print("  DuckDB 有、Polars SQL 还没有的：")
    attempt(
        "MERGE INTO",
        lambda: ctx.execute(
            "merge into w using w as s on w.x = s.x when matched then update set v = 0"
        ),
        False,
    )
    attempt("ALTER TABLE", lambda: ctx.execute("alter table w rename to w2"), False)
    attempt(
        "窗口 EXCLUDE 子句",
        lambda: ctx.execute(
            "select sum(v) over (order by x rows between 1 preceding and 1 following "
            "exclude current row) from w",
            eager=True,
        ).rows(),
    )
    attempt(
        "RANGE + INTERVAL 偏移",
        lambda: ctx.execute(
            "select sum(v) over (order by x range between interval 1 day preceding "
            "and current row) from w",
            eager=True,
        ).rows(),
    )

    print("\n  多维聚合 —— **这个两边都有**（Polars 是用 UNION 拼出来的）：")
    for label, sql in (
        ("GROUPING SETS ((x), ())", "select x, sum(v) from w group by grouping sets ((x), ())"),
        ("ROLLUP (x)", "select x, sum(v) from w group by rollup (x)"),
        ("CUBE (g)", "select g, sum(v) from w group by cube (g)"),
    ):
        attempt(label, lambda sql=sql: ctx.execute(sql, eager=True).rows())

    print("\n  DuckDB 侧这些都正常（对照）：")
    for label, sql in (
        (
            "MERGE INTO",
            "CREATE TABLE tgt AS SELECT * FROM w; "
            "MERGE INTO tgt USING w ON tgt.x = w.x WHEN MATCHED THEN UPDATE SET v = 0",
        ),
        ("GROUPING SETS", "SELECT x, sum(v) FROM w GROUP BY GROUPING SETS ((x), ())"),
    ):
        try:
            con.execute(sql)
            print(f"  {label:<42} ✅ 能跑")
        except Exception as exc:  # noqa: BLE001
            print(f"  {label:<42} ❌ {type(exc).__name__}: {str(exc).splitlines()[0]}")


# ---------------------------------------------------------------- 8. 安全


def scenario_security() -> None:
    section("场景 8 · 一个新开关：`allow_file_reads=False`")

    print("  Polars SQL 默认能读文件（`read_csv` 等表函数）：")
    ok_ctx = pl.SQLContext(allow_file_reads=True)
    attempt(
        "allow_file_reads=True",
        lambda: ok_ctx.execute("select count(*) from read_csv('/etc/hostname')", eager=True).rows(),
    )

    print("\n  关掉之后直接报错 —— SQL 注入面小了一块：")
    locked = pl.SQLContext(allow_file_reads=False)
    attempt(
        "allow_file_reads=False",
        lambda: locked.execute("select count(*) from read_csv('/etc/hostname')", eager=True).rows(),
    )

    print("\n  → DuckDB 侧没有对应的开关（它的文件访问靠 `enable_external_access` 之类的全局设置，")
    print("    但**不能按连接**关；Polars 这个是**按 context** 关的）。")


# ---------------------------------------------------------------- 小结


def scenario_summary(con: duckdb.DuckDBPyConnection) -> None:
    section("小结：Polars 2.2 的 SQL 表面总账")

    rows = [
        ("改表", "INSERT / UPDATE / DELETE，事务里", "✅ 有（无约束、无事务）"),
        ("主键 / 唯一 / 非空", "报错拦住", "❌ 语法收，约束不生效"),
        ("视图", "CREATE VIEW，存进数据库文件", "✅ 有（活在 context 里）"),
        ("宏", "CREATE MACRO", "✅ 有"),
        ("查询参数", "`$1` / `$name`", "✅ 有（`params=` 传）"),
        ("COPY", "COPY TO / COPY FROM", "✅ TO 有 / FROM 要表先存在"),
        (
            "窗口 frame",
            "ROWS / RANGE / GROUPS 全支持",
            "RANGE 带数字偏移有；ROWS 带 FOLLOWING、GROUPS 带偏移没有",
        ),
        ("PIVOT", "支持（缺的组合填 NULL）", "✅ 有，缺的组合也填 NULL"),
        ("UNPIVOT", "支持（两种语法）", "❌ 语法能过，一执行就报错"),
        ("UNNEST WITH ORDINALITY", "支持", "✅ 有"),
        ("POSITIONAL JOIN", "支持", "✅ 有"),
        ("LATERAL", "支持", "✅ 有"),
        ("多维聚合（ROLLUP 等）", "支持", "✅ 有（2.1 就有）"),
        ("分位数", "quantile_cont / quantile_disc", "✅ percentile_cont / percentile_disc"),
        ("正则取子串", "regexp_extract", "✅ regexp_substr / regexp_matches"),
        ("MERGE INTO", "支持", "❌ 只支持 catalog 表"),
        ("RETURNING", "支持", "❌ 不支持"),
        ("ON CONFLICT", "支持", "❌ 不支持"),
        ("UPDATE ... FROM", "支持", "❌ 不支持"),
        ("事务（BEGIN/COMMIT）", "支持", "❌ 不支持"),
        ("窗口 EXCLUDE", "支持", "❌ 解析不过"),
        ("按连接禁读文件", "❌ 没有", "✅ `allow_file_reads=False`"),
    ]
    print(common.pad("能力", 26) + common.pad("DuckDB", 34) + common.pad("Polars 2.2", 44))
    print("-" * 104)
    for a, b, c in rows:
        print(common.pad(a, 26) + common.pad(b, 34) + common.pad(c, 44))

    print("\n  → 一句话：**Polars 2.2 的 SQL 从「只能跑 SELECT」变成了「大部分能跑」，")
    print("    但改表那部分是「无约束、无事务」的 —— 拿来跑分析没问题，")
    print("    拿来当数据库写，还是 DuckDB 稳。**")
    print()


def main() -> None:
    print(f"DuckDB {duckdb.__version__} · Polars {pl.__version__}")
    print(f"演示数据：{SMALL.height} 行（排序键 x 有并列值）")

    con = duckdb.connect()
    con.register("w", SMALL)
    try:
        scenario_context()
        scenario_dml(con)
        scenario_frames(con)
        scenario_objects()
        scenario_functions()
        scenario_shapes(con)
        scenario_missing(con)
        scenario_security()
        scenario_summary(con)
    finally:
        con.close()

    print()


if __name__ == "__main__":
    main()
