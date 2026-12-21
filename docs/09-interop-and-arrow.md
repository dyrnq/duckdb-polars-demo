# 互操作、物化与 Arrow

收录：互操作：两个引擎能通用到什么程度 · 方言差异专场 · 自定义函数（UDF） · 结果物化方式的代价：把数据拿出引擎的几条通道 · Arrow 的三层版本，和「零拷贝」到底在哪儿断。完整索引见 [README](../README.md)。

## 互操作：两个引擎能通用到什么程度

`uv run python src/interop.py` 把这件事拆成 6 步跑一遍。结论：

| 层面 | 通用的部分 | 不通用的部分 |
| --- | --- | --- |
| 磁盘格式 | Parquet / CSV / JSON —— 两边都能读 | **Arrow IPC 只有一边能读**：Polars 有 `pl.read_ipc`，DuckDB 2.0.1 **读不了也写不了**（`SELECT * FROM 'x.arrow'` 报 `No extension found`；`COPY … (FORMAT arrow)` 报 `Copy Function with name arrow does not exist`）—— 不是「没装扩展」，是 `duckdb_extensions()` 的 32 项里**压根没有 `arrow`**；`demo.duckdb` 也只有 DuckDB 能开 |
| 内存格式 | **Arrow** —— Polars 的内部模型就是 Arrow，DuckDB 的结果集能直接物化成 Arrow Table | 无 |
| 引擎私有对象 | 能互相转换：DuckDB→Arrow→Polars，Polars→`con.register()`→DuckDB 表 | 直接用 SQL 查对方的 DataFrame 需要 DuckDB 的 `polars` 扩展（联网下载，本项目默认不装） |

实测要点：

- 两个引擎读同一个 `data/orders.parquet`，schema 一致、`equals()` 为 True —— 这是「比谁快」能站得住脚的前提
- DuckDB → Arrow → Polars 转换后，**Arrow 底层 buffer 地址不变**（脚本里直接比对了地址），没有 Python 层的行拷贝 —— 准确说是**那一列**（`revenue`，float64）地址不变；字符串列过 polars 会重建缓冲区，详见 `Arrow 的三层版本，和「零拷贝」到底在哪儿断`
- 接力流水线成立：DuckDB 做谓词下推 + 并行聚合 → Arrow → Polars 算窗口函数收尾，结果与纯 DuckDB、纯 Polars 三者逐值一致 ✅

```python
# 两个方向都成立
pl.from_arrow(con.sql("SELECT ...").to_arrow_table())  # DuckDB -> Polars
con.register("t", polars_df)  # Polars -> DuckDB
```

> `.to_arrow_table()` 那一步**不能省**：直接 `pl.from_arrow(con.sql("SELECT ..."))`
> 不报错，但给的是一列 struct 的 Series（shape `(3,)` 而不是 `(3, 2)`）——
> 实测见 `Arrow 的三层版本，和「零拷贝」到底在哪儿断`。
> （duckdb 2.0.0 上这条还会顺带漏 nanobind 引用，2.0.1 修好了；形状那条两版都一样。）

但**格式通用 ≠ 语义通用**：默认类型和名次规则仍要显式对齐（见[语义差异总表](10-semantic-differences.md)第 2、3、7 条）。选型时的实用结论是：想让两个引擎都能碰的数据存 Parquet 最安全；引擎私有的 `.duckdb` 一旦落盘就把引擎锁死了。

## 方言差异专场

`uv run python src/dialect_demo.py` 用同一份 6 行小表（故意含 NULL 和 NaN），并排跑 8 个场景。
这些差异**不会报错**，只会静默地算错 —— 正是最容易踩的坑。

