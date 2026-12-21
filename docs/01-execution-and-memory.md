# 执行模型、内存与并发

收录：流式处理与内存 · 线程扩展性 · 查询计划：EXPLAIN 与投影裁剪 · 列式存储：行组里按列分段 · 内存上限与落盘 · 并发、锁与多进程访问：DuckDB 拒绝，Polars 不设防 · ATTACH 与 catalog 内省：DuckDB 有「库」，Polars 只有「文件」。完整索引见 [README](../README.md)。

## 流式处理与内存

`uv run python src/streaming_demo.py` 把同一件事在两个数据规模上各跑一遍，量「内存里同时驻留了多少数据」。

实测（400 万行，本机）：

| 方式 | 引擎 | 100 万行 | 400 万行 | 倍数 | 判定 |
| --- | --- | --- | --- | --- | --- |
| 物化 | DuckDB | 27.1 MB | 108.2 MB | **4.00×** | O(n) |
| 物化 | Polars | 19.1 MB | 76.3 MB | **4.00×** | O(n) |
| 流式 | DuckDB | 3.3 MB | 2.7 MB | 0.81× | O(1) |
| 流式 | Polars | 1.5 MB | 1.5 MB | 1.00× | O(1) |

数据翻 4 倍，物化的驻留量精确地翻 4 倍，流式的几乎不动 —— 这就是「有没有物化」的区别。
四种做法的 `SUM(revenue)` 逐值一致 ✅。

两个引擎的流式写出（DuckDB `COPY (…) TO` / Polars `sink_parquet()`）产出的文件也一致 ✅。

> **量内存的两个坑**（脚本注释里也写了）：
> 1. Linux 上子进程的 `ru_maxrss` 会**继承父进程的峰值** —— vfork/posix_spawn 短暂共享父进程的 `mm`，
>    `signal->maxrss` 会带着父进程的历史峰值；写 `/proc/self/clear_refs` 也重置不掉。
> 2. RSS **差值**会被分配器 arena 的历史高水位污染，跨进程不可比（DuckDB 的 buffer manager、
>    Polars 的 arena 各有各的脾气，实测能出现「数据更多、内存反而更少」）。
>
> 所以主指标用的是**对象自己报的字节数**（Arrow Table 的 `nbytes`、Polars 的 `estimated_size()`），
> 确定性可复现；RSS 只作为参考值附在旁边。

## 线程扩展性

`uv run python src/scaling_demo.py` 在同一份 400 万行数据上，用 1/2/4/8 线程各跑三条查询。
每个「引擎 × 线程数」组合放进独立子进程，再把所有组合**交错跑若干轮**（每轮把所有组合测一遍），
最后分别给两个口径：「各轮中位数的中位数」和「所有轮次里的最快一次」。

机器状态：8 核，load1 在 3.3~3.8 之间 —— 这是台共享开发机，数字只能看相对关系
（同一台机器加满负载时 load1 实测能飘到 4.5，那一轮测出来的加速比要保守看）。

**口径一：各轮中位数的中位数（ms）**

| 查询 | 引擎 | 1 线程 | 2 线程 | 4 线程 | 8 线程 | 8 线程加速比 |
| --- | --- | --- | --- | --- | --- | --- |
| 区域 × 类目 Top-N | DuckDB | 179.0 | 100.9 | 61.2 | 62.5 | 2.86× |
| 区域 × 类目 Top-N | Polars | 154.2 | 88.2 | 48.8 | 45.8 | **3.37×** |
| 每日收入趋势 | DuckDB | 149.1 | 84.2 | 50.6 | 53.1 | 2.81× |
| 每日收入趋势 | Polars | 138.1 | 72.9 | 41.2 | 37.5 | **3.68×** |
| 高价值客户 Top 20 | DuckDB | 162.4 | 98.8 | 61.8 | 66.0 | 2.46× |
| 高价值客户 Top 20 | Polars | 185.8 | 108.2 | 66.9 | 63.8 | **2.91×** |

**口径二：所有轮次里的最快一次（ms）** —— 更接近「机器空闲时」的上限

| 查询 | 引擎 | 1 线程 | 2 线程 | 4 线程 | 8 线程 | 8 线程加速比 |
| --- | --- | --- | --- | --- | --- | --- |
| 区域 × 类目 Top-N | DuckDB | 173.1 | 97.7 | 57.8 | 58.1 | 2.98× |
| 区域 × 类目 Top-N | Polars | 149.2 | 79.9 | 45.0 | 39.1 | **3.82×** |
| 每日收入趋势 | DuckDB | 145.8 | 82.5 | 49.0 | 48.6 | 3.00× |
| 每日收入趋势 | Polars | 136.3 | 69.6 | 39.1 | 32.1 | **4.25×** |
| 高价值客户 Top 20 | DuckDB | 155.4 | 94.3 | 57.8 | 56.5 | 2.75× |
| 高价值客户 Top 20 | Polars | 179.9 | 100.7 | 60.9 | 50.8 | **3.54×** |

结论：

- **Polars 的扩展性更好。** 三个查询的 8 线程加速比（中位数口径）Polars 3.37× / 3.68× / 2.91×，
  DuckDB 2.86× / 2.81× / 2.46×；最快一次口径也全部是 Polars 赢（3.82× / 4.25× / 3.54× vs 2.98× / 3.00× / 2.75×）。
- **两个引擎在 2 线程时就有接近线性的收益**（DuckDB 1.64×~1.77×、Polars 1.72×~1.89×，并行效率 82%~95%）——
  这个量级的查询到 2 线程都还没把 CPU 用满，真正掉效率是从 4 线程起（效率 66%~84%）。
- **并行效率掉得厉害**（效率 = 加速比 / 线程数）：8 线程时 DuckDB 只有 31%~36%，Polars 36%~46%。
  线程不是加得越多越好 —— DuckDB 三个查询在**中位数口径下全是** 8 线程比 4 线程慢
  （61.2 → 62.5、50.6 → 53.1、61.8 → 66.0）。
- **轮间波动跟加速比已经只差一个量级的一半**：同一组合各轮中位数的 max/min 最高到 1.45×
  （Polars 高价值客户 Top 20 8 线程），而同一组合的加速比是 2.91× —— 机器比上次忙，波动明显变大。
  加速比本身也在动 —— 同一轮里 Polars 三个查询的 8 线程加速比就在 2.91×~3.68× 之间。
  「8 线程比 1 线程快 3 倍」这种结论，说到底是噪声 —— 想看真实上限得在机器空闲时重测。
- **机器闲的时候测出来的加速比是偏乐观的上限**：本次 load1 在 3.3~3.8 之间（8 核）；
  负载接近核数时，多线程引擎抢不到 CPU，线程越多亏得越多。

结果一致性：六个「查询 × 引擎」组合在 1/2/4/8 线程下结果**完全一致**（SUM 相对差 ≤ 8.53e-15）。
并行执行不改变结果，但会改变浮点求和的**顺序**，所以跨线程数比较 SUM 时末位有 1e-9 级差异 —— 别当成 bug。

## 查询计划：EXPLAIN 与投影裁剪

`src/plan_demo.py`。两个引擎都有计划，但**计划没法对读**，而且**只有一边能证明它做了什么**。

### 1. 同一个查询，两边的 EXPLAIN 长得完全不一样

DuckDB 给的是**盒式图**（默认就是**物理计划**）：

```
╭─ Projection ──────────────────────╮
│ Projections: CAST(#0 AS BIGINT),  │
│              #1                   │
╰─────────────────┬─────────────────╯
╭─ Perfect Hash Group By ───────────╮
│ Groups: #0                        │
│ Aggregates: sum(#1)               │
╰─────────────────┬─────────────────╯
...
╭─ Seq Scan ──────┴─────────────────╮
│ Table: memory.main.t              │
│ Projections: g, v                 │
│ Filters: id < 500                 │
╰───────────────────────────────────╯
```

Polars 给的是**缩进树**（画的是**算子树**，没有物理算子这一层）：

