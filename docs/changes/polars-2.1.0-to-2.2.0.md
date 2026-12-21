# Polars 2.1.0 → 2.2.0

收录：Polars 的一次版本升级，逐条实测记录。完整索引见 [版本升级记录](README.md)。

| | |
| --- | --- |
| 版本 | 2.1.0 → 2.2.0（2.2.0 的 sdist 上传时间 2026-11-24，见 `uv.lock`） |
| 提交 | `08bb16f`，2026-12-20 |
| 影响面 | 36 个文件，+2223 / −826：`README.md` 1504 行、33 个 `src/*.py`（含新增的 `polars_sql_demo.py` 600 行）、`scripts/ci_demos.sh`、`uv.lock` |
| 总表 | [第 305~323 条](../10-semantic-differences.md) |
| 锁版本的地方 | `uv.lock`（`pyproject.toml` 写的是 `polars>=1.30` 这个**松下限**，不在那儿改） |

**一句话**：Polars 2.2 给 `pl.SQLContext` 补了一大块 SQL（DML、视图、宏、查询参数、COPY TO、
PIVOT、窗口 frame 的 RANGE 带数字偏移、UNNEST WITH ORDINALITY、分位数、正则函数），
但「Polars 没有 X」那类结论要按实测一条条改写。**同时有 5 处旧行为变了** ——
1 处静默改了值、1 处换了返回类型、1 处换了报错类型，还有 2 处是**以前不报错、现在报错**。

提交信息当时的原话：

> Polars 2.2 给 `pl.SQLContext` 补了一大块：DML（INSERT / UPDATE / DELETE）、
> 视图、宏、查询参数、COPY TO、PIVOT、窗口 frame 的 RANGE 带数字偏移、
> UNNEST WITH ORDINALITY、PERCENTILE_CONT、正则函数。
> README 里「Polars 没有 X」那类结论要按实测一条条改写。

## 查出的 19 处变更

按性质分四类。**「新增能力」和「行为变了」要分开看** —— 前者不影响老代码，
后者会让老代码的运行结果或报错方式变掉。

### 一、行为变了（5 处）—— 老代码会受影响

| # | 变更 | 2.1 | 2.2 | 性质 | 落在哪 |
| --- | --- | --- | --- | --- | --- |
| 305 | `str.find` 给的是字节还是字符偏移 | 给**字节**偏移（`str.find('1')` → 6） | 给**字符**偏移（→ 2） | 静默改结果 | `src/regex_demo.py` |
| 306 | `mean()` / `median()` 遇到非数值列 | 静默给 `None` | 抛 `InvalidOperationError` | 静默变报错 | 总表里记着，demo 里没有 |
| 307 | SQL 里字符串函数的返回 dtype | `UInt32`（`length` / `strpos` / `position`） | `Int64` | 类型变了（UInt32 窄，量大了会溢出） | `src/polars_sql_demo.py` |
| 308 | 传列当标量参数时报什么错 | `ComputeError` | `ShapeError` | 报错类型变了 | `src/sample_demo.py` |
| 309 | `from_dicts` 遇到多出来的键 | **静默丢掉**那个键 | 抛 `ComputeError: extra key in dict 1: "b"` | 静默变报错 | 总表里记着，demo 里没有 |

> 第 305 条的口径跟 DuckDB 的 `strpos` 对齐了（都是字符，只差 1 起 / 0 起这个基准），
> **但从 2.1 升上来的代码必须重查这个值** —— 拿旧的字节偏移去切 UTF-8 会切出半个汉字。
>
> 第 308 条最阴险：只写 `except ComputeError:` 的代码**会漏接**。改成 `except PolarsError:`。
>
> 第 309 条有个前提：只在 `infer_schema_length` **小于行数**时才触发。
> 实测 `pl.from_dicts([{"a":1},{"a":2,"b":3}], infer_schema_length=1)` ——
> 2.1 静默只留 `['a']`，2.2 抛 `ComputeError`；
> 但用**默认**的 `infer_schema_length=100` 时，'b' 本来就在推断出来的 schema 里，**两版都正常返回**。

### 二、新增能力（12 处）