| # | 场景 | DuckDB | Polars | 对齐方式 |
| --- | --- | --- | --- | --- |
| 1 | NULL 排序位置 | 升序默认 NULLS **LAST** | 默认 NULLS **FIRST** | Polars `sort(nulls_last=True)` |
| 2 | NaN vs NULL | NaN 不是 NULL，且**污染 SUM** | 同左 | 两边都用 `isnan()` / `is_not_nan()` 过滤 |
| 3 | 日期截断单位 | `date_trunc('month', …)` | `dt.truncate('1mo')` | 单位名不同；`'1month'` 会报错，`'m'` 是**分钟**不是月 |
| 4 | 正则分组编号 | `regexp_extract(s, p, 1)` | `str.extract(p, 1)` | 编号口径一致（1 = 第一个括号组） |
| 5 | 透视表缺失组合 | 填 **NULL** | 填 **0**，且 NULL 类别会造出一个叫 `"null"` 的列 | Polars 侧 `fill_null(0)` |
| 6 | 按组取第一条 | `DISTINCT ON (region)` | 无等价语法 | `sort` + `unique(subset=, keep="first")` |
| 7 | 递归 CTE | `WITH RECURSIVE` 支持 | **不支持** | 只能用 `int_range` 展开，或做不到 |
| 8 | 改数据 | `UPDATE` / `DELETE` 原地改 | DataFrame API 无原地修改（2.2 起 SQL 方言有 DML，但**无约束、无事务**） | `with_columns` + `filter` 返回新表 |
| 9 | 窗口默认 frame | `ORDER BY x` 不带 frame 默认 RANGE | `cum_sum()` 是 ROWS 口径 | SQL 显式写 `ROWS BETWEEN …` |
| 10 | 集合运算里的 NULL | `EXCEPT`/`INTERSECT` 中 NULL 相等 | 无对应函数 | `join(..., nulls_equal=True)` |
| 11 | 序列端点 | `generate_series` 含 / `range` 不含 | `int_range` 不含 / `date_range` 含 | `int_range(1, 6)` |
| 12 | 正则切分的默认值 | `string_split` 字面量 | `str.split` 默认字面量 | Polars 显式 `literal=False` |
| 13 | 正则替换 | `regexp_replace` 默认只换第一个（`'g'` 全局） | `str.replace` 默认只换第一个（`replace_all` 全局） | 两边默认一致 |
| 14 | 字符串聚合顺序 | `string_agg` 无 ORDER BY 时不保证 | `implode()` 保证输入顺序 | DuckDB 加 `ORDER BY` |
| 15 | 整数求和 | BIGINT sum → HUGEINT | Int64 sum 溢出静默回绕 | 先转 Int128 / Decimal |
| 16 | 分位数插值 | `quantile_cont` = linear | `quantile()` 默认 nearest | `interpolation="linear"` |
| 17 | 近似 distinct | HLL | HLL | 误差方向不固定 |
| 18 | 多维小计 | `ROLLUP` / `CUBE` / `GROUPING SETS` | **DataFrame API 没有**（SQL 方言有，逐值对得上） | 两次 `group_by` + `concat` 手工拼 |
| 19 | 小计的占位 NULL | `GROUPING()` 可区分占位与真 NULL | **DataFrame API 没有**（SQL 方言有） | 自己加一列 `level` 标记 |
| 20 | PIVOT 的缺失组合 | 填 **NULL** | 填 **0**（`sum`） | 语义不同，`IS NOT NULL` 过滤结果不同 |
| 21 | PIVOT 的行序 | 不保证 | 保证 | DuckDB 侧 `ORDER BY` |
| 22 | UNPIVOT 的 NULL | 简化语法丢 / `INCLUDE NULLS` 留 | 全留 | DuckDB 侧用 `INCLUDE NULLS` |
| 23 | `ignore_errors` | 丢整行 | 坏字段置 NULL，行还在 | Polars 侧再丢一次空行 |
| 24 | 坏行记账 | `reject_errors` 表 | 没有 | —— |
| 25 | `NOT IN` 的 NULL | 右表有一个 NULL 就**返回空集** | `~is_in()` 正常返回 | 改成 `NOT EXISTS` |
| 26 | 约束 | PK / UNIQUE / NOT NULL / CHECK / FK **五种全支持** | **零个 assert API** | 自己用 `is_duplicated` 等原语拼 |
| 27 | 序列 | `CREATE SEQUENCE` + `nextval()` | 没有 | 手工维护 offset（一致性没引擎兜底） |
| 28 | 递归 | `WITH RECURSIVE` | 没有 | 逐层 join / `map_elements` |
| 29 | 命名持久对象 | 视图 / 宏 / 序列 / 触发器都是**数据库级** | **没有这个概念** | —— |
| 30 | 物化视图 | **没有** `CREATE MATERIALIZED VIEW` | 没有 | CTAS 或定时覆盖写 parquet |
| 31 | 内存上限 | `SET memory_limit='50MB'` | **没有** | 自己套 cgroup / 容器限额 |
| 32 | 默认采样 | **system（块采样）**，小表上非 0 即全 | reservoir，精确命中 | DuckDB 侧显式写 `reservoir` |
| 33 | 随机函数 | `random()`（**没有 `rand()`**） | **一个都没有** | 退回 numpy |
| 34 | lambda | 2.0 废弃 `x ->`，必须 `lambda x:` | 没有 lambda | 对应物是 `pl.element()` |
| 35 | EXPLAIN 默认给什么 | **物理计划** | **优化后**的算子树 | —— |
| 36 | 流式 collect | —— | `streaming=True` 在 2.0 **已移除** | `collect(engine="streaming")` |

第 2 条还有个细节：Polars 的 `is_nan()` 对 NULL 返回 `null`（不是 `false`），别拿它直接当条件用。

## 自定义函数（UDF）

`uv run python src/udf_demo.py` 用同一个自定义规则，两边各写几种，量「算这条规则」的代价（输入已物化，不含扫描 Parquet 的时间）。

实测（**100 万行** = 脚本默认数据量，本机，两组规则；
同一份代码连跑 5 遍，下面的数是每格取中位数，倍数按表里显示的数字算）：

| 引擎 | 写法 | 实现细节 | 轻量规则 | 计算密集规则 |
| --- | --- | --- | --- | --- |
| DuckDB | 原生 SQL | `CASE WHEN` | 13.3 ms | **11.8 ms** |
| DuckDB | Python UDF | `type='native'`（**逐行**） | 251.6 ms | 292.4 ms |
| DuckDB | Python UDF | `type='arrow'`（批）+ pyarrow.compute | 579.8 ms | 1328.1 ms |
| DuckDB | Python UDF | `type='arrow'`（批）+ **numpy** | 97.2 ms | 122.7 ms |
| Polars | 原生表达式 | `when/then` | **4.7 ms** | 42.6 ms |
| Polars | `map_batches` | 批内**逐行** Python | 169.0 ms | 273.6 ms |
| Polars | `map_batches` | 批内**向量化** | 4.6 ms | 45.8 ms |

七种写法结果逐值一致 ✅。同一份脚本连跑 5 遍，**每一行都有自己的抖动区间**：
DuckDB 原生 SQL 9~29 ms（相对波动最大，3.1×）、Polars 批内向量化 4.0~9.2 ms、
arrow UDF 两行 433~726 ms / 94~174 ms（绝对值飘得最厉害），
最稳的是 Polars 批内逐行 166~171 ms。**表里给的是中位数，单次数字别当真。**

五个反直觉的发现：

1. **同样叫「Python UDF」，两个引擎的默认粒度不一样。** DuckDB 的 `type='native'` 是**逐行**调用
   （每行跨一次 Python/C 边界），Polars 的 `map_batches` 拿到的**是整批**。