```
AGGREGATE[maintain_order: false]
  [col("v").sum().alias("sum(v)")] BY [col("g")]
  FROM
  simple π 2/2 ["g", "v"]
    FILTER col("id") < 500
    FROM
      simple π 3/3 ["g", "v", "id"]
        DF ["id", "g", "v"]; PROJECT */3 COLUMNS
```

两边的计划**没有一一对应的节点**：DuckDB 的 `Projection` 在 Polars 里是 `π`；
DuckDB 把过滤塞进扫描节点（`Filters: id < 500`），Polars 在内存表上是独立的一行 `FILTER`。

→ **别指望两边能对照着读**。计划长得像不算数，**结果能对账才算数**（脚本里每次都配一次对账）。

### 2. 投影裁剪：两边都裁，但只有一边能证明

12 列宽表、10 万行，只查 2 列：

| | 计划里写的 | 实际读盘 |
| --- | --- | --- |
| DuckDB | `Projections: id, v` | **953,441 字节** |
| DuckDB（查全 12 列） | 全部 12 列 | **13,435,510 字节**（只查 2 列是它的 **7.1%**） |
| Polars | `PROJECT 2/12 COLUMNS` | **没有数字可给** |

Polars 侧 `explain()` 只给计划文本，没有 IO 计数器；`collect()` 返回的 DataFrame
也不带任何元数据。

→ 那句 `PROJECT 2/12` 是一句**承诺**，不是一个**观测**。
调优的时候 DuckDB 能直接拿「读盘字节数」当反馈信号，Polars 只能靠「改代码再测一遍」间接验证。

> **但「读盘字节数」测不到的不等于「测不了」。** 读多少字节只是其中一种口径；
> 「这个行组到底有没有被读」可以用另一种办法量 —— 把行组的数据页弄坏，看报不报错。
> 见 [`行组裁剪的探针`](07-file-formats.md) 那一节（Polars 侧的结论就是那里推翻的）。

### 3. 过滤下推：过滤被塞进了哪一步

DuckDB 优化**前**的计划里，过滤是一个独立的 `Filter` 节点；优化**后**它被塞进了扫描节点
（`Projections` 和 `Filters` 写在同一个 `Read Parquet` 节点里）—— 少一次中间结果物化。

Polars 优化前是独立的 `FILTER`，优化后变成扫描节点里的 `SELECTION:` 一行。语义一样，**画法**不一样。

#### 但「计划里塞进去了」≠「reader 跳过了数据」

上面证的是**计划层面**。读者手里能拿到的只有计划，所以很容易把这两件事当成一件。
脚本把两件事分开测：同一份 200,000 行 × 3 列（id / v / s）写成三种格式
（parquet 显式按 25,000 行一个行组写 → **8 个行组**），
跑同一条 `SELECT sum(id) ... WHERE id < 100`，量**实际读盘**（profiling JSON 的
`io.total_bytes_read`）和**行组扫描**（`EXPLAIN ANALYZE` 的 `Row Groups Scanned`）：

| 读法 | 过滤在哪 | 实际读盘 | 占文件 | 行组扫描 |
| --- | --- | ---: | ---: | ---: |
| parquet（有过滤） | 扫描节点内 | **123,718** | 7.7% | **1 / 8** |
| parquet（无过滤） | （没过滤） | 817,827 | 50.6% | 8 / 8 |
| csv（有过滤） | **独立 Filter 节点** | 3,393,342 | 100.0% | — |
| csv（无过滤） | （没过滤） | 3,393,342 | 100.0% | — |
| json（有过滤） | **独立 Filter 节点** | 13,586,670 | 200.0% | — |
| json（无过滤） | （没过滤） | 13,586,670 | 200.0% | — |
| json 显式列（有过滤） | **独立 Filter 节点** | 6,793,335 | 100.0% | — |
| json 显式列（无过滤） | （没过滤） | 6,793,335 | 100.0% | — |

三件事，一次测出来：

1. **csv / json 加不加过滤，读盘字节一模一样** —— 整个文件都得读一遍，
   因为它们没有行组统计可依，reader 只能把行读回来再扔掉。
   parquet 那边从 817,827 掉到 123,718，**行组 8 → 1**：
   reader 拿着行组的 min/max 统计，直接跳过了 7 个行组。
2. **「过滤在哪」这一列是决定性的** —— 它是从 profiling JSON 的**算子树**里读出来的：
   过滤在扫描节点里 → 写在扫描的 `Filters:`，reader 拿得到；
   过滤是独立的 `FILTER` 节点 → 它压在扫描**上面**，reader 拿不到。
   所以差的不是「哪个引擎快」，是**过滤有没有送到 reader 手里**。
3. **`read_json_auto` 为了探测 schema，把整个文件多读了一遍** ——
   13,586,670 = 2 × 6,793,335。显式给列（`read_json(?, columns=...)`）就只读一遍。

> parquet 那两行只读了 `id` 这一列（列存只读用得到的列块，见上一节），
> 所以「无过滤」也只有 50.6% —— 剩下的是 `v` / `s` 两个列块。
> 字节也不是正好 1/8：行组行数是 26,624 × 7 + 13,632（最后一个是余数，
> DuckDB 把行组向上取整到 2048 的倍数），再加上两次都要读的 parquet footer/元数据
> 约 16.4 KB，合计 15.1%。

> 行组裁剪本身的细节（zonemap 长什么样、排序对不对有多关键）在
> [`Parquet 元数据内省与行组裁剪`](07-file-formats.md) 那一节 —— 那一节讲的是**为什么**能剪，
> 这一节讲的是**剪没剪**。

#### 计划里写着 `Filters:`，也可能一个字节都省不下

同一份 parquet，换几种谓词：

| 谓词 | 计划里的 Filters | 行组扫描 | 读盘字节 |
| --- | --- | ---: | ---: |
| `id < 100` | `(id < 100)` | **1 / 8** | 123,718 |
| `id % 2 = 0` | `((id % 2) = 0)` | 8 / 8 | 817,827 |
| `lower(s) = 'a1'` | `(lower(s) = 'a1')` | 8 / 8 | 828,773 |
| `s = 'a1'` | `(s = 'a1')` | 8 / 8 | 829,413 |
| `id + 1 < 100` | `(id < 99)` | **1 / 8** | 123,718 |

→ 所以「下推」得分**两层**看：

- **下推到扫描节点**（计划层面）—— 什么谓词都能塞进去，`(id % 2) = 0` 照样写着 `Filters:`。
- **下推到 reader 让它跳数据**（统计层面）—— 得统计能证明才行。
  parquet 的统计是列的 min/max，证明不了「这一组全是偶数」，8 个行组一个都没剪。

最后一行是个彩蛋：`id + 1 < 100` 在计划里被优化器**先改写**成 `id < 99`，于是照样能剪 ——
**能被代数改写的谓词，等于白捡一次下推**。改写是在下推**之前**发生的，
改写得好不好直接决定下推有没有用。

#### 连接侧的下推：运行时的 dynamic filters

`EXPLAIN`（静态计划）里**看不到** `Dynamic Filters`；只有 `EXPLAIN ANALYZE`（真跑一遍）才有：

```
Dynamic Filters:
optional: (id IN (5, 199990)) AND optional: id IN PRF(CAST(id AS BIGINT))
```

效果（实测）：probe 侧的 parquet 扫描了 **2 / 8** 个行组 —— build 侧只有两个 key，
动态过滤把 probe 侧的行组剪到 2 个；没有这个下推的话是全扫。

→ 「谓词下推」在 DuckDB 里至少有**三个地方**在发生：扫描节点（静态）、
连接侧（运行时 dynamic filters）、以及优化器自己的代数改写。
第三个最容易被忽略。

### 4. 两边的默认值不一样：看计划的前提不同

- Polars `explain()` 的默认就是**优化后**的（`optimized=True`），想看优化前必须显式写 `optimized=False`。
- DuckDB 的默认是 **`physical_only`**（直接给物理计划），
  `PRAGMA explain_output='all'` 能一次拿到三份：未优化 / 已优化 / 物理。

→ **「计划」这个词在两边指的不是一回事**，看计划不能跨引擎比对。

### 5. 聚合：DuckDB 会告诉你它选了哪种算法，Polars 不会

