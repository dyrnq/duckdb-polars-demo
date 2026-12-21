# DuckDB 2.0.0 → 2.0.1

收录：DuckDB 的一次版本升级，逐条实测记录。完整索引见 [版本升级记录](README.md)。

| | |
| --- | --- |
| 版本 | 2.0.0 → 2.0.1（2.0.1 的 sdist 上传时间 2026-11-20，见 `uv.lock`） |
| 提交 | `b88010c`，2026-12-20 |
| 影响面 | 15 个文件，+1437 / −711：`README.md` 1264 行、13 个 `src/*.py`、`uv.lock` |
| 总表 | [第 297~304 条](../10-semantic-differences.md) |
| 锁版本的地方 | `uv.lock`（`pyproject.toml` 写的是 `duckdb>=1.5.3` 这个**松下限**，不在那儿改） |

**一句话**：2.0.1 不是「改个版本号看看能不能跑」。两版对着跑，查出 10 处语义变更，
其中大部分**不报错但结果变了**，还有一处是回归 —— 以前能算，现在抛异常。

提交信息当时的原话：

> 2.0.1 不是「改个版本号看看能不能跑」：两版对着跑，改了 10 处语义，
> 其中 8 处会**静默**改变结果，1 处是回归。逐条实测后写进 README 事实表
> （新增第 297~304 条）。

## 查出的 10 处变更

| # | 变更 | 2.0.0 | 2.0.1 | 性质 | 落在哪 |
| --- | --- | --- | --- | --- | --- |
| 1 | 8 个相似度函数按字节还是按字符 | 按 UTF-8 **字节** | 按**字符** | 静默改结果 | `src/similarity_demo.py` |
| 2 | MERGE 源里有重复键 | 报 `InvalidInputException` | 不报错，只让其中一行生效，**哪一行生效没有可依赖的规则** | 静默改结果（保护没了） | `src/merge_demo.py` |
| 3 | `epoch_us(TIMESTAMP_NS)` 怎么取整 | **四舍五入**（1704067200123457） | **截断**（1704067200123456） | 静默改结果（差 1 微秒） | `src/tz_demo.py` |
| 4 | `epoch_ms` 能吃哪些时间类型 | NS / MS / S **都能算** | 非微秒的类型抛 `ConversionException` | **回归** | `src/tz_demo.py` |
| 5 | `TIMESTAMPTZ` 取成 Python 对象 | 要装 `pytz`，否则报 `Required module 'pytz' failed to import` | 标准库 `zoneinfo` | 依赖变了（少一个） | `src/tz_demo.py` |
| 6 | `fsum` / `sumKahan` | 给的是朴素 `SUM` 的结果（**错的**） | **才真的补偿** | 静默改结果 | `src/decimal_demo.py` |
| 7 | 同一个浮点查询连跑两遍 | 并行聚合的归约次序不固定，**连跑会给出好几个末位**（`SET threads=1` 才稳） | 归约次序固定了 | 静默改结果 | `src/decimal_demo.py` |
| 8 | 量词能不能吃数组 | `x = ANY(ARRAY(SELECT …))` 是 `Binder Error` | 支持（`ARRAY[…]` 字面量两版都行） | 新增能力 | `src/quantifier_demo.py` |
| 9 | 内省函数的条目数 | `duckdb_settings()` 170 项、`duckdb_extensions()` 30 项 | **167 项**、**32 项**（多了 `glue`、`legacy_parser`） | API 表面变了 | `src/config_demo.py`、`src/arrow_demo.py` |
| 10 | `parquet_metadata()` 的列数 | 33 列 | **37 列**（多了 `column_index_offset` / `column_index_length` / `offset_index_offset` / `offset_index_length`） | API 表面变了 | `src/parquet_meta_demo.py` |

另有一处**只在 demo 里、没进总表**：

- **`pl.from_arrow(rel)` 的 nanobind 引用泄漏**：2.0.0 上子进程退出时报 3 条 `nanobind: leaked`，
  **2.0.1 修好了**。记在 `src/arrow_demo.py` 里（子进程隔离跑，stderr 单独收）。

## 怎么测的

### 一次只升一个引擎

Polars 那一版全程钉在 2.1.0，只有 DuckDB 在动：

| 快照 | DuckDB | Polars |
| --- | --- | --- |
| `out_step1b` | 2.0.0 | 2.1.0 |
| `out_step2b` | 2.0.1 | 2.1.0 |

两个快照都是**全套 demo 的输出**。67 个 demo 里 56 个的输出有差异（去掉版本横幅和明显的计时行之后）——
**但这不是「变了 56 处」**：里面混着非确定性的输出和计时行，逐条分类之后，
真正是语义变更的只有上表这 10 处。