2. **DuckDB 的 arrow UDF 是批式接口，但函数体怎么写决定成败** —— 同一批数据，
   numpy 函数体比 pyarrow.compute 函数体快 **6.0×（轻量）~ 10.8×（计算密集）**。
   原因是 `pc.if_else` 在 ChunkedArray 上做标量广播很慢，
   numpy 走的是连续内存。
3. **批式接口不一定比逐行快。** 轻量规则下，用 pyarrow.compute 写的 arrow UDF（579.8 ms）
   甚至比逐行 UDF（251.6 ms）还慢 —— 慢 2.3 倍。
4. **「原生」的赢家随规则变。** 轻量规则 Polars 原生表达式更快（4.7 ms vs 13.3 ms），
   计算密集规则反过来 DuckDB 原生 SQL 更快（11.8 ms vs 42.6 ms）—— 原因见下一条。
5. **分支求值：两个引擎都是逐行短路，只算命中的那个分支。**
   先看计时。构造一条规则，每个分支里都塞一次 `power()`（脚本第 3 部分实测）：

   | 引擎 | 单分支 | 四分支 | 四分支 ÷ 单分支 |
   | --- | --- | --- | --- |
   | DuckDB `CASE WHEN` | 6.4 ms | 8.5 ms | 1.3× |
   | Polars `when/then` | 19.4 ms | 35.3 ms | 1.8× |

   **光看这个倍数判不出「算了几遍」** —— 固定开销会把倍数往 1 拉，
   而且倍数还随数据分布变（哪个分支命中的行多，代价就不一样）。
   所以直接问引擎：分支体到底算没算。
   探针的做法是**把布尔性质变成「报不报错」**：分支体写成 `cast(s AS INTEGER)`，
   而 `s` 里有一半是 `'abc'`（转整数必报错）—— 三组对照，报不报错就是答案：

   | 对照组 | DuckDB | Polars |
   | --- | --- | --- |
   | 条件一行都不命中 | 没报错 → **这个分支体没被算** | 没报错 → **这个分支体没被算** |
   | 条件命中那几行 | 报错了 → 分支体被算了 | 报错了 → 分支体被算了 |
   | 会报错的值在不命中的行上 | 没报错 → **这个分支体没被算** | 没报错 → **这个分支体没被算** |

   → **两个引擎都是逐行短路**（polars 2.1.0 和 2.2.0 实测一致）：
   一个分支的条件一行都不命中，整个分支都不算；命中的行只算自己那条分支。
   两个引擎选中的分支结果完全一致（脚本里跟 NumPy 逐行算的基准对过账，最大偏差 0.00e+00）。
   所以四分支比单分支贵的那点，差的是**每个分支的固定代价**
   （多一次条件判断、多一次拼装），**不是「算了几遍」的差别** —— 这也正是第 4 条的成因：
   Polars 的分支固定代价更高，分支多、每支的活重时，差距就显出来了。

   顺带一个例外：分支体**不是逐行的**时候（脚本里用的是 `cum_sum`），又是另一回事 ——
   选中行的值 `[1.0, 6.0, 15.0]` 等于**整列** cum_sum 的值，而不是命中行自己累加的
   `[1.0, 4.0, 9.0]`。也就是说这类表达式是**整列算完再按条件遮罩** ——
   累计/窗口本来就得看整列，跟 CASE 怎么选分支无关。

选型口诀：

- 规则能改写成原生表达式 —— **永远用原生**（比逐行 UDF 快一个量级）
- 只能用 Python 写 —— 用**批式**接口（DuckDB `type='arrow'` / Polars `map_batches`）
- DuckDB 的 arrow UDF，函数体优先用 **numpy**，别用 pyarrow.compute
- 批内别退回逐行 Python —— 那是把批式接口用废了

顺带一个类型坑：DuckDB 的 `CASE WHEN` 里 `100.0` 是 **DECIMAL 字面量**，整列会变成
`decimal[4,1]`，和 UDF 返回的 DOUBLE 对不上 —— 需要 `::DOUBLE` 对齐。

## 结果物化方式的代价：把数据拿出引擎的几条通道

`uv run python src/materialize_demo.py`

前面所有 demo 讲的都是**在引擎里算**。但 ETL 的最后一步总是同一个动作：**把结果交出去**。
这一步两边各有好几条通道，每条的代价能差一个数量级，**语义还不一样**。

### 1. 出口清单：两边各有哪些方法

DuckDB 有**两个**对象，各带一套出口：

```
con = duckdb.connect()  —— DB-API 连接
  fetch_df, fetch_df_chunk, fetchall, fetchdf, fetchmany, fetchnumpy,
  fetchone, to_arrow_reader, to_arrow_table

rel = con.sql(sql)      —— 关系对象（多几个 dict / Arrow 出口）
  fetch_arrow_reader, fetch_arrow_table, fetch_record_batch, fetchall, fetchdf,
  fetchnumpy, iter_rows, to_arrow_reader, to_arrow_table, to_dicts, to_table
```

Polars 只有一个对象 —— `DataFrame`：

```
iter_rows, rows, rows_by_key, to_arrow, to_dict, to_dicts, to_dummies,
to_init_repr, to_jax, to_numpy, to_pandas, to_series, to_struct, to_torch
```

**DuckDB 多了一层对象**，所以同一个引擎有两套出口，而且两套**不完全重叠** ——
关系对象才有 `to_dicts()`。Polars 侧就一个 DataFrame。

但**功能上大体能对上**：

| 想要什么 | DuckDB | Polars |
| --- | --- | --- |
| Python 元组 | `fetchall()` | `rows()` |
| Python 字典 | `rel.to_dicts()` | `to_dicts()` |
| numpy 数组 | `fetchnumpy()` | `to_numpy()` |
| Arrow 表 | `rel.to_arrow_table()` | `to_arrow()` |
| Arrow 流 | `rel.to_arrow_reader()` | `scan_parquet().collect_batches()` |
| pandas | `rel.df()` | `to_pandas()` |