| 分组键 | DuckDB | Polars |
| --- | --- | --- |
| 小值域整数（7 组） | `Perfect Hash Group By` | `AGGREGATE[maintain_order: false]` |
| 大值域整数（10 万组） | `Hash Group By` | `AGGREGATE[maintain_order: false]` |
| 字符串键（50 组） | `Hash Group By` | `AGGREGATE[maintain_order: false]` |

DuckDB 的计划**暴露了算法选择**，而**选哪个取决于数据的值，不取决于 schema**。
Polars 三种数据给出**字面上完全一样**的节点名 —— 你看不出它内部会走哪条路。

顺带注意 `maintain_order: false`：**两边聚合结果的行序都不保证**，想要稳定行序都得显式 `ORDER BY`。

### 6. Join：节点名完全对不上

| | DuckDB | Polars |
| --- | --- | --- |
| 等值连接 | `Hash Join` | `INNER JOIN:` |
| 非等值连接 | `Piecewise Merge Join` | `INNER JOIN:` |
| 笛卡尔积 | `Cross Product` | —— |

DuckDB 里 LEFT / INNER / SEMI 是同一个节点加一行 `Join Type:`，Polars 里是三个不同的节点名。
但 DuckDB 一定会告诉你**用的什么算法**，Polars 只写 `INNER JOIN` ——
底下是 hash join 还是 merge join，计划里一个字都没有。

→ **「看计划判断 join 会不会退化」这件事，只有 DuckDB 做得到。**

### 7. 前提：谁有计划、计划里有什么、看不到什么

- **Polars 只有 LazyFrame 有计划** —— eager 的 DataFrame 是已经算完的结果，没有计划可言
  （想看得先 `.lazy()`）。DuckDB 没这个区分，SQL 本来就是惰性的。
- **DuckDB 的 `EXPLAIN` 不执行查询，`EXPLAIN ANALYZE` 会执行** ——
  后者会给出 `Total Time` / `Data Read` / `Row Groups Scanned`，别在大表上随手用。
- Polars 侧两个想「看细节」的入口在 2.x 都没了：`profile()` 在 2.0 被**移除**；
  `show_graph()` 还在，但要额外的 matplotlib。
- **Polars 没有任何运行时指标**：`collect()` 返回一个光秃秃的 DataFrame，
  拿不到「读了几个字节」「扫了多少行」这种引擎内部数字。

→ DuckDB 的 EXPLAIN 是一条**完整的诊断链**（计划 → 三种粒度 → 实测 → 机器读得懂的 JSON），
Polars 的 EXPLAIN 是**一段文本**。DuckDB 能一路查到底，Polars 只能在「计划对不对」这一层打转。

### 8. 代价：投影裁剪到底值多少时间

| 实现 | 中位数 (ms) | 最快 (ms) | 结果 |
| --- | --- | --- | --- |
| DuckDB 只读 1 列 | 15.4 | 11.8 | 2,999,998,500,000 |
| DuckDB 读全部 12 列 | 158.9 | 146.0 | 17,475,795,107,475 |
| Polars 只读 1 列 | 11.1 | 10.1 | 2,999,998,500,000 |
| Polars 读全部 12 列 | 160.9 | 154.8 | 17,475,795,107,475 |

口径：数据已物化成 parquet，两个引擎读的是**同一个文件**（268,644,289 字节）；
「只读 1 列」和「读全部 12 列」在两边指的是**同一件事**：
把要读的列读出来做聚合（数值列求和、字符串列求长度和），区别只在读几列。
计时包含「打开文件 + 读 parquet + 解码 + 聚合」的全过程。
DuckDB 侧每次都重新 parse + bind SQL；Polars 侧每次都重新 scan + collect，
两边都是「从零跑一遍这条查询」的口径。
重复次数取中位数，机器是共享开发机，单次数字会有抖动。

差距的大小取决于「被丢掉的列」有多宽 —— 一列窄的 int 和一列宽的 string，省下来的字节数差着量级。
所以**列的顺序和选列**在宽表上比想象中值钱。

反过来，「我只 select 了几列」这句话在两个引擎里都是**真的** ——
不需要担心 `select *` 把整张表拖下来，前提是别在后面又 `SELECT *` 回去。

## 列式存储：行组里按列分段

`uv run python src/columnar_demo.py`（默认 100 万行）。`object_demo.py` 讲了「CREATE 出来的东西」，
`config_demo.py` 讲了「怎么调引擎」，这一层是**数据在磁盘上到底怎么排的** ——
为什么 DuckDB 读一列不用把整行拉出来。

先把话说在前面：**「列式」不是 DuckDB 对 Polars 的差异点** —— Polars 也是列式的。
真正决定快慢的是**格式**。

| | DuckDB | Polars |
| --- | --- | --- |
| 磁盘上的排布 | 行组 + 每列独立的段 | Parquet 列块 / Arrow 列块 |
| 一列一个文件？ | ❌ 一个文件里按行组分段 | ❌ 一个文件里按列块分段 |
| 自带的存储格式 | 有：`.duckdb` 文件 | 没有原生格式，原生是 Parquet / Arrow IPC |
| 原地更新 | 有（按行组重写） | 没有，只能重写文件 |

### 1. 行组里按列分段

`PRAGMA storage_info` 把磁盘上的段全列出来（100 万行 × 4 列）：

```
    行组 列         段类型         压缩            block          偏移          行数
--------------------------------------------------------------------------
   0 high_card BIGINT      BitPacking        0     161328      122880
   0 id        BIGINT      BitPacking        0          0      122880
   0 konst     VARCHAR     DICT_FSST         0     167368      122880
   0 low_card  BIGINT      BitPacking        0       6040      122880
   8 high_card BIGINT      BitPacking        2     158912       16960
   8 id        BIGINT      BitPacking        1     189712       16960
   8 konst     VARCHAR     DICT_FSST         2     205304       16960
   8 low_card  BIGINT      BitPacking        1     189904       16960
（中间还有 28 行）
```

→ 1,000,000 行被切成 **9 个行组**（行组号 0~8），
满的行组 122,880 行，最后一个 16,960 行（不满）。
**列是一段一段分开存的**：同一个行组里，四列各占各的段，**各用各的压缩算法**
（三个整数列是 `BitPacking`，字符串列是 `DICT_FSST`）。

第 0 个行组里，四列的段（按 DuckDB 记的「块号 + 块内偏移」排）：

```
列               块号        块内偏移          压缩算法        行数
------------------------------------------------------
id               0           0    BitPacking   122,880
low_card         0       6,040    BitPacking   122,880
high_card        0     161,328    BitPacking   122,880
konst            0     167,368     DICT_FSST   122,880
```

→ 9 个行组逐个查过：同一个行组里，各列的段**各占一段、彼此不交错** ✅。
行式存储做不到这点 —— 它必须把一行的几列拼在一起挨着放，行与行之间也就交错开了。

> 口径：`block_id` / `block_offset` 是 DuckDB 自己记的**段位置**（块号 + 块内偏移），
> 不是整个文件的绝对字节位置；每一列到底占了多少字节，用第 3 节的文件大小差量出来。
> `pragma_database_size()` 另外能看到：这张表占 2.2 MiB，block 大小 262,144 B，共 9 个 block。

→ **列式不等于「一个列一个文件」**：DuckDB 的最小存储单位是「行组 + 列段」，
一个文件里同时装着所有列；列式体现在**行组内部按列分开**。

### 2. 要哪列读哪列

同一份数据存成三种格式，只取**一列**（`high_card`）来读（100 万行 × 4 列，3 轮交错跑）：

| 来源 | 文件大小 | 中位 (ms) | 最快 (ms) |
| --- | --- | --- | --- |
| DuckDB 自己的文件 | 2.3 MiB | 0.98 | 0.97 |
| Parquet 文件 | 7.8 MiB | 4.29 | 3.14 |
| CSV 文件 | 23.5 MiB | 70.01 | 68.89 |

→ CSV（行存）比 DuckDB 自己的文件慢 **71×**（70.01 / 0.98），比 Parquet（列存）慢 **16×**（70.01 / 4.29）。
行存文件里，取一列也得把整个文件扫过一遍 —— 这是**格式**的代价，不是引擎的。