| # | 变更 | 2.1 | 2.2 | 性质 | 落在哪 |
| --- | --- | --- | --- | --- | --- |
| 310 | SQL 方言能改表 | `statement type is not supported` | `SQLContext` 里有 DML | 新增能力（**没有约束、没有事务**） | `src/polars_sql_demo.py` 场景 2 |
| 311 | SQL 里插重复主键 | —— | `create table pk (id integer primary key)` 照收不误，插两遍 id=1 得到 2 行 | 新增能力，但**约束只是语法、不生效** | `src/polars_sql_demo.py` 场景 2 |
| 312 | 建视图和宏 | `statement type is not supported` | `CREATE VIEW` / `CREATE MACRO` 都有了 | 新增能力（**只在那个 context 里**） | `src/polars_sql_demo.py` 场景 4 |
| 313 | 窗口 frame 带偏移 | `sum with window frame 'RANGE BETWEEN 1 PRECEDING AND CURRENT ROW' is not supported` | RANGE 带数字偏移支持 | 新增能力（**部分**） | `src/polars_sql_demo.py` 场景 3 |
| 314 | PIVOT / UNPIVOT | `not yet implemented` | 有 `PIVOT(sum(v) FOR g IN ('a','b'))`；**UNPIVOT 仍报错** | 新增能力（**部分**） | `src/polars_sql_demo.py` 场景 6 |
| 315 | 正则函数 | `unsupported function 'regexp_substr'` | `regexp_substr` / `regexp_matches` 有了 | 新增能力（**语义还没逐条对过账**） | `src/polars_sql_demo.py` 场景 5 |
| 316 | 分位数 | `unsupported function 'percentile_cont'` | `percentile_cont` / `percentile_disc` 有了 | 新增能力 | `src/polars_sql_demo.py` 场景 5 |
| 317 | SQL 查询参数 | 连 `params=` 这个参数都没有 | `$1` / `$name` + `params=` | 新增能力 | `src/polars_sql_demo.py` 场景 4 |
| 318 | SQL 的连接方式 | `unsupported SQL join constraint` / `` `LATERAL` clause is not supported `` | POSITIONAL JOIN 和 LATERAL 都有了 | 新增能力 | `src/polars_sql_demo.py` 场景 6 |
| 319 | `UNNEST ... WITH ORDINALITY` | `UNNEST table alias requires 1 column name, found 2` | 有了 | 新增能力 | `src/polars_sql_demo.py` 场景 6 |
| 322 | `COPY TO` / `COPY FROM` | `statement type is not supported` | `COPY TO` 有了；`COPY FROM` 能跑但会撞类型推断 | 新增能力（**半**） | `src/polars_sql_demo.py` 场景 4 |
| 323 | 新 Python API | —— | `pl.scan_database` / `pl.date_diff` / `str.from_code_point` / `Expr.x_log_y` / `str.replace` 逐行模式 | 新增能力 | 只有 `pl.date_diff` 进了 demo |

### 三、仍然没有的（1 处）

| # | 变更 | 2.1 | 2.2 | 性质 |
| --- | --- | --- | --- | --- |
| 320 | Polars 的 SQL 还差什么 | `statement type is not supported` | **逐条报错**：`BEGIN` → `` `BEGIN` is not supported: there are no transactions, and each statement applies as it runs `` | 仍然没有 |

2.2 依然没有的：事务、`MERGE`、`ALTER`、`RETURNING`、`ON CONFLICT`、`UPDATE ... FROM`。
DuckDB 的 DML 能当事务型库用，Polars 的不能。

### 四、不是这次的新功能（1 处）—— 别记成新的

| # | 变更 | 2.1 | 2.2 | 性质 |
| --- | --- | --- | --- | --- |
| 321 | 多维聚合（ROLLUP / CUBE / GROUPING SETS / GROUPING()） | **2.1 就有**（在 SQLContext 里）；DataFrame API 里一直没有 | 同左 | 不是 2.2 的新功能 |

这条是拿两版实测出来的：同样的 ROLLUP 查询，两版输出的**行完全一样**（只是行的顺序不同）。
**没有新东西** —— 写进升级记录时要说清楚，否则下次会误以为是 2.2 才有的。

### 另有一处只在 demo 里、没进总表

- **`entropy()` 含 0.0 时的返回值**：2.1 给 `nan`，**2.2 给 `-0.0`**。
  记在 `src/agg_demo.py` 里（那段按版本分支：`if zero_ent != zero_ent` 判 NaN，
  `elif zero_ent == 0` 判 `-0.0`），总表没收。

### API 表面也涨了

| | 2.1 | 2.2 |
| --- | --- | --- |
| `str` 命名空间方法数 | 47 | **48** |
| `Expr` 方法数 | 224 | **225** |
| `Series` 方法数 | 233 | **234** |

## 怎么测的

### 两个 venv 各跑一遍

旧版装在独立环境里，两个版本谁也不动谁：

```bash
uv venv /tmp/depcheck/venv210
/tmp/depcheck/venv210/bin/pip install "polars==2.1.0"
```

然后同一份探针脚本，两个 python 各跑一遍，输出存两份，直接 diff。

### 探针只打「事实行」

每行只有 `OK | 标签 | 值` 或 `ERR | 标签 | 异常类型: 消息`，**不打印时间戳、不打印随机值**：