名字对不上，**活儿是对得上的** —— 迁移时是改个方法名，不是改逻辑。
真正要小心的是**语义**。

### 2. 同一个 NULL，几条通道，几种归宿

一列 int64：`[NULL, 42]`。

| 通道 | 结果 |
| --- | --- |
| DuckDB `fetchall()` | `[(None,), (42,)]` |
| DuckDB `fetchnumpy()` | **MaskedArray**，`mask = [True, False]` |
| DuckDB `rel.to_dicts()` | `[{'n': None}, {'n': 42}]` |
| Polars `to_dicts()` | `[{'n': None}, {'n': 42}]` |
| Polars `to_numpy()` | **float64** `[nan, 42.0]` |
| Polars `to_numpy(masked=True)` | **MaskedArray** int64，`[None, 42]` |

DuckDB 给的 MaskedArray **mask 是真的**，`.tolist()` 还能看到 NULL。
但有个陷阱：

```python
np.asarray(masked)   # → [ 0 42]   ← mask 被丢掉了，NULL 变成 0
```

**一个填 0 的传感器读数，比一个 NaN 危险得多** —— NULL 和「真的读到 0」在下游算平均值时结果一样，
但它们根本不是一回事。Polars 的 `to_numpy()` 直接给 float64 + NaN，
NaN 往下传会一直传染，反而更容易发现。

> **要 NULL 一路保真，就走 Arrow。** numpy 通道在两个引擎里都会把 NULL 变成「某个具体的数」。

### 3. 精度的暗礁：int64 和 DECIMAL 丢的东西正好相反

两个「装不下 float64」的值：`int64 9007199254740993`（2^53 + 1）和
`DECIMAL(24,3) 12345678901234567.890`。

小表 `t` 的两行故意摆成三种对照（`big_int` 有 NULL、`big_int_clean` 两行都有值）：

| 通道 | 结果 |
| --- | --- |
| DuckDB `fetchall()` | **一字不差**（Python 的 int 任意精度，Decimal 精确） |
| DuckDB `fetchnumpy()` | int64 列**保住了**；**DECIMAL 列变 float64**，尾数当场丢失 |
| Polars `to_numpy()`（一列 int64，无 NULL） | int64 **一字不差** |
| Polars `to_numpy()`（两列 int64，一列有 NULL） | **整表统一降级成 float64** |
| Polars `to_numpy()`（混了 DECIMAL / 字符串） | **object**，每列各自转 |
| Arrow（两边） | **一字不差** |

Polars 那个「整表统一降级」最狠 —— 要拼成一个 numpy 数组，各列必须同类型，
所以**一列有 NULL，全表的 int64 都跟着降**：

```
to_numpy() 之前：  big_int = 9007199254740993（有 NULL）  big_int_clean = 9007199254740993
to_numpy() 之后：  big_int = 9007199254740992.0          big_int_clean = 9007199254740992.0
                                                                              ↑ 连没 NULL 的那列也降了
```

**不报错、不警告**，就是少了一个。

而混了 DECIMAL 的整表退成 `object` 之后，反而**每列各自转**、值不丢：

```
[[9007199254740992.0, 9007199254740993, Decimal('12345678901234567.890'), 'a', nan],
 [nan,             9007199254740993, None,                   'b', 42.0]]
       ↑ 这列有 NULL，掉了        ↑ 这列没 NULL，保住了      ↑ DECIMAL 也保住了
```

**所以两边的 numpy 通道，丢的东西正好相反**：

- **DuckDB 丢 DECIMAL**（int64 用 MaskedArray 保住了）；
- **Polars 丢 int64**（DECIMAL 退成 Python 对象反而保住了）。

### 4. Arrow 是唯一一字不差的通道

`DECIMAL(24,3)`、`int64`、`date32` 全部原样保留 ——
原因很简单：Arrow 本来就是两边共同的存储格式，**「转换」这一步根本不存在，没有地方可以丢精度**。

顺带一个类型上的小差别：

| 引擎 | Arrow 里的字符串 |
| --- | --- |
| DuckDB | `string`（32 位偏移） |
| Polars | `large_string`（64 位偏移） |

两边互相读都没问题，但**写到同一个 Arrow 文件里**再让第三方读，得留意对方认不认 `large_string`。

### 5. 代价：各条通道有多贵

20 万行，两边读**同一个 parquet 文件**，从零读起，再走各自的通道
（端到端对比，两边都包含 parquet 解码，对称）。

| 通道 | DuckDB 中位 | Polars 中位 | 比值（Polars / DuckDB） |
| --- | --- | --- | --- |
| Arrow 表 | 17.0 ms | 9.9 ms | 0.58× |
| numpy | 27.5 ms | 63.3 ms | **2.30×** |
| Python 元组 | 181.5 ms | 188.4 ms | 1.04× |
| Python 字典 | 357.7 ms | 335.6 ms | 0.94× |

体积（同一个结果，不同包装）：

| 通道 | 体积 |
| --- | --- |
| Arrow 表 | 9.09 MB |
| numpy | 9.00 MB |
| Python 元组 | 56.79 MB |
| Python 字典 | 91.99 MB |

**Python 对象是 Arrow 的 6.2 倍（tuple）/ 10.1 倍（dict）** ——
每个元素都要一个 PyObject，外加 dict 的哈希表。
数据量一大，这就是「内存爆掉」和「跑得动」的分水岭。

> 口径：两边**交错**跑 3 轮取中位数和最快（避免「谁先跑谁吃亏」）。
> 共享开发机，单次数字会抖，看趋势。

三条结论：