同一个 DuckDB 文件，只改**读几列**：

| 读几列 | 中位 (ms) | 相对 1 列 |
| --- | --- | --- |
| 只读 1 列 | 1.21 | 1.00× |
| 读 2 列 | 1.38 | 1.14× |
| 读 4 列 | 2.43 | 2.01× |

→ 读四列只比读一列多 **2.01×** —— 列式存储的账是**按列算的**，
不是按「表有多宽」算的。要哪列读哪列，多出来的列一个字节都不碰。

> 口径：三个来源都先跑一次预热，再**交错**跑，两边轮流当第一个，噪声摊平；
> 文件都在操作系统的页缓存里，所以量到的是「扫多少字节 + 解多少码」的差距，不是磁盘延迟。

### 3. 压缩是按列做的

100 万行，每次在同一张表上**加一列**。DuckDB 自己的格式（`.duckdb` 文件）：

| 变体 | 文件大小 | 多占 | 新列的压缩算法 |
| --- | --- | --- | --- |
| 一列 | 524.0 KiB | 0 B | — |
| 加一列常量 | 524.0 KiB | 0 B | `DICT_FSST` |
| 加一列随机 | 17.5 MiB | 17.0 MiB | `DICT_FSST` |

→ 加一列**常量**（每行都一样）：文件**一个字节都没多**。
加一列**随机**（每行不同）：多占 **17.0 MiB**（≈ 17.8 B/行 —— md5 是 32 个字符，
随机字符串本来就压不动，字典编码也省不下什么）。

> 口径：DuckDB 的文件按 **256 KiB 的 block** 分配，所以「一个字节都没多」的准确含义是
> 「连一个 block 都没多占」；要更细的数，看下面的 Parquet。

同样的三份数据存成 Parquet（文件大小是**字节精确**的）：

| 变体 | 文件大小 | 多占 | 每行多占 |
| --- | --- | --- | --- |
| 一列 | 3.8 MiB | 0 B | 0.0000 B |
| 加一列常量 | 3.8 MiB | 1.7 KiB | 0.0018 B |
| 加一列随机 | 34.6 MiB | 30.8 MiB | 32.2796 B |

→ 常量列一共只多占 **1,764 字节**（0.0018 B/行），随机列多占 **32,279,582 字节**（32.28 B/行）。
两者差 **18299 倍** —— 「每行都一样」这个规律，只有在**按列**压的时候才抓得住。

→ **压缩是按列做的**：常量列被字典编码压到几乎不占地方。
行式存储做不到 —— 它必须先把几列拼成一行再压，拼起来之后「每行都一样」这个规律就没了。

### 4. Polars 侧也是列式的

Polars 的 DataFrame 就是 Arrow 的**列块**（不是行）：

```
id          int64       1 个 chunk，缓冲区字节 [8000000]
low_card    int64       1 个 chunk，缓冲区字节 [8000000]
high_card   int64       1 个 chunk，缓冲区字节 [8000000]
konst       large_string1 个 chunk，缓冲区字节 [8000008, 6000000]
```

→ 每一列是**独立的一段连续内存**，跟别的列不挨着 ——
这就是列式在内存里的样子。DuckDB 的行组 + 列段是同一件事的磁盘版。

同一个文件、同一个列，两边各读一遍（3 轮交错跑）：

| 读法 | 中位 (ms) | 最快 (ms) |
| --- | --- | --- |
| DuckDB 读 Parquet | 4.80 | 4.32 |
| Polars 读 Parquet | 4.96 | 3.67 |
| DuckDB 读 CSV | 68.22 | 67.59 |
| Polars 读 CSV | 14.05 | 13.58 |

→ Parquet（列存）：DuckDB 4.80 ms vs Polars 4.96 ms
CSV（行存）：DuckDB 68.22 ms vs Polars 14.05 ms

→ 注意 CSV 这一栏：**Polars 反超 DuckDB**（14.05 ms vs 68.22 ms，快 4.9 倍）——
DuckDB 的 CSV 解析器比 Polars 慢。但这是**解析行存文本**的本事，跟列式一点关系没有。

→ **「列式」是格式的属性，不是引擎的属性** ——
两边读 Parquet 都快，读 CSV 都慢（Polars 相对自己的 Parquet 慢了 2.8 倍，DuckDB 慢了 14.2 倍）。
DuckDB 和 Polars 的差距，在「行存 vs 列存」这个量级面前是零头。
DuckDB 独有的不是「列式」，而是**自己的存储格式**：行组 + 自有压缩 + 原地更新。

### 5. 小结：列式这一层，谁有什么

| 维度 | DuckDB | Polars |
| --- | --- | --- |
| 磁盘布局 | 行组 + 每列独立的段 | Arrow 列块（内存）/ Parquet 列块（磁盘） |
| 一列一个文件？ | ❌ 一个文件里按行组分段 | ❌ 一个文件里按列块分段 |
| 读一列的代价 | 跟表宽基本无关 | 同样跟表宽基本无关 |
| 压缩粒度 | **按列**（常量列几乎不占地方） | 按列（Parquet 字典编码） |
| 自带存储格式 | 有：`.duckdb` 文件，行组 + 自有压缩 | 没有原生格式，原生是 Parquet / Arrow IPC |
| 原地更新 | 有（按行组重写） | 没有，只能重写文件 |

三个必须记住的实测结论：

1. **列式 = 行组里按列分段，不是一个列一个文件。**
   DuckDB 的最小存储单位是「行组 + 列段」；一个文件里同时装着所有列，
   每列各有自己的段和压缩算法。
2. **要哪列读哪列 —— 账是按列算的。**
   读四列只比读一列多一倍多（不是四倍）；而同样一份数据存成 CSV，取一列要多花两个数量级。
3. **压缩按列做 —— 这是列式最值钱的地方。**
   100 万行：加一列常量，DuckDB 的文件一个字节都不多、Parquet 只多 **1,764 字节**；
   加一列随机，Parquet 多 **32,279,582 字节**（32.3 B/行），DuckDB 的文件多 **17.0 MiB**。
   行式存储必须先把列拼成行，这个便宜占不到。

**实务建议**：

- 表很宽、但每次查询只碰几列 → 列存格式（DuckDB 文件 / Parquet）最划算；
  把宽表存成 CSV 再读，是把「不要的列」的钱也付了；
- 派生列多、且每行取值重复 → 列存 + 按列压缩能省下大量空间，
  但**读取时要现算**（见 `object_demo.py`）；
- 要写又要改 → DuckDB 的 `.duckdb` 文件（原地更新）比 Parquet 合适；
  一次性导出、给别的系统读 → Parquet。

→ 这也是为什么本项目里「同一份数据换个格式再读一遍」总是差很多：
差的是**格式**，不是引擎 —— `materialize_demo.py` 量的也是同一件事。

## 内存上限与落盘

`src/memory_demo.py`。这一段是**两边最不对等**的地方：
DuckDB 有一套能兑现的内存预算机制，Polars 压根没有这套机制。

### 1. `memory_limit` 是个预算，不是一堵墙

刚连上时的默认值：`current_setting('memory_limit')` → **100.3 GiB**，
物理内存 125.5 GiB —— 默认上限就是**物理内存的 80%**。

顺带一提，默认的 `temp_directory` 是 **`.tmp`** —— 也就是**当前工作目录**。
不改它，DuckDB 落盘的时候就会往你正在跑脚本的那个目录里写临时文件。

`SET memory_limit='50MB'` 之后回显成 **47.6 MiB** —— DuckDB 认的是十进制：
50 MB = 50,000,000 字节 = 47.7 MiB。「我设了 50MB」在内部其实是 47.6 MiB，
差的那点不是误差，是**单位制**。

这个上限管的是**缓冲区管理器**的总预算（扫描缓冲、哈希表、排序的临时空间）。
超了 DuckDB 有两条路：往磁盘上溢写，或者报错。

→ 它**不是**「不许超过」的硬墙 —— 它是「超了以后怎么办」的开关。