```python
def line(label: str, fn) -> None:
    try:
        val = fn()
        print(f"OK   | {label} | {val!r}")
    except Exception as exc:  # noqa: BLE001
        msg = str(exc).splitlines()[0] if str(exc) else type(exc).__name__
        print(f"ERR  | {label} | {type(exc).__name__}: {msg[:170]}")
```

当次的探针和输出：

| 探针 | 覆盖 | 2.1 输出 | 2.2 输出 |
| --- | --- | --- | --- |
| `ab_surface.py` | SQL DML/DDL、窗口、正则、分位数、dtype、标量参数、`from_dicts`、新 Python API | `ab_210.txt` | `ab_220.txt` |
| `ab_windows.py` | 16 条 frame 逐条跟 DuckDB 对账 | `abw_210.txt` | `abw_220.txt` |
| `ab_misc.py` | QUALIFY / PIVOT / UNPIVOT / LATERAL / 量词 / 仍然没有的那些 | `misc_210.txt` | `misc_220.txt` |
| `ab_aggtypes.py` | 聚合类型、标量参数、`from_dicts`、SQL 字符串 dtype、`str.find` | `abt_210.txt` | `abt_220.txt` |
| `ab_fromdict.py` | `from_dicts` 的多键 | `fd_210.txt` | `fd_220.txt` |
| `ab_agg.py` | 多维聚合（Polars 2.1 / 2.2 / DuckDB 三列并排） | `gs_210.txt` | `gs_220.txt` |
| `ab_global_sql.py` | 全局 SQL 上下文里的 insert / describe / view | `gsql_210.txt` | `gsql_220.txt` |

### 实锤的几行 diff

第 305 条（`str.find` 的偏移口径）：

```
<   str.find('1') -> [6]   （字节偏移 = 6）
>   str.find('1') -> [2]   （字节偏移 = 6）
```

第 306 条（`mean` / `median` 遇非数值列）：

```
<   String       mean    -> None
>   String       mean    -> InvalidOperationError: `mean` operation not supported for dtype `str`
```

第 308 条（标量参数的报错类型）：

```
< ERR  | top_k(col) | ComputeError: `k` must be a single value for `top_k`.
> ERR  | top_k(col) | ShapeError: 'k' must be a scalar value in `top_k`; use a literal or an aggregation such as `.item()`, `.first()` or, for a list, `.implode()`
```

第 309 条（`from_dicts` 的严格性）：

```
< OK   | from_dicts 缺键 | ['a']
> ERR  | from_dicts 缺键 | ComputeError: extra key in dict 1: "b", consider increasing infer_schema_length, or manually specifying the full schema to ignore extra keys
```

（探针里那一条是 `pl.from_dicts([{"a": 1}, {"a": 2, "b": 3}], infer_schema_length=1).columns` ——
`infer_schema_length=1` 是关键，见上面的说明。）

第 307 条（SQL 字符串函数的 dtype）：

```
< OK   | length dtype | [UInt32]
> OK   | length dtype | [Int64]
```

### 第 313 条的判据：16 条 frame 逐条跟 DuckDB 对账

`ab_windows.py` 对 16 条 frame 子句各跑一遍 Polars 和 DuckDB，逐值比：

```
- | RANGE BETWEEN 1 PRECEDING AND CURRENT ROW   | polars=SQLInterfaceError: … is not supported | duck=[10, 170, …]
== | RANGE BETWEEN 1 PRECEDING AND CURRENT ROW   | polars=[10, 170, …]  | duck=[10, 170, …]
```

2.2 上 **16 条里 12 条两边逐值一致**。仍然不行的：**ROWS 带 FOLLOWING、GROUPS 带偏移、
RANGE 带 INTERVAL**（2.2 的报错原文是
`` a RANGE window frame takes a number offset over a number ORDER BY key and an INTERVAL of … ``）。

### 第 321 条的判据：两版输出一样

`gs_210.txt` 与 `gs_220.txt` 的 Polars 那 12 行**完全相同**（只是行的顺序不同）：

```
2.1  Polars  12 行: [(…'华东','数码',100), …, (None, None, 272), (None, None, 57), (None, None, 7)]
2.2  Polars  12 行: [(…'华东','数码',100), …, (None, None, 57), (None, None, 272), (None, None, 7)]
```

**多维聚合 2.1 就有** —— 这条不是 2.2 的新功能。

### 探针输出里的噪声

`ab_surface.py` 里成功执行的 DML 打印的是 `<LazyFrame at 0x7EFEAD09D090>` ——
**对象地址每次都不一样**，diff 时全是噪声。真正的信号是 `OK` / `ERR` 那一列和后面的报错原文。
写探针时别打印对象地址。

## 连带改了什么

### 新增 demo

`src/polars_sql_demo.py`（600 行）—— 把两边的 SQL 表面摆在一起逐条点名，
对不上的把**报错原文**打出来。八个场景：