### 实锤的两行 diff

`bounds_demo.out`（第 3 条，`epoch_us` 的取整）：

```
<     epoch_us(TIMESTAMP_NS)  = 1577836800123457
>     epoch_us(TIMESTAMP_NS)  = 1577836800123456
```

`similarity_demo.out`（第 1 条，字节 vs 字符）：

```
<   无线蓝牙耳机      蓝牙无线耳机      10        4             10            ✅ 字节级
>   无线蓝牙耳机      蓝牙无线耳机      4         4             10            ❌ 字符级
<   无线蓝牙耳机 vs 蓝牙无线耳机       jaro = 0.9074   jaro_winkler = 0.9074
>   无线蓝牙耳机 vs 蓝牙无线耳机       jaro = 0.8889   jaro_winkler = 0.8889
```

### 一个探针脚本，两版各跑一遍，输出 JSON 对比

探针把每个 case 的结果或**报错原文**都记下来，两个版本各存一份 JSON，直接 diff：

```python
for k, e in exprs.items():
    try:
        R[k] = str(con.execute(e).fetchone()[0])
    except Exception as ex:
        R[k] = f"ERR {type(ex).__name__}: {str(ex).splitlines()[0][:110]}"
```

> **踩过的坑**：第一版探针把一整块 case 包在**一个** `try` 里，结果第一个 case 抛异常，
> **后面几个 case 一个都没跑到** —— `ANY(ARRAY(SELECT …))` 那条因此在 2.0.0 侧
> 只留下了一个不相干的 `LIST = ANY(LIST)` 报错。改成**每个 case 单独 try/except** 才测出来。
> 写探针时按 case 逐个包，别按块包。

### 判据：让引擎的数自己去对上

第 1 条「现在按字符算」这句话本身不算证据。做法是**写两个参考实现** ——
一个字符级、一个字节级 —— 再拿 DuckDB 的输出去比，看跟哪一边一致。
8 个函数 × 各自 3~8 组样本，实测结果：

| 函数 | 样本 | 2.0.0 | 2.0.1 |
| --- | --- | --- | --- |
| `levenshtein` | `中文` vs `中` | 3（字节级） | 1（字符级） |
| `levenshtein` | `无线蓝牙耳机` vs `蓝牙无线耳机` | 10（字节级） | 4（字符级） |
| `levenshtein` | `kitten` vs `sitting` | 3 | 3（纯 ASCII，两版一样） |
| `jaro_similarity` | `无线蓝牙耳机` vs `蓝牙无线耳机` | 0.9074 | 0.8889 |
| `jaccard` | `🐱🐶` vs `🐱` | 0.8 | 0.5 |
| `hamming` / `mismatches` | `中文` vs `中中` | 3 | 1 |

**8 个函数无一例外**：levenshtein、damerau_levenshtein、editdist3、jaro_similarity、
jaro_winkler_similarity、jaccard、hamming、mismatches。

这条变更的实际后果：同一个 `levenshtein <= 2`，**2.0.0 命中 3 条、2.0.1 命中 5 条** ——
不报错、不告警。阈值口径变了，升级前后必须拿真实数据重跑对账。

### 第 6、7 条的判据：同一批数据，两种归约次序

数据是 `[1e16, 1.0, -1e16, 1.0] * 1000`，真值 **2000.0**：

| | 2.0.0 | 2.0.1 |
| --- | --- | --- |
| `SUM(DOUBLE)` | 1.0 | 1.0（**至今还是朴素累加**） |
| `fsum` | 1.0 | **2000.0** |
| `sumKahan` | 1.0 | **2000.0** |
| 先 `GROUP BY` 再 `SUM`（归约次序变了） | 2000.0 | 2000.0 |

这张表同时证明两件事：

- **第 6 条**：2.0.0 的 `fsum` / `sumKahan` 给的是朴素 `SUM` 的结果（1.0，错的），
  2.0.1 才真的补偿（2000.0，对的）。但 `SUM(DOUBLE)` 两版都还是 1.0。
- **第 7 条**：只要**归约次序变了**（先分组再求和），两版都给出 2000.0 ——
  2.0.0 的错不是「算不准」，是**并行分块的归约次序不固定**；
  2.0.1 把次序固定了，连跑给同一个数。

### 报错原文照抄