（另外：DuckDB 2.0 里没有 `PRAGMA memory_limit`，只有 `current_setting`；
`PRAGMA temp_directory` 同样不存在，别按老文档写。）

### 2. 落盘：预算不够时，中间结果写到 temp_directory

能落盘的窗口其实很窄 —— 上限太小，缓冲区管理器的固定开销就把预算吃光了，直接 OOM；
上限太大，中间状态又装得下，压根不用落盘。脚本里是**试**出来的（每个组合都真跑几遍）：

| 上限 | 4 线程（连跑 3 遍） | 8 线程（连跑 3 遍） |
| --- | --- | --- |
| 10MB | OOM | OOM |
| 12MB | OOM | OOM |
| 14MB | OOM | OOM |
| 16MB | OOM | OOM |
| 18MB | OOM | OOM |
| 20MB | OOM | OOM |
| 30MB | 连跑都过，落盘 14,516,224 字节 | OOM |
| 40MB | 连跑都过，落盘 6,619,136 字节 | OOM |
| 50MB | 连跑都过，落盘 163,840 字节 | OOM |
| 60MB | 连跑都过，落盘 0 字节 | 连跑都过，落盘 4,816,896 字节 |
| 80MB | 连跑都过，落盘 0 字节 | 连跑都过，落盘 0 字节 |
| 100MB | 连跑都过，落盘 0 字节 | 连跑都过，落盘 0 字节 |

> 这一轮试出来能落盘的窗口是 **40MB / 4 线程**（下面所有场景都用这个上限：
> `SET memory_limit='40MB'` + `SET threads=4`）—— 上限太小固定开销就把预算吃光了，
> 太大就压根不用落盘。

「跑完」的标准是**同一个连接上连跑 3 遍都跑完**，不是跑一遍就算：
后面每个场景都要在这个上限下把这条查询跑好几遍，只跑一遍的话，
选出来的上限可能只是**碰巧**过了第一次 —— 下一次分配就撞顶。
（macOS CI 上就撞过：预热那次过了，计时段炸了，整个 demo 被带走。）

阶梯在 10~20MB 之间**插了细档**（12 / 14 / 16 / 18MB），就是为了这个：
粗档（10 → 20）会整个跨过窗口 —— 10MB 贴着失败线，20MB 又已经宽到压根不用落盘。
中间几档才是真正「既落盘、又离失败点还有距离」的地方。

> 口径：同一份代码连跑 5 遍，上表每格取中位数。
> 溢写的字节数是**查询跑的过程中**观察到的，每遍都不一样
> （30MB 那档 5 遍测出 5 个不同的数）—— 这里给的是中位数。

临时文件长这样（文件名里那个数字是**进程 PID**）：

```
duckdb_temp_3503052_10_owner
duckdb_temp_3503052_10_storage_DEFAULT-0.tmp
duckdb_temp_3503052_10_storage_S128K-0.tmp
duckdb_temp_3503052_10_storage_S96K-0.tmp
```

**查询跑完之后再看目录** —— 数据文件（`*.tmp`）都删了，只剩一个 0 字节的 `_owner` 锁文件。
临时文件是**用完即删**的：「有没有落盘」只能靠运行期间观察，事后去目录里找是找不到的。
（想从 SQL 侧看，`duckdb_temporary_files()` 有 `path` / `size` 两列 ——
但查询结束再查它就是空的，同一张表，区别只在查的时刻。）

### 3. 反直觉：线程一多，同样上限直接 OOM

同样的查询、同样的 40MB 上限，只改线程数：

```
threads=8 -> OutOfMemoryException
  Out of Memory Error: could not allocate block of size 256.0 KiB (38.1 MiB/38.1 MiB used)
    Possible solutions:
    * Reducing the number of threads (SET threads=X)
    * Disabling insertion-order preservation (SET preserve_insertion_order=false)
    * Increasing the memory limit (SET memory_limit='...GB')
```

→ **DuckDB 的 `memory_limit` 是全局预算，但每个线程各自持有缓冲区。**
线程越多，单线程能分到的就越少 —— 同一个上限下反而更容易直接 OOM。
注意 8 线程那次：**连落盘都没轮到**（0 个临时文件、0 字节写盘），就直接撞上限了 ——
线程一多，它压根来不及溢写就炸了。DuckDB 自己的报错第一条建议就是降线程数。

→ 所以「内存不够就调大 memory_limit」不是唯一解，**先把 `SET threads` 调小**往往就够了。

### 4. 反直觉：`memory_limit` 是**连接级**的

| 连接 | `memory_limit` |
| --- | --- |
| 连接 A（内存库） | 47.6 MiB |
| 连接 B（新建的内存库） | 100.3 GiB（**完全没受影响**） |
| 连接 C（文件库） | 47.6 MiB |
| 连接 D（重开同一个文件） | 100.3 GiB |

文件库也不记这个设置：它是**连接状态**，不写进 `.duckdb` 文件。
这跟视图、宏不一样 —— 对照表：

| 设置 / 对象 | 存在哪 | 换个连接还有吗 |
| --- | --- | --- |
| `CREATE VIEW` / `MACRO` | `.duckdb` 文件 | 在 |
| `SET memory_limit` | 连接状态 | 不在 |
| `SET threads` | 连接状态 | 不在 |

→ 实务上的后果：同一个 Python 进程里 `duckdb.connect()` 两次就是两个互不相关的世界；
多个进程各连同一个 `.duckdb` 文件，各自的 memory_limit 互不影响 ——
这既是好事（不会互相踩），也是坏事（你以为设了，其实是各设各的）。

### 5. Polars 的流式引擎：`collect(engine="streaming")`

```
lf.collect(streaming=True)
-> ArgumentRemovedError: the argument 'streaming' ... was removed in version 2.0.
   Use `engine="streaming"` instead.
```

而且 **2.x 的默认引擎已经是流式的**（1.x 默认是内存引擎）。
实测判据是抓 Polars 的 verbose 日志：流式引擎会把聚合**拆成子图并行跑**
（`running group-by in subgraph`），内存引擎是一把梭（`keys/aggregates are not partitionable`）：

| 写法 | 拆子图 | 一把梭 |
| --- | --- | --- |
| 默认 `collect()` | True | False |
| `engine="streaming"` | True | False |
| `engine="in-memory"` | False | True |

流式的意思是**一批一批**往外吐：`collect_batches(chunk_size=20000)` → 5 批，
每批 `[20000, 20000, 20000, 20000, 20000]` 行。
（对比 DuckDB：DuckDB 没有「批次」这个概念，它是一条流水线，内存不够就往 `temp_directory` 溢写。）

→ 流式引擎是 Polars **唯一**的省内存手段 —— 但它**不是上限**：
它让峰值更低，可它没有「不许超过 X MB」这个开关。

### 6. 谁在管内存：峰值 RSS 实测

每个实现单独跑在独立子进程里，用 `/proc/self/status` 的 `VmHWM` 报它自己占了多少
（不能用 `ru_maxrss`：Linux 上它会被子进程从父进程继承，测出来会一排相同；
macOS 没有 `/proc`，那边才退回 `ru_maxrss`）。
基线（只 import 引擎）：DuckDB 65.3 MB · Polars 59.6 MB。

| 实现 | 峰值 RSS (MB) | 减去基线 | 结果行数 |
| --- | --- | --- | --- |
| DuckDB 不限内存 | 183.3 | 118.0 | 100,000 |
| DuckDB 40MB 上限（落盘） | 142.0 | 76.6 | 100,000 |
| Polars in-memory | 227.0 | 167.4 | 100,000 |
| Polars streaming | 219.8 | 160.2 | 100,000 |

> 口径：同一份代码连跑 5 遍，上表每格取中位数。

- DuckDB 侧的关键对照是前两行：**同一个引擎、同一个查询，只把上限从「不设」改成那个试出来的值** ——
  多出来的内存从 118.0 MB 降到 76.6 MB，上限确实在起作用。
- 但**别把它当成「进程 RSS 的上限」**：它管的是 DuckDB 自己记账的那部分
  （扫描缓冲、哈希表、排序空间），进程里还有引擎常驻开销和分配器碎片。
  它是**引擎账本的上限**，不是操作系统账本的上限。