1. **通道之间的差距是量级上的，跨引擎的差距是零头。** Arrow 17.0 ms 对字典 357.7 ms —— 差 21 倍以上；
   而同一个通道上两个引擎的差距，除了 numpy 那条之外都在 **2 倍以内**
   （元组那一条几乎一模一样：181.5 vs 188.4 ms）。
   **选通道比选引擎重要得多。**
2. **两个引擎内部都是「dict 比 tuple 贵」**：DuckDB 2.0×、Polars 1.8× ——
   dict 每个键都要一个 PyObject 外加哈希表，tuple 是连续的一块。
3. **Arrow 通道 DuckDB 比 Polars 慢**（17.0 vs 9.9 ms，差 7.1 ms）——
   DuckDB 得先从自己的列存格式转成 Arrow，Polars 本来就活在 Arrow 里。

**唯一反过来的通道是 numpy**：Polars 63.3 ms vs DuckDB 27.5 ms（慢 2.3 倍）。
原因是这份 parquet 里有 DECIMAL 列 —— Polars 的 `to_numpy()` 退成 `object` dtype，
每一格都得装箱成一个 Python 对象；DuckDB 把 DECIMAL 转成 float64，代价小得多，
但**精度丢了**（见上一节）。**「快」和「准」在这里是二选一。**

→ 实务结论：**下游只要 Arrow（pandas / pyarrow / 另一个引擎），就别在 Python 对象这一层绕一圈。**
一定要 Python 对象时，优先 `rows()` / `fetchall()`（元组），别一上来就要 dict。

### 6. 一次性还是流式

结果比内存大的时候，别用 `to_arrow_table()` / `collect()` —— 那两个都要求全量进内存。

| 引擎 | 流式接口 | 给什么 |
| --- | --- | --- |
| DuckDB | `rel.to_arrow_reader()` | **Arrow 批次**（零额外转换） |
| DuckDB | `rel.fetch_record_batch()` | Arrow 批次（自己收） |
| Polars | `lf.collect_batches()` | **DataFrame 列表**（不是 Arrow），要 Arrow 得自己再转一次 |
| Polars | `lf.sink_batches(callback)` | 不在内存里攒着，来一批处理一批 |

实测 20 万行：DuckDB 的 reader 分 2 批（122,880 + 77,120 行），
Polars 的 `collect_batches()` 也是 2 批（`[122880, 77120]`）。

**接口粒度不同是重点**：DuckDB 直接给 Arrow 批次，Polars 给 DataFrame，
中间多一次转换。

### 7. 顺带一提：pandas 通道

两边都依赖 pandas（本机没装，所以都报错），但**报错方式不一样**：

| 引擎 | 报错 |
| --- | --- |
| DuckDB `.df()` | `InvalidInputException: 'pandas' is required for this operation but it was not installed` |
| Polars `.to_pandas()` | `ModuleNotFoundError: No module named 'pandas'` |

DuckDB 抛自己的异常类型，把「你该去装 pandas」说得很清楚；
Polars 直接把 `ModuleNotFoundError` 抛出来，底层原因被包在异常链里。

还有 DuckDB 的一个坑：`con.execute(sql).to_arrow_table()` 会**多拷一份**，
DuckDB 自己会警告：

```
Arrow output on a DB-API result makes an extra copy of the rows,
use con.sql(query).to_arrow_table() instead.
```

实测 20 万行（两条路**交错**跑，避免「谁先跑谁吃亏」）：

| 写法 | 耗时 |
| --- | --- |
| `con.execute(sql).to_arrow_table()`（DuckDB 会警告的那条） | 13.6 ms |
| `con.sql(sql).to_arrow_table()`（DuckDB 推荐的那条） | 13.8 ms |

差 **−0.2 ms** —— **在这个行数下，那份额外的拷贝淹没在噪声里了**（±1 ms 量级）。

这是本项目里少数几个「测不出差别」的结论，如实记下来：
**拷贝确实存在**（DuckDB 自己会警告），但在这个规模上它的**时间**代价量不出来；
它真正的影响是**内存** —— 那一份多出来的 Arrow 缓冲是实打实的。

⚠️ **但别把「警告 = 慢」当通则。** 行数大、行组多的文件上，方向会反过来 ——
同样两条路、同样交错着跑，100 万行的实测（`src/reader_demo.py`）：

| 文件 | `execute()` | `sql()` | 谁快 |
| --- | --- | --- | --- |
| 1 个行组（15.1 MB） | 109.0 ms | 151.5 ms | `execute()` 快 1.39× |
| 8 个行组（18.8 MB） | 45.6 ms | 36.9 ms | `sql()` 快 1.24× |

**两条路的结果完全一样**，快慢取决于文件的行组数 ——
**别照着警告改代码，也别照着某一次测量改代码。**

### 8. 小结：四条通道，怎么选

| 通道 | 类型保真 | 代价 | 什么时候用 |
| --- | --- | --- | --- |
| Arrow | ✅ 一字不差 | 最快 | 下游是 pandas / pyarrow / 另一个引擎；数据量大 |
| Python 元组 | ✅ 一字不差 | 慢 | 要按行处理，行数不大（几百万以内） |
| Python 字典 | ✅ 一字不差 | 最慢 | 要按列名取值（`row['col']`）；行数不大 |
| numpy | ❌ 降级 | 居中 | **确认没有 DECIMAL、没有大 int** 才用；否则先转 Arrow |

**一句话：默认走 Arrow。** 它是唯一两边都「一字不差」的通道，
也是唯一在数据量大时还保持数量级的通道。

**三个具体的坑，按踩中概率排**：

1. `np.asarray(masked_array)` —— **mask 被丢掉，NULL 变 0**；
2. `to_numpy()` 把带 NULL 的 int64 变 float64 —— `9007199254740993` 变 `9007199254740992`，
   **差 1 不报错**，而且是**整表**降级；