| 场景 | 讲什么 |
| --- | --- |
| 1 | `SQLContext` 是什么 —— 表建得出来，但活在一个 Python 对象里 |
| 2 | DML：INSERT / UPDATE / DELETE 真能改表了 —— 但没有约束，也没有事务 |
| 3 | 窗口 frame：RANGE 带数字偏移现在能写了（逐条跟 DuckDB 对账） |
| 4 | 宏、参数、COPY —— 2.2 新增的三样 |
| 5 | 函数：正则和分位数补上了几个 |
| 6 | 形状转换：PIVOT / UNNEST WITH ORDINALITY / POSITIONAL JOIN |
| 7 | 还是没有的（逐条点名，报错原文在这儿） |
| 8 | 一个新开关：`allow_file_reads=False` |

`scripts/ci_demos.sh` 的清单补上它 —— 那个脚本自己有「漏了新 demo」的自检，会拦下来。

### 写死的版本号

demo 里凡是「当前版本」的标签，都改成了 `f"Polars {pl.__version__}"` —— 当次改了 **34 处**。

但**「Polars 2.2 起…」「2.1 给的是 NaN，这一处 2.2 改过」这种历史陈述不能改** ——
改了就成了假话。现在 `src/` 里还剩 22 处写死的 `Polars 2.x`，逐条看过去全是历史陈述。

### demo（33 个）

改动最多的是 `polars_sql_demo.py`（新增 600 行）、`udf_demo.py`（149）、
`groupsets_demo.py`（86）、`parquet_meta_demo.py`（78）、`dml_demo.py`（46）、
`config_demo.py`（44）、`ddl_demo.py`（35）、`partition_demo.py`（33）、`regex_demo.py`（32）。

剩下 24 个多半只是版本号改成 `pl.__version__`，加上 `is_in` 三种写法的告警差异
（结果一样、告警不同）这类小改。

### 有几条只进了总表、没进 demo

写这类记录时要分清「查到了」和「落地了」：

| # | 变更 | 落点 |
| --- | --- | --- |
| 306 | `mean()` / `median()` 遇非数值列 | 总表里记着，**demo 里没有**（现在 `src/` 里没有任何一处在非数值列上算 `mean()` / `median()`） |
| 309 | `from_dicts` 遇到多出来的键 | 总表里记着，**demo 里没有** |
| 323 | 5 个新 Python API | 只有 `pl.date_diff` 进了 demo（`bounds_demo.py` / `timeseries_demo.py`）；`pl.scan_database` / `str.from_code_point` / `Expr.x_log_y` / `str.replace` 逐行模式只在总表里 |

### 文档

- 总表新增第 **305~323** 条；
- 第 305~323 条里凡是跟「Polars 自带的 SQL」有关的，
  都在 [`调引擎与改配置`](../06-write-and-objects.md) 的 §3「Polars 自带的 SQL」里
  有一张**逐条实测的总表**（Polars 2.1 / Polars 2.2 / DuckDB 三列并排，报错原文照抄）；
- 其余分别在
  [`正则与字符串`](../04-query-semantics.md)、[`聚合函数语义`](../04-query-semantics.md)、
  [`增删改（DML）`](../06-write-and-objects.md)、[`约束与完整性`](../06-write-and-objects.md)、
  [`视图、宏与持久化对象`](../06-write-and-objects.md)、[`窗口函数`](../05-joins-and-windows.md)、
  [`多维聚合`](../08-structured-data.md) 里展开。

## 性能表

- 改了代码的四个 demo（`order_demo` / `reader_demo` / `udf_demo` / `parquet_meta_demo`）
  按 **5 次串行重跑取中位数**重写表格，每张表标了口径；
- 其余 demo 用同一轮 polars 2.2.0 的实测结果；
- 倍数一律用**表里显示的数字**算 —— 之前是从未取整的中位数算的，读者在表里除一遍对不上。

## 这次没有变的

- **多维聚合 2.1 就有**（第 321 条）—— 别记成 2.2 的新功能；
- 事务、`MERGE`、`ALTER`、`RETURNING`、`ON CONFLICT`、`UPDATE ... FROM` 依然没有（第 320 条）；
- 窗口 frame 里 **ROWS 带 FOLLOWING、GROUPS 带偏移、RANGE 带 INTERVAL** 依然不行（第 313 条）；
- **`UNPIVOT` 依然报错** —— 2.2 的报错从 `not yet implemented` 变成了
  `UNPIVOT expects column names, found 'a'`（第 314 条）；
- `COPY FROM` 能跑但会撞类型推断：`ComputeError: could not parse 'x' as dtype 'i64' at column 'x'`（第 322 条）；
- 新增的正则函数**语义还没逐条对过账** —— 函数名对上了（第 315 条）。