- Polars 侧：换流式引擎**基本没省** —— in-memory 多用 167.4 MB，streaming 多用 160.2 MB，
  省了 7 MB（4%），数据量本来就不大的时候流式的收益看不出来。
  而且不管选哪个引擎，都**没有任何一个旋钮**能把它钉在某个数上。

实测枚举（Polars 2.2）：

- `pl.Config` 里名字带 `mem` 的设置项 → `[]`
- `pl.exceptions` 里名字带 `memory` 的异常 → `[]`

一个都没有。Polars 的内存是 Python 和 Rust 运行时直接向系统要的，
中间**没有一层「记账 + 拦截」**。

| 能力 | DuckDB | Polars |
| --- | --- | --- |
| 内存上限 | `SET memory_limit='50MB'` | 没有 |
| 溢写落盘 | `SET temp_directory='...'` | 没有 |
| 批大小 | 随上限自动调整 | `set_streaming_chunk_size()` |
| 超限时的异常 | `OutOfMemoryException` | 没有 |

两边的**失败方式**完全不同：

- DuckDB：失败发生在**进程内**，是一个能被 try/except 接住的 `OutOfMemoryException`，
  报错里写着「Reducing the number of threads」「Increasing the memory limit」——
  失败是**可诊断、可修复**的，连接还能接着用。
- Polars：没有上限，也就没有「预算超了」的判定点。真到分配不出来的时候，
  是 Rust 运行时 abort 掉整个进程（或者被系统的 OOM killer 干掉），
  Python 侧什么都拿不到 —— 没有异常、没有 traceback、没有部分结果。

→ **DuckDB 的内存上限是一套能兑现的机制，Polars 压根没有这套机制。**
迁过去之前得自己加一层：用 cgroup / 容器限额把进程框住，
否则「跑一半被 kill」这种事在生产环境里最难查。

### 7. 代价：落盘比全放内存慢多少

| 实现 | 中位数 (ms) | 最快 (ms) | 结果行数 |
| --- | --- | --- | --- |
| DuckDB 不限内存 | 47.9 | 47.0 | 100,000 |
| DuckDB 40MB 上限（落盘） | 77.4 | 75.4 | 100,000 |
| Polars in-memory | 22.2 | 20.0 | 100,000 |
| Polars streaming | 20.1 | 19.0 | 100,000 |

> 口径：同一份代码连跑 5 遍，上表每格取中位数。

对账（两个引擎对同一份 parquet 做的同一个聚合，逐组比对）：
**✅ 100000 行 × 2 列全部一致**。
（落盘那一行跑了 5 次，期间最多写了 7,798,784 字节到 `temp_directory`。）

口径：四个实现跑的是**同一个聚合**（10 万个分组、每组求和），读的是**同一份 parquet**，
结果的行数一样（上面的对账已确认）。计时的范围是「从 parquet 读进来到拿到最终结果」，
**包含读盘**。DuckDB 两行都固定 4 线程 —— 两行之间只差一个 `memory_limit`，
所以它们可以直接比大小。Polars 两行用的是引擎默认线程池；跨引擎只能看量级，别当成严格对比。

「带上限」那一行是在**贴着失败线**的上限上跑的，机器负载一变就可能中途撞上限。
撞上了也不该把整个 demo 带走 —— 那一行会显示成 `[OutOfMemoryException]` 而不是耗时，
其余几行照常测完，demo 照常跑完。

解读：

- 落盘的代价就是**多了一轮磁盘 I/O**：中间状态本来在内存里，现在要写出去再读回来。
  差距的大小取决于溢写了多少 —— 溢写得多差距就大；工作集本来就不大的话，差距接近零。
- 所以「把 memory_limit 调小」是有代价的，但这个代价是**可预期的**：
  它换来的是「不管机器内存多小都能跑完」。
- DuckDB 和 Polars 在这里没有本质差别 —— 两边都能在低内存下跑完。
  真正的差别在**失败的那一侧**（场景 6）：DuckDB 给你一个带解法的异常，
  Polars 那边连一个内存异常类型都没有，进程被带走你就什么也拿不到了。

## 并发、锁与多进程访问：DuckDB 拒绝，Polars 不设防

`uv run python src/concurrency_demo.py`

ETL 里最常见的事故之一是「多个进程同时往同一个 `.duckdb` 里写」。这个 demo 把两边在**真实多进程**下的行为逐条测出来 —— 每一行都是开了另一个进程实测的，不是查文档。

一句话结论：**DuckDB 用「拒绝」换正确，Polars 用「不设防」换灵活。**

### 1. DuckDB 的文件锁：第二个进程碰同一个文件

主进程先以读写模式占住 `orders.duckdb`，另一个进程用四种方式去开同一个文件：

| 打开方式 | 结果 |
| --- | --- |
| 读写 `connect(db)` | ❌ 被挡 |
| 只读 `connect(db, read_only=True)` | ❌ 被挡 |
| `ATTACH ... (读写)` | ❌ 被挡 |
| `ATTACH ... (READ_ONLY)` | ❌ 被挡 |

完整报错：

```
IOException: IO Error: Could not set lock on file "…/orders.duckdb":
Conflicting lock is held in /usr/bin/python3.13 (PID 1981503) by user bill.
See also https://duckdb.org/docs/current/connect/concurrency
```

**这里有个必须纠正的误解**：`READ_ONLY` **绕不过这个锁**。别的进程正在写的时候，你用只读模式打开、或者 `ATTACH ... (READ_ONLY)`，拿到的是**同一个 IOException**。「我不写」不等于「我能读」。

而报错里带着**持锁进程的 PID、用户名和文档链接** —— 抢不到锁的时候，一眼就知道是谁占着，这在排查线上事故时非常值钱。

### 2. 锁矩阵：到底什么能共享

把「谁在占锁」和「另一个进程想怎么开」交叉着测了 8 种组合：

| 进程 A | 进程 B | 结果 | 说明 |
| --- | --- | --- | --- |
| 读写 | 读写 | ❌ 冲突 | 有人要写 → 独占锁，别人全挡住 |
| 读写 | 只读 | ❌ 冲突 | 同上 |
| 读写 | ATTACH 只读 | ❌ 冲突 | 同上 |
| 读写 | ATTACH 读写 | ❌ 冲突 | 同上 |
| 只读 | 读写 | ❌ 冲突 | 同上 |
| 只读 | **只读** | ✅ 能开 | 两边都只读 → 共享锁，不冲突 |
| 只读 | **ATTACH 只读** | ✅ 能开 | 同上 |
| 只读 | ATTACH 读写 | ❌ 冲突 | 同上 |

规则一句话：**只要有一边想写，就上独占锁；全只读才共享。** 这就是 DuckDB 的「单写者模型」。

同一个进程里开两个连接写同一个文件**不算**「两个写者」—— 两个连接都成功，第二个读到 30 行。

### 3. 同一个文件不能 ATTACH 两次

```sql
ATTACH 'sales.duckdb' AS sales;        -- 成功
ATTACH 'sales.duckdb' AS warehouse;    -- ResourceInUseException
```

```
Resource In Use Error: Unique file handle conflict:
Cannot attach "warehouse" - the database file "…/sales.duckdb" is already attached by database "sales"
```

别名换成什么都一样 —— DuckDB 对同一个文件只保留**一个 handle**。所以「先 ATTACH 读写、同一进程再 ATTACH 只读看看」这种写法行不通；这跟上一节「另一个进程只读打开被挡」是同一个根因。

### 4. WAL：进程被 kill 了，数据还在

起一个子进程写 900 行，然后 `SIGKILL` 自己（模拟机器被 kill，来不及 checkpoint）：

| 步骤 | 结果 |
| --- | --- |
| 子进程被 kill 后 `.wal` 还在吗 | 在（**约 7.5 KB**，实测 7560 字节） |
| 下次打开这个文件 | **自动回放 WAL，读到 900 行** |
| 回放之后 `.wal` 还在吗 | 不在了（已并进主文件） |