3. DuckDB `fetchnumpy()` 把 DECIMAL 变 float64 —— **尾数当场丢失**。

这三条的共同点：**都不报错**。结果照样出来、类型照样是 numpy 数组，
只有在下游做聚合的时候，答案悄悄差了一点。

## Arrow 的三层版本，和「零拷贝」到底在哪儿断

`uv run python src/arrow_demo.py` 把「Arrow 是两个引擎之间的通用货币」这句话拆开、逐条实测。
前面的 demo 比的是**引擎**；这一节往下一格，问的是**两个框架之间那道缝**是怎么架起来的。

### 1. 「Arrow 的版本」是三层，别混着说

| 层 | 实测值 | 谁管它 |
| --- | --- | --- |
| 发行版 | pyarrow 26.0.1 / polars 2.2.0 / duckdb 2.0.1 | 各自独立，谁也不约束谁 |
| 磁盘格式版本 | 文件格式 **4 (V5)**；body 消息 **V1~V5** | Arrow 规范 |
| ABI（C Data Interface） | `struct ArrowSchema` / `struct ArrowArray` 里**没有 version 字段** | C Data Interface 规范 |

第 2 层有个容易搞混的地方：IPC 文件里有**两个**版本号。
同一份数据，换 `metadata_version` 写出来（实测）：

| 写入选项 | 文件格式版本 (footer) | body 消息的 MessageVersion | 字节数 |
| --- | --- | --- | --- |
| V1 | 4 (V5) | 0 (V1) | 666 |
| V2 | 4 (V5) | 1 (V2) | 666 |
| V3 | 4 (V5) | 2 (V3) | 666 |
| V4 | 4 (V5) | 3 (V4) | 666 |
| V5 | 4 (V5) | 4 (V5) | 666 |

**文件外层的格式版本永远是 V5**；`metadata_version` 控制的是每条消息**内部**的版本 ——
Arrow 当年加新特性（decimal256、视图类型）就是在这里**加 flag 位**，不改已有位的含义。
所以老 reader 读到新 flag 只会「不认识」，不会「读错」。

实测向后兼容：写一个 Feather V1 老格式（654 字节），用 pyarrow 26.0.1 读回来 →
`3 行 / ['a', 'b']` ✅。**磁盘格式这一层是向后兼容的** ——
「Arrow 版本差异」在磁盘上不是个坑。

### 2. ABI 里没有版本号 —— 这才是能共享的根本原因

实测自 pyarrow 自带的 `arrow/c/abi.h`：

```c
struct ArrowSchema {
  const char* format; const char* name; const char* metadata;
  int64_t flags; int64_t n_children;
  struct ArrowSchema** children; struct ArrowSchema* dictionary;
  void (*release)(struct ArrowSchema*);   // ← 所有权回调
  void* private_data;
};
```

`ArrowSchema` 和 `ArrowArray` 里**都没有 version 字段**，但**都有 `release` 回调**。
所以共享靠的不是「我们版本一样」，而是三件事：

1. **布局标准化** —— 一个 Arrow 数组 = 一组指向内存的 buffer 指针 + 一个描述 format 的字符串。
   谁的实现都一样，谁的指针都能被读懂。
2. **所有权靠回调移交** —— 生产方交出数据的同时交出一个 `release` 函数，消费方用完调它，
   生产方才真正释放。**没有版本号协商，也没有「谁负责 free」的歧义** ——
   这就是不需要版本协商也能安全共享的原因。
3. **入口统一** —— 见下一节。

本仓库三个库的版本差得很远（**26.0.1 / 2.2.0 / 2.0.1**），照样互通 ——
靠的是上面这三条，不是靠版本对齐。

### 3. 共同的入口是 `__arrow_c_stream__`，不是 `__arrow_c_array__`

| 对象 | `__arrow_c_array__` | `__arrow_c_stream__` |
| --- | --- | --- |
| `pyarrow.Table` | — | 有 |
| `pyarrow.Array` | 有 | — |
| `pyarrow.ChunkedArray` | — | 有 |
| `polars.DataFrame` | — | 有 |

反直觉的地方：`__arrow_c_array__`（单个数组）在 **Table 和 DataFrame 上都没有**，
两边都有的只有 **stream**。

这不是巧合 —— stream 额外带上了 **schema** 和**分批**的语义，两个框架各自实现一遍就能互通；
单数组接口没有 schema，对面收到也不知道列名和类型。
**Arrow 官方推荐的跨框架通道是 stream。**

### 4. 零拷贝有边界 —— 它是**列**的性质，不是 DataFrame 的性质

比的是 Arrow buffer 的**实际地址**（`buffer.address`），不是「看起来没拷贝」：

| 方向 | 列 | 各 buffer 是否同一块 | 连续两次导出同一块 | 结论 |
| --- | --- | --- | --- | --- |
| pyarrow → polars → pyarrow | num (float64) | validity:— data:✅ | 是 | 零拷贝 ✅ |
| pyarrow → polars → pyarrow | txt (string) | validity:— offsets:≠ data:≠ | **否** | **拷了** |
| pyarrow → polars → pyarrow | ts (timestamp) | validity:— data:✅ | 是 | 零拷贝 ✅ |
| pyarrow → DuckDB → pyarrow | num | validity:≠ data:≠ | —（每次重算） | **拷了** |
| pyarrow → DuckDB → pyarrow | txt | validity:≠ offsets:≠ data:≠ | —（每次重算） | **拷了** |
| pyarrow → DuckDB → pyarrow | ts | validity:≠ data:≠ | —（每次重算） | **拷了** |

三件事：

