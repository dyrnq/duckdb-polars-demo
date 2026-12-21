# 语义差异总表

收录：语义差异（踩坑记录）。完整索引见 [README](../README.md)。

## 语义差异（踩坑记录）

两个引擎默认行为并不一致，这是本项目最有价值的部分。以下每一条都在代码里跑过、对过账，
要么给出了显式对齐的写法，要么明确标出「没有对齐办法、只能靠约定避开」：

> **第 1~304 条比的是「DuckDB vs Polars」**；
> **第 305~323 条比的是「Polars 2.1 vs Polars 2.2」** ——
> 这是**同一个引擎换了版本**之后自己变了的地方，升级前必须重查。
> 这一段的两版对照是用一个独立的 venv（`polars==2.1.0`）跟本项目的 venv（`2.2.0`）
> 各跑一遍同一段代码量出来的，报错原文照抄。
>
> 两次升级的**完整逐条记录**（含怎么测的、连带改了哪些 demo、性能表口径）在
> [`版本升级记录`](changes/README.md)：
> [DuckDB 2.0.0 → 2.0.1](changes/duckdb-2.0.0-to-2.0.1.md)（第 297~304 条）、
> [Polars 2.1.0 → 2.2.0](changes/polars-2.1.0-to-2.2.0.md)（第 305~323 条）。