**没丢数据。** 这是 WAL 的全部意义：写出去的要么在主文件里，要么在 WAL 里，下次打开一定在。

对照：**正常退出**（没被 kill）→ `.wal` 已被自动 checkpoint 掉（不存在了）。

`PRAGMA disable_checkpoint_on_shutdown` + 正常退出 → `.wal` 留着（几百字节），下次打开照样回放。这个 pragma 是给「批量写完之后自己控制 checkpoint 时机」用的。

### 5. 事务隔离：没提交的数据，别人看不见

连接 1 开一个事务插一行（但不提交），连接 2 同时读：

| 时点 | 连接 2 看到那行吗 | 连接 2 看到的总行数 |
| --- | --- | --- |
| 连接 1 未提交 | **0 行** | 10 行（事务开始前的快照） |
| 连接 1 回滚后 | —— | 10 行 |
| 连接 1 提交后 | 1 行 | **11 行** |

DuckDB 是 **MVCC**：读到的永远是「某一时刻的快照」，提交之前别人看不见，提交之后才看得见 —— 两边都不需要显式加锁。

**Polars 没有这一层。** DataFrame 是一次性的物化结果，没有「事务」「未提交」「隔离级别」这些概念。

### 6. Polars 侧：没有锁，只有文件

**场景 A：两个进程同时覆盖写同一个 parquet 路径。** worker A 写第 0~99 行，worker B 写第 100~199 行，两边循环覆盖写同一路径：

```
写 A 段的进程：退出码 0，最后一句：OK
写 B 段的进程：退出码 0，最后一句：OK
```

**两个进程都成功，没有一个人报错。** 最终文件有两种结局，**都很糟**：

- **一种是少了整整一半**：本该有 200 行，实际只有 **100 行** —— **整整一个分片没了**；没有任何异常、警告，或「谁覆盖了谁」的痕迹 —— 你只会拿到一份**不完整**的数据，而且不知道少了什么；
- **另一种是文件直接坏掉**：两个写进程的内容在文件里交错，footer 是碎的 —— `ComputeError: File out of specification: invalid utf8`，**连读都读不出来** —— 而两个写进程**都认为自己成功了**。

> 这一段是竞态，落在哪一边取决于交错时机。demo 会把本次实测值如实印出来（本机两种结局都实测到过）。

**场景 B：一个进程在写，另一个进程同时读。**

| 测法 | 结果 |
| --- | --- |
| B1（确定性）：写进程把文件截断成一半停住 | `ComputeError: parquet: File out of specification: The file must end with PAR1 or PARE` |
| B2（竞态）：200k 行文件被反复覆盖写，读 40 次 | 本机实测：**成功 0~2 次 / 失败 38~40 次**，全是 `ComputeError` |

**没有锁，所以读到半截文件是常态。** 而 DuckDB 这边，写进程持锁期间读进程会拿到明确的 IOException —— 不是「偶尔读到坏数据」，是**每次都明确失败**。

> B2 是竞态，失败比例随机器负载浮动 —— 上面的区间是本机多次实测的范围，demo 每次都把当次的值印出来。
>
> 失败时除了常见的 `ComputeError`，本机实测还出现过一次 Rust 的 **`pyo3_runtime.PanicException`**（`thread 'async-executor-N' panicked at crates/polars-io/src/utils/byte_source.rs:461`）—— 它继承的是 `BaseException` 而不是 `Exception`，**`except Exception` 接不住**。这就是 demo 里那个 `except BaseException` 的来由（Polars 侧要兜底只能这么写）。

Polars 的正确做法（也是本项目 `write_demo.py` 讲的）：**先写临时文件，写完再原子替换** —— 读的人永远看到完整的旧版本或新版本。但这是**你自己要写的事**，Polars 不会替你做，也没有任何机制提醒你没做。

### 7. 小结：并发的两套模型

| 维度 | DuckDB | Polars |
| --- | --- | --- |
| 多个进程写同一个文件 | 第二个 IOException（带持锁 PID） | 两个都成功，数据悄悄少一半 |
| 只读连接能不能插队 | ❌ 不能，同样被锁挡 | 没有锁，随便读（可能读到半截） |
| 写一半的文件被读到 | 读不到（写者持锁） | ComputeError，偶尔 Rust panic |
| 崩溃后数据会丢吗 | 不会，WAL 自动回放 | 会，文件是半截的 |
| 事务 / 隔离级别 | 有（MVCC，看得见快照） | 没有 |
| 要自己保证原子写 | 不需要 | **需要**（写临时文件 + 原子替换） |

**ETL 里多进程抢写同一个 `.duckdb` 的正确姿势**：

1. 一个进程写、别的进程等 —— 别并发写；
2. 要并行，就各写各的文件，最后由一个进程合并；
3. 只读的进程可以用 `ATTACH ... (READ_ONLY)`，但**前提是没有别的进程正在写** —— 这一条最容易踩。

**Polars 侧的对应做法**：每个进程写自己的一份 parquet（天然并行、互不干扰）；要合并就读目录（`scan_parquet('dir/*.parquet')`，见 `partition_demo.py`）；**永远不要让两个进程写同一个路径** —— 实测不会报错，只会让你的数据悄悄少一半。

## ATTACH 与 catalog 内省：DuckDB 有「库」，Polars 只有「文件」

`uv run python src/attach_demo.py`

DuckDB 的一个 `.duckdb` 文件是一个**独立的数据库**，可以挂到另一个连接上：

```sql
ATTACH 'sales.duckdb'   AS sales;
ATTACH 'orders.duckdb'  AS orders_db;
```

挂上之后就能直接跨库 join，写法跟单库一模一样：

```sql
SELECT s.name, o.amount
FROM sales.customers s
JOIN orders_db.orders o ON s.id = o.id;
```

而且 DuckDB 自带一整套 catalog 内省（`SHOW TABLES` / `INFORMATION_SCHEMA` / `duckdb_tables()` / `duckdb_schemas()` / `duckdb_columns()` …）。

**Polars 完全没有这一层** —— 没有「数据库」这个概念，只有文件和目录。

### 1. 挂上之后长什么样

`duckdb_databases()`：

| 库名 | 路径 | 类型 | 只读 | internal |
| --- | --- | --- | --- | --- |
| memory | （内存 / 无文件） | duckdb | 否 | 否 |
| orders_db | orders.duckdb | duckdb | 否 | 否 |
| sales | sales.duckdb | duckdb | 否 | 否 |
| system | （内存 / 无文件） | duckdb | 否 | **是** |
| temp | （内存 / 无文件） | duckdb | 否 | **是** |

`system` / `temp` 是 DuckDB 自带的（`internal = 是`），`memory` 是内存库；自己挂上来的 `sales` / `orders_db` 是 external 的。

### 2. 跨库查询：三段式限定名

跨库 join 两库各 100 行、按 id 对上 → 100 行。跨 schema 也能写：

| 写法 | 结果 |
| --- | --- |
| `sales.main.customers`（库.表） | 100 行 |
| `sales.prod.orders`（库.模式.表） | 100 行 |
| `sales.vip`（库.视图） | 10 行 |

**限定名跟单库一模一样**，只是多了一段前缀 —— 迁移的时候不需要为「多库」改任何查询写法。

### 3. `ATTACH` 的选项

**`READ_ONLY`**：挂上之后 `duckdb_databases()` 里 `readonly = True`，往里写直接报

```
InvalidInputException: Invalid Input Error: Cannot execute statement of type "INSERT"
on database "ro" which is attached in read-only mode
```

只读是**引擎层**保证的：不是「你小心点别写」，是写不了。

**`TYPE`** —— 挂什么类型的存储：

| TYPE | 结果 | 说明 |
| --- | --- | --- |
| duckdb | ✅ 接受 | DuckDB 自己的文件（.duckdb） |
| sqlite | ✅ 接受 | SQLite 文件 |
| postgres | ⚠️ 连不上 | 需要真实的连接串（本机没连） |
| mysql | ⚠️ 连不上 | 需要真实的连接串（本机没连） |
| **parquet** | ❌ **不支持** | `Unrecognized storage type "parquet"` |
| csv | ⚠️ 要扩展 | 需要 csv 扩展（下载被挡，见 `fts_demo`） |