1. **定宽列过 polars 是真零拷贝，而且地址稳定** —— float64 / timestamp 的 buffer 地址
   跟原始 pyarrow 一模一样，**连续两次导出还是同一块**。
   因为 Polars 的内部模型**就是** Arrow（它用的就是 arrow2 那套布局）。
2. **字符串列过 polars 每次导出都重建缓冲区** —— 注意第四列：连续两次 `to_arrow()`
   拿到的 offsets / data **地址都不一样**。不是「导入时拷一次」，是**每导一次就重拷一次**。
   数据一个字节不差，但内存一直在动。
3. **过 DuckDB 一律要拷** —— DuckDB 内部是它自己的 Vector，
   Arrow 在它那儿只是**输入格式和输出格式**，不是内部表示。

拿本仓库的真实数据（`data/orders.parquet`）再验一遍：

| 列 | Polars 类型 | 各 buffer 是否同一块 | 连续两次导出同一块 | 结论 |
| --- | --- | --- | --- | --- |
| `revenue` | Float64 | validity:— data:✅ | 是 | 零拷贝 ✅ |
| `region` | String | validity:— offsets:≠ data:≠ | **否** | **拷了** |

**这正是 `interop.py` 里「Arrow 底层 buffer 地址不变」那句话的边界**：
它比的是 `revenue`（float64）那一列，成立；字符串列（`region`）过 polars 每次导出都重建缓冲区。

### 5. 三个框架，三种性格

12 种 Arrow 类型，分别过 pyarrow（参考实现）、polars 2.2、duckdb 2.0
（实测；跑在**子进程**里 —— polars 对新类型会触发 Rust panic，在主进程里炸掉会连累整个 demo）：

| Arrow 类型 | pyarrow（参考） | polars 2.2 | duckdb 2.0 | 值 |
| --- | --- | --- | --- | --- |
| int64 | int64 | int64 ✅ | int64 ✅ | ✅ |
| string | string | large_string ⚠ | string ✅ | ✅ |
| large_string | large_string | large_string ✅ | string ⚠ | ✅ |
| struct | struct\<x: int32\> | struct\<x: int32\> ✅ | struct\<x: int32\> ✅ | ✅ |
| list | list\<item: int32\> | large_list\<item: int32\> ⚠ | list\<l: int32\> ⚠ | ✅ |
| fixed_size_list | fixed_size_list\<item: int32\>\[2\] | fixed_size_list\<item: int32\>\[2\] ✅ | fixed_size_list\<: int32\>\[2\] ⚠ | ✅ |
| map | map\<string, int32\> | map\<large_string, int32\> ⚠ | map\<string, int32\> ✅ | ✅ |
| dictionary | dictionary\<values=string, indices=int32\> | dictionary\<values=large_string, indices=uint32\> ⚠ | string ⚠ | ✅ |
| decimal256 | decimal256(40, 2) | **接不住** PanicException | **接不住** NotImplementedException | — |
| string_view | string_view | large_string ⚠ | string ⚠ | ✅ |
| run_end_encoded | run_end_encoded\<run_ends: int32\> | **接不住** ComputeError | int32 ⚠ | ✅ |
| list_view | list_view\<item: int32\> | **接不住** ComputeError | list\<l: int32\> ⚠ | ✅ |

图例：✅ 原样收下 · ⚠ **改型**（schema 变了） · **接不住** 直接报错；
「pyarrow（参考）」那列 = 进去的类型（pyarrow 就是 Arrow 的定义本身，收下什么是什么）；
「值」列 = **接住的那边**进出两边的值逐个比对（不是只看类型）。

三种性格：

- **pyarrow = 参考实现** —— 它就是 Arrow 的定义本身，什么都原样收下。
- **polars = 最严** —— 实测 3 种硬断、5 种改型。
- **duckdb = 最宽** —— 实测 1 种硬断、7 种改型：几乎什么都接，但会**偷偷改型**。

**硬断**（实测原文）：

- polars 2.2 根本不认 Arrow 26 的新类型：
  - `decimal256` → `PanicException: operator does not support primitive Int256`
  - `run_end_encoded` → `ComputeError: The datatype "+r" is still not supported in Rust implementation`
  - `list_view` → `ComputeError: The datatype "+vl" is still not supported in Rust implementation`
  - 其中 `decimal256` 抛的是 **Rust panic**（pyo3 翻译成 `PanicException`）。
    实测这个异常**不是 `Exception` 的子类** —— 写 `except Exception` 接不住，
    得写 `except BaseException`。
- duckdb 2.0 只有 `decimal256` 不行 →
  `NotImplementedException: Not implemented Error: Unsupported Internal Arrow Type for Decimal d:40,2,256`
  —— 规规矩矩的 Python 异常。

**改型** —— 谁改了型，改成了什么：

| Arrow 类型 | polars 2.2 | duckdb 2.0 |
| --- | --- | --- |
| string | string → large_string | —— |
| large_string | —— | large_string → string |
| list | list\<item: int32\> → large_list\<item: int32\> | list\<item: int32\> → list\<l: int32\> |
| fixed_size_list | —— | fixed_size_list\<item: int32\>\[2\] → fixed_size_list\<: int32\>\[2\] |
| map | map\<string, int32\> → map\<large_string, int32\> | —— |
| dictionary | dictionary\<values=string, indices=int32\> → dictionary\<values=large_string, indices=uint32\> | dictionary\<values=string, indices=int32\> → string |
| string_view | string_view → large_string | string_view → string |
| run_end_encoded | —— | run_end_encoded\<run_ends: int32, values: int32\> → int32 |
| list_view | —— | list_view\<item: int32\> → list\<l: int32\> |

**改型只动 schema，不动数据** —— 上表每一行的「值」都是 ✅：
接住的那边把值取回来逐个比，一个字节不差。

但两边的改型**不是一回事**：