| # | 差异 | DuckDB | Polars | 对齐方式 |
| --- | --- | --- | --- | --- |
| 1 | 并列名次 | `RANK()` 取最小名次（1,2,2,4） | `rank()` 默认 `average`（1,2,2.5,4） | `rank(method="min")` |
| 2 | 整数求和类型 | `SUM(int32)` → HUGEINT（Arrow 里是 `decimal[38,0]`） | `sum()` 保持输入类型（Int32 → Int32） | 两边都转 `Int64` / `::BIGINT` |
| 3 | 计数类型 | `COUNT(*)` → BIGINT | `pl.len()` → UInt32 | 两边都转 Int64 |
| 4 | 窗口过滤 | 有 `QUALIFY` 子句 | 没有等价语法 | 先 `with_columns` 算窗口，再 `filter` |
| 5 | 浮点求和顺序 | 并行 + 向量化，顺序不保证 | 同左 | `SUM` 末位可能有 1e-9 级差异，校验用容差（`rtol=1e-9`）而非精确相等 |
| 6 | DuckDB 2.0 Python API | `con.execute(sql).arrow()` 已移除 | —— | 用 `con.sql(query, params).to_arrow_table()`；参数绑定受支持，且是 relation（每次读取都重新执行），不走 DB-API 就不会多一次行拷贝 |
| 7 | 存储格式版本 | 2.x 写 v999，1.5.3 的 CLI 只认 v64~v68 | —— | 探索数据走 `src/sql.py`（同一个 Python DuckDB），别指望老 CLI |
| 8 | NULL 排序位置 | 升序默认 NULLS **LAST** | 默认 NULLS **FIRST** | Polars `sort(nulls_last=True)` |
| 9 | 数值字面量类型 | `CASE WHEN … THEN 100.0` → **decimal[4,1]** | `pl.lit(100.0)` → Float64 | DuckDB 侧 `::DOUBLE` |
| 10 | 「Python UDF」的粒度 | `type='native'` **逐行**调用 | `map_batches` **按批**给数据 | DuckDB 用 `type='arrow'`，且函数体优先用 numpy |
| 11 | ASOF JOIN 的默认连接 | `ASOF JOIN` 是 **INNER**，匹配不上的行直接消失 | `join_asof` 是**左连接**语义，匹配不上给 null | DuckDB 侧写 `ASOF LEFT JOIN` |
| 12 | ASOF 并列时间戳 | 取右表物理顺序的**第一条** | backward 取命中点往前扫到的**最后一条** | 右表加确定性 tie-break 键，或保证 (symbol, ts) 唯一 |
| 13 | ASOF 输入有序性 | 不要求，引擎自己排 | 要求有序，但**带 `by` 分组时只警告不报错** | Polars 侧永远先 `sort(["symbol","ts"])` |
| 14 | ASOF 容忍窗口 | 没有 `tolerance` 参数 | 原生 `tolerance=` 参数 | DuckDB 侧用 `ASOF LEFT JOIN` + ON 里加不等式 |
| 15 | JSON 时间戳推断 | 认出 ISO-8601 → **TIMESTAMP** | 保持 **String** | Polars 侧 `str.to_datetime()` |
| 16 | JSON 超大整数 | 没有 UHUGEINT，退化成 **DOUBLE**（精度丢失） | 推断成 **Int128**，不丢 | 对账要拿原始 JSON 文本比，别比读进来的列 |
| 17 | 取嵌套字段 | `json_extract` 返回 **JSON** 类型、`json_value` 返回 **VARCHAR** | 只能整份 `str.json_decode(dtype=...)` | DuckDB 侧要数字得自己 `::DOUBLE` |
| 18 | 索引 | 有 ART 索引 | 没有索引 | Polars 靠 Parquet row group 统计剪枝 + 向量化过滤 |
| 19 | 执行计划里看不看得出用了索引 | `EXPLAIN` 只渲染 "Seq Scan"，要看真相得用 `EXPLAIN ANALYZE` | —— | 判断索引有没有生效只能看 `EXPLAIN ANALYZE` 的 Row Groups Scanned |
| 20 | `is_in` 的入参类型 | —— | 传**同 dtype** 的 `pl.Series` 会告警（2.1 废弃警告） | 用 `pl.Series(...).implode()` 或 Python list |
| 21 | 全 NULL 求和 | `SUM(v)` → **NULL** | `sum()` → **0** | 空集的和，两边定义不同；对账前先对齐 |
| 22 | `COUNT(DISTINCT)` 里的 NULL | **不计入** | `n_unique()` **计入** | Polars 用 `drop_nulls().n_unique()` |
| 23 | `NOT IN (…, NULL)` | 返回**空集** | `~is_in` 不这样 | DuckDB 侧改用 `NOT EXISTS` |
| 24 | 连接键为 NULL | 默认**不匹配** | 默认**不匹配** | `IS NOT DISTINCT FROM` / `nulls_equal=True` |
| 25 | 整数除以零 | **抛异常** | 给 **null** | DuckDB 侧用 `TRY(...)` |
| 26 | 浮点求和精度 | 朴素累加（和 Python 逐行累加**结果完全一样**） | 偏序合并，**明显更准** | 两边都别拿浮点算钱 |
| 27 | 数值溢出 | **抛异常**（Conversion / OutOfRange） | Float64 静默给 `inf` | Polars 的 Decimal 会报错，Float64 不会 |
| 28 | JOIN 的输出列 | `ON` 出**两个**同名列，`USING` 才合并成一个 | 永远一个；`how='right'` 把右表列放前面；`how='full'` / `how='cross'` 多一列 `k_right` | DuckDB 侧写 `USING (k)` |
| 29 | 连接键类型不一致 | 把字符串侧**偷偷转成整数**后继续连 | **SchemaError**，干脆不连 | 连接前先把两侧类型对齐 |
| 30 | 写同一个路径 | **静默覆盖** | **静默覆盖** | 两边一样：增量场景要自己防 |
| 31 | 覆盖已有文件的原子性 | 先写 `tmp_*` 再 rename（**原子替换**） | 直接写目标路径 | Polars 侧自己写临时文件再 rename |
| 32 | 事务 | 有 ACID（`BEGIN`/`ROLLBACK`/WAL/MVCC 快照隔离） | **没有事务这个概念** | Polars 侧靠「写临时文件 + 原子替换」 |
| 33 | 默认压缩 | SNAPPY | **ZSTD**（同一份数据小 19%） | 显式指定 `COMPRESSION ZSTD` / `compression='snappy'` |
| 34 | CSV 里的日期 | **自动识别**成 DATE / TIMESTAMP | 默认当 **String** | Polars 开 `try_parse_dates=True` |
| 35 | CSV 里的前导零 | 保守地当 **字符串** | 推成**整数**，前导零没了 | Polars 用 `schema_overrides` |
| 36 | CSV 采样窗口外的类型冲突 | **静默改数**（1.5 被读成 2） | **直接报错** | DuckDB `sample_size=-1` / Polars `infer_schema_length=None` |
| 37 | naive 与 aware 直接比较 | 按**会话时区**静默补齐，答案随时区变 | **SchemaError** | 报错的那一边更安全 |
| 38 | 夏令时的空档 / 歧义时刻 | **静默选一个**（往后挪 1 小时 / 选 EST） | 默认**报错** | Polars 用 `ambiguous=` / `non_existent=` |
| 39 | 「贴标签」与「换显示」 | 都叫 `AT TIME ZONE`，靠输入类型区分方向 | `replace_time_zone` / `convert_time_zone` | 照名字翻译必错 |
| 40 | 截断 vs 四舍五入 | `time_bucket` 是**向下取** | `dt.truncate` 向下取，**`dt.round` 是四舍五入** | 别把 `dt.round` 当 `time_bucket` |
| 41 | 星期几编号 | `dayofweek` 0=周日 | `dt.weekday()` 1=周一（ISO） | 用 DuckDB 的 `isodow` 对齐 |
| 42 | 排序稳定性 | 并行 `ORDER BY` **不保证稳定**（2 线程起实测会变） | `sort` 默认 `maintain_order=False` | DuckDB 加唯一 tiebreaker；Polars 开 `maintain_order=True` |
| 43 | 多文件类型不一致 | 自动提升（int64 + float64 → DOUBLE） | **SchemaError** | Polars 用 `cast_options` 放行 |
| 44 | 多文件列名不一致 | 默认报错，`union_by_name=true` 能并 | `extra_columns='ignore'` + `missing_columns='insert'` | 两个开关要**一起**开 |
| 45 | Hive 分区目录 | 传 glob **自动认**分区列 | 传 glob **不认**，得传目录或 `hive_partitioning=True` | 路径写法决定结果里有没有分区列 |
| 46 | 分区值当字符串过滤 | 隐式转换掉，不报错 | **报类型错** | Polars 用 `pl.lit(date(...))` |
| 47 | 写分区 | **不把分区列写进文件**（读时从路径补） | **把分区列留在文件里** | 两边目录名都是 hive 写法，能互相读 |
| 48 | 分支求值（`CASE WHEN` / `when/then`） | **只算命中的那个分支** | **也是只算命中的那个分支**（探针实测，2.1/2.2 一致） | 两边一致；差的是**每个分支的固定代价**，不是「算了几遍」 |
| 49 | 窗口默认 frame | 不带 frame 默认 **RANGE**（并列行一起进窗口） | `cum_sum()` 是 **ROWS** 口径 | SQL 里显式写 `ROWS BETWEEN …` |
| 50 | 窗口默认 frame 随排序键个数变 | `ORDER BY x` 是 RANGE；`ORDER BY x, ord` 退化成 **ROWS**（RANGE 配多键直接报错） | 只有 ROWS 口径 | 别依赖默认值，显式写 frame |
| 51 | frame 家族 | ROWS / RANGE / **GROUPS** | 只有 ROWS 口径的表达式 | RANGE / GROUPS 得自己 group_by + join 拼 |
| 52 | 命名窗口 | `WINDOW w AS (…)` 可复用 | 没有 | Polars 把 `over(...)` 抄两遍 |
| 53 | 分位数插值 | `quantile_cont` = linear；`quantile_disc` = 取实际值 | `quantile()` 默认 **nearest / higher** | Polars 显式 `interpolation="linear"` |
| 54 | 分位数跟着列类型走 | DECIMAL 列上插值结果被**截断**回精度（1.75 → 1.7） | 不受此影响 | 两边都转 DOUBLE 再对账 |
| 55 | 众数 | `mode()` 返回**一个**标量 | `mode()` 返回**所有**并列众数（顺序还不保证） | Polars `.mode().first()` |
| 56 | arg_max 并列 | 碰到第一个就返回（**不保证**） | `get(arg_max)` 同口径（**也不保证**） | 两边都自己加唯一的 tie-break 键 |
| 57 | 字符串聚合顺序 | `string_agg` 不带 ORDER BY **不保证顺序** | `implode()` 保证输入顺序 | DuckDB 侧写 `ORDER BY`，或两边都排序 |
| 58 | 整数求和溢出 | BIGINT 的 sum 升到 **HUGEINT** | 保持 Int64，**静默回绕**成负数 | Polars 侧先转 Int128 / Decimal |
| 59 | entropy | 以 2 为底的**标准香农熵** | 同名函数算的是别的东西（随数值变，常数列也不为 0） | 两个同名函数不可互换 |
| 60 | 集合运算里的 NULL | `EXCEPT`/`INTERSECT` 里 **NULL 相等** | **没有** difference / intersection | Polars 用 `join(..., nulls_equal=True)` |
| 61 | 去重保留哪一行 | `DISTINCT ON` 依赖外层 ORDER BY，没写就任意 | `unique(subset=, keep="first")` 取当前行序第一行 | 先 sort 再 unique |
| 62 | 正则不匹配时的表示 | `regexp_extract` 返回**空串** | `str.extract` 返回 **null** | 判空要按各自的写法写 |
| 63 | 整串匹配 | `regexp_full_match` | **没有** `str.fullmatch` | Polars 侧加 `^` `$` 锚定 |
| 64 | 正则切分的默认值 | `string_split`（字面量）/ `regexp_split_to_array`（正则）分开 | `str.split` 默认 **literal=True** | Polars 侧显式 `literal=False` |
| 65 | 正则位置查找 | `strpos` 只认**字面量**，没有 `regexp_instr` | `str.find` 走正则，返回**字符偏移 0 起数**（2.2 改的，2.1 是字节偏移） | 只差 1 起 / 0 起这个基准，但**从 2.1 升上来的代码必须重查** |
| 66 | LIKE | 有 `LIKE` / `ILIKE` | **没有** LIKE，只能用正则 | Polars 用正则 + `(?i)` 模拟 ILIKE |
| 67 | 改数据 | `UPDATE`/`DELETE`/`INSERT` **原地**改 | DataFrame **不可变**，每次返回新对象 | Polars 侧自己拼 join / concat |
| 68 | Polars 的 update | —— | `DataFrame.update` **unstable**，重复键会**复制行** | 别在生产代码里依赖它 |
| 69 | upsert | `ON CONFLICT DO UPDATE` / `DO NOTHING` | 没有 | Polars 侧 anti join + coalesce 手工拼 |
| 70 | 子查询更新 | 按**更新前的快照**算一次（无 Halloween 问题） | 纯表达式，天然没有 | —— |
| 71 | RETURNING / 事务 | 有 `RETURNING`、`BEGIN`/`COMMIT`/`ROLLBACK` | **没有事务这个概念** | Polars 侧自己套「临时文件 + 原子替换」 |
| 72 | 改表结构 | 完整 `ALTER TABLE`（加/删/改名/改类型） | 没有，改 schema = 造新 DataFrame | —— |
| 73 | 标识符大小写 | **不敏感**（`SELECT ID` 查得到 `id`） | **敏感** | 两边各记一份字段名 |
| 74 | 类型转换失败 | 默认**报错**，`TRY_CAST` 才放宽 | 默认**报错**，`cast(strict=False)` 才放宽 | 两边默认都是报错（这是好事） |
| 75 | 读 schema 不一致的 parquet | 少列**报错**；多列**静默丢掉** | 两种都报错 | DuckDB `union_by_name=true` / Polars `missing_columns='insert'` |
| 76 | 拼表 | `UNION ALL` 自动提升类型 | `concat` 默认**严格** | Polars 用 `how="diagonal_relaxed"` |
| 77 | 序列端点 | `generate_series` **含**终点；`range` 不含 | `int_range` 不含；`date_range` **含** | `int_range(1, 6)` 才等于 `generate_series(1, 5, 1)` |
| 78 | generate_series 的时间类型 | 起点是 DATE 时结果是 **TIMESTAMP** | `date_range` 返回 **Date** | —— |
| 79 | 补齐缺失时间段 | 自己生成完整轴 + LEFT JOIN | `upsample` **只补中间**，不补两端 | Polars 侧要补两端得自己 join |
| 80 | 按月截断 | `date_trunc('month', …)` 清零时分秒 | `dt.truncate('1mo')` 同上，但 `dt.month_start()` **保留时分秒** | 别拿 month_start 当 truncate |
| 81 | 加一个月 | `INTERVAL 1 MONTH` 就是日历月 | `pl.duration()` **没有 months** | Polars 侧用 `dt.offset_by("1mo")` |
| 82 | 近似 distinct | `approx_count_distinct`（HLL），本轮**偏低** | `approx_n_unique`（HLL），本轮**偏高** | 误差方向不固定，别比大小 |
| 83 | 近似分位数 | `approx_quantile`（t-digest） | `approx_quantile`（KLL / REQ，可选算法） | 随机 sketch，每次运行结果都不同 |
| 84 | 负数整除与取模 | `//` **向零截断**（`-7//3` = -2）；`%` 是**截断余数**（`-7%3` = -1），跟 C 一致 | `//` **向下取整**（`-7//3` = -3）；`%` 是 **floor mod**（`-7%3` = 2），跟 Python 一致 | 两边各自对齐了不同的「事实标准」，负数参与时结果**不是差 1 的关系** |
| 85 | 除法不是整除 | `7/2` = **3.5**（`/` 永远浮点，`typeof` 是 DOUBLE） | `7/2` = 3.5 | 两边一致；但 DuckDB **不**像 Postgres 那样整除，要整数除法得写 `//` |
| 86 | 舍入规则 | `round` **四舍五入远离零**（`round(2.5)` = 3，`round(-2.5)` = -3），对齐 Excel | `round` **银行家舍入**（`round(2.5)` = 2，`round(-2.5)` = -2），对齐 Python | 账单场景必须显式选一边，差 1 分就是差 1 分 |
| 87 | 整数溢出 | **报错** `OutOfRangeException: Overflow in addition of INT32` | **静默绕回**（Int32 最大值 + 1 = -2147483648） | Polars 侧改用 Decimal，或在写库前自己检查量级 |
| 88 | 整数除零 | **报错** `InvalidInputException`（`try()` / `SET error_on_division_by_zero=false` 可变 NULL） | 返回 **NULL**，不报错 | DuckDB 当场炸、Polars 安静传播 —— 迁移时最容易漏的一类 |
| 89 | 截断取整 | 有 `trunc(x)` / `trunc(x, n)` | **没有**同名函数 | `cast(pl.Int64)`（向零截断）或 `floor()`（向下），负数上两者不同 |
| 90 | NaN 的比较 | `nan = nan` 为 True，`nan > 1` 为 True | 同左 | 两边一致，但都**不是** IEEE 语义（IEEE 说 NaN ≠ NaN） |
| 91 | 多维小计 | `ROLLUP` / `CUBE` / `GROUPING SETS` 全支持 | **三个都没有** | Polars 侧只能两次 `group_by` + `concat` 手工拼 |
| 92 | 小计的占位 NULL | `GROUPING(g)` 能区分「占位」和「真 NULL」 | **没有 `GROUPING()`** | 信息在拼 `concat` 时就丢了，只能自己加一列 `level` 标记 |
| 93 | PIVOT 的缺失组合 | 填 **NULL** | `sum` 填 **0**、`max` 填 NULL；**没有 `fill_value` 参数** | 语义不同：`WHERE 服饰 IS NOT NULL` 两边给出不同的地区集合 |
| 94 | PIVOT 的行序 | **不保证**（实测连跑 20 次，出现 8~16 种顺序，每次还不一样） | `maintain_order=True`，稳定 | DuckDB 侧对账前必须先 `ORDER BY` |
| 95 | 多列 PIVOT 的列名 | `a_x`（下划线拼接） | `{"a","x"}`（元组字符串）；`column_naming='combine'` 是 `v_{"a","x"}` | 只能自己 `rename` |
| 96 | UNPIVOT 的 NULL | 简化语法**丢 NULL**（12 格 → 7 行）；`UNPIVOT INCLUDE NULLS` 才留 | **永远全留** | DuckDB 侧先看用的是哪种语法 |
| 97 | `ignore_errors` | **丢整行**（实测 8 行物理数据只剩 7 行） | **保留行、只把坏字段置 NULL**（仍是 8 行） | Polars 侧要再丢一次空行才能对上 |
| 98 | 坏行记账 | `store_rejects=true` + `reject_errors` 表（行号 / 列名 / 原始行 / 错误类型） | **没有** | 想记账只能用 DuckDB |
| 99 | 脏 CSV 的类型推断 | 嗅探到脏值会**把整列降成 VARCHAR**，不报错 | 同样降成 String，不报错 | 两边一致但危险 —— 显式给 schema |
| 100 | 嵌套类型的构造方式 | **字面量**（`SELECT [1,2,3]`），类型由值推出来 | **dtype 声明**（`dtype=pl.List(pl.Int64)`） | 少写 dtype → Polars 把它当 Struct，`.map.keys()` 全不能用 |
| 101 | MAP 的 dtype | `MAP{...}` 字面量，一定是 map | 光给 list of dict **不够**，必须 `dtype=pl.Map(...)` | 漏写就是 Struct，`.map.*` 全部报 InvalidOperationError |
| 102 | 空列表求和 | `list_sum([])` → **NULL** | `list.sum()` → **0** | 差一个值不是差一个数：DuckDB 给的是 NULL，聚合时污染整列 |
| 103 | 列表里的 NULL 成员判定 | `list_contains([1,NULL,3], NULL)` → **NULL** | `list.contains(None)` → **True** | 三值逻辑 vs 布尔；Polars 把 UNKNOWN 压成了 True |
| 104 | lambda 语法 | DuckDB 2.0 **废弃 `x ->`**，必须 `lambda x: x*2`，否则 binder 报错 | 没有 lambda，对应物是 `pl.element()` | 1.x 迁 2.0 是**编译期就炸**；逃生口 `SET lambda_syntax='ENABLE_SINGLE_ARROW'` |
| 105 | 列表归约函数 | 有 `list_reduce` / `list_position` | **两个都没有** | 自己 fold，或者退回 `explode` 之后用普通算子 |
| 106 | EXPLAIN 默认给什么 | **物理计划**（盒式图，默认 `physical_only`） | **优化后**的算子树（缩进树，`optimized=True` 是默认） | Polars 想看优化前要显式 `optimized=False`；DuckDB 要改 `PRAGMA explain_output` |
| 107 | EXPLAIN 会不会执行 | `EXPLAIN` 不执行，`EXPLAIN ANALYZE` **会执行** | `explain()` 不执行 | 大表上别随手 ANALYZE —— 它是真的把查询跑一遍 |
| 108 | 运行时指标 | profiling JSON 有 `io.total_bytes_read`（实测查 2 列 = 查 12 列的 **7.1%**） | **一个都没有** | Polars 只能自己套 `time.perf_counter()`，拿不到引擎内部数字 |
| 109 | 算子的算法选择 | 计划里写明 `Perfect Hash Group By` / `Hash Join` / `Piecewise Merge Join` | 永远只写 `AGGREGATE` / `INNER JOIN` | 「会不会退化」这个问题，只有 DuckDB 的计划能回答 |
| 110 | 逐节点计时 | —— | `profile()` 在 2.0 **已移除**；`show_graph()` 还要 matplotlib | Polars 侧能看的只有 `explain()` 那几行文本 |
| 111 | 默认采样方法 | `USING SAMPLE` 默认 **system（块采样）** | `sample()` 是 **reservoir** 口径 | 小表上 DuckDB 只给 **0 行或全量**，中间值一个都不出现 |
| 112 | 采样行数准不准 | system 波动大（10 万行请求 10%，实测 **4,096 ~ 16,384**）；reservoir **精确命中** | 精确命中 | 想要确定行数只能写 `reservoir`，别用默认值 |
| 113 | 采样 + 离散行数 | `bernoulli(100 ROWS)` → **ParserException** | `sample(n=100)` 正常 | bernoulli 只能按比例；报错原文里直接点名了替代方案 |
| 114 | 随机种子 | `setseed()` 只管 `random()`，**管不住采样** | `seed=` 跟着调用走 | DuckDB 采样要复现得写 `USING SAMPLE 10% (bernoulli, 42)` |
| 115 | 随机函数 | 只有 `random()`，**没有 `rand()` 这个别名** | **一个都没有**（只能退回 numpy） | 随机数从「引擎内部」搬到了「Python 进程里」，能做的事少一截 |
| 116 | 约束 | PK / UNIQUE / NOT NULL / CHECK / FK **五种全支持**，写入时引擎强制执行 | **零个 assert API**，只有 `is_duplicated` / `null_count` / `n_unique` 这些原语 | 迁移时最危险的不是 API 对不上，是「少写一行，坏数据静默进去」 |
| 117 | 约束的持久性 | 写在 `.duckdb` 文件里，**换进程换连接都还在** | 检查是**一次函数调用**，这次调了下次忘了就凭空消失 | DuckDB 一次投入长期生效；Polars 每个写入点都要重复投入 |
| 118 | 序列 | `CREATE SEQUENCE` + `nextval()`，跨连接全局唯一，能当列默认值 | **没有序列**；`with_row_index()` 只是**当批次的行号**（从 0 开始、每次重数） | 重跑一次批次 id 全变 → 外键、增量同步、幂等写入全乱 |
| 119 | `NOT IN` 遇 NULL | **一行都不剩**（三值逻辑 UNKNOWN，WHERE 只放行 TRUE） | `~is_in()` 正常返回（UNKNOWN 被压成 FALSE） | `NOT IN (子查询)` **一律改 `NOT EXISTS`**；加 `IS NOT NULL` 补救无效（NULL 在右表） |
| 120 | 成员判定的三值逻辑 | IN 在 SELECT 列表里给 TRUE / FALSE / **NULL** | 只给 TRUE / FALSE | 需要 UNKNOWN 得自己补 —— Polars 侧没有现成的三值逻辑 |
| 121 | 计划里的连接类型 | `EXISTS`→SEMI、`NOT EXISTS`→ANTI、`IN` 在 WHERE→SEMI、在 SELECT 列表→**MARK** | 没有对应物 | 同一个 `IN` 放 WHERE 和放 SELECT 列表，**改写结果不一样** |
| 122 | 递归 | `WITH RECURSIVE` 一句 SQL | **没有**，只能逐层 join 或 `map_elements` | `map_elements` 版的 depth 是 **Int64**，DuckDB 递归 CTE 是 **Int32** |
| 123 | 递归的收敛 | `UNION`（去重）= 求不动点，**会停**；`UNION ALL` 不会停 | 循环自己数轮数 | 从 Postgres 抄过来默认是 `UNION`；**抄反了的后果不是结果错，是跑不完** |
| 124 | 递归的迭代上限 | **没有内置上限**（`max_expression_depth` 跟这事无关） | 循环是自己的，`range(1000)` / `break` 都是现成护栏 | DuckDB 侧必须自己在递归项里写 `WHERE depth < N` |
| 125 | 命名持久对象 | 视图 / 宏 / 序列 / 触发器都是**数据库级**，写进 `.duckdb` 文件 | **没有「命名对象」这个概念** | Polars 的 LazyFrame 只是个变量名，不是对象名 |
| 126 | 视图存的是什么 | 存 **SQL 文本**（不是结果），EXPLAIN 里**没有 VIEW 节点** | 存**执行计划** | 两边都是「配方」，但 DuckDB 的配方能落盘，Polars 的不能 |
| 127 | 物化视图 | **没有** `CREATE MATERIALIZED VIEW`（ParserException 在 `MATERIALIZED` 这个 token 上） | 没有（只能 `write_parquet`） | 替代品是 CTAS 或定时覆盖写 parquet，刷新逻辑自己写 |
| 128 | 触发器 | **有**，但只实现了子集：`AFTER ... FOR EACH STATEMENT` 可用，`BEFORE ... FOR EACH ROW` → NotImplementedException | **没有** | 「DuckDB 不支持触发器」这句话在 2.0 上不准确 —— 是「只实现了子集」 |
| 129 | Python UDF 的持久性 | **连接级**，重连后 `CatalogException`（宏还在，UDF 没了） | 进程内的普通函数 | 跨进程要活就用宏；UDF 的真正代价是 DuckDB 对它**逐行**调用 |
| 130 | 内存上限 | `SET memory_limit='50MB'`（回显成 **47.6 MiB**，DuckDB 认十进制） | **没有任何旋钮**（`pl.Config` 里带 mem 的设置项 = `[]`） | Polars 侧得自己套 cgroup / 容器限额 |
| 131 | 溢写落盘 | `SET temp_directory='...'`，超了自动落盘（临时文件**用完即删**） | 没有 | Polars 只能靠流式引擎**降低峰值**，但降不了上限 |
| 132 | 超限时的失败方式 | `OutOfMemoryException`（进程内可捕获，报错里带解法，**连接还能接着用**） | **没有内存异常类**，真不够时 Rust runtime abort 整个进程 | 「跑一半被 kill」在生产环境里最难查 |
| 133 | 线程数与内存上限 | `memory_limit` 是全局预算，但**每线程各自持有缓冲区** → 8 线程反而 OOM，4 线程能跑完 | —— | 内存不够先调 `SET threads`，不是先调大上限（DuckDB 自己的报错第一条建议就是这个） |
| 134 | `memory_limit` 的作用域 | **连接级**，新连接完全不受影响（连文件库重开也不记得） | —— | 同一个 Python 进程 `duckdb.connect()` 两次 = 两个互不相关的世界 |
| 135 | 类型全集 | **41** 个逻辑类型 | **30** 个具体 dtype | UUID / BIT / GEOMETRY / VARIANT / BIGNUM 两边根本没有对位 |
| 136 | 128 位整数的 parquet 落盘 | HUGEINT → **DOUBLE**，精度在**落盘那一刻**就没了 | Int128 写出去，**DuckDB 读成 BLOB**（16 字节，值对类型不对） | 落成字符串或 `Decimal(38,0)`；两边都过不了 128 位整数 |
| 137 | ENUM 的排序规则 | 按**物理码**（类型里声明的顺序） | `Enum` 按物理码 / **`Categorical` 按字典序** | 显式写排序规则，别靠默认 —— DuckDB ENUM ↔ Polars Enum 是一对，跟 Categorical 不是 |
| 138 | ENUM 转整数 | **没有直接办法**（`::INTEGER` 报错，它想按字符串转） | `.cat.physical()` 直接给码 | DuckDB 侧绕 `list_position(enum_range(...), e)` |
| 139 | 枚举里的未知值 | **报错** ConversionException | `Enum` 报错 / **`Categorical` 默默多一个类别**（还给它编新码） | Categorical 不能当约束用 |
| 140 | 枚举的物理码 | —— | **进程内字符串缓存的序号**：跨进程会变、对象回收后从 0 重排 | 别把物理码当业务值或主键 |
| 141 | 枚举的往返 | 写 parquet 就变 VARCHAR（`.duckdb` 文件里还在） | 自己的 parquet / Arrow IPC **保得住**（靠 Arrow 字段元数据） | 跨引擎一律掉成字符串 |
| 142 | BLOB 字面量的 `\x` | **只吃两位**十六进制：`'\xDEADBEEF'` 是 **7 个字节** | 没有字面量语法 | 每个字节都写全：`'\xDE\xAD\xBE\xEF'` |
| 143 | `encode` / `decode` | 是 **UTF-8** 编解码，**不是** base64 | base64 在 `.bin` 命名空间里 | 别照着别的系统（PostgreSQL / Java）的 `decode` 猜 |
| 144 | base64 / hex 的入口 | `to_base64()` / `from_base64()`、`hex()` / `unhex()` | `.bin.encode('base64'\|'hex')` / `.bin.decode(...)` | hex **大小写相反**（DuckDB 大写、Polars 小写）；Polars 的 `.bin.decode()` 只吃 Binary 输入 |
| 145 | VARCHAR → BLOB 的 cast | **只吃 ASCII**，还会把 `\xNN` 当转义解开 | —— | 要真字节用 `encode()`，别用 `::BLOB` |
| 146 | BLOB → VARCHAR 的 cast | **转义**成 `\xNN`（不报错），字符数 ≠ 字节数 | **硬解**，非法 UTF-8 直接 ComputeError | 同一个坏字节，一个当错一个当数据 |
| 147 | 二进制的长度函数 | 只有 `octet_length`（**没有** `length(BLOB)`） | `.bin.size()`（`.str.len_bytes()` 只吃 String） | 别把字节数和字符数搞混 |
| 148 | 二进制工具函数 | BLOB 上**没有** `contains` / `substring` | `.bin.contains/get/slice` 都有 | DuckDB 侧得先 hex / base64 绕一圈 |
| 149 | UUID 类型 | **原生**：可排序、可做主键、能生成、能提版本号 | **没有 UUID dtype** | Polars 侧只能用 String / UInt128 / Binary 模拟 |
| 150 | UUID 的大小写 | `'550E…'` 和 `'550e…'` 认成**同一个值**（count DISTINCT = 1） | String 认成**两个**（`n_unique()` = 2） | 一进系统就统一小写 —— 或者干脆用 Binary 模拟 |
| 151 | UUID 的生成 | 4 个函数（`gen_random_uuid` / `uuid` / `uuidv4` / `uuidv7`）+ `uuid_extract_version()` | **没有**，只能走 Python 标准库 | 批量生成靠 Python 循环，比 DuckDB 慢得多 |
| 152 | UUID 的排序 | 按**字节**（大端十六进制） | String / Binary / UInt128 **三种模拟都跟它一致** | 前提是文本是规范小写 |
| 153 | UUID 的 parquet 往返 | 保住（FIXED_LEN_BYTE_ARRAY + UUID 标注） | 读成 16 字节 **Binary** | DuckDB 侧补一次 `::UUID` 能救回来 |
| 154 | UUID 转整数 | `::BIGINT` / `::HUGEINT` 都是 **Unimplemented** | UInt128 模拟**能**存下这 128 位 | 模拟方案唯一比原生强的地方（但也只是「存得下」） |
| 155 | INTERVAL 的 parquet | 落成 FIXED_LEN_BYTE_ARRAY + Interval 标注 | **整个文件读不了**（Rust **panic**，不是 Python 异常） | 读之前先把 interval 列转成字符串或秒数 |
| 156 | 字符串转数值失败 | 严格 `CAST` **报错**（`ConversionException`）、宽松 `TRY_CAST` 给 **NULL** | 严格 `cast` **报错**（`InvalidOperationError`）、宽松 `cast(strict=False)` 给 **None** | 行为其实**对齐**，差别只在异常类型 —— 按类型 catch 的代码要改 |
| 157 | 量词 `= ANY` / `> ALL` | SQL **三值逻辑**：命中 TRUE、没命中但子集里有 NULL → **UNKNOWN** | `is_in` 是**两值**的：只答「在不在」，把 UNKNOWN 压成 FALSE | 量词判定要留在结果里 → DuckDB 侧 `COALESCE(x = ANY(s), FALSE)`；要保留 UNKNOWN 得自己维护三值 |
| 158 | `x > ALL(s)` 改写成 `x > max(s)` | s 里有 NULL 时给 **UNKNOWN** | `max()` **忽略 NULL** → 给出**确定的** TRUE/FALSE | 这个改写只在 s **无 NULL 且非空**时成立；有 NULL 要按三值逻辑分三种情况写 |
| 159 | 空集上的量词 | `ALL` 是 **TRUE**（`1 > ALL(∅)` → TRUE，连 `NULL > ALL(∅)` 都是 TRUE）、`ANY` 是 FALSE | `max(∅)` 是 NULL → `1 > NULL` 是 NULL | 空集单独处理，别套 max/min 改写 |
| 160 | 相关标量子查询 | 优化器改写成 **delim join**（`__duckdb_delim_N` + Nested Loop Join），不是「每行跑一次子查询」 | **没有**，只能手工 join + group_by | DuckDB 侧留原样最好；Polars 侧手工 join 或 `join_asof` |
| 161 | LATERAL | 支持；子查询是聚合就永远返回一行，不是聚合就可能**丢行** | **没有** | `join_asof`（首选）/ `map_elements`（字面翻译）/ 手工 join + group_by |
| 162 | `join_asof` 的边界 | 写 `v < x` 就不含等号 | `join_asof` 固定匹配 `v <= x`（含等号） | DuckDB 侧写 `v <= x` 才对得齐 |
| 163 | `UNNEST` 与 NULL 列表 | **丢行** | `explode()` **留一行**（值是 NULL） | Polars 侧先 `filter(pl.col("tags").is_not_null())` 再 explode |
| 164 | `with_columns(explode())` | —— | 行数不变，新列**按位置**贴回原表 → **静默错位**（不报错不警告） | 展开会改行数时只能用 `df.explode(...)`，绝不能塞进 `with_columns` |
| 165 | `GROUP BY ALL` | 按**所有未被聚合的列**分组（不是「所有列」） | `group_by` 的键**必须写全** | Polars 侧键写全；全 NULL 组的 `sum` 还要自己补 NULL 语义（DuckDB 给 NULL、Polars 给 0） |
| 166 | `SELECT * EXCLUDE` / `REPLACE` | 有 | `drop()` / `with_columns()` | **完全一致**（列的顺序也一样）—— 这两条糖没有坑 |
| 167 | `IS [NOT] DISTINCT FROM` | 有 | `eq_missing()` / `ne_missing()` | **完全一致**；用普通 `==` / `!=` 则给 NULL，不是 TRUE/FALSE |
| 168 | 聚合的 `FILTER (WHERE ...)` | 组**保留**：没有命中行的组，sum 是 **NULL**、count 是 **0** | 先 filter 再 group_by 会**把组弄丢**；agg 内 `.filter()` 保留组，但 sum 给 **0** | 用 agg 内 `.filter()` 或 `when-then`，sum 自己补 `otherwise(None)` |
| 169 | `ORDER BY ALL` / `NULLS FIRST` | 升序、降序默认都是 **NULLS LAST** | 升序、降序默认都是 **NULLS FIRST**；`sort()` **只有** `nulls_last` 一个开关 | Polars 侧写 `nulls_last=True`；要按列分别设 NULL 位置，只能在 SQL 侧排好 |
| 170 | 全文本搜索 | 有 `fts` 扩展：倒排索引 + **BM25 打分** + 排序 | **一个相关 API 都没有**（字符串命名空间 48 个方法，0 个相关） | Polars 侧只能 `str.contains` 硬扫，或者自己造倒排表 —— 这条**没有对齐办法**，只能靠约定避开 |
| 171 | `str.contains` 的语义 | —— | 默认**大小写敏感**，参数是**正则**不是字面量 | 先 `to_lowercase()`；要字面匹配加 `literal=True`；`contains_any` 反过来是字面匹配且没有 `literal` 参数 |
| 172 | `TIMESTAMP` 的上界 | int64 **微秒** → **294247-01-10 04:00:54.775806** | `Datetime('us')` 同一个量级 | 「2262-04-11 溢出」说的是 **ns**，不是 `TIMESTAMP`（µs） |
| 173 | 「2262」属于哪个类型 | `TIMESTAMP_NS` → **2262-04-11 23:47:16.854775806** | `Datetime('ns')` → **2262-04-11 23:47:16.854775**（转 Python 只到微秒） | 差的是一个**单位**，不是「几年」 |
| 174 | `DATE` 的上界 | int32 天 → **5881580-07-10** | `Date` ← int32 最大值 → out-of-range date | 上界 = 整型最大值**减一**（那一格留给了 infinity / NaT） |
| 175 | 越界时的异常类型 | `ConversionException`（`Exception` 子类，`except Exception` **接得住**） | `PanicException` —— 继承的是 **`BaseException`**，`except Exception` **接不住** | Polars 侧要兜底只能写 `except BaseException` |
| 176 | 越界在哪一步炸 | 写进去就报错 | `cast` **成功**，Series 一直好着，炸在**转 Python 对象**那一步（`to_list()` / `print(df)`） | cast 过了不代表安全 —— 数据一直躺在那儿，直到有人看一眼 |
| 177 | 越界值取回 Python | **静默降级成 `str`**（按列，整列都变 `str`） | panic | DuckDB 这边是「不报错但类型变了」，后面的 `.dt.year` 全 AttributeError |
| 178 | 同一件事走 Arrow | `to_pylist()` 抛 **`OverflowError`** | panic | 两条通道两种行为：Python 驱动降级，Arrow 通道报错 |
| 179 | 纳秒的可见性 | `::TIMESTAMP` 是**引擎里四舍五入**（.123456789 → .123457），纳秒真丢了 | `Datetime('ns')` 转 Python 是**截断**，**内部 int64 纳秒还在**（`cast(pl.Int64)` 取回 …789） | 拿 ns 当 key 两边都得自己算：DuckDB 用 `epoch_ns()`，Polars 用 `cast(pl.Int64)` |
| 180 | naive 的纪元换算 | 按 **UTC** 算 epoch | 按 **UTC** 算 epoch | ✅ **两边一致**，不用操心（真正会分叉的是「naive 存、aware 读」的混用） |
| 181 | 运算溢出 | `上界 + 1 微秒` → `Conversion Error: Date and time not in timestamp range` | —— | 越界不只发生在写入，发生在**算**的时候 |
| 182 | `make_date()` 越界 | **静默给 9999-12-31**（不报错） | —— | 这类「不报错但给别的值」的函数最危险 |
| 183 | 默认字符串排序 | **UTF-8 字节序** | **Unicode 码点序** | ✅ **逐行一致**（UTF-8 是保序编码），这条不用操心 |
| 184 | 中文排序 | 默认**码点**（「上海」在「北京」前面）；`COLLATE "zh_cn"` 排**拼音**，`zh_tw` 排**笔画** | **只有码点**，连 `COLLATE` 这个概念都没有 | 要拼音就得让 DuckDB 出排序键（`icu_sort_key`） |
| 185 | 排序规则的数量 | **144 个 ICU 规则**（ICU 静态链接，不用装）+ `NOCASE` / `NOACCENT` | **零个**（`Expr.sort` / `DataFrame.sort` 的参数里没有任何 collation / locale） | locale 选错**不报错**，只是给你错的顺序 |
| 186 | `COLLATE` 的作用域 | 改的是**比较语义**，不只是顺序：`=`、`DISTINCT`、`GROUP BY` 全跟着变（apple/Apple/APPLE 合并成一个值） | —— | 想大小写不敏感的唯一键，DuckDB 侧写 `s COLLATE NOCASE = 'apple'` |
| 187 | `GROUP BY s COLLATE NOCASE` | **Binder Error**（写不出来：分组键变了，于是抱怨「s 必须出现在 GROUP BY 里」） | —— | 改用 `GROUP BY lower(s)`，或者用列级 COLLATE |
| 188 | 列级 COLLATE | `VARCHAR COLLATE NOCASE` —— **整列**的比较语义变掉，连 JOIN 的连接结果都不一样（3 vs 1） | **没有这个概念** | 这是「不报错但结果不一样」的典型 |
| 189 | Polars 侧的出路 | —— | `icu_sort_key()` 拿到的键能**一字不差**复现 ICU locale 的顺序；但喂 `NOCASE` / `NOACCENT` 给它**不报错**，只是**静默回退到 root 键**，排出来的顺序跟 `COLLATE NOCASE` 对不上 | 有效范围只有 ICU 的 locale，且要求旁边有个 DuckDB |
| 190 | `lower()` 的 Unicode 细节 | `İ` → **1 个码点**的 `'i'` | `İ` → **2 个码点**的 `'i' + U+0307` —— **长度都不一样**（`length(lower('İSTANBUL'))`：8 vs 9） | 拿 `lower(x)` 当去重键，两边的去重结果不同 |
| 191 | `log(x)` 的底数 | **log10**（`log(1000)` = 3.0） | **自然对数**（`log(1000)` = 6.907755278982137） | DuckDB 的 `ln` → Polars 的 `log`；DuckDB 的 `log` → Polars 的 `log10` |
| 192 | `ln(x)` | 有 | **没有**（它的 `log` 本身就是 ln） | Polars 侧不写 `ln` |
| 193 | 双参数 `log(b, v)` | 有，且是 **`log(底数, 真数)`** | **没有** | Polars 侧自己写 `log(v)/log(b)`，精度不如原生（见第 195 条） |
| 194 | `log10(1000)` 的最后一位 | **精确 3.0**（`= 3.0` 判 True） | **2.9999999999999996**（差 1 ULP，`= 3.0` 判 False） | `floor(log10(x))`：3.0 vs **2.0** —— 数学函数的结果别拿来做等值判断 |
| 195 | 任意底数对数 | `log(10, 1000)` = 3.0（精确） | `log(1000)/log(10)` = 2.9999999999999996 | 用除法凑的底数精度更低 |
| 196 | `log1p` / `erf` / `erfc` | **都没有** | **三个都有** | 这次是 Polars 领先；DuckDB 侧用 `ln(1+x)` 拼 |
| 197 | 数学函数集合 | 候选 32 个里**有 29 个**（独有 13 个：`ln`/`log2`/`power`/`factorial`/`gamma`/`lgamma`/`asin`/`acos`/`atan`/`atan2`/`even`/`trunc`/`pi`） | 候选 32 个里**有 19 个**（独有 3 个） | 缺的都能用初等函数拼出来，但要自己负责精度 |
| 198 | NaN 的传播 | `nan > 0` → **True**，`nan = nan` → **True** | 同左 | 两边都**不是** IEEE 语义；NaN 会「混进」结果而不是被滤掉 —— 要挡得显式写 `NOT isnan(x)` / `~is_nan()` |
| 199 | 字符串相似度 / 编辑距离 | **8 个内置函数**（levenshtein / damerau_levenshtein / editdist3 / hamming / mismatches / jaro_similarity / jaro_winkler_similarity / jaccard） | **一个都没有**（字符串命名空间 48 个方法，0 个相关；整个 Expr API 225 个方法也是 0） | Polars 侧只能手写 UDF —— 实测**慢 16.6×** |
| 200 | 相似度函数的粒度 | **全部按字符算**（8 个函数无一例外）—— **2.0.1 改的**（2.0.0 是按 UTF-8 字节） | —— | 2.0.1 上中文「差一个字」= 1；**升级前后的阈值口径不一样**，详见第 297 条 |
| 201 | Parquet 元数据内省 | **5 个表函数**（`parquet_schema` / `parquet_file_metadata` / `parquet_metadata` / `parquet_kv_metadata` / `parquet_full_metadata`） | 3 个（`read_parquet_schema` / `read_parquet_metadata` / `collect_schema`） | **行组级**（每个行组的 min/max、压缩、编码）Polars 一个都拿不到 |
| 202 | `sniff_parquet` | **不存在**（只有 `sniff_csv`） | —— | Parquet 的 schema 在文件头里写死了，不需要「猜」 |
| 203 | 看得见自己剪了多少 | `EXPLAIN ANALYZE` 直接报 **「Row Groups Scanned: 1 / 49」** | 只有 `use_statistics=True/False` 一个开关 | 想验证裁剪是否生效，DuckDB 侧看得到，Polars 侧只能看耗时 |
| 204 | 多个进程写同一个文件 | 第二个进程 **`IOException: Could not set lock on file …`** | **两个都退出 0**，后写的赢，谁也不知道自己覆盖了谁 | DuckDB 失败得很响，Polars 静默丢数据 |
| 205 | 只读连接能不能插队 | ❌ **不能**：`read_only=True` 和 `ATTACH (READ_ONLY)` 一样被挡 | 没有锁，随便读 | 只读的前提是**没有别的进程正在写** |
| 206 | 锁矩阵 | 只有**全只读**才共享；任何一边要写就上独占锁 | 没有锁这一层 | — |
| 207 | 锁冲突的报错 | 带**持锁进程的 PID + 用户名 + 文档链接** | 没有报错 | 排查线上事故时一眼知道是谁占着 |
| 208 | 进程被 kill 后 | **WAL 自动回放**：`.wal` 留在盘上（**约 7.5 KB**，实测 7560 字节），下次打开读到 900 行 | 文件是半截的，读都读不出来 | — |
| 209 | 正常退出后 | 自动 checkpoint，`.wal` 被并进主文件并删除 | —— | — |
| 210 | 事务 / 隔离级别 | **MVCC**：没提交的行别的连接看不见（0 行），提交后才可见（11 行） | 没有事务、没有「未提交」 | — |
| 211 | 同一个文件 ATTACH 两次 | `ResourceInUseException: Unique file handle conflict` | —— | 别名换成什么都一样 |
| 212 | 并发写同一个 parquet 路径 | —— | **两个进程都退出 0**，最终文件只剩 **100 / 200 行**（整整一个分片没了），有时直接坏掉 | 必须写临时文件 + 原子替换 |
| 213 | 读到写了一半的文件 | 读不到（写者持锁） | `ComputeError: File out of specification`，偶尔 Rust `PanicException` | — |
| 214 | PanicException 接不接得住 | —— | `PanicException` 继承的是 **`BaseException`**，`except Exception` **接不住** | 要写 `except BaseException` |
| 215 | 「库」这个概念 | 有：一个 `.duckdb` 文件就是一个库 | 没有，只有文件和目录 | — |
| 216 | 把别的库挂进来 | `ATTACH 'x.duckdb' AS sales` | 没有等价物 | — |
| 217 | 跨库 join | 直接 `sales.t JOIN orders_db.u`，写法和单库一模一样 | 读多个路径后自己拼 | — |
| 218 | 跨 schema 限定名 | `库.模式.表` 三段全支持 | 没有模式的概念 | — |
| 219 | 枚举有哪些表 | `SHOW ALL TABLES` / `duckdb_tables()` / `INFORMATION_SCHEMA` | 只能自己扫目录 | — |
| 220 | `SHOW TABLES` 的范围 | **当前 schema + 当前库的 main**（`USE sales.prod` → 3 行） | ❌ 没有这个语句 | 要全部用 `SHOW ALL TABLES` |
| 221 | `INFORMATION_SCHEMA` 的范围 | **跨库**（`table_catalog` 是库名）—— 跟 Postgres 不一样 | ❌ 没有 | Postgres 迁过来的人会**多看到一堆别的库的表** |
| 222 | `SHOW DATABASES` | 3 个 external 库（不含 system / temp） | ❌ 没有 | — |
| 223 | 只读挂载 | `ATTACH (READ_ONLY)`，往里写 → `InvalidInputException` | 没有这层 | 引擎层禁止，不靠自觉 |
| 224 | 挂 parquet 当库 | ❌ `Unrecognized storage type "parquet"` | parquet 本来就是它唯一的输入格式 | parquet 是「读的格式」，不是「一个库」 |
| 225 | `DESCRIBE` | `DESCRIBE 库.模式.表`（跨库跨 schema 都能用） | `pl.describe` **不存在**；`DataFrame.describe()` 是**列的统计摘要** | 搜「describe」命中的是后者，不是 catalog |
| 226 | Postgres 工具能不能直连 | 带 **pg_catalog 兼容层**（22 个视图） | —— | `information_schema` 本身就是拿这些视图拼出来的 |
| 227 | 排名函数一共几个 | **9 个**：`row_number` / `rank` / `dense_rank` / `percent_rank` / `cume_dist` / `ntile` / `first_value` / `last_value` / `nth_value` | 直接对齐 **4 个**，手搓 **3 个**，语义不同 **1 个**，完全没有 **1 个** | —— |
| 228 | `row_number()` | 有 | 有：`cum_count().over(g, order_by=v)` | **逐行一致** ✅ |
| 229 | `rank()` / `dense_rank()` | 有 | 有：`rank('min')` / `rank('dense')` | **逐行一致** ✅（Polars `rank()` 默认 `average`，DuckDB 没有对应函数） |
| 230 | `percent_rank()` | 有 | ❌ **没有** | 手搓 `(rank('min') − 1) / (行数 − 1)`，逐行一致 ✅ |
| 231 | `cume_dist()` | 有 | ❌ **没有** | 手搓 `rank('max') / 行数`，逐行一致 ✅ |
| 232 | `ntile(k)` | 有 | ❌ **没有** | 手搓 `((cum_count() − 1) × k) // 行数 + 1`，逐行一致 ✅ |
| 233 | `last_value()` 默认 frame | 默认 frame 是 `RANGE UNBOUNDED PRECEDING → CURRENT ROW`，给的是**当前行自己的值** | `last().over()` 给的是**分区最后一行** | **同一个名字两个意思** —— 要分区最后一行，SQL 里得显式写全 frame |
| 234 | `nth_value(v, n)` | 有，frame 不够长时给 **NULL** | ❌ **没有** | —— |
| 235 | 单行分区的 `percent_rank()` | **0.0**（不是 NaN、也不报除零） | 手搓版是 **NaN**（÷0） | 手搓版要自己兜这个边界，不然 NaN 会流进报表 |
| 236 | 「把结果拿出去」的方法名 | conn 上 `fetchall` / `fetchnumpy` / `to_arrow_table`；rel 上多 `to_dicts` | DataFrame 上 `to_dicts` / `to_numpy` / `to_arrow` / `rows` | **名字对不上，活儿对得上** —— 迁移是改方法名，不是改逻辑 |
| 237 | numpy 通道里的 NULL | **MaskedArray**（mask 是真的，`.tolist()` 还看得到 NULL） | `to_numpy()` 给 **float64 + NaN**；`masked=True` 才给 MaskedArray | 要 NULL 一路保真就**走 Arrow** |
| 238 | `np.asarray(masked_array)` | **mask 被丢掉，NULL 变成 0** | —— | 别这么拆 —— 填 0 的读数比 NaN 危险得多 |
| 239 | numpy 通道里的 DECIMAL | **float64**，尾数当场丢失 | `to_numpy()` 退成 **object**（值还是精确的 Decimal） | 两边**丢的东西正好相反**：DuckDB 丢 DECIMAL，Polars 丢 int64 |
| 240 | numpy 通道里的大 int64 | int64 **保住了**（MaskedArray 底子还是 int64） | 带 NULL 的 int64 列 → **float64**，`9007199254740993` 变 `…992`，**差 1 不报错** | 而且是**整表统一降级**：一列有 NULL，全表 int64 跟着降 |
| 241 | Arrow 通道 | **一字不差** | **一字不差** | 默认走 Arrow —— 没有「转换」这一步就没有地方丢精度 |
| 242 | Arrow 里的字符串类型 | `string`（32 位偏移） | `large_string`（64 位偏移） | 写同一个 Arrow 文件给第三方读，得留意对方认不认 |
| 243 | pandas 通道报错 | `InvalidInputException`，说清了「该去装 pandas」 | `ModuleNotFoundError`，原因藏在异常链里 | 按异常类型 catch 的代码要改 |
| 244 | `con.execute(sql).to_arrow_table()` | DuckDB 会警告「多拷一份」；**时间上哪条路快取决于文件的行组数**（1 行组：execute 快 1.19×；8 行组：sql 快 1.28×） | —— | 警告讲的是**内存**不是时间；两边的结果完全一样，别照着警告改代码 |
| 245 | `rank()` 的并列口径 | 按**排序键整体**数名次：`ORDER BY x, ord` 里 `(x, ord)` 是一个键，并列打破后**不算并列** | 按**被排名的值**数名次：值相同就并列同名次 | 排序键**只有一列**时两边一致；加了唯一 tiebreaker 就分叉 —— 最常见的做法恰好会踩上 |
| 246 | 生成列 | `GENERATED ALWAYS AS (...)`，引擎强制：插入不给值、更新自动重算 | ❌ 没有，只能 `with_columns` 自己算 | 不变量由谁负责：DuckDB 引擎保证，Polars 靠自觉（改基列派生列不跟着变，也不报错） |
| 247 | 生成列存不存 | **不存**，`PRAGMA storage_info` 里连一个 segment 都没有，读时现算 | 存不存由你决定 | 省空间、花 CPU —— 但实测多出来的是**每次查询的固定开销**（零点几毫秒），不是「每行多算一遍」 |
| 248 | 生成列上的约束 | `CREATE INDEX` 允许，`ALTER COLUMN … SET NOT NULL` → `BinderException: Binder Error: Unsupported constraint for generated column!` | —— | 生成列不是普通列，别按普通列加约束 |
| 249 | 注释（`COMMENT ON`） | 表 / 列 / 视图 / 索引都能挂，**schema 和库挂不上**（引擎回 not implemented） | ❌ 没有 | 注释是**可查询的元数据**（`duckdb_tables().comment`），Polars 没有 catalog 可查 |
| 250 | 注释的持久性 | **写进 .duckdb 文件**，重开连接还在 | 没有这层 | 数据字典写在库里比维护一张文档表可靠 |
| 251 | 临时表 | `CREATE TEMP TABLE`：住在 `temp` 库、**不落盘**、别的连接看不见 | 最接近的是 `pl.SQLContext` 里的表（跟着那个 Python 对象活） | 中间结果用临时表；Polars 侧就写成个 Python 变量 |
| 252 | 表函数（`FROM` 位置） | `FROM range(3)` / `generate_series` / `unnest` / `glob` / `read_csv` / `duckdb_tables()` 等，输入零行直接产出一张表 | 有对应函数（`pl.int_range` / `explode` / `scan_csv`），但**不能出现在 FROM 位置** | DuckDB 的表函数能进 FROM、能被规划器当成一张表；Polars 侧是表达式 |
| 253 | `CALL` | 有：`CALL range(3)` / `CALL pragma_version()`；不存在时报 **CatalogException**（表函数不存在），不是语法错误 | ❌ 没有 `CALL` 这个语句 | `CALL` 和 `FROM` 是同一个函数的两种位置，走的是同一条 catalog 解析路 |
| 254 | Polars 的 SQL | —— | `pl.SQLContext` 里 `create table` 是**真建表**；全局 `pl.sql()` **每次都是新上下文**（建完就丢） | 想让表活下来必须自己攥着 `SQLContext`；`pl.sql()` 只当「跑个 SELECT」用 |
| 255 | SQL 方言 | 完整方言 | 小得多，但**2.2 补了一大块**：DML、视图、宏、查询参数、COPY、PIVOT、窗口 frame 偏移都有了；`current_setting` 不支持、`pragma` 不认、`MERGE INTO` / `ALTER TABLE` / 事务 / `RETURNING` / `ON CONFLICT` 都没有 | 「Polars 支持 SQL」在 2.2 之后不再是「只能跑 SELECT」，但**改表那部分是「无约束、无事务」的** |
| 256 | 配置的作用域 | **连接级**：`SET threads=2` 只影响这个连接（另一个连接还是默认值），`RESET` 能还原 | **进程级**：环境变量，整个进程共享 | 一个进程要跑多套配置 → DuckDB 开两个连接，Polars 只能起两个进程 |
| 257 | 配置什么时候能改 | 运行时随时改 | **只能启动时**（运行中改 `os.environ` 对 `pl.thread_pool_size()` 纹丝不动） | Polars 这条要写进部署脚本 —— 改完得重启进程 |
| 258 | 配置能不能读回 | 能：`current_setting()` 能读，`duckdb_settings()` 能列全部 **167 个** | 只有 `pl.thread_pool_size()`；`pl.Config` 的 25 个 setter 全是**表格打印格式**，跟执行无关 | Polars 没有「读回当前配置」这个概念 |
| 259 | 设置值的校验 | 不认识的名字报 CatalogException；但**上界不校验** —— `threads=999` 照单全收 | —— | 别指望引擎替你拦下离谱的值 |
| 260 | 是不是列式 | **是**：表按行组切（本机实测 122,880 行一组），每个行组里每列各有自己的段、自己的压缩算法 | **也是**：Arrow 列块（内存）/ Parquet 列块（磁盘） | 「列式」**不是** DuckDB 对 Polars 的差异点 —— 差异在**格式** |
| 261 | 一列一个文件 | ❌ 一个文件里装着所有列，按行组分段 | ❌ 一个文件里装着所有列，按列块分段 | 「列式」说的是**文件内部的排布**，不是「一个列一个文件」 |
| 262 | 读一列的代价 | 跟表宽基本无关（读四列只比读一列多一倍多，不是四倍） | 同样跟表宽基本无关 | 真正决定差多少的是**行存 vs 列存**：同一份数据存成 CSV，取一列要多花两个数量级 |
| 263 | 压缩粒度 | **按列**（常量列几乎不占地方：本机实测 Parquet 里只多 397 字节） | **按列**（Parquet 字典编码） | 两边都按列压 —— 行式存储做不到这个 |
| 264 | 自带存储格式 | 有：`.duckdb` 文件（行组 + 自有压缩 + 原地更新） | 没有原生格式，原生是 Parquet / Arrow IPC | 要写又要改 → 用 `.duckdb`；一次性导出、给别的系统读 → Parquet |
| 265 | 原地更新 | 有（按行组重写） | 没有，只能重写文件 | Polars 侧的「更新」就是「重新写一遍」 |
| 266 | 读 parquet 的口径 | 冷进程 **128.3 ms** / 热进程 **103.7 ms** | 冷进程 **67.5 ms** / 热进程 **22.7 ms** | 同一个文件换个 reader 能差 4.6 倍；**报数字必须带口径**（冷热进程、整表还是单列、哪个物化端点） |
| 267 | 「读 parquet 慢」慢在哪 | 扫描只占 **32%**，七成在「收集结果 + 转 Arrow」 | —— | DuckDB 的 reader 不慢，是**产物管道**长 |
| 268 | 读 parquet 的并行粒度 | parquet 扫描**按行组并行** —— 1 个行组的文件用不上，线程数 1→8 扫描时间不变（53.0 → 51.4 ms）；拆成 8 个行组后快 **2.2×** | 行组级并行，拆成 8 个行组后快 **1.3×** | **行组数是选 reader 之前必须看的第一个数** |
| 269 | Arrow 的「版本」有几层 | 发行版 / 磁盘格式版本（文件外层**永远 V5**，消息版本 V1~V5 可选、**向后兼容**） / ABI | —— | 别把发行版当 ABI：pyarrow 26 / polars 2.2 / duckdb 2.0 版本差很远照样互通 |
| 270 | ABI 里有没有版本号 | —— | —— | **没有**：`ArrowSchema` / `ArrowArray` 里只有布局 + `release` 回调；共享靠的是**约定**（布局标准化 + 所有权回调 + `__arrow_c_stream__` 入口），不靠版本协商 |
| 271 | 零拷贝是不是整个表的性质 | 过 DuckDB **一律要拷**（Arrow 是它的输入/输出格式，不是内部表示） | 定宽列过 polars **地址不变**（连续两次导出还是同一块）；字符串列**每次导出都重建缓冲区** | **零拷贝是列的性质**：定宽列成立、变宽列不成立 |
| 272 | 跨框架的类型会不会断 | —— | pyarrow 26 的 decimal256 / run_end_encoded / list_view，polars 2.2 **直接不认**（decimal256 是 Rust panic，`except Exception` 接不住）；`string`/`list`/`map`/`dictionary` 被**改型** | 数据一个字节不差，**schema 变了**；跨框架传数据前先在两边各读一遍 |
| 273 | 三个框架的「性格」 | duckdb 2.0 **最宽**：12 种类型接住 11 种（只有 decimal256 报 `NotImplementedException`），但会**偷偷改型** | polars 2.2 **最严**：3 种硬断、5 种改型；pyarrow 是参考实现，什么都原样 | **改型只动 schema，不动数据**；但 duckdb 是**语义层面**的改型（字典被解开、run-end-encoded 被解码），原始编码拿不回来 |
| 274 | Arrow IPC 文件谁读得了 | duckdb 2.0.1 **读不了也写不了** —— `duckdb_extensions()` 的 32 项里**压根没有 `arrow`**（不是「没装」，是「没这一项」） | `pl.read_ipc` ✅ / `pl.DataFrame.write_ipc` ✅ | 不是「版本太老」，是**没有这个 reader**；格式本身 pyarrow ↔ polars 互相读得动 |
| 275 | polars 能不能直接吃 DuckDB 的 relation | `rel` 有 `__arrow_c_stream__` ✅（没有 `__arrow_c_array__`） | `pl.from_arrow(rel)` **不报错，但静默给错形状** —— 给你一列 struct 的 Series（shape `(3,)` 而不是 `(3, 2)`） | 必须先 `.to_arrow_table()`；同一个 stream 换 pyarrow 读出来是对的（3 行 2 列） |
| 276 | 「过滤下推」是不是同一件事 | **分两层**：计划层面（`Filters:` 塞进扫描节点）≠ 统计层面（reader 跳行组）—— `id < 100` → 1/8 行组、读盘 7.7%；`(id % 2) = 0` → 计划里照样有 `Filters:`，但 8/8 行组一个没剪 | **也剪**（实测出来的）：`use_statistics=True` 跳过 7/8 个行组，`False` 一个都不跳 —— 不靠 IO 计数器，靠「把行组弄坏看报不报错」 | **别把「计划里写着 Filters」当成「reader 跳过了数据」**；csv / json 在 DuckDB 里过滤是独立的 `FILTER` 节点，整个文件照读 |
| 277 | 「reader 跳没跳过那个行组」能不能测 | 能 —— 关掉 `filter_pushdown`，探针立刻从「跳过」翻成「报错」 | 能 —— `use_statistics=False`，探针从「跳过」翻成「报错」 | **把行组的数据页弄坏**，看报不报错：跳过就不报错，读了必报错。三个引擎同一把尺子 |
| 278 | 「一条语句同时改插删」有没有对应物 | `MERGE INTO`：`WHEN MATCHED` / `WHEN NOT MATCHED` / `WHEN NOT MATCHED BY SOURCE` + `RETURNING` | `DataFrame.update(how='full')` ≈ 更新 + 插入；**删除、条件分支、RETURNING 都没有** | 手工拼：`update` + `anti join` + `concat` —— 结果能对齐，原子性对不齐 |
| 279 | 源里有重复键 | **更新分支报错**（不能影响同一目标行两次）；**插入分支不查重** —— 插两行也不报错 | 静默把目标行**复制成两行** | DuckDB 靠主键约束兜底；Polars 侧得自己先 `unique()` |
| 280 | 合并的键是 NULL | NULL = NULL 不是 TRUE → 算「没匹配」→ 插进去 → 目标表出现两行 id=NULL | 结果**一致**；但键列全是 NULL 时 dtype 推断成 `Null`，join 直接 `SchemaError`（报的是**类型错**，不是「键不能是 NULL」） | 两边语义一致；Polars 侧先把 dtype 统一 |
| 281 | 合并是不是原子的 | 一条语句 —— 事务里 `ROLLBACK` 撤得干干净净 | 三步操作，中间失败停在半路；而且**没有事务**这个概念 | 要原子性得自己写临时文件再原子替换（那是另一回事） |
| 282 | 同一批时间戳分桶，两边一样吗 | 默认参数下**逐桶完全一致** —— `time_bucket(INTERVAL 1 MINUTE, t)` ↔ `group_by_dynamic(every='1m', period='1m')` | 默认参数一致，但多四个旋钮：`closed` / `label` / `every` / `period` | 默认值别依赖 —— **把参数钉死**（`closed='left'`, `label='left'`, `every=period`） |
| 283 | 改一个旋钮会怎样 | 没有旋钮：`time_bucket` 只有一种语义 | `closed='both'` 总量 15→26（边界行算两遍）；`closed='none'` 总量 15→4（**丢 4 行**，桶也从 4 个变成 2 个） | 静默改数，不报错 —— **看表格看不出来少了行** |
| 284 | `every` 和 `period` 分别是什么 | 没有这两个旋钮 | `every` = **步长**，`period` = **宽度**（官方 docstring）：步长>宽度留空档（丢行），宽度>步长重叠（重复计） | 「重叠窗口」在 DuckDB 侧没有一一对应的写法；且方向相反 —— Polars 向前看，DuckDB 的 RANGE frame 向后看 |
| 285 | 按时间列做滚动窗口 | 窗口函数 RANGE frame 能做 | `rolling_mean` **没有 `by=`** —— 按时间列滚动没有直接对应物；且默认 `min_samples=window_size`，开头几行给 NULL，DuckDB 给的是部分窗口的平均值 | 对齐要显式写 `min_samples=1` |
| 286 | 指数加权移动平均 | **没有 `ewm_mean`**（Catalog Error），得自己写递归 CTE | `ewm_mean(alpha=…)` | 一边倒的能力差：Polars 有、DuckDB 没有 |
| 287 | 「看起来一样」的字符串是不是同一个 | 不是 —— 两边都按字节比 | 不是 —— 两边都按字节比 | 预组合 `é`(U+00E9) 和分解形 `e`+U+0301 是**两个键**：去重多一个、join 漏一半 |
| 288 | 规范化函数有几种 | **只有 `nfc_normalize`**（NFD / NFKC / NFKD 全是 Catalog Error） | `str.normalize('NFC'/'NFD'/'NFKC'/'NFKD')` 四种全有 | **NFC 是唯一的公共路径** —— 实测 14 个样本逐样本一致 |
| 289 | 兼容性分解（①→1、ﬁ→fi、Ⅻ→XII） | **补不了** —— 没有 `nfkc_normalize` | NFKC / NFKD 都能做 | `①` 和 `1` 在 DuckDB 侧永远是两个键；要对齐只能进 DuckDB 之前先在 Python 侧规范化 |
| 290 | `strip_accents` 是不是 NFKD | 不是 —— 它是**拉丁重音剥离器**：é→e、ğ→g 会动，**ı/ø/ß/ﬁ/①/Ⅻ 原样不动** | 没有 `strip_accents`，只能 `NFKD` + 去组合标记凑 | 10 个样本里两边只有 7 个结果一样 —— 当去重键，两边的键集合不同 |
| 291 | 「一个字」是几个（grapheme） | **有**：`length_grapheme` / `left_grapheme` / `right_grapheme` / `substring_grapheme` | **一个都没有** —— `str` 命名空间 48 个方法，没有一个带 grapheme | 家庭 emoji = 1 个字但 7 个码点；「取前 N 个字」在 Polars 侧做不到 |
| 292 | 大小写映射会不会改长度 | `upper('ß')` = `ẞ`（1 个字符，**简单映射**） | `to_uppercase('ß')` = `SS`（2 个字符，**完整映射**） | 拿 `upper(x)` 当去重键，两边结果不一样；Polars 另有 `to_titlecase`，DuckDB 一个 titlecase 函数都没有 |
| 293 | 时间滑窗的左端点算不算 | `RANGE BETWEEN INTERVAL n DAY PRECEDING` 是**闭区间** `[t-Δ, t]` | `rolling_*_by` 默认 `closed='right'` = 左开 `(t-Δ, t]` | 差一行而且不报错；Polars 加 `closed="both"` 才跟 DuckDB 一致 |
| 294 | 能不能把窗口里的某些行踢掉 | `EXCLUDE CURRENT ROW / GROUP / TIES / NO OTHERS` 四种全有 | **没有** EXCLUDE，得自己 group_by + join 减 | EXCLUDE 不能挂在命名窗口后面（Parser Error）；Polars 侧能拼出来，多一次聚合 + 一次 join |
| 295 | 窗口宽度能不能每行不一样 | **能**：偏移可以引用列（`ROWS BETWEEN w PRECEDING AND CURRENT ROW`） | `rolling_*(window_size)` 的 size 必须是标量（传 Expr 直接 TypeError） | 每行一个宽度得自己用前缀和 + 索引 gather 拼 |
| 296 | 小数能不能当窗口宽度 | 能跑，但取整跟**列的类型**走：DOUBLE 五成双、DECIMAL 逢五远离零 | —— | 同一个 2.5 写成 DOUBLE 列和 DECIMAL 列差一行，都不报错；先 CAST 成 INTEGER 才没歧义 |
| 297 | 相似度函数按字节还是按字符 | **2.0.1 改成按字符**（2.0.0 是按 UTF-8 字节） | 没有内置函数；手写的**按字符**实现 | **静默变更**：同一个 `levenshtein <= 2`，两版判出的集合不同（中文上 2.0.0 命中 3 条、2.0.1 命中 5 条）；升级前后必须拿真实数据重跑对账 |
| 298 | MERGE 遇到源里有重复键 | **2.0.1 不再报错**（2.0.0 报 `InvalidInputException`），只让其中一行生效，**哪一行生效没有可依赖的规则** | 静默把目标行复制成两行（行数 +1） | DuckDB 2.0.1 这条保护没了 → **源必须唯一得自己保证**（先 `DISTINCT ON` / `GROUP BY`）；Polars 那边是脏数据，不是对账问题 |
| 299 | `epoch_us(TIMESTAMP_NS)` 怎么取整 | **2.0.1 截断**（2.0.0 跟着 cast 一起四舍五入），而 `::TIMESTAMP` 的 cast 还是四舍五入 | `dt.cast(pl.Datetime("us"))` 是截断 | 同一个瞬间两条路差 1 微秒；要跟老结果对齐，先想清楚走哪条 |
| 300 | `epoch_ms` 能吃哪些时间类型 | **2.0.1 上非微秒的类型（NS / MS / S）直接抛 `ConversionException`**（2.0.0 都能算）—— 一条回归 | `dt.epoch("ms")` 各精度都能算 | 先 cast 成 `TIMESTAMP`，或改用 `epoch_us` / `epoch_ns` |
| 301 | `TIMESTAMPTZ` 取成 Python 对象 | **2.0.1 用标准库 `zoneinfo`**（2.0.0 要装 `pytz`，否则报 `Required module 'pytz' failed to import`） | 标准库 `zoneinfo` | 2.0.1 少一个依赖；走 Arrow 那条路两个版本都不需要 |
| 302 | 浮点补偿求和（`fsum` / `sumKahan`） | **2.0.1 才真的补偿**（2.0.0 给的是朴素 `SUM` 的结果）；`SUM(DOUBLE)` 至今还是朴素累加 | 没有内置的，只有 `sum()` | 想精确就别拿 `SUM(DOUBLE)`；2.0.0 上「DuckDB 浮点求和不准」这句话只对 `SUM(DOUBLE)` 成立 |
| 303 | 同一个浮点查询连跑两遍 | **2.0.1 上并行聚合的归约次序固定了**（2.0.0 连跑会给出好几个末位，`SET threads=1` 才稳） | `group_by` 的**输出行顺序**不保证，末位会飘 | 对账一律用容差（`rtol=1e-9`），别用精确相等 —— 连自己跟自己都对不上 |
| 304 | 量词能不能吃数组 | **2.0.1 支持 `ARRAY(SELECT …)`**（2.0.0 是 `Binder Error`）；`ARRAY[…]` 字面量两版都行 | `is_in` 只回答「在不在」，不回答 UNKNOWN | 三值逻辑对数组和子查询一视同仁（带 NULL 就是 UNKNOWN） |
| 305 | `str.find` 找子串给的是字节还是字符 | `strpos('订单1','1')` → **3**（第几个**字符**，1 起数） | **2.2 起给字符偏移**（2.1 给的是字节偏移 6） | 口径对齐了（只差 1 起 / 0 起）—— 但**从 2.1 升上来的代码必须重查**：拿旧的字节偏移去切 UTF-8 会切出半个汉字 |
| 306 | `mean()` / `median()` 遇到非数值列 | `AVG(VARCHAR)` → `Binder Error: No function matches the given name and argument types 'avg(VARCHAR)'` | **2.2 起抛 `InvalidOperationError`**（2.1 静默给 `None`） | 「空」和「不能算」现在分得清了；想保留旧行为得自己兜 |
| 307 | SQL 里字符串函数的返回类型 | `length()` → BIGINT | **2.2 起 Int64**（2.1 是 UInt32） | 对齐了 —— UInt32 窄，量大了会溢出 |
| 308 | 传列当标量参数时报什么错 | —— | **2.2 起是 `ShapeError`**（2.1 是 `ComputeError`） | 只写 `except ComputeError:` 会漏接；改成 `except PolarsError` |
| 309 | `from_dicts` 遇到多出来的键 | —— | **2.2 起抛 `ComputeError: extra key in dict 1: "b"`**（2.1 静默丢掉那个键）—— 只在 `infer_schema_length` **小于行数**时触发，用默认值两版一样 | 显式给 schema，或先把键统一 |
| 310 | Polars 的 SQL 方言能改表 | `INSERT` / `UPDATE` / `DELETE` 齐全，带约束和事务 | **2.2 起 SQLContext 里有 DML**（2.1 是 `statement type is not supported`） | 但**没有约束、没有事务** —— 见下一条 |
| 311 | SQL 里插重复主键 | `Constraint Error: Duplicate key "id: 1" violates primary key constraint.` | **Polars 2.2 静默插进去**：`create table pk (id integer primary key)` 照收不误，插两遍 id=1 得到 2 行 | 主键 / unique / not null 在 Polars 的 SQL 里**只是语法、不生效** |
| 312 | Polars 的 SQL 方言能建视图和宏 | `CREATE VIEW` / `CREATE MACRO`，catalog 级、跨连接持久 | **2.2 起 SQLContext 里有**（2.1 是 `statement type is not supported`） | 但**只在那个 context 里** —— 换个 context 就是 `relation 'v' was not found` |
| 313 | 窗口 frame 带偏移 | ROWS / RANGE / GROUPS 全支持，数字偏移和 INTERVAL 都行 | **2.2 起 RANGE 带数字偏移支持**（2.1：`sum with window frame 'RANGE BETWEEN 1 PRECEDING AND CURRENT ROW' is not supported`） | 16 条 frame 实测 **12 条两边逐值一致**；**ROWS 带 FOLLOWING、GROUPS 带偏移、RANGE 带 INTERVAL 仍不行** |
| 314 | PIVOT / UNPIVOT | `PIVOT (...) ON ... USING ...`，也有 `UNPIVOT` | **2.2 起有 `PIVOT(sum(v) FOR g IN ('a','b'))`**（2.1 是 `not yet implemented`） | 写法不一样：Polars 只认 DuckDB 那种窄写法，SQL 标准那种 `PIVOT (...) ON ...` 两边都不认；**UNPIVOT 2.2 仍报错** |
| 315 | 正则函数 | `regexp_substr` / `regexp_matches` / `regexp_replace` 都有 | **2.2 起 `regexp_substr` / `regexp_matches` 有了**（2.1：`unsupported function 'regexp_substr'`） | 函数名对上了，**语义还没逐条对过账** |
| 316 | 分位数 | `percentile_cont` / `percentile_disc` | **2.2 起有了**（2.1：`unsupported function 'percentile_cont'`） | 0.5 分位两边都给 2.0，插值口径一致 |
| 317 | SQL 查询参数 | `?` 占位符 | **2.2 起 `$1` / `$name` + `params=`**（2.1 连 `params=` 这个参数都没有） | 占位符写法不同（`?` vs `$1`） |
| 318 | SQL 的连接方式 | `JOIN ... ON` / `POSITIONAL JOIN` / `LATERAL` | **2.2 起 POSITIONAL JOIN 和 LATERAL 都有了**（2.1：`unsupported SQL join constraint` / `` `LATERAL` clause is not supported ``） | 2.2 的 LATERAL 要显式给别名（`lateral (...) as b`） |
| 319 | `UNNEST ... WITH ORDINALITY` | 有 | **2.2 起有了**（2.1：`UNNEST table alias requires 1 column name, found 2`） | 别名要给两个列名 |
| 320 | Polars 的 SQL 还差什么 | 事务 / `MERGE` / `ALTER` / `RETURNING` / `ON CONFLICT` / `UPDATE ... FROM` 都有 | **2.2 起逐条报错**：`BEGIN` → `` `BEGIN` is not supported: there are no transactions, and each statement applies as it runs `` | DuckDB 的 DML 能当事务型库用，Polars 的不能 |
| 321 | 多维聚合（ROLLUP / CUBE / GROUPING SETS / GROUPING()） | 全都有 | **Polars 的 SQL 方言里一直都有**（2.1 就有）；**DataFrame API 里没有** | 用 SQLContext 写得出来，写 DataFrame 就得手搓 —— 这条**不是** 2.2 的新功能 |
| 322 | `COPY TO` / `COPY FROM` | 都有 | **2.2 起 `COPY TO` 有了**；`COPY FROM` 能跑但会撞类型推断 | 文件读取的开关是 `SQLContext(allow_file_reads=False)` |
| 323 | 新 Python API | —— | **2.2 起有**：`pl.scan_database` / `pl.date_diff` / `str.from_code_point` / `Expr.x_log_y` / `str.replace` 逐行模式 | `str.replace` 逐行模式 2.1 直接报 `dynamic pattern length in 'str.replace' expressions is not supported yet` |