**`ATTACH` 不能挂 parquet。** parquet 在 DuckDB 里是「读的时候的格式」，不是「一个库」—— 要读 parquet 直接 `read_parquet('x.parquet')` 就行（见 `parquet_meta_demo.py`）。

### 4. 同一个文件不能 ATTACH 两次

跟 `concurrency_demo.py` 那节是同一个根因：别名换成什么都一样，`ResourceInUseException: Unique file handle conflict`。

### 5. catalog 内省：三层接口，各能看到什么

**① SQL 标准写法**

| 语句 | 看到几行 | 覆盖范围 |
| --- | --- | --- |
| `SHOW TABLES` | 0 | **当前 schema + 当前库的 main**（当前库是 memory，没建表 → 0 行） |
| `SHOW TABLES FROM sales` | 3 | 指定库的**所有** schema（3 张表/视图） |
| `SHOW ALL TABLES` | 4 | **所有挂上来的库**（4 张表/视图） |
| `SHOW DATABASES` | 3 | 所有 external 库（memory / orders_db / sales） |
| `DESCRIBE sales.customers` | 2 | 指定表的三段式限定名 |
| `DESCRIBE sales.prod.orders` | 2 | 跨 schema 也能 DESCRIBE |

`USE` 之后再看 `SHOW TABLES`，范围跟着「当前库 + 当前 schema」走：

| 当前设置 | `SHOW TABLES` |
| --- | --- |
| `USE sales` | 2 行：customers, vip |
| `USE sales.prod` | 3 行：customers, orders, vip |
| `USE orders_db` | 1 行：orders |
| `USE memory` | 0 行 |

**`SHOW TABLES` = 当前 schema 的表 + 当前库的 main schema**（`USE sales.prod` 时看到的是 `prod.orders` **加上** main 的 customers / vip）。`SHOW TABLES FROM <库>` 才是那个库的**所有** schema；`SHOW ALL TABLES` 才是**所有挂上来的库**。

**② `INFORMATION_SCHEMA`（SQL 标准的那套）**

| 视图 | 行数 |
| --- | --- |
| `INFORMATION_SCHEMA.tables` | 4（表和视图） |
| `INFORMATION_SCHEMA.columns` | 8（列） |
| `INFORMATION_SCHEMA.schemata` | 8（模式） |

剔掉系统表之后，`INFORMATION_SCHEMA.tables` 里剩下：

```
('orders_db', 'main', 'orders')
('sales', 'main', 'customers')
('sales', 'main', 'vip')
('sales', 'prod', 'orders')
```

**`table_catalog` 里是各个库的名字** —— `INFORMATION_SCHEMA` **是跨库的**。

> 这一条反直觉：**Postgres 的 information_schema 只描述当前库**，DuckDB 这里却是所有挂上来的库都进来了。从 Postgres 迁过来的人会以为「查 information_schema 就等于查当前库」，在 DuckDB 这里会**多看到一堆别的库的表** —— 好消息是不会漏，坏消息是过滤条件得自己加。

**③ `duckdb_*()` 表函数**（DuckDB 自己的接口，这一层也跨库，还多一个 `internal` 标记）

| 表函数 | 跨库吗 | 能拿到什么 |
| --- | --- | --- |
| `duckdb_databases()` | ✅ | 所有库 + 路径 + 只读标记 + internal 标记 |
| `duckdb_schemas()` | ✅ | 库 + 模式（含 main / prod）+ internal 标记 |
| `duckdb_tables()` | ✅ | 库 + 模式 + 表名 + 行数估计 |
| `duckdb_columns()` | ✅ | 库 + 表 + 列名 + 序号 + 类型 |
| `duckdb_views()` | ✅ | 库 + 视图 + 定义 SQL |
| `duckdb_indexes()` | ✅ | 库 + 索引（见 `index_demo.py`） |

> **注意：视图不在 `duckdb_tables()` 里**，在 `duckdb_views()` 里 —— 拼 `duckdb_tables()` + `duckdb_views()` 才是一张完整的表清单。

**三层接口的覆盖面不一样，这是最容易踩的地方**：

- `SHOW TABLES` 只看**当前 schema + 当前库的 main**；
- `INFORMATION_SCHEMA` **是跨库的**（这点跟 Postgres 不一样）；
- `duckdb_*()` 跨库，还多给一个 `internal` 标记 —— 用它把 system / temp 这些内置库滤掉最方便。

附：DuckDB 还带了一整套 **pg_catalog 兼容层**（`pg_catalog.pg_class` / `pg_tables` / `pg_attribute` … 共 **22 个视图**），好让 Postgres 的工具能直接连上来 —— `information_schema` 本身也是拿这些视图拼出来的。

### 6. Polars 侧：没有「库」这个概念

| 想要的东西 | Polars 有吗 | Polars 实际的做法 |
| --- | --- | --- |
| `SHOW TABLES` | ❌ 没有 | 读目录：`scan_parquet('dir/*.parquet')` |
| `INFORMATION_SCHEMA` | ❌ 没有 | 读 schema：`read_parquet_schema()` |
| `SHOW DATABASES` | ❌ 没有 | 自己维护一份目录清单 |
| `ATTACH` | ❌ 没有 | 没有等价物 —— 直接读多个路径 |

**「describe」这个词在 Polars 里的命中**：顶层命名空间里带 `describe` 的**一个都没有**，`pl.describe` 不存在（AttributeError）。只有 `DataFrame.describe()` —— 那是**列的统计摘要**（列名 / dtype / 计数 / …），跟「列出库里有哪些表」完全是两回事。搜「describe」命中的是它，不是 catalog。

Polars 的「库」实际长什么样：**一个目录 = 一张虚拟表**。

```
目录里有 3 个 parquet 文件
scan_parquet('customers/*.parquet') → 惰性帧，collect 出来 30 行
```

这个东西扮演的就是「表」的角色：能查、能 join、能聚合；schema 靠所有文件的 schema 推出来，不一致就报错。但它**没有名字** —— 你只能靠路径指认它，所以 Polars 里没有「列出所有表」这种事可做。

还有一个理论上能用的 `pl.read_database(query, connection)`，但它要靠 connectorx 去连真正的 SQL 数据库，跟 DuckDB 文件不是一回事（本机也没装 connectorx，实测调用会 ImportError）。

### 7. 小结：多库与内省

| 维度 | DuckDB | Polars |
| --- | --- | --- |
| 「数据库」这个概念 | 有（一个 .duckdb 文件就是一个库） | 没有，只有文件和目录 |
| 把别的库挂进来 | `ATTACH 'x.duckdb' AS sales` | 没有等价物 |
| 跨库 join | 直接写 `sales.t JOIN orders_db.u` | 读多个路径后自己拼 |
| 跨 schema 限定名 | 库.模式.表 三段全支持 | 没有模式的概念 |
| 枚举有哪些表 | `SHOW ALL TABLES` / `duckdb_tables()` | 只能自己扫目录 |
| SQL 标准元数据 | `INFORMATION_SCHEMA`（跨库，跟 Postgres 不同） | 没有 |
| 只读挂载 | `ATTACH ... (READ_ONLY)`，引擎层禁止写 | 没有这层 |
| 挂 parquet 当库 | ❌ 不支持 | 本来就是它唯一的输入格式 |

这不是「谁更先进」的问题，是**任务形态不同**：

- **DuckDB 是数据库** —— 业务库要能被多个下游同时连、要能只读挂载、要能查元数据；
- **Polars 是文件处理器** —— 数据在 parquet 里，「目录 = 表」够用了，加一层「库」反而是负担。

**实务上的取舍**：

- 要「一个库多个下游读」→ DuckDB（但记住并发那节那条：**只读挂载的前提是没有别的进程正在写**）；
- 要「一堆 parquet 上并行跑」→ Polars + 目录（见 `partition_demo.py`）；
- 要「跨库 join」→ DuckDB 一次 ATTACH 搞定；Polars 侧就是读两个路径再 join，或者干脆让 DuckDB 去 join。