- **polars 的改型是物理层面的** —— 换个等价的存储类型（`string` → `large_string`、
  `int32` indices → `uint32` indices）。原始信息还在，只是类型对不上。
- **duckdb 的改型是语义层面的** —— 读的时候顺手把编码解了：
  字典被**解开**成 `string`、run-end-encoded 被**解码**成 `int32`、
  `list` 的子字段名从 `item` 改成 `l`。原始编码**拿不回来了**。

真正会咬人的是**改型**而不是断：**读进来是对的，写出去就变了型**。

### 6. 磁盘格式的实际互通范围，比「版本向后兼容」小得多

| 框架 | 写 .arrow | 读 .arrow |
| --- | --- | --- |
| pyarrow | `ipc.new_file` ✅（666 字节） | `ipc.open_file` ✅（3 行） |
| polars | `pl.DataFrame.write_ipc` ✅（736 字节） | `pl.read_ipc` ✅（3 行 2 列） |
| duckdb | `COPY … (FORMAT arrow)` ❌ | `SELECT * FROM 'x.arrow'` ❌ · `read_arrow()` ❌ |

duckdb 三处失败的错误原文（实测）：

- 写：`Catalog Error: Copy Function with name arrow does not exist!`
- 读（自动识别扩展名）：`Binder Error: No extension found that is capable of reading the file "…"`
- 读（显式 reader）：`Catalog Error: Table Function with name read_arrow does not exist!`

原因**不是「版本太老」**：实测 duckdb 2.0.1 的 `duckdb_extensions()` 共 32 项，
**清单里压根没有 `arrow`** —— 不是「默认没装、装一下就行」，是这个版本没有这个 reader/writer。

换个方向看 —— **格式**是共享的，差别只在谁实现了 reader：
pyarrow 写的文件 polars 读得动（3 行 2 列 ✅），polars 写的文件 pyarrow 读得动（3 行 ✅）。
第 1 节说的「磁盘格式向后兼容」是真的；duckdb 读不了，
**不是因为格式，是因为它没有这个 reader**。

（顺带：`.arrow` / `.feather` 是二进制 Arrow IPC，和 DuckDB 熟悉的 `.parquet` 是两回事 ——
本仓库的 `data/orders.parquet` 才是两个框架都能读的那个。）

### 7. polars 吃 DuckDB 的 relation：直连是个坑

DuckDB 的 relation 上伸出来哪些手（实测）：

| 入口 | 拿到什么 | polars 吃下去是什么 |
| --- | --- | --- |
| `rel`（relation 本身） | `__arrow_c_stream__` 有 / `__arrow_c_array__` — | **Series，shape (3,)** ⚠ |
| `rel.to_arrow_table()` | pyarrow.Table | DataFrame，shape (3, 2) ✅ |
| `rel.to_arrow_reader()` | pyarrow.RecordBatchReader | DataFrame，shape (3, 2) ✅ |
| `rel.arrow()` | pyarrow.RecordBatchReader | DataFrame，shape (3, 2) ✅ |
| `rel.pl()` | polars.DataFrame | DataFrame，shape (3, 2) ✅（DuckDB 自己转的，跟 Arrow 无关） |

**坑在这儿**：

- `pl.from_arrow(con.sql("SELECT ..."))` **不报错**，但给的是「一列 struct 的 Series」——
  shape `(3,)` 而不是 `(3, 2)`。
- 同一个 stream，pyarrow 读出来是对的（3 行 2 列 ✅）——
  所以不是 DuckDB 给的数据不对，是 **polars 这条路把 relation 当成了「一个 struct 列」**。
- 还有更隐蔽的：**polars 直连 relation 会在退出时触发 nanobind 引用泄漏**。
  实测 —— duckdb 2.0.0 上直连那版 stderr 里有 3 条 `nanobind: leaked`
  （27 个实例 + 2 个类型 + 10 个函数，全是 `_duckdb.*` 的东西）；
  同一段代码**只去掉 `pl.from_arrow(rel)` 这一行**，就是 0 条；
  换成 `.to_arrow_table()`，也是 0 条。
  **duckdb 2.0.1 上这个泄漏没有了** —— 同样是直连，0 条。

→ `pl.from_arrow(con.sql(...))` 这种写法在 duckdb 2.0.0 上是**又错形状、又漏引用**，
两个问题叠在一起；2.0.1 上只剩「错形状」。
**polars 要吃 DuckDB 的结果，先 `.to_arrow_table()`。**

### 8. 小结

1. **「Arrow 的版本」是三层。** 发行版各走各的；磁盘格式版本向后兼容；
   **ABI 层根本没有版本号**。
2. **共享不是靠版本对齐，是靠约定。** 布局标准化 + `release` 回调移交所有权 +
   统一的 `__arrow_c_stream__` 入口。
3. **零拷贝是列的性质。** 定宽列过 polars 地址不变；字符串列每次导出都重建；
   过 DuckDB 一律要拷。
4. **三个框架三种性格。** pyarrow 参考、polars 最严、duckdb 最宽；
   硬断 polars 3 种 / duckdb 1 种，改型 polars 5 种 / duckdb 7 种。
   **改型只动 schema，不动数据。**
5. **磁盘格式的实际互通范围比「向后兼容」小得多。** Arrow IPC 文件 pyarrow / polars 能读写，
   **duckdb 2.0 读不了也写不了** —— 它的扩展清单里没有 `arrow`。
6. **polars 直接吃 DuckDB 的 relation 会静默给错形状** —— 先 `.to_arrow_table()`。
   （2.0.0 上顺带还漏 nanobind 引用，**2.0.1 修好了**；形状那条照旧。）
7. **实用结论**：跨框架传数据优先传**定宽列**，或者先统一 schema 再传；
   遇到新类型先在两个框架各读一遍确认能不能过。