> 第 6 条的坑：`con.execute(sql)` 在 2.0 里返回的是连接对象而不是结果，`.arrow()` 已经不存在；退而用 `con.execute(sql).to_arrow_table()` 会警告 "makes an extra copy of the rows" —— 那份拷贝是**内存**代价；**时间**上哪条路快取决于文件的行组数（本项目这份 1 行组的 fixture 上，反而是 `execute()` 快 1.19×），所以别照着警告改代码。

第 8~10 条在这三节里展开：[`方言差异专场`](09-interop-and-arrow.md)、[`流式处理与内存`](01-execution-and-memory.md)、[`自定义函数（UDF）`](09-interop-and-arrow.md)；
第 11~14 条在 [`ASOF JOIN（时间序列 join）`](05-joins-and-windows.md)、第 15~17 条在 [`JSON 与嵌套类型`](08-structured-data.md)、第 18~20 条在 [`索引与点查`](07-file-formats.md) 里展开；
第 21~25 条在 [`NULL 与三值逻辑`](02-types-and-numbers.md)、第 26~27 条在 [`金额与 Decimal`](02-types-and-numbers.md)、第 28~29 条在 [`JOIN 全景`](05-joins-and-windows.md)、
第 30~33 条在 [`写入路径与事务`](06-write-and-objects.md)、第 34~36 条在 [`CSV 读写与往返保真`](07-file-formats.md)、第 37~41 条在 [`日期时间与时区`](03-time-and-text.md)、
第 42 条在 [`排序稳定性`](03-time-and-text.md)、第 43~47 条在 [`多文件与分区表`](07-file-formats.md)、第 48 条在 [`自定义函数（UDF）`](09-interop-and-arrow.md) 里展开。
第 49~83 条在 [`窗口函数`](05-joins-and-windows.md)、[`聚合函数语义`](04-query-semantics.md)、[`集合运算与去重`](04-query-semantics.md)、[`正则与字符串`](04-query-semantics.md)、[`增删改（DML）`](06-write-and-objects.md)、
[`Schema 演进`](06-write-and-objects.md)、[`时间轴与序列生成`](03-time-and-text.md)、[`近似计算 vs 精确`](04-query-semantics.md) 里展开；
第 84~90 条在 [`数值与算术边界`](02-types-and-numbers.md) 里展开；第 91~92 条在 [`多维聚合：GROUPING SETS / ROLLUP / CUBE`](08-structured-data.md)、
第 93~96 条在 [`透视与重塑：PIVOT / UNPIVOT`](08-structured-data.md)、第 97~99 条在 [`容错模式与坏数据`](08-structured-data.md) 里展开；
第 100~105 条在 [`嵌套类型：LIST / STRUCT / MAP`](08-structured-data.md)、第 106~110 条在 [`查询计划：EXPLAIN 与投影裁剪`](01-execution-and-memory.md)、
第 111~115 条在 [`采样与随机`](08-structured-data.md)、第 116~118 条在 [`约束与完整性`](06-write-and-objects.md)、
第 119~121 条在 [`存在性查询与半连接`](04-query-semantics.md)、第 122~124 条在 [`递归 CTE 与迭代计算`](05-joins-and-windows.md)、
第 125~129 条在 [`视图、宏与持久化对象`](06-write-and-objects.md)、第 130~134 条在 [`内存上限与落盘`](01-execution-and-memory.md) 里展开；
第 135~136 条在 [`类型系统全景对照`](02-types-and-numbers.md)、第 137~141 条在 [`ENUM / Categorical：三种枚举，三种脾气`](02-types-and-numbers.md)、
第 142~148 条在 [`BLOB / 二进制：字节、编码、base64`](02-types-and-numbers.md)、第 149~156 条在 [`UUID：原生类型 vs 自己模拟`](02-types-and-numbers.md) 里展开；
第 157~159 条在 [`量词与相关子查询：SQL 的一等公民`](04-query-semantics.md)、第 160~164 条在 `同一节的相关子查询 / LATERAL / UNNEST`、
第 165~169 条在 [`SQL 语法糖对照：八条糖逐条对账`](04-query-semantics.md)、第 170~171 条在 [`全文本搜索：DuckDB 有扩展，Polars 没有`](04-query-semantics.md)、
第 172~182 条在 [`时间戳与日期的边界`](03-time-and-text.md)、第 183~190 条在 [`排序规则与中文排序`](03-time-and-text.md) 里展开；
第 191~198 条在 [`数学函数语义：同一个 log()，两个底数`](02-types-and-numbers.md)、
第 199~200 条在 [`字符串相似度与编辑距离：DuckDB 有 8 个，Polars 有 0 个`](04-query-semantics.md)、
第 201~203 条在 [`Parquet 元数据内省与行组裁剪`](07-file-formats.md) 里展开；
第 204~214 条在 [`并发、锁与多进程访问：DuckDB 拒绝，Polars 不设防`](01-execution-and-memory.md)、
第 215~226 条在 [`ATTACH 与 catalog 内省：DuckDB 有「库」，Polars 只有「文件」`](01-execution-and-memory.md) 里展开；
第 227~235 条在 [`排名函数全家桶：DuckDB 有 9 个，Polars 直接对齐 4 个`](05-joins-and-windows.md) 里展开、
第 236~244 条在 [`结果物化方式的代价：把数据拿出引擎的几条通道`](09-interop-and-arrow.md) 里展开；
第 245 条（rank 的并列口径）在 [`窗口函数`](05-joins-and-windows.md) 和 [`排名函数全家桶`](05-joins-and-windows.md) 两节里都展开，
第 246~251 条（生成列 / 注释 / 临时表）在 [`数据库对象：生成列、注释、临时表`](06-write-and-objects.md) 里、
第 252~255 条（表函数 / CALL / Polars 的 SQL）在 [`调引擎与改配置：表函数、CALL、会话设置`](06-write-and-objects.md) 里、
第 256~259 条（配置的作用域 / 时机 / 读回 / 校验）同样在 [`调引擎与改配置`](06-write-and-objects.md) 里展开；
第 260~265 条（列式 / 一列一个文件 / 读一列的代价 / 压缩粒度 / 自带存储格式 / 原地更新）
在 [`列式存储：行组里按列分段`](01-execution-and-memory.md) 里展开；
第 266~268 条（读 parquet 的口径 / 「读慢」慢在哪 / 并行粒度）在
[`读 parquet 到底谁快：四个 reader 的口径对照`](07-file-formats.md) 里展开。
第 269~275 条（Arrow 的三层版本 / ABI 里没有版本号 / 零拷贝是列的性质 / 类型会断会改 /
三个框架三种性格 / Arrow IPC 文件的互通范围 / polars 吃 DuckDB relation 的坑）在
[`Arrow 的三层版本，和「零拷贝」到底在哪儿断`](09-interop-and-arrow.md) 里展开；
第 276~277 条（过滤下推的计划层面 vs 统计层面 / 「跳没跳过」能不能测）在
[`查询计划：EXPLAIN 与投影裁剪`](01-execution-and-memory.md) 和 [`行组裁剪的探针`](07-file-formats.md) 里展开；
第 278~281 条（一条语句改插删 / 重复键 / NULL 键 / 原子性）在
[`MERGE INTO：一条语句里的改、插、删`](06-write-and-objects.md) 里展开；
第 282~286 条（分桶默认值 / 旋钮静默改数 / every 与 period / 按时间列滚动 / 指数加权移动平均）在
[`时间分桶：同一批时间戳，两边怎么切`](03-time-and-text.md) 里展开；
第 287~292 条（规范等价性 / 规范化函数 / 兼容性分解 / strip_accents / grapheme / 大小写映射改长度）在
[`Unicode 文本：肉眼一样，字节可以不一样`](03-time-and-text.md) 里展开；
第 293~296 条（时间滑窗的左端点 / EXCLUDE / 每行一个窗口宽度 / 小数窗口宽度）在
[`窗口函数`](05-joins-and-windows.md) 里展开；
第 297~304 条（2.0.1 的八条变更：相似度函数的粒度 / MERGE 的重复键 / epoch_us 的取整 /
epoch_ms 的回归 / pytz 依赖 / fsum 补偿 / 并行聚合确定性 / 量词吃数组）分别在
`字符串相似度与编辑距离`、`MERGE INTO`、[`日期时间与时区`](03-time-and-text.md)、[`金额与 Decimal`](02-types-and-numbers.md)、
[`量词与相关子查询`](04-query-semantics.md) 里展开。
第 305~323 条（Polars 2.2 的十九条变更：`str.find` 的偏移 / `mean`·`median` 的类型 /
SQL 字符串函数的类型 / 标量参数的报错类型 / `from_dicts` 的严格性 / SQL 的 DML /
主键不生效 / 视图与宏 / 窗口 frame 偏移 / PIVOT / 正则函数 / 分位数 / 查询参数 /
POSITIONAL JOIN 与 LATERAL / UNNEST WITH ORDINALITY / 还差什么 / 多维聚合 / COPY /
新 Python API）分别在
[`正则与字符串`](04-query-semantics.md)、[`聚合函数语义`](04-query-semantics.md)、[`增删改（DML）`](06-write-and-objects.md)、[`约束与完整性`](06-write-and-objects.md)、
[`视图、宏与持久化对象`](06-write-and-objects.md)、[`窗口函数`](05-joins-and-windows.md)、`透视与重塑`、`量词与相关子查询`、
[`多维聚合`](08-structured-data.md)、[`调引擎与改配置`](06-write-and-objects.md) 里展开；
第 305~323 条里凡是跟「Polars 自带的 SQL」有关的，
都在 [`调引擎与改配置`](06-write-and-objects.md) 的 §3「Polars 自带的 SQL」里有一张**逐条实测的总表**
（Polars 2.1 / Polars 2.2 / DuckDB 三列并排，报错原文照抄）。

两边都能把过滤和投影下推到 Parquet 扫描，用 `--explain` 可以直接看到：

- DuckDB：`Table Scan → Filters: (order_ts >= …) AND NOT is_returned`，且 Hash Join 会生成 `Dynamic Filters` 反向优化扫描
- Polars：`Parquet SCAN → SELECTION: (col("is_returned").not() & (…))`，投影从 10 列裁到 7 列