```
# 第 2 条：MERGE 源里有重复键（2.0.0）
InvalidInputException: Invalid Input Error: MERGE INTO command cannot affect the same target row
more than once. A target row matched more than one source row; ensure the source rows are
deduplicated or the ON condition is unique.

# 第 4 条：epoch_ms 在非微秒类型上（2.0.1）
ConversionException: Conversion Error: Unimplemented type for cast (INT64 -> INT64)

# 第 8 条：量词吃数组（2.0.0）
BinderException: Binder Error: Cannot compare values of type INTEGER_LITERAL and INTEGER[] in
IN/ANY/ALL clause - an explicit cast is required
# 2.0.1 上同一条 SQL：true

# 第 5 条：TIMESTAMPTZ → Python 对象（2.0.0）
InvalidInputException: Invalid Input Error: Required module 'pytz' failed to import, due to the
following Python exception:
# 2.0.1 上同一条 SQL：
# datetime.datetime(2024, 1, 1, 12, 0, tzinfo=zoneinfo.ZoneInfo(key='Asia/Shanghai'))
```

第 3 条还有一条容易漏的细节：`::TIMESTAMP` 的 cast 路径**两版都还是四舍五入** ——
2.0.0 的 `epoch_us(TIMESTAMP_NS)` = 1704067200123457，2.0.1 的
`epoch_us(TIMESTAMP_NS::TIMESTAMP)` 也还是 1704067200123457。
**只有直接 `epoch_us(TIMESTAMP_NS)` 这一条路在 2.0.1 上改成了截断。**

## 连带改了什么

### demo（13 个）

| demo | 改动 | 原因 |
| --- | --- | --- |
| `similarity_demo.py` | +243 / −（最大的一块） | 第 1 条：加了两个参考实现，8 函数 × 8 样本逐个对账 |
| `reader_demo.py` | +127 | 补了两处实测：线程数 1→8 扫 parquet（55.8 → 51.4 ms）、行组数那节改成按实测生成 |
| `merge_demo.py` | +106 | 第 2 条：重复键从「报错」改成「不报错」，叙事跟着改 |
| `decimal_demo.py` | +101 | 第 6、7 条：`fsum` 的补偿、并行聚合的确定性 |
| `tz_demo.py` | +89 | 第 3、4、5 条：epoch 取整、`epoch_ms` 回归、pytz → zoneinfo |
| `arrow_demo.py` | +57 | 第 9 条（`duckdb_extensions()`）、nanobind 泄漏那条 |
| `quantifier_demo.py` | +43 | 第 8 条：量词吃数组的几种写法 + 带 NULL 的三值逻辑 |
| `config_demo.py` | +26 | 第 9 条：设置个数改成 `settings_count()` 现算，不写死 |
| `parquet_meta_demo.py` | +21 | 第 10 条：新增那四列的存在性检查 |
| `scaling_demo.py` | +21 | 倍数改成从**表里显示的数字**算 |
| `benchmark.py` | +11 | 同上 |
| `prune_probe_demo.py` | +3 | 同上 |
| `approx_demo.py` | +4 | 顺手修：`pct(-max_duck)` 的符号错了，误差应该是正的 |

> **「顺手修的」和「版本引起的」要分开记。** 上表最后四个改动跟 DuckDB 版本无关 ——
> 是倍率口径和符号的老毛病，借这次升级一并修了。下次读这份记录时别误以为是版本带来的。

### 文档

- 总表新增第 **297~304** 条；
- 第 297~304 条分别在
  [`字符串相似度与编辑距离`](../04-query-semantics.md)、
  [`MERGE INTO`](../06-write-and-objects.md)、
  [`日期时间与时区`](../03-time-and-text.md)、
  [`金额与 Decimal`](../02-types-and-numbers.md)、
  [`量词与相关子查询`](../04-query-semantics.md) 里展开；
- 第 200 条（相似度函数的粒度）里「2.0.1 改的」那句要指回第 297 条。

## 性能表

- 68 个 demo 的性能表**按 2.0.1 串行重测**（默认参数、逐节对照）；
- 倍数一律用**表里显示的数字**算 —— 之前是从未取整的中位数算的，
  读者在表里除一遍对不上（quantifier 7.0× vs 7.3×、prune_probe 1.42× vs 1.39×、
  benchmark 2.04× vs 2.05×、scaling 2.85× vs 2.86×）；
- 现在脚本存的就是表里显示的那个数，倍数从它算。

## 这次没有变的

- `SUM(DOUBLE)` 仍是朴素累加 —— 只有 `fsum` / `sumKahan` 才补偿；
- `epoch_us(TIMESTAMP_NS)` 截断了，但 `::TIMESTAMP` 的 cast 还是四舍五入 —— 同一个瞬间两条路差 1 微秒；
- `LIST = ANY(LIST)` 两版都是 `Binder Error` —— 第 8 条只修了 `ARRAY(SELECT …)`，
  **数组字面量跟 ANY 比还是不行**；
- DuckDB 仍然**读不了也写不了 Arrow IPC**（`duckdb_extensions()` 的 32 项里压根没有 `arrow`）。
