# duckdb-polars-demo

[![CI](https://github.com/dyrnq/duckdb-polars-demo/actions/workflows/ci.yml/badge.svg)](https://github.com/dyrnq/duckdb-polars-demo/actions/workflows/ci.yml)

用同一份数据，对比 **DuckDB** 与 **Polars** 两种分析引擎在 Python 侧的用法、语义差异与运行性能。

每条查询都有两份实现（DuckDB/SQL 与 Polars/DataFrame），**基准测试除了计时，还会逐值校验两个引擎的输出是否等价** —— 只比快慢而不对账是没有意义的。

## 项目目标

| 关注点 | 说明 |
| --- | --- |
| 用法差异 | SQL（声明式）与 DataFrame API（命令式）如何表达同一个分析任务 |
| 执行模型 | DuckDB 向量化执行 + SQL 优化器 vs. Polars 惰性查询 + 流式执行 |
| 语义差异 | 排名、聚合类型、窗口过滤等地方两个引擎的默认行为是否一致 |
| 并行 | 多线程扩展性与并行效率；线程数变了结果是否还一致 |
| 存储与索引 | 数据布局、索引的适用边界与代价 —— 点查快不快到底取决于什么 |
| 金额精度 | 浮点求和会错到什么程度；想要精确金额该用哪种类型 |
| 类型系统 | 两边各有哪些类型、逐一对位、Parquet 往返会变型、隐式转换规则 —— 整个项目的「总表」 |
| 时间与时区 | naive / aware、DST、session 时区 —— 跨时区算错的几种方式 |
| 写入与事务 | 覆盖还是追加、原子性、事务与并发读写 |
| 文件布局 | 多文件与分区表：schema 冲突、分区裁剪、往返保真 |
| 读取路径 | 同一个 parquet 文件换个 reader 能差多少 —— 口径（冷热进程 / 物化端点）、物化代价、行组数决定谁能并行 |
| 跨框架共享 | Arrow 是怎么让两个框架互通数据的 —— 三层版本、ABI 为什么没有版本号、零拷贝在哪儿断、三个框架各自的脾气 |
| 性能 | 相同数据规模下的耗时对比；结果等价性校验 |
| 语义覆盖面 | 窗口 / 聚合 / 集合运算 / 正则 / 增删改 / Schema / 时间轴 / 近似计算 —— 每个都有一份实测对账 |
| 形状与能力 | 多维聚合 / 透视重塑 / 嵌套类型 / 查询计划 / 采样 / 约束 / DDL / 内存 —— 引擎能做什么、不能做什么 |
| 边界与容错 | 算术边界 / 值域上界 / 存在性查询 / 递归计算 / 坏数据 —— 出错时是「炸掉」还是「安静地算错」 |
| 排序规则 | 默认码点序 vs ICU 排序规则：中文按拼音还是按码点、大小写和重音怎么折叠 |

## 环境要求

- Python **3.13**（`.python-version` 已锁定；`requires-python = ">=3.11"`）
- [uv](https://docs.astral.sh/uv/) 0.13+ —— 依赖管理与虚拟环境
- DuckDB CLI（可选，用于交互式探索）
- Linux / macOS

实测环境：Python 3.13.5、DuckDB 2.0.1、Polars 2.2.0、8 核 x86_64 Linux。

两个平台都能跑，但有几处「量机器状态」的代码要换实现 —— `/proc` 是 Linux 独有的：

| 测什么 | Linux | macOS |
| --- | --- | --- |
| 机器负载 load1 | `/proc/loadavg` | `os.getloadavg()`（底层是 sysctl） |
| 子进程峰值内存 | `/proc/self/status` 的 `VmHWM` | `resource.getrusage` 的 `ru_maxrss`（那边单位是**字节**，不是 KiB） |
| 进程当前 RSS | `/proc/self/statm` | 同上，退回到峰值 |
| 物理内存 | `/proc/meminfo` 的 `MemTotal` | `os.sysconf("SC_PHYS_PAGES")` |

负载读不到时（比如在容器里、`/proc` 没挂载），demo 会**明说「读不到」**，
而不是报一个假的 0.0 —— 「量不到」和「机器很闲」是两回事，
后者会直接影响那些性能结论到底能不能信。

## 快速开始

```bash
uv sync                              # 建 .venv，装 duckdb / polars / pyarrow / numpy
uv run python src/gen_data.py        # 造数（100 万订单 + 2 万用户）
uv run python src/duckdb_demo.py     # 跑 DuckDB 实现
uv run python src/polars_demo.py     # 跑 Polars 实现
uv run python src/benchmark.py       # 计时 + 等价性校验
uv run python src/interop.py         # 互操作演示：同一份 Parquet + Arrow 零拷贝接力
uv run python src/dialect_demo.py    # 方言差异专场：NULL 排序 / NaN / 透视表 / 递归 CTE …
uv run python src/streaming_demo.py  # 流式 vs 物化：内存随数据量怎么变
uv run python src/udf_demo.py        # 自定义函数：两边「Python UDF」代价差很多
uv run python src/scaling_demo.py    # 线程扩展性：1/2/4/8 线程各跑一遍，看加速比与并行效率
uv run python src/asof_demo.py       # ASOF JOIN：时间序列 join 的语义差异（并列 / 排序 / tolerance）
uv run python src/json_demo.py       # JSON 与嵌套类型：类型推断、精度损失、STRUCT/LIST 互转
uv run python src/index_demo.py      # 索引与点查：ART 索引的作用范围与代价，以及 Polars 的点查方案
uv run python src/decimal_demo.py    # 金额与 Decimal：0.1+0.2、百万笔求和、谁更准
uv run python src/null_demo.py       # NULL 与三值逻辑：=、JOIN、SUM、NOT IN 的空洞
uv run python src/join_demo.py       # JOIN 全景：七种连接、输出列结构、重复键放大行数
uv run python src/write_demo.py      # 写入路径与事务：覆盖还是追加、原子替换、ACID
uv run python src/csv_demo.py        # CSV 读写：类型推断、采样窗口、往返保真
uv run python src/tz_demo.py         # 日期时间与时区：naive/aware、夏令时、Parquet 往返
uv run python src/order_demo.py      # 排序稳定性：NULL 位置、并列顺序、LIMIT 取到不同的行
uv run python src/partition_demo.py  # 多文件与分区表：glob、schema 冲突、分区裁剪
uv run python src/type_demo.py       # 类型系统全景：类型清单、对位总表、Parquet 往返、隐式转换
uv run python src/enum_demo.py       # ENUM / Categorical：排序、cast、未知值、物理码、往返
uv run python src/blob_demo.py       # BLOB / 二进制：字面量陷阱、编解码、cast、长度、往返
uv run python src/uuid_demo.py       # UUID：原生类型 vs 模拟、大小写、排序、Parquet 往返
uv run python src/quantifier_demo.py # 量词 ANY/ALL、相关标量子查询、LATERAL、UNNEST
uv run python src/sql_sugar_demo.py  # SQL 语法糖逐条对账：GROUP BY ALL / EXCLUDE / FILTER …
uv run python src/fts_demo.py        # 全文本搜索：DuckDB 有 fts 扩展，Polars 只能硬扫
uv run python src/bounds_demo.py     # 时间戳与日期的边界：能表示到哪一年，越界时谁报错
uv run python src/collation_demo.py  # 排序规则与中文排序：DuckDB 有 COLLATE，Polars 没有
uv run python src/math_demo.py       # 数学函数语义：log() 在 DuckDB 是 log10，在 Polars 是自然对数
uv run python src/similarity_demo.py # 字符串相似度 / 编辑距离：DuckDB 有 8 个内置函数，Polars 一个都没有
uv run python src/parquet_meta_demo.py # Parquet 元数据内省 + 行组裁剪：zonemap 在哪儿、剪掉了多少
uv run python src/concurrency_demo.py  # 并发 / 锁 / 多进程：DuckDB 单写者模型 vs Polars 只剩文件
uv run python src/attach_demo.py       # ATTACH 多库 + catalog 内省：DuckDB 有「库」，Polars 只有文件
uv run python src/ranking_demo.py      # 排名函数全家桶：9 个函数逐个对账，4 种结局
uv run python src/object_demo.py       # 数据库对象：生成列、注释、临时表 —— 引擎保管 vs 靠自觉
uv run python src/config_demo.py       # 调引擎与改配置：表函数、CALL、连接级 vs 进程级设置
uv run python src/materialize_demo.py  # 结果物化方式的代价：把数据拿出引擎的几条通道
uv run python src/columnar_demo.py     # 列式存储：行组里按列分段、投影下推、按列压缩
uv run python src/reader_demo.py       # 四个 reader 读同一份 parquet：口径决定数字，行组数决定谁能并行
uv run python src/arrow_demo.py        # Arrow 的三层版本 + 零拷贝的边界 + 三个框架的脾气：共享靠什么、断在哪
uv run python src/prune_probe_demo.py  # 行组裁剪的探针：把「跳没跳过」变成「报没报错」
uv run python src/merge_demo.py        # MERGE INTO vs Polars 的手工复刻：逐行对账 + 重复键的两种错法
uv run python src/temporal_demo.py     # 时间分桶：closed / label / every / period 四个旋钮，三个会静默改数
uv run python src/unicode_demo.py      # Unicode 文本：规范等价性、规范化工具箱、grapheme cluster
uv run python src/json_full_demo.py    # JSON 扩展全特性：57 个函数逐个点名，最后自动对账
uv run python src/polars_sql_demo.py   # Polars 自带的 SQL：2.2 补上的 DML/视图/宏/frame，一条条对账
```

一键跑完整流程：

```bash
scripts/bench.sh 1000000 5           # 参数：订单行数、重复次数
```

### 演示脚本一览

| 脚本 | 讲什么 |
| --- | --- |
| `gen_data.py` | 造可复现的测试数据 |
| `duckdb_demo.py` / `polars_demo.py` | 同一条分析任务的两种写法 |
| `benchmark.py` | 计时 **并且** 逐值校验两个引擎的输出等价 |
| `interop.py` | Parquet / Arrow 零拷贝接力，两个方向都能通 |
| `dialect_demo.py` | 8 个「静默算错」的语义差异场景 |
| `streaming_demo.py` | 流式消费的内存是 O(1)，一次性物化是 O(n) |
| `udf_demo.py` | 同样叫 UDF，DuckDB 逐行、Polars 按批，代价差很多 |
| `scaling_demo.py` | 线程扩展性：加速比、并行效率、轮间波动，以及线程数变了结果是否还一致 |
| `asof_demo.py` | ASOF JOIN：INNER/LEFT 语义、并列时间戳、排序要求、容忍窗口 |
| `json_demo.py` | JSON 与嵌套类型：类型推断差异、大整数精度、STRUCT/LIST 互转、解析代价 |
| `index_demo.py` | 索引与点查：ART 索引的作用范围与代价，以及 Polars 没有索引时的点查办法 |
| `decimal_demo.py` | 金额与 Decimal：字面量类型、浮点求和误差有多大、想要精确金额的三条路 |
| `null_demo.py` | NULL 与三值逻辑：`=`、连接键、`SUM`、`COUNT(DISTINCT)`、`NOT IN` 里的空洞 |
| `join_demo.py` | JOIN 全景：七种连接行数一致，但**输出列结构**不同；重复键放大行数 |
| `write_demo.py` | 写入路径与事务：覆盖还是追加、原子替换、ACID 与读写并发 |
| `csv_demo.py` | CSV 读写：类型推断、采样窗口、坏行、往返保真 |
| `tz_demo.py` | 日期时间与时区：精度、会话时区、夏令时、Parquet 往返 |
| `order_demo.py` | 排序稳定性：NULL/NaN 位置、并列顺序不确定、LIMIT 会取到不同的行 |
| `partition_demo.py` | 多文件与分区表：glob 读法、schema 冲突、分区裁剪、分区写 |
| `window_demo.py` | 窗口函数 + 排名全家桶：默认 frame 是 RANGE 还是 ROWS、frame 家族、时间滑动窗口（RANGE + INTERVAL）、EXCLUDE、每行一个窗口宽度、命名窗口、QUALIFY、LAG/LEAD，以及 9 个排名函数逐个对账 |
| `agg_demo.py` | 聚合函数语义：分位数插值、众数、arg_max 并列、字符串聚合顺序、整数求和溢出 |
| `setop_demo.py` | 集合运算与去重：EXCEPT/INTERSECT 里的 NULL、UNION、去重保留哪一行 |
| `regex_demo.py` | 正则与字符串：分组编号、整串 vs 子串、替换、切分、位置、中文与 Emoji 的字节/字符 |
| `dml_demo.py` | 增删改：UPDATE/DELETE/INSERT、upsert、子查询快照、RETURNING、事务 |
| `schema_demo.py` | Schema 演进：ALTER TABLE、标识符大小写、类型转换、读不一致的 schema、拼表 |
| `timeseries_demo.py` | 时间轴与序列生成：端点语义、时间类型、补齐空档、截断、间隔加减 |
| `approx_demo.py` | 近似计算 vs 精确：HLL 误差方向与量级、近似分位数、histogram、值不值 |
| `arith_demo.py` | 数值与算术边界：除法语义、取模符号、舍入规则、整数溢出、除以零 |
| `groupsets_demo.py` | 多维聚合：GROUPING SETS / ROLLUP / CUBE，以及 Polars 侧的手工复刻 |
| `pivot_demo.py` | 透视与重塑：PIVOT / UNPIVOT 的形状、缺失组合填充、往返保真 |
| `nested_demo.py` | 嵌套类型：LIST / STRUCT / MAP 与 DuckDB 2.0 的 lambda 语法变更 |
| `plan_demo.py` | 查询计划：EXPLAIN 的两种形状、投影裁剪、过滤下推到底省了多少读盘 |
| `sample_demo.py` | 采样与随机：system / bernoulli / reservoir、种子可复现性 |
| `constraint_demo.py` | 约束与完整性：PK / FK / CHECK / NOT NULL、序列 |
| `ddl_demo.py` | 视图、宏与持久化对象：CREATE VIEW / MACRO / SEQUENCE，物化视图的缺席 |
| `memory_demo.py` | 内存上限与落盘：memory_limit、temp_directory、流式引擎 |
| `exists_demo.py` | 存在性查询与半连接：EXISTS / IN / NOT IN 与 semi / anti join |
| `recursive_demo.py` | 递归 CTE 与迭代计算：WITH RECURSIVE 与 Polars 侧的替代写法 |
| `fault_demo.py` | 容错模式与坏数据：ignore_errors / store_errors / try_cast |
| `compress_demo.py` | 压缩与编码：默认压缩差多少、压缩矩阵、zstd 级别曲线、字典编码、行组大小 |
| `skew_demo.py` | 数据倾斜：热点分布长什么样、GROUP BY 怕不怕、JOIN 的 build 侧悬崖 |
| `type_demo.py` | 类型系统全景：两边各有哪些类型、逐一对位总表、Parquet 往返会变型、隐式转换规则 |
| `enum_demo.py` | ENUM / Categorical：三种枚举的排序规则、cast、未知值、物理码与往返 |
| `blob_demo.py` | BLOB / 二进制：字面量陷阱、四个编解码函数、VARCHAR↔BLOB cast、长度与往返 |
| `uuid_demo.py` | UUID：原生类型 vs 自己模拟、大小写这个最大的坑、排序、parquet 往返 |
| `quantifier_demo.py` | 量词 ANY/ALL、相关标量子查询（优化器改写成 delim join）、LATERAL、UNNEST vs explode |
| `sql_sugar_demo.py` | SQL 语法糖逐条对账：GROUP BY ALL / ORDER BY ALL / EXCLUDE / REPLACE / FILTER / IS DISTINCT FROM / NULLS FIRST |
| `fts_demo.py` | 全文本搜索：DuckDB 的 fts 扩展（倒排索引 + BM25）vs Polars 只能硬扫 |
| `bounds_demo.py` | 时间戳与日期的边界：各类型能表示到哪一年、越界时谁报错、Python 端的静默降级 |
| `collation_demo.py` | 排序规则与中文排序：COLLATE 改的是比较语义、144 个 ICU 规则、Polars 没有 COLLATE |
| `math_demo.py` | 数学函数语义：`log()` 在 DuckDB 是 log10、在 Polars 是自然对数；定义域边界、浮点精度、函数集合 |
| `similarity_demo.py` | 字符串相似度 / 编辑距离：DuckDB 8 个内置函数 vs Polars 零个；2.0.1 起**全部按字符算**（2.0.0 按 UTF-8 字节） |
| `parquet_meta_demo.py` | Parquet 元数据内省 + 行组统计裁剪：zonemap 在哪儿、剪掉了多少、两边能不能看见 |
| `concurrency_demo.py` | 并发 / 锁 / 多进程：文件锁、只读连接插队、WAL 崩溃恢复、MVCC、Polars 静默丢数据 |
| `attach_demo.py` | ATTACH 多库 + 跨库 join + catalog 内省：DuckDB 有「库」和元数据，Polars 只有文件 |
| `ranking_demo.py` | 排名函数全家桶：DuckDB 9 个 vs Polars 对齐 4 个 / 手搓 3 个 / 语义不同 1 个 / 没有 1 个 |
| `object_demo.py` | 数据库对象：生成列（引擎强制 vs 靠自觉、不落盘）、注释（能挂什么、存不存）、临时表（会话级、不落盘） |
| `config_demo.py` | 调引擎与改配置：表函数与 `CALL`、Polars 自带的 SQL（方言小得多）、连接级 `SET` vs 进程级环境变量 |
| `materialize_demo.py` | 结果物化方式的代价：Arrow / numpy / 元组 / 字典几条通道，代价差一个数量级，语义还不一样 |
| `columnar_demo.py` | 列式存储：行组里按列分段、投影下推的代价、按列压缩，以及「列式不是 DuckDB 对 Polars 的差异点」 |
| `reader_demo.py` | 读 parquet 的四个 reader 对照：口径不对数字能差 102 倍、DuckDB 慢在物化不在读、行组数决定谁能用上并行 |
| `arrow_demo.py` | Arrow 的三层版本 + 零拷贝的边界 + 三个框架的脾气：ABI 里没有版本号、共享靠的是布局与所有权回调、零拷贝是列的性质、类型会断也会改、Arrow IPC 文件只有一边能读、polars 吃 DuckDB relation 会静默给错形状 |
| `prune_probe_demo.py` | 行组裁剪的探针：把「跳没跳过」变成「报没报错」，不靠计数器就测出 Polars 到底剪没剪 |
| `merge_demo.py` | MERGE INTO：一条语句里的改、插、删，和 Polars 侧的手工复刻逐行对账 |
| `temporal_demo.py` | 时间分桶：`closed` / `label` / `every` / `period` 四个旋钮，三个会静默改数（多算、丢行、重复计） |
| `unicode_demo.py` | Unicode 文本：预组合 vs 分解形、去重多一个 join 漏一半、NFC 是唯一公共路径、grapheme 只有 DuckDB 有 |
| `json_full_demo.py` | JSON 扩展全特性：57 个函数逐个点名（取值 / 探针 / Schema / 拆解 / 构造 / 合并 / 聚合 / 读取器 / 脏数据 / 序列化 / GeoJSON），最后一节自动对账「一个没漏」 |
| `polars_sql_demo.py` | Polars 自带的 SQL：2.2 补上的 DML / 视图 / 宏 / 查询参数 / COPY / 窗口 frame 偏移 / PIVOT，逐条跟 DuckDB 对账，还缺什么也逐条点名 |
| `sql.py` | 临时跑一条 SQL（绕开 duckdb CLI 的版本问题） |

其他开关：

```bash
uv run python src/duckdb_demo.py --explain     # 打印 DuckDB 执行计划
uv run python src/polars_demo.py --explain     # 打印 Polars 优化后计划
uv run python src/benchmark.py --source duckdb # DuckDB 读物化后的 .duckdb 文件
uv run python src/benchmark.py --json out.json # 结果写成 JSON
uv run python src/streaming_demo.py --rows 8000000  # 换更大的数据量
uv run python src/udf_demo.py --rows 200000        # 换更小的数据量
uv run python src/interop.py --extension           # 试装 duckdb 的 polars 扩展（要联网）
uv run python src/scaling_demo.py --rows 8000000 --threads 1,2,4,8
uv run python src/asof_demo.py --trades 800000 --quotes 400000
uv run python src/json_demo.py --rows 500000
uv run python src/index_demo.py --rows 8000000 --rounds 5
uv run python src/decimal_demo.py --rows 200000     # 换更小的金额笔数
uv run python src/order_demo.py --rows 500000       # 换更小的排序样本
uv run python src/partition_demo.py --files 500     # 换更多的小文件
uv run python src/join_demo.py --repeat 3          # 换更少的重复次数
uv run python src/write_demo.py --repeat 3
uv run python src/tz_demo.py --repeat 3
uv run python src/window_demo.py --rows 2000000 --repeat 5
uv run python src/agg_demo.py --rows 2000000 --repeat 5
uv run python src/setop_demo.py --rows 2000000 --repeat 5
uv run python src/regex_demo.py --rows 1000000 --repeat 5
uv run python src/dml_demo.py --rows 2000000 --repeat 5
uv run python src/schema_demo.py --rows 2000000 --repeat 5
uv run python src/timeseries_demo.py --rows 2000000 --repeat 5
uv run python src/approx_demo.py --rows 10000000 --repeat 5
uv run python src/arith_demo.py --rows 5000000 --repeat 5
uv run python src/groupsets_demo.py --rows 2000000 --repeat 5
uv run python src/pivot_demo.py --rows 2000000 --repeat 5
uv run python src/nested_demo.py --rows 2000000 --repeat 5
uv run python src/plan_demo.py --rows 2000000 --repeat 5
uv run python src/sample_demo.py --rows 5000000 --repeat 5
uv run python src/constraint_demo.py --rows 2000000 --repeat 5
uv run python src/ddl_demo.py --rows 2000000 --repeat 5
uv run python src/memory_demo.py --rows 2000000 --repeat 5
uv run python src/exists_demo.py --rows 2000000 --repeat 5
uv run python src/recursive_demo.py --rows 2000000 --repeat 5
uv run python src/fault_demo.py --rows 2000000 --repeat 5
uv run python src/compress_demo.py --rows 500000 --repeat 3   # 行数别开太大：zstd 高级别很贵
uv run python src/skew_demo.py --rows 2000000 --repeat 5
uv run python src/quantifier_demo.py --rows 100000 --repeat 5
uv run python src/fts_demo.py --rows 50000 --repeat 5
uv run python src/fts_demo.py --extension            # 试装 duckdb 的 fts 扩展（要联网）
uv run python src/math_demo.py --rows 2000000 --repeat 5
uv run python src/similarity_demo.py --pairs 20000 --repeat 5
uv run python src/parquet_meta_demo.py --rows 1000000 --repeat 5
uv run python src/concurrency_demo.py --hold 3    # 持锁进程待多久（秒）
uv run python src/ranking_demo.py --rows 2000000 --repeat 5
uv run python src/object_demo.py --rows 2000000 --repeat 5
uv run python src/config_demo.py --rows 2000000 --repeat 5
uv run python src/materialize_demo.py --rows 2000000 --repeat 5
uv run python src/columnar_demo.py --rows 2000000 --repeat 5
```

用 DuckDB 交互式探索数据：

```bash
uv run python src/sql.py "SELECT region, count(*) AS n FROM orders GROUP BY 1 ORDER BY n DESC"
uv run python src/sql.py --source parquet "SELECT * FROM users LIMIT 5"
```

> **别直接用 `duckdb data/demo.duckdb`**：DuckDB 2.x 写出的存储格式是 v999，而系统里装的
> duckdb CLI（1.5.3）只认 v64~v68，会报 `Trying to read a database file with version number 999`。
> 用 `src/sql.py` 走 Python 侧的 DuckDB，版本和项目里其他地方一致，不会有这个问题。

## CI

`.github/workflows/ci.yml` 在 **Linux 和 macOS 两个平台**上跑同一套流程（matrix 分开，`fail-fast: false`）：

1. **装环境**：`astral-sh/setup-uv` 按 `.python-version` 装 Python 3.13，`uv sync --locked` 按 `uv.lock` 装依赖 —— 锁文件跟 `pyproject.toml` 对不上就直接失败，不让它悄悄漂。
2. **lint**：`ruff format --check` + `ruff check`（跟本仓库的要求一致）。
3. **跑全部 demo**：`scripts/ci_demos.sh` 把 `src/` 下每个 demo 都跑一遍，任何一个非零退出码就判失败。
4. **存档**：每个 demo 的完整输出（`.out`，含性能表和逐值对账的结论）连同汇总表 `SUMMARY.md` 上传成 artifact，保留 14 天；汇总表同时贴到 CI 页面，不用下载 artifact 就看得到哪个 demo 挂了。

CI 里的规模是**特意调小**的（`--rows 200000 --repeat 3`）—— CI 要的是「跑通 + 存档」，不是测性能。想看真实数字在本地跑 `scripts/bench.sh 1000000 5`。

本地可以原样复现 CI 跑的每一行：

```bash
bash scripts/ci_demos.sh 200000 3 ci-out    # 输出目录默认 ci-out/
```

`ci_demos.sh` 负责把每个 demo 的规模开关对上（`--rows` / `--repeat` / `--repeats` / `--rounds` / `--files` / `--trades` / `--quotes` / `--keys` —— 每个 demo 叫的名字都不一样），并且**所有 demo 都会跑完**再汇总：这样 CI 挂掉时，artifact 里照样能看到其它 demo 的输出，而不只是第一个失败的那个。

汇总表里的「用时」是**毫秒**：按秒算的话，69 个 demo 里有一大半会被抹成 `0s` —— 分不出「快」和「更快」，也看不出有没有卡住。它量的是从拉起进程到退出的整段墙钟时间，每个 demo 都要先付约 250ms 的固定开销（启动 Python + import polars/duckdb），所以「不到 300ms」的那几个基本上只付了这份开销。

> **加了新 demo，要把它补进 `scripts/ci_demos.sh` 的清单。** 脚本会检查 `src/` 下有没有「能直接跑却不在清单里」的脚本，有就报错退出 —— 因为这种漏法是**静默**的（CI 照样绿，新 demo 一次都没跑过）。

两个平台各存各的 artifact（`demo-output-ubuntu-latest` / `demo-output-macos-latest`），别混着看 —— macOS 上没有 `/proc`，机器状态的读法不一样（`os.getloadavg()` / `ru_maxrss` / `os.sysconf`），报出来的负载数字跟 Linux 本来就不可比。

## 数据模型

`src/gen_data.py` 用固定随机种子（`SEED = 42`）生成，数据跨机器可复现。

**orders**（事实表，100 万行）

| 列 | 类型 | 说明 |
| --- | --- | --- |
| `order_id` | i64 | 主键 |
| `user_id` | i64 | 外键 → users |
| `order_ts` | timestamp[ns] | 下单时间，落在 2023-07 ~ 2025-06 |
| `region` | str | 华东/华北/华南/西南/华中 |
| `category` | str | 数码/家居/服饰/食品/美妆/运动 |
| `channel` | str | app/web/小程序/门店 |
| `quantity` | i32 | 数量 |
| `unit_price` | f64 | 单价 |
| `revenue` | f64 | 金额 = quantity × unit_price |
| `is_returned` | bool | 退货标记，退货率与渠道相关（门店最高 18%） |

**users**（维表，2 万行）：`user_id`、`signup_date`、`country`、`tier`。

用户订单数服从幂律分布（少量高频用户）；数据时间跨度大于分析窗口，让 `WHERE` 过滤真正做功。

**分析窗口**：`[2024-01-01, 2024-07-01)`，左闭右开。

### 各 demo 自己的数据集

后面的 demo 各带一份自己的数据（都是脚本自己造的，重复跑同一个规模就直接复用）：

| 文件 | 规模 | 列 | 用来演示 |
| --- | --- | --- | --- |
| `scale_orders.parquet` / `scale_users.parquet` | 400 万订单 / 5 万用户 | 与 `orders`/`users` 同构 | 线程扩展性（量足够大才看得出线程差异） |
| `asof_trades.parquet` | 40 万笔成交 | `symbol`、`ts`、`qty` | ASOF JOIN |
| `asof_quotes.parquet` | 20 万条报价 | `symbol`、`ts`、`px` | ASOF JOIN（单独一份是刻意的：时间序列 join 的右表要能乱序，才能测出排序要求的坑） |
| `json_events.ndjson` | 20 万行 | `event_id`、`user_id`、`event_type`、`ts`、`amount`、`props`（含嵌套 STRUCT/LIST） | JSON 与嵌套类型 |
| `json_bigint.ndjson` | 3 行 | 超大整数 | JSON 大整数精度 |
| `json_docs.ndjson` | 20 万行 | `doc_id`、`name`、`amount`、`city`、`event`、`user`（嵌套）、`tags`（数组） | JSON 扩展全特性（主线数据源） |
| `json_mixed.ndjson` | 4 行 | 同一个键在不同行里是不同类型 | JSON 扩展全特性（类型不一致时两边怎么和解） |
| `json_dirty.ndjson` | 3 行 | 第 2 行是**坏的**（截断的 JSON） | JSON 扩展全特性（`json_valid` / `ignore_errors`） |
| `json_array.json` | 2 个对象 | 顶层是 **JSON 数组**（不是 NDJSON） | JSON 扩展全特性（读同一个文件，四个读取器四种结果） |
| `index_customers_sorted_*.parquet` | 500 万行 | `customer_id`、`name`、`region`、`balance` | 索引与点查（**按主键排序**） |
| `index_customers_shuf_*.parquet` | 500 万行 | 同上（**整行随机置换**） | 索引与点查（对照组） |
| `decimal_amounts_1000000.parquet` | 100 万笔金额 | `id`、`amount`（最小单位 0.0001 元）、`amount_units`（整数最小单位，**精确答案的基准列**） | 金额与 Decimal |
| `write_demo/` | 每次运行产出（目录**不清空**，旧文件会越攒越多） | 各种写入产物 | 写入路径与事务（覆盖/原子替换/压缩） |
| `csv_demo/` | 每次运行覆盖同名文件 | 各种 CSV 样本（含坏行、超采样窗口的值） | CSV 读写与往返保真 |
| `tz_demo/` | 每次运行覆盖同名文件 | `duckdb_ts.parquet`、`polars_ts.parquet`（两边各写一份时间戳） | 日期时间与时区（Parquet 往返） |
| `bounds_demo/` | 每次运行覆盖同名文件 | `extreme.parquet`（上界值）、`normal.parquet`（对照组） | 时间戳与日期的边界（Parquet 往返） |
| `compress_demo/` | 每次运行覆盖同名文件 | 压缩矩阵 / zstd 各级别 / 各种行组大小的 parquet | 压缩与编码（压缩参数、行组大小） |
| `parquet_meta/` | 文件名带行数，**永远不覆盖** | `sorted_<行数>.parquet`（按 `v` 排序落盘）、`shuffled_<行数>.parquet`（同内容、顺序打乱） | Parquet 元数据内省 + 行组统计裁剪（**两份内容完全一样，只有行组布局不同**） |

`index_customers_*` 和 `parquet_meta/` 的文件名里带行数：换个 `--rows` 就是另一份文件，**永远不覆盖已有数据**。

`concurrency_demo` 和 `attach_demo` **不往 `data/` 里写任何东西** —— 它们的实验数据全在 `tempfile.mkdtemp()` 建的临时目录里，跑完当场删掉（只删自己建的那个目录）。理由很直接：这两个 demo 测的正是「多进程同时碰同一个文件」，实验目录必须是**干净的、独占的** —— 要是落在 `data/` 里，跟别的 demo 并发跑就测不准了。

## 三条对照查询

| 查询 | DuckDB | Polars |
| --- | --- | --- |
| 区域 × 类目汇总 + 区域内 Top-3 | `GROUP BY` + `RANK() OVER` + `QUALIFY` | `group_by` + `rank().over()` + `filter` |
| 每日收入趋势 | `order_ts::DATE` + `GROUP BY` | `.dt.date()` + `group_by` |
| 高价值客户 Top 20 | `GROUP BY` + `ORDER BY … LIMIT` | `group_by` + `sort` + `head` |

完整 SQL 见 `src/duckdb_demo.py`，完整表达式链见 `src/polars_demo.py`。

## 基准结果

100 万订单 / 2 万用户。每个场景**跑 5 轮**，每轮进程内重复 5 次取中位数，
表里是 **5 轮的中位数**（本机实测，**仅供参考，硬件差异很大**）：

**场景 A：两边都直接扫描同一份 Parquet**

| 查询 | DuckDB(ms) | Polars(ms) | 更快 | 等价 |
| --- | --- | --- | --- | --- |
| 区域 × 类目 Top-N | 50.5 | 23.6 | Polars 2.14× | ✅ |
| 每日收入趋势 | 43.2 | 23.4 | Polars 1.85× | ✅ |
| 高价值客户 Top 20 | 44.6 | 31.3 | Polars 1.43× | ✅ |

**场景 B：DuckDB 读物化后的 `demo.duckdb`，Polars 仍读 Parquet**

| 查询 | DuckDB(ms) | Polars(ms) | 更快 | 等价 |
| --- | --- | --- | --- | --- |
| 区域 × 类目 Top-N | 11.0 | 23.8 | DuckDB 2.16× | ✅ |
| 每日收入趋势 | 7.4 | 23.4 | DuckDB 3.16× | ✅ |
| 高价值客户 Top 20 | 10.9 | 30.0 | DuckDB 2.75× | ✅ |

**结论**：直接扫 Parquet 时 Polars 更快；但 DuckDB 读自己的存储格式快得多 —— **存储格式带来的差异（2.2~3.2×）大于引擎本身的差异（1.4~2.1×）**。选型时先决定存储格式，再谈用什么引擎。

另外注意：这个量级下两个引擎都在 6~50 ms，单次数字会跟着机器负载浮动 —— 场景 A 和场景 B 是**两次独立运行**，Polars 那两列测的是同一个查询（读同一份 parquet），Top 20 场景 A 那轮是 31.3 ms、场景 B 那轮是 30.0 ms。

> **为什么是 5 轮取中位数，而不是一轮**：单轮之间能差出一倍 ——
> 场景 A 的「区域 × 类目 Top-N」Polars 侧，5 轮里有一轮飘到 32.8 ms，
> 场景 B 的「每日收入趋势」DuckDB 侧在 6.1~8.4 ms 之间跑。
> 只报一轮等于报一个随机数。**单次测量没有意义**，
> 本项目默认进程内重复 5 次取中位数，再跨进程跑 5 轮取中位数，
> 并保留 `--json` 便于做多轮统计。

## 语义差异（踩坑记录）

两个引擎默认行为并不一致，这是本项目最有价值的部分。以下每一条都在代码里跑过、对过账，
要么给出了显式对齐的写法，要么明确标出「没有对齐办法、只能靠约定避开」：

> **第 1~304 条比的是「DuckDB vs Polars」**；
> **第 305~323 条比的是「Polars 2.1 vs Polars 2.2」** ——
> 这是**同一个引擎换了版本**之后自己变了的地方，升级前必须重查。
> 这一段的两版对照是用一个独立的 venv（`polars==2.1.0`）跟本项目的 venv（`2.2.0`）
> 各跑一遍同一段代码量出来的，报错原文照抄。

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
| 250 | 注释的持久性 | **写进 .duckdb 文件**，重开连接还在 | 没有这层 | 数据字典写在库里比维护一张 README 表可靠 |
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
| 309 | `from_dicts` 遇到多出来的键 | —— | **2.2 起抛 `ComputeError: extra key in dict 1: "b"`**（2.1 静默丢掉那个键） | 显式给 schema，或先把键统一 |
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

第 8~10 条在下面三节里展开：`方言差异专场`、`流式处理与内存`、`自定义函数（UDF）`；
第 11~14 条在 `ASOF JOIN（时间序列 join）`、第 15~17 条在 `JSON 与嵌套类型`、第 18~20 条在 `索引与点查` 里展开；
第 21~25 条在 `NULL 与三值逻辑`、第 26~27 条在 `金额与 Decimal`、第 28~29 条在 `JOIN 全景`、
第 30~33 条在 `写入路径与事务`、第 34~36 条在 `CSV 读写与往返保真`、第 37~41 条在 `日期时间与时区`、
第 42 条在 `排序稳定性`、第 43~47 条在 `多文件与分区表`、第 48 条在 `自定义函数（UDF）` 里展开。
第 49~83 条在 `窗口函数`、`聚合函数语义`、`集合运算与去重`、`正则与字符串`、`增删改（DML）`、
`Schema 演进`、`时间轴与序列生成`、`近似计算 vs 精确` 里展开；
第 84~90 条在 `数值与算术边界` 里展开；第 91~92 条在 `多维聚合：GROUPING SETS / ROLLUP / CUBE`、
第 93~96 条在 `透视与重塑：PIVOT / UNPIVOT`、第 97~99 条在 `容错模式与坏数据` 里展开；
第 100~105 条在 `嵌套类型：LIST / STRUCT / MAP`、第 106~110 条在 `查询计划：EXPLAIN 与投影裁剪`、
第 111~115 条在 `采样与随机`、第 116~118 条在 `约束与完整性`、
第 119~121 条在 `存在性查询与半连接`、第 122~124 条在 `递归 CTE 与迭代计算`、
第 125~129 条在 `视图、宏与持久化对象`、第 130~134 条在 `内存上限与落盘` 里展开；
第 135~136 条在 `类型系统全景对照`、第 137~141 条在 `ENUM / Categorical：三种枚举，三种脾气`、
第 142~148 条在 `BLOB / 二进制：字节、编码、base64`、第 149~156 条在 `UUID：原生类型 vs 自己模拟` 里展开；
第 157~159 条在 `量词与相关子查询：SQL 的一等公民`、第 160~164 条在 `同一节的相关子查询 / LATERAL / UNNEST`、
第 165~169 条在 `SQL 语法糖对照：八条糖逐条对账`、第 170~171 条在 `全文本搜索：DuckDB 有扩展，Polars 没有`、
第 172~182 条在 `时间戳与日期的边界`、第 183~190 条在 `排序规则与中文排序` 里展开；
第 191~198 条在 `数学函数语义：同一个 log()，两个底数`、
第 199~200 条在 `字符串相似度与编辑距离：DuckDB 有 8 个，Polars 有 0 个`、
第 201~203 条在 `Parquet 元数据内省与行组裁剪` 里展开；
第 204~214 条在 `并发、锁与多进程访问：DuckDB 拒绝，Polars 不设防`、
第 215~226 条在 `ATTACH 与 catalog 内省：DuckDB 有「库」，Polars 只有「文件」` 里展开；
第 227~235 条在 `排名函数全家桶：DuckDB 有 9 个，Polars 直接对齐 4 个` 里展开、
第 236~244 条在 `结果物化方式的代价：把数据拿出引擎的几条通道` 里展开；
第 245 条（rank 的并列口径）在 `窗口函数` 和 `排名函数全家桶` 两节里都展开，
第 246~251 条（生成列 / 注释 / 临时表）在 `数据库对象：生成列、注释、临时表` 里、
第 252~255 条（表函数 / CALL / Polars 的 SQL）在 `调引擎与改配置：表函数、CALL、会话设置` 里、
第 256~259 条（配置的作用域 / 时机 / 读回 / 校验）同样在 `调引擎与改配置` 里展开；
第 260~265 条（列式 / 一列一个文件 / 读一列的代价 / 压缩粒度 / 自带存储格式 / 原地更新）
在 `列式存储：行组里按列分段` 里展开；
第 266~268 条（读 parquet 的口径 / 「读慢」慢在哪 / 并行粒度）在
`读 parquet 到底谁快：四个 reader 的口径对照` 里展开。
第 269~275 条（Arrow 的三层版本 / ABI 里没有版本号 / 零拷贝是列的性质 / 类型会断会改 /
三个框架三种性格 / Arrow IPC 文件的互通范围 / polars 吃 DuckDB relation 的坑）在
`Arrow 的三层版本，和「零拷贝」到底在哪儿断` 里展开；
第 276~277 条（过滤下推的计划层面 vs 统计层面 / 「跳没跳过」能不能测）在
`查询计划：EXPLAIN 与投影裁剪` 和 `行组裁剪的探针` 里展开；
第 278~281 条（一条语句改插删 / 重复键 / NULL 键 / 原子性）在
`MERGE INTO：一条语句里的改、插、删` 里展开；
第 282~286 条（分桶默认值 / 旋钮静默改数 / every 与 period / 按时间列滚动 / 指数加权移动平均）在
`时间分桶：同一批时间戳，两边怎么切` 里展开；
第 287~292 条（规范等价性 / 规范化函数 / 兼容性分解 / strip_accents / grapheme / 大小写映射改长度）在
`Unicode 文本：肉眼一样，字节可以不一样` 里展开；
第 293~296 条（时间滑窗的左端点 / EXCLUDE / 每行一个窗口宽度 / 小数窗口宽度）在
`窗口函数` 里展开；
第 297~304 条（2.0.1 的八条变更：相似度函数的粒度 / MERGE 的重复键 / epoch_us 的取整 /
epoch_ms 的回归 / pytz 依赖 / fsum 补偿 / 并行聚合确定性 / 量词吃数组）分别在
`字符串相似度与编辑距离`、`MERGE INTO`、`日期时间与时区`、`金额与 Decimal`、
`量词与相关子查询` 里展开。
第 305~323 条（Polars 2.2 的十九条变更：`str.find` 的偏移 / `mean`·`median` 的类型 /
SQL 字符串函数的类型 / 标量参数的报错类型 / `from_dicts` 的严格性 / SQL 的 DML /
主键不生效 / 视图与宏 / 窗口 frame 偏移 / PIVOT / 正则函数 / 分位数 / 查询参数 /
POSITIONAL JOIN 与 LATERAL / UNNEST WITH ORDINALITY / 还差什么 / 多维聚合 / COPY /
新 Python API）分别在
`正则与字符串`、`聚合函数语义`、`增删改（DML）`、`约束与完整性`、
`视图、宏与持久化对象`、`窗口函数`、`透视与重塑`、`量词与相关子查询`、
`多维聚合`、`调引擎与改配置` 里展开；
第 305~323 条里凡是跟「Polars 自带的 SQL」有关的，
都在 `调引擎与改配置` 的 §3「Polars 自带的 SQL」里有一张**逐条实测的总表**
（Polars 2.1 / Polars 2.2 / DuckDB 三列并排，报错原文照抄）。

两边都能把过滤和投影下推到 Parquet 扫描，用 `--explain` 可以直接看到：

- DuckDB：`Table Scan → Filters: (order_ts >= …) AND NOT is_returned`，且 Hash Join 会生成 `Dynamic Filters` 反向优化扫描
- Polars：`Parquet SCAN → SELECTION: (col("is_returned").not() & (…))`，投影从 10 列裁到 7 列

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

但**格式通用 ≠ 语义通用**：默认类型和名次规则仍要显式对齐（见上面第 2、3、7 条）。选型时的实用结论是：想让两个引擎都能碰的数据存 Parquet 最安全；引擎私有的 `.duckdb` 一旦落盘就把引擎锁死了。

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

## ASOF JOIN（时间序列 join）

`uv run python src/asof_demo.py` 用同一份数据（40 万笔成交 × 20 万条报价），
把「拿成交时刻之前最近的一条报价」这件事在两个引擎里各写一遍，再逐值对账。

四个语义差异（都是静默的错数据，不报错）：

| # | 差异 | DuckDB | Polars | 对齐方式 |
| --- | --- | --- | --- | --- |
| 1 | 默认连接类型 | `ASOF JOIN` 是 **INNER** —— 匹配不上的行直接消失 | `join_asof` 是**左连接** —— 匹配不上给 null，行还在 | DuckDB 侧写 `ASOF LEFT JOIN` |
| 2 | 并列时间戳 | 取右表物理顺序的**第一条**（10.0） | backward 取命中点往前扫到的**最后一条**（11.0） | 右表加确定性 tie-break 键，或保证 (symbol, ts) 唯一 |
| 3 | 输入要不要先排序 | 不要求，引擎自己排 | 要求有序，但**带 `by` 分组时只警告不报错** | Polars 侧永远先 `sort(["symbol","ts"])` |
| 4 | 容忍窗口 | 没有 `tolerance` 参数 | 原生 `tolerance=` 参数 | DuckDB 侧用 `ASOF LEFT JOIN` + ON 里加不等式 |

第 1 条最容易踩：5 行的成交里有一笔早于所有报价，DuckDB 侧**根本不返回这一行**（5 行 vs 6 行）。
写成 `ASOF LEFT JOIN` 之后两边逐值完全一致 ✅。

第 3 条是雷区 —— 报价表倒着排（最新的在最前面）时：

| 引擎 | 结果 |
| --- | --- |
| DuckDB | 5 行，px = `[10.0, 10.0, 20.0, 20.0, 30.0]`（引擎自己排，结果不变） |
| Polars 不排序 | 6 行，px = `[None, None, None, 20.0, 20.0, 30.0]` |
| Polars 排序后 | 6 行，px = `[None, 10.0, 10.0, 20.0, 20.0, 30.0]` ✅ |

**顺序错了，但 Polars 照样返回了结果** —— 没有报错，只有结果不对。`join_asof` 在**不带** `by` 时会检查顺序（不有序直接抛错），
一旦用了 `by` 分组（真实场景基本都要用），检查就只剩一条警告。

第 4 条：容忍窗口 = 60 秒时，两边都是 `[10.0, 12.0, None]`（最后一笔距离上一条报价 90 秒 > 60 秒 → null）。
边界是闭区间 —— 差值正好等于 tolerance 时仍然匹配。DuckDB 不加条件会给 `[10.0, 12.0, 12.0]`。

大数据对账：40 万行 × 4 列逐值一致 ✅（这份数据里成交时间戳刻意和报价错开了 500 微秒，不存在并列；
场景 2 说明了有并列时两边会选到不同的行）。

性能（40 万成交 × 20 万报价，本机，load1 = 3.3）：

| 做法 | 耗时 (ms，中位数) |
| --- | --- |
| DuckDB ASOF JOIN（端到端，含扫 parquet） | 88.8 |
| Polars `join_asof`（只算 join，输入已排序） | **11.1** |
| Polars 读 parquet + 排序 | 46.3 |
| Polars 端到端（读 + 排 + join） | 66.0 |

- 只看 join 这一步：Polars 11.1 ms vs DuckDB 88.8 ms，快 8.0×。
- 但 DuckDB 那 88.8 ms 里**已经包含了把右表排好**的成本；Polars 端到端 66.0 ms 比「只算 join」多了 54.9 ms，
  这 54.9 ms 就是「Polars 必须自己排序」的代价（单独测的「读 parquet + 排序」是 46.3 ms）—— DuckDB 一次 ASOF JOIN 就把它藏起来了。
- 结论：**Polars 两头都快 —— join 这一步快 8.0×，端到端也快 1.35×（66.0 ms vs 88.8 ms）**；
  但 DuckDB 的写法更省心（不用管排序，也不用管 INNER/LEFT 的默认差异）。

## JSON 与嵌套类型

`uv run python src/json_demo.py` 用同一份 20 万行 NDJSON，比两个引擎读同一份 JSON 之后的行为。

**类型推断：6 列里 5 列一致**，唯一不一致的是 `ts`：

| 列 | DuckDB | Polars |
| --- | --- | --- |
| `event_id` / `user_id` | BIGINT | Int64 |
| `event_type` | VARCHAR | String |
| `amount` | DOUBLE | Float64 |
| `props` | `STRUCT("source" VARCHAR, campaign STRUCT(id BIGINT, "name" VARCHAR), "value" DOUBLE, flags VARCHAR[])` | `Struct{source=String, campaign=Struct{id=Int64, name=String}, value=Float64, flags=List(String)}` |
| `ts` | **TIMESTAMP** | **String** |

`ts` 的差异不是 bug，是两边「顺手多做了」的事：DuckDB 的 JSON 读取器认出 ISO-8601 字符串直接推成 TIMESTAMP，
Polars 的 `read_ndjson` 只做 JSON 类型映射，字符串就是字符串。对齐办法：Polars 侧 `str.to_datetime()`，
DuckDB 侧 `read_json(..., timestampformat=…)` 或直接 `::TIMESTAMP`。
不对齐的代价：按 `ts` 过滤/排序时 Polars 侧是在**比字符串**，格式一旦不统一（比如有人写成 `2024-1-5`）排序结果就是错的，而且不报错。

**大整数：两边读出来的数不是同一个数。**

| 原始值 | DuckDB | Polars |
| --- | --- | --- |
| 1 | 1.0 | 1 |
| 99999999999999999999 | **1e+20** | 99999999999999999999 |
| 12345678901234567890 | **1.2345678901234567e+19** | 12345678901234567890 |

DuckDB 的 JSON 读取器没有 UHUGEINT，超大整数会退化成 DOUBLE，**精度直接没了**；Polars 推断成 Int128，一个不丢。
对账时要拿「原始 JSON 文本」比，别拿读进来的列比。

**取嵌套字段：两边的写法完全不同。** DuckDB 有 JSON 路径：

- `json_extract(j, '$.props.value')` 返回的是 **JSON 类型**，不是数字 —— 值是**原文**（字符串会带引号，比如 `"双十一"`），要数字得自己 `::DOUBLE`。
- `json_value(j, '$.props.value')` 看起来该给个类型，其实**返回 VARCHAR**，`'9.5'` 还是字符串。
- `->` 返回 JSON，`->>` 返回 VARCHAR，分别等价于 `json_extract` / `json_extract_string`。
- 路径不存在时三个函数都返回 NULL，不报错。

Polars 没有「JSON 路径取值」，只有「整份解码」，而且 `str.json_decode` 的 `dtype` 在 2.1 里是**必填参数**：

```python
pl.col("j").str.json_decode(dtype=pl.Struct({...}))   # 忘了 dtype -> TypeError
pl.col("props").struct.field("campaign").struct.field("name")   # 不支持 'a.b.c' 点号路径
```

**嵌套类型（STRUCT / LIST）两边是对齐的** —— 在 Arrow 上是标准格式，DuckDB → Arrow → Polars、
Polars → `con.register()` → DuckDB 两个方向来回转都不丢信息、不丢类型。
真正有差异的是「JSON 文本」这一层。

**代价：JSON 文本列，每抽一个字段就重新解析一次。**

| 做法 | 耗时 |
| --- | --- |
| DuckDB 抽 1 个字段 | 114 ms |
| DuckDB 抽 3 个字段 | 297 ms（每多抽一个字段 ≈ **+91 ms**，基本线性） |
| Polars 整份解码成 struct（20 万行） | 287 ms |
| Polars 解码之后取 3 个字段 | **1.4 ms** |

DuckDB 的 `json_extract` 是「一行一次解析」，抽 N 个字段就解析 N 次；Polars 是「整份解码成 struct」，
解码一次之后取字段是纯内存操作。所以**数据在磁盘上就是 JSON 文本时，DuckDB 侧最好先把需要的字段抽出来落成列**，
别在下游反复抽。

读一份 NDJSON 谁快（load1 = 3.1）：DuckDB `read_json_auto` 242.6 ms vs Polars `read_ndjson` 149.1 ms —— **Polars 快 1.6×**。
两边读出来的行数一致（200,000 / 200,000），`amount` 求和一致（34996936.3200002 vs 34996936.319999985）。

> 这一条**两个引擎的版本都换了，比值也没动**：
> DuckDB 那边把 2.0.0 和 2.0.1 各跑两遍，耗时没有差别（2.0.0：239 / 244 ms；2.0.1：241 / 246 ms）；
> Polars 那边把 2.1.0 和 2.2.0 各跑一遍，比值也没变（2.1.0：238.7 / 125.7 ms = 1.90×；
> 2.2.0：248.3 / 129.5 ms = 1.92×，Python 也从 3.12 换成了 3.13）。
>
> 机器负载会压缩这个比值，但**压不到打平** —— 不过这里有个测法的坑：
> 「DuckDB 跑完 N 遍、再换 Polars 跑 N 遍」这种分组口径在 load 8 时会塌到 **1.07×**，
> 因为先测的那边占了先手、后测的那边在抢 CPU；**交替着测**（A/B/A/B…）才是公平口径，
> 同样的 load 8 下给出的是 1.36~1.41×，空闲时 1.86~1.96×。
> （README 上一版写的「比值一直在 1.5×~1.9× 之间，没有回到打平」用的正是分组口径 ——
> 那个口径在 load 8 时明明塌到了 1.07×。结论碰巧对，支撑它的数不能用。）

→ 上面讲的是 JSON 的**主线**（怎么读、怎么取字段、类型推断的坑、解析代价）。
json 扩展整个函数面的逐个对账见下一节。

## JSON 扩展全特性：57 个函数逐个点名

`src/json_full_demo.py`。DuckDB 的 **json 扩展**整个摊开 —— 不挑主线，**每个函数**都过一遍：

- 扩展目录里一共 **141 个重载**（98 个标量函数 + 31 个表函数 + 11 个宏 + 1 个 pragma），
  **去重后 57 个函数名**；
- 每个函数要么**用起来**、要么**证明用不了**（两个 `__internal_*` 被 DuckDB 在绑定期就拦下来）；
- 最后一节**自动对账**：demo 把自己执行过的每一条 SQL 都过一遍，统计这 57 个名字
  各自在哪一节被真的调用过 —— 「全部特性」是量出来的，不是写出来的。

json 扩展是**静态链接**的（`install_mode = STATICALLY_LINKED`），不联网、不装扩展就能用。

> 口径：本节所有数字都来自 `uv run python src/json_full_demo.py --rows 200000 --repeat 5`
> 的**一次串行**运行（load1 = 1.8）。demo 自己会打印机器状态 —— 共享开发机上绝对值会飘，看相对关系。

### 1. 取值：五种写法，三种返回类型

同一份文档 `{"doc_id":7,"name":"双十一","price":9.5,"active":true,"tags":["a","b"],"user":{…},"note":null}`：

| 写法 | 返回类型 | 取数字 `$.doc_id` | 取字符串 `$.name` |
| --- | --- | --- | --- |
| `json_extract(j, '$.doc_id')` | **JSON** | `7` | `"双十一"`（带引号） |
| `json_extract_string(j, '$.doc_id')` | VARCHAR | `7` | `双十一`（没引号） |
| `json_value(j, '$.doc_id')` | VARCHAR | `7` | `"双十一"`（**带引号**） |
| `j -> '$.doc_id'` | **JSON** | `7` | `"双十一"` |
| `j ->> '$.doc_id'` | VARCHAR | `7` | `双十一` |

→ `json_extract` / `->` 给的是 **JSON 类型** —— 值是 JSON 原文，字符串带引号，要数字得自己 `::INTEGER`。
→ `json_extract_string` / `->>` 给的是**去掉引号的裸文本**。
→ `json_value` 名字像「取值」，**返回 VARCHAR，但给的是 JSON 原文**（repr 实测）：

```
json_extract_string(j, '$.name')    '双十一'
json_value(j, '$.name')             '"双十一"'
j ->> '$.name'                      '双十一'
```

→ 路径不存在时三个函数都返回 NULL，**不报错**。

Polars 侧只有 `str.json_path_match`，返回的永远是字符串：字符串取值两边一致（`'双十一'` vs `'双十一'`），
但 `json_value` 这种「带引号的原文」Polars 给不出来。

### 2. `json_extract_path` 的数组是「并列的路径」，不是「嵌套的路径」

`json_extract_path` 的第二个参数可以是 `VARCHAR[]`，一次取多条路径：

```
json_extract_path(j, ['$.doc_id', '$.user.city'])  →  ['7', '"杭州"']
```

**关键**：数组里每个元素是一条**独立**的路径，并列，不是串起来的。

| 路径数组 | 结果 |
| --- | --- |
| `['$.user', '$.user.city']` | `['{"id":42,…,"city":"杭州"}', '"杭州"']` —— 「user」和「user.city」是两条路，各取各的 |
| `['$.user', '$.tags']` | `['{"id":42,…}', '["a","b"]']` —— 「tags」不是 user 里的东西 |
| `['$.user.city']` | `['"杭州"']` —— 想要「user 里的 city」这一条路径，得写全 |

第二个参数也可以是**一个**路径字符串 —— 那就是普通取值，返回标量：
`json_extract_path(j, '$.user.city')` → `'"杭州"'`，`json_extract_path_text(j, '$.user.city')` → `'杭州'`。

`json_extract` 有同样的重载（第二个参数是路径数组），两者等价（实测一致）。

Polars 侧没有「一次给多个路径」的对应物 —— 只能一条一条写。

### 3. 五个探针：存在性、类型、键、长度、包含

**`json_exists`** —— 路径在不在：`$.doc_id` → True，`$.user.city` → True，`$.user.zip` → False。

**`json_type`** —— 给的是 **DuckDB 的 SQL 类型名**，不是 JSON 的说法：

| 路径 | `json_type` | JSON 里的说法 |
| --- | --- | --- |
| `$.doc_id` | UBIGINT | 整数 |
| `$.price` | DOUBLE | 小数 |
| `$.name` | VARCHAR | 字符串 |
| `$.active` | BOOLEAN | 布尔 |
| `$.tags` | ARRAY | 数组 |
| `$.user` | OBJECT | 对象 |
| `$.note` | NULL | null |

注意整数是 **UBIGINT**（无符号）；负数会变成 BIGINT —— 实测 `json_type('{"n":-1}')` → `BIGINT`。

**`json_keys`** —— 对象有哪些键：`json_keys(j)` → `['doc_id','name','price','active','tags','user','note']`，
`json_keys(j, '$.user')` → `['id','name','city']`。

**`json_array_length`** —— 数组多长。对**不是数组**的值调用返回 **0**（不报错），
只有**路径本身不存在**才返回 NULL：

```
json_array_length(j, '$.tags')      → 2
json_array_length(j, '$.user')      → 0      （对象，不是数组）
json_array_length(j, '$.missing')   → NULL   （路径不存在）
```

**`json_contains`** —— **JSON 语义**的包含（不是字符串包含），而且**两个参数都是整份文档**，
没有「在某条路径下包含」这种用法：

| 左 | 右 | 结果 |
| --- | --- | --- |
| `{"a":[1,2,3]}` | `[1,2]` | True |
| `{"a":[1,2,3]}` | `[1,2,3]` | True |
| `{"a":[1,2,3]}` | `[9]` | False |
| `{"a":{"b":1}}` | `{"b":1}` | True |
| `{"a":{"b":1}}` | `{"b":2}` | False |
| `{"a":"abc"}` | `"abc"` | True |

数组包含是**递归**的（`[1,2,3]` 包含 `[1,2]` → True）。

Polars 侧这五个探针一个都没有 —— 要么自己写 path 匹配，要么先把 JSON 解开再判。

### 4. Schema 驱动：`json_structure` → `json_transform` → 强类型列

**第 1 步 · `json_structure`** —— 看这份文档长什么样（反推 schema）：

```json
{"doc_id":"UBIGINT","name":"VARCHAR","price":"DOUBLE","active":"BOOLEAN",
 "tags":["VARCHAR"],"user":{"id":"UBIGINT","name":"VARCHAR","city":"VARCHAR"},"note":"NULL"}
```

**第 2 步 · `json_transform`** —— 照着 schema 把 JSON 投影成**带类型的列**：

```python
{'doc_id': 7, 'name': '双十一', 'price': 9.5, 'user': {'id': 42, 'city': '杭州'}}
# 类型：STRUCT(doc_id INTEGER, "name" VARCHAR, price DOUBLE, "user" STRUCT(id INTEGER, city VARCHAR))
```

值是**原生类型**，不是 JSON 文本（`doc_id` 是 INTEGER 不是 `'7'`）；
嵌套也保留了（`user` 是 STRUCT，不是被摊平的 `'user.id'` 字符串列）。

**第 3 步 · 缺字段时两种模式完全不同**：

| 写法 | 缺字段时 |
| --- | --- |
| `json_transform` | 不报错 → `{'没有的字段': None}` |
| `json_transform_strict` | **报错** → `Invalid Input Error: Object {…} does not have key "没有的字段"` |

**第 4 步 · `from_json` / `from_json_strict`** —— 同一件事，**参数顺序反过来**（schema 在前）：

```
from_json        {'doc_id': 7, 'name': '双十一', 'price': 9.5, 'user': {'id': 42, 'city': '杭州'}}
from_json_strict 同上；缺字段时同样报错
```

Polars 侧两条路，都比 DuckDB 多一步：

- `str.json_decode(dtype=…)`：dtype 得**用 Python 对象写出来**（`pl.Int32` / `pl.Struct({…})`），
  DuckDB 那边是一段 JSON Schema 文本；而且 Polars **不认 JSON Schema**，只认 Polars 的 dtype。
  缺字段给 null，**不报错** —— 没有 strict 那条路。
- `pl.json_normalize`：把嵌套**摊平**成 `'user.city'` 这样的列名
  （实测列名：`['doc_id','name','price','active','tags','note','user.id','user.name','user.city']`）。
  它靠的是 **Python 值**的类型（不是 schema 文本），而且形状是摊平的 ——
  跟 DuckDB 的 `json_transform`（保留嵌套）不是一回事。

### 5. 拆解：`json_each` 拆一层，`json_tree` 递归拆

`json_each` 输出 **8 列**：`key, value, type, atom, id, parent, fullkey, path`（只拆一层）：

| key | value | type | atom | fullkey |
| --- | --- | --- | --- | --- |
| doc_id | 7 | UBIGINT | 7 | `$.doc_id` |
| name | `"双十一"` | VARCHAR | `"双十一"` | `$.name` |
| price | 9.5 | DOUBLE | 9.5 | `$.price` |
| active | true | BOOLEAN | true | `$.active` |
| tags | `["a","b"]` | ARRAY | None | `$.tags` |
| user | `{"id":42,"name":"张三",…` | OBJECT | None | `$.user` |
| note | null | NULL | None | `$.note` |

→ `value` 是 **JSON 类型**（对象那行看到的是 `'{"id":42,…}'`），`atom` 才是原子值。
→ `fullkey` 是这一项的完整路径 —— `json_each` 顶层的 fullkey 就是 `'$.xxx'`。

`json_tree` 递归拆到底，多出 `fullkey` 的层级和 `parent`：

```
0     VARCHAR  "a"      $.tags[0]      $.tags
user  OBJECT   None     $.user         $
city  VARCHAR  "杭州"    $.user.city    $.user
id    UBIGINT  42       $.user.id      $.user
```

`user.city` 这一层被拆出来了，`fullkey` 是 `'$.user.city'`，`path` 是 `'$.user'`。
`json_each` 要做到同一件事，得自己递归。

**Polars 侧 —— 能拆，但形状不一样，而且必须先知道 schema**：

| | DuckDB | Polars |
| --- | --- | --- |
| 拆出来是什么 | **行**（key / value / type / fullkey 每一项一行） | **列**（`struct.unnest` 之后每个键一列） |
| 要不要先声明 schema | 不要 | **要** |

顶层键集合对账（同一份文档）：

| | 顶层键 |
| --- | --- |
| DuckDB `json_each` | `['active','doc_id','name','note','price','tags','user']` |
| Polars（dtype 只写了一半） | `['doc_id','name','tags','user']` ❌ 不一致 |
| Polars（dtype 写全了） | `['active','doc_id','name','note','price','tags','user']` ✅ 一致 |

→ **键集合能不能对上，取决于 dtype 写没写全**。DuckDB 那边不需要事先声明 ——
文档里有什么它就拆出什么；Polars 这边少写一个字段，那个字段就**整条消失**，不是变成 NULL。

### 6. 构造与改写

| 写法 | 结果 |
| --- | --- |
| `json_object('k', 1, 'j', 'x')` | `{"k":1,"j":"x"}` |
| `json_array(1, 'x', true)` | `[1,"x",true]` |
| `to_json(t)` / `row_to_json(t)` | `{"a":1,"b":"x"}`（两者等价） |
| `array_to_json([1,2,3])` | `[1,2,3]` |
| `json_quote('he said "hi"')` | `"he said \"hi\""` —— **包成 JSON 字符串字面量** |
| `json_normalize('{ "a" : 1 }')` | `{"a":1}` |
| `json_strip_nulls('{"a":1,"b":null}')` | `{"a":1}` |

→ `json_value` 拿到的是 JSON 原文（带引号），`json_extract_string` 拿到的是去引号的裸文本 ——
这跟 `json_quote` 是同一个分界：**「JSON 值」和「文本」**。

往已有 JSON 里塞东西 —— 三个函数，**语义不一样**（原值 `{"a":1}`）：

| 写法 | 结果 |
| --- | --- |
| `json_insert(j, '$.a', '9')` | `{"a":1}` —— 键**已经存在就原样不动** |
| `json_set(j, '$.a', '9')` | `{"a":9}` —— 覆盖 |
| `json_replace(j, '$.a', '9')` | `{"a":9}` —— 覆盖 |
| `json_insert(j, '$.b', '9')` | `{"a":1,"b":9}` —— 插进去了 |
| `json_remove('{"a":1,"b":2}', '$.a')` | `{"b":2}` |

Polars 侧没有 JSON 构造器：造 JSON 只能自己拼字符串，改 JSON 只能 `json_decode` 成 struct → 改 → 再 encode ——
而 Polars 2.2 连 `str.json_encode` 都没有（只有 `DataFrame.write_json` / `write_ndjson`）。

### 7. 合并语义三兄弟

左 `{"a":1,"b":{"x":1},"c":3}`，右 `{"b":{"y":2},"c":null,"d":4}`：

| 写法 | 结果 |
| --- | --- |
| `json_merge_patch(左, 右)` | `{"a":1,"b":{"x":1,"y":2},"d":4}` |
| `json_deep_merge(左, 右)` | `{"a":1,"c":3,"b":{"x":1,"y":2},"d":4}` |

两个合并函数的语义**完全相反**：

- **`json_merge_patch`（RFC 7396）** —— 右边是「补丁」：
  右边的 `null` 表示**删掉这个键**（`c` 没了）；
  右边的对象**整个替换**左边的同名对象（`b.x` 没了，不是合并）。
- **`json_deep_merge`** —— 右边是「新版本」，**递归合并**：
  右边的 `null` **保留**（`c` 变成 null，而不是消失）；
  嵌套对象是合并不是替换（`b` 变成 x 和 y 都有）。

**`json_merge_patch_diff(source, target)`** 是第三个：**第二个参数是目标，不是补丁**。
它算的是「怎么把 source 变成 target」的那份补丁：

```
source = {"a":1,"b":{"x":1},"c":3}
target = {"a":2,"b":{"x":9,"z":8}}
diff   = {"c":null,"a":2,"b":{"x":9,"z":8}}
        （c 在 target 里没了 → diff 里标成 null = 删掉；
          b.x 从 1 变成 9 → diff 里写 9；b.z 是新增 → 写 8。）

patch(source, diff) = {"a":2,"b":{"x":9,"z":8}}   == target   ✅
```

**但这个回放有个坑**：target 里只要有一个 `null` 值，就回放不回去。

```
target 带 null = {"b":{"y":2},"c":null,"d":4}
diff            = {"a":null,"b":{"x":null,"y":2},"c":null,"d":4}
patch(source,diff) = {"b":{"y":2},"d":4}          ← 那个 null 没了   ❌
```

原因：**RFC 7396 里 `null` 的意思是「删掉这个键」**，
所以「把某个键设成 null」这个动作**没法用补丁表达** —— diff 只能写 null（=删），写不出「设成 null」。

Polars 侧这三个都没有。最接近的是把两个 struct 用 `pl.concat` 拼，但那是「同名列取左边/右边」，
不是 JSON 的合并语义 —— null 的含义完全不一样。

### 8. 聚合回写：把行再聚合成一份 JSON

| 写法 | 结果 |
| --- | --- |
| `json_group_array(x)` | `[1,2,3]` |
| `json_group_object(k, v)` | `{"a":1,"b":2}` |
| `json_group_structure(...)` | `{"a":"UBIGINT","b":"VARCHAR"}` |

→ `json_group_structure` 把多行的**结构**合成一份 schema；
**类型撞车的时候退化成 `'JSON'`**（`1` 和 `"x"` 混在一起 → `{"a":"JSON"}`，
逐行 `json_structure` 则是各说各的）。
→ `json_group_object` 的键**不能是 NULL** —— 直接报 `Invalid Input Error: json_group_object key cannot be NULL`。

Polars 侧没有「聚合成 JSON」的原生函数：最接近的是 `agg.list()` 拿到一个 Python list 再 `str.join`，
但键值对、嵌套结构都得自己拼。

### 9. 读取器家族：8 个读取器 + 3 个表函数

json 扩展里一共 **31 个表函数重载**，去重后 **11 个名字**：

| 类别 | 名字 |
| --- | --- |
| 读取器（8 个） | `read_json` / `read_json_auto` / `read_json_objects` / `read_json_objects_auto` / `read_ndjson` / `read_ndjson_auto` / `read_ndjson_objects` / `read_single_json_file` |
| 其他表函数（3 个） | `json_each` / `json_tree` / `json_execute_serialized_sql` |

挨个实测（NDJSON 文件 200,000 行 / JSON 数组文件 2 个对象）：

| 读取器 | 喂 NDJSON | 喂 JSON 数组文件 |
| --- | --- | --- |
| `read_json_auto` | 200,000 行 | 2 行 |
| `read_json` | 200,000 行 | 2 行 |
| `read_json_objects` | 200,000 行，每行一条**原始 JSON 文本** | 2 行（每个对象一行文本） |
| `read_json_objects_auto` | 同上 | 2 行 |
| `read_ndjson` / `read_ndjson_auto` | 200,000 行 | ⚠️ **不报错，但只有 1 行**（整个数组塞进一个 LIST 列） |
| `read_ndjson_objects` | 200,000 行，每行一条原文 | 1 行（整个数组一行文本） |
| `read_single_json_file` | — | 读**只含一个 JSON 对象的文件**，出一行（顶层字段各成一列） |

→ `read_json` **一个函数两种格式都吃**（NDJSON 和 JSON 数组都行，不写 `format` 也能自己认）。
→ `read_ndjson` 喂数组文件**不报错**，但把整个数组当成**一行** ——
静默给错形状，比直接报错还难查。

Polars 侧要**两个函数**才覆盖同样的输入，而且**喂错格式会报错**：

| 写法 | 结果 |
| --- | --- |
| `pl.read_json(NDJSON 文件)` | ❌ 报错：`InternalError(TapeError) at character 122 ('}')` |
| `pl.read_json(JSON 数组文件)` | ✅ 2 行 × 2 列 |
| `pl.read_ndjson(NDJSON 文件)` | ✅ 200,000 行 × 7 列 |
| `pl.read_ndjson(JSON 数组文件)` | ❌ 报错：`NDJSON line expected to contain JSON object: list[struct[2]]` |

→ **DuckDB 的 `read_json` 一个函数两种格式都吃；Polars 侧喂错格式直接炸。**

### 10. 读取器选项

| 选项 | 干什么 |
| --- | --- |
| `columns=` | 自己指定 schema，不让 DuckDB 猜 |
| `format='array'` | 顶层是数组 |
| `records=false` | 每条记录**整体塞进一列**（行数不变，列名固定叫 `json`，整条记录是一个 STRUCT） |
| `maximum_depth=` | 嵌套超过几层就不再往里拆 |
| `sample_size=` | 推断类型时看多少行（auto 系列才有） |
| `union_by_name=` | 多个文件、列不一样时，把列并起来 |
| `filename=true` | 额外给一列来源文件名 |
| `maximum_object_size=` | 单个 JSON 对象最大多少字节（超过就当字符串存） |

`maximum_depth` 那一行值得单独看 —— **每一层都会降级成 JSON 文本列**，拆不动了就整块留着：

```
maximum_depth=0 → ('{"a":{"b":{"c":{"d":1}}}}',)
maximum_depth=1 → ('{"b":{"c":{"d":1}}}',)
maximum_depth=2 → ({'b': '{"c":{"d":1}}'},)
maximum_depth=3 → ({'b': {'c': '{"d":1}'}},)
```

这是防「深嵌套把解析器撑爆」的开关，也是防 JSON 炸弹的手段。

Polars 侧只有 `pl.read_json(schema=…, schema_overrides=…, infer_schema_length=…)` ——
**没有** `format` / `records` / `maximum_depth` / `maximum_object_size` / `union_by_name` / `filename`。
也就是说 Polars 没有「拆到第几层就停」这个概念。

### 11. 脏数据：`json_valid` 与容错读取

`json_valid` 是**唯一**能提前问一句「这份文本是不是合法 JSON」的办法
（它对 `NULL` 返回 `NULL`，不是 `false`）。

直接读坏文件会报错：

```
Invalid Input Error: Malformed JSON in file "…/json_dirty.ndjson", at byte 23 in line 3: unexpected character.
```

**`ignore_errors=true` —— 注意它不是「跳过坏行」**：实测坏行**还在那儿**，只是**整行变成 NULL**，
行数没少（3 行 → 3 行，第 2 行 id 和 v 都是 NULL）。想要「只要好的那些行」，还得自己筛。

另一条路 —— 先拿文本、再自己筛：

```sql
SELECT * FROM read_csv('json_dirty.ndjson', columns={'json':'VARCHAR'},
                       delim='\x01', quote='', escape='', header=false)
WHERE json_valid(json)     -- → 2 行
```

→ `json_valid` 判的是**语法**，不判语义 —— `'[1,2]'` 合法但可能不是你想要的形状。
真正的形状校验得靠 `json_structure` / `json_transform_strict`。

Polars 侧没有 `json_valid` —— 读坏了只能等 Python 的 `json` 库在循环里抛异常，或者自己写正则去猜。
（`pl.read_ndjson` 遇到坏行也是直接抛异常，没有容错开关。）

### 12. 序列化往返：SQL → JSON → SQL → 执行

```
SELECT 1 AS a, 'x' AS b
  → json_serialize_sql  → {"error":false,"statements":[{"node":{"type":"SELECT_NODE",…}}]}   （681 字符）
  → json_deserialize_sql → "SELECT 1 AS a, 'x' AS b"     和原文一致 ✅
  → json_execute_serialized_sql → [(1, 'x')]
```

`json_serialize_plan` 序列化的是**执行计划**（不是 SQL 文本）：

```json
{"error":false,"plans":[{"type":"LOGICAL_PROJECTION","children":[{"type":"LOGICAL_DUMMY_SCAN",…
```

→ 这四个函数是 DuckDB 独有的「**把查询本身当数据处理**」的能力。
用途：把一条查询序列化下来发给别的机器执行；或者把计划存下来做审计。
→ `json_serialize_sql` 的输出**不含数据**，只含语法树 —— 它是「查询的形状」，不是「查询的结果」。
→ Polars 侧没有对应物 —— LazyFrame 没有可序列化的执行计划对象。

### 13. GeoJSON 互转：这两个函数**属于 json 扩展**

`st_geomfromgeojson` / `st_asgeojson` 名字里带 geo，但归类是 **json**（不是 spatial），
因为它们干的是 JSON 解析。

| 输入 GeoJSON | `ST_AsText(ST_GeomFromGeoJSON(…))` | `ST_AsGeoJSON(ST_GeomFromGeoJSON(…))` |
| --- | --- | --- |
| `{"type":"Point","coordinates":[1.5,2.5]}` | `POINT (1.5 2.5)` | `{"type":"Point","coordinates":[1.5,2.5]}` |
| `{"type":"Point","coordinates":[1,2]}` | `POINT (1 2)` | `{"type":"Point","coordinates":[1.0,2.0]}` |

→ **整数坐标会被规范化成浮点**：输入 `[1,2]`，回写出来是 `[1.0,2.0]`；
输入本来就是浮点的 `[1.5,2.5]`，回写还是 `[1.5,2.5]`。
所以 GeoJSON → GeoJSON 往返，字符串**不一定**和原文逐字相同。
（WKT 那边的文本输出更忠实：整数坐标写成 `POINT (1 2)`。）

Polars 侧零空间支持 —— 没有 `pl.geo`，DataFrame 上也没有任何 geo/point/space 方法。
GeoJSON 在 Polars 里就是**一个字符串**，要自己 `json_decode` 再取 `coordinates`。

### 14. 宏与内部函数

`json(x)` 是个宏，等价于 `json_extract(x, '$')`（实测两者结果一致）。

`json_copy_strftime_if_date` / `_timestamp` 是 `to_json` 的内部钩子，直接调会露馅：

| 写法 | 结果 |
| --- | --- |
| `json_copy_strftime_if_date(DATE '2024-01-01', 'x')` | `'x'` —— 类型检查通过就**原样返回** |
| `json_copy_strftime_if_date(DATE '2024-01-01', '%Y/%m/%d')` | `'2024/01/01'` |
| `json_copy_strftime_if_date(123, '%Y/%m/%d')` | `123` —— 不是日期就原样返回 |

`__internal_json_copy_to_json` / `__internal_json_copy_to_geojson` —— DuckDB 自己说「不许直接调」：

```
Binder Error: __internal_json_copy_to_json is for internal use only
Binder Error: __internal_json_copy_to_geojson is for internal use only
```

这两个是 json 扩展挂在**函数目录里的内部函数**，但 DuckDB 在**绑定阶段**就拦下来 ——
不是「没有权限」，是「不给你用」。所以覆盖自检里它们标成「调过，但报错」。

### 15. 代价：同样一件事，两个引擎各要多少

- 数据：`json_docs.ndjson`，200,000 行
- 重复 5 次取中位数；**三行做的是同一件活儿**

| 做法 | DuckDB (ms) | Polars (ms) | 倍数 |
| --- | --- | --- | --- |
| A. NDJSON → 强类型列 → 求和 | 155.1 | **90.4** | Polars 快 1.72× |
| B. JSON 文本行 → 取嵌套字段 | **166.1** | 539.7 | DuckDB 快 3.25× |
| C. JSON 文本行 → 照 schema 投影 | 561.6 | **452.9** | Polars 快 1.24× |

口径：

- A. 两边都是「读 NDJSON → 推断/给定类型 → 求和」，读的是同一个文件。
- B. 两边都是「读文件 → 拿到原始 JSON 文本 → 解析 → 按路径取一个字段」——
  DuckDB 用 `read_json_objects` 拿文本列，Polars 用 `read_text().splitlines()`。
- C. 两边都是「读文件 → 拿到原始 JSON 文本 → 解析 → 照给定的类型定义投影」——
  DuckDB 给的是 JSON Schema 文本，Polars 给的是 `pl.Struct`。

→ B/C 两行里，**读文件都在计时范围内**：DuckDB 每次重读，Polars 侧也是每次重读
（没有把 I/O 挪到计时外面）。
→ 两边读到的行数都是 200,000。倍数是用**表里显示的那两个毫秒数**算的。

→ 读法：**B 是 DuckDB 赢**（单点路径提取，DuckDB 的 JSON 解析器更快，3.2× 左右）；
**C 基本打平**（照 schema 投影，Polars 的 `str.json_decode` 只快 1.08~1.24×，落在噪声里，不算结论）。
A 是「整份读成强类型列再聚合」，Polars 领先（1.6~1.8×）。

> C 这一行的差距**很窄**：另一次串行重跑是 584.0 / 541.6（1.08×），Polars 侧 452.9–541.6 ms 之间飘。
> 共享开发机上这是常态 —— C 这一行「谁快」都算不上结论（两次跑是 1.08× 和 1.24×，都在噪声量级），
> 「快多少」更别当精确值用。
> A / B 两行在两次跑里方向和量级都没变（A 1.72× 和 1.72×，B 3.22× 和 3.25×）。

### 16. 覆盖自检：57 / 57

最后一节把前面各节**真的执行过**的 SQL 过一遍，跟 `duckdb_functions()` 的目录对账：

| 结论 | 数字 |
| --- | --- |
| 目录里的函数名（去重） | **57** |
| 成功调用过的 | **55** |
| 调了但 DuckDB 报错（`__internal_*`） | **2** |
| **完全没碰的** | **0** |

→ **成功调用 55 个 + 调过但用不了 2 个 = 57 个**，加上不在目录里的 `->` 运算符，
整个 json 扩展的函数面**一个没漏**。

换到 Polars：

| | 数字 |
| --- | --- |
| 在 Polars 侧**有**对应物 | **16 / 57** |
| 在 Polars 侧**没有**对应物（要自己补的活儿） | **41 / 57** |

有对应物的 16 个是：
`->>`、`from_json`、`from_json_strict`、`json_each`、`json_extract`、`json_extract_string`、
`json_structure`、`json_transform`、`json_transform_strict`、`json_value`、
`read_json`、`read_json_auto`、`read_ndjson`、`read_ndjson_auto`、`row_to_json`、`to_json`。

→ **「有对应物」≠「语义一样」**：第 1 节 `json_value` 的引号、第 4 节 `json_normalize` 的形状
（Polars 是摊平成表）、第 5 节 `json_each` 的路径（Polars 没有 `fullkey`），三处都对不上。

Polars 2.2 的 JSON API 表面（实测过，不是印象）：

| 位置 | 跟 JSON 有关的名字 |
| --- | --- |
| `pl` 顶层 | 4 个：`json_normalize` / `read_json` / `read_ndjson` / `scan_ndjson` |
| 字符串命名空间 | 2 个：`json_decode` / `json_path_match` |
| DataFrame | 2 个：`write_json` / `write_ndjson` |
| `Expr` | **0 个** |

→ 也就是说：**读、写、解、查**四件事 Polars 都有，
但「按 schema 投影」「递归拆」「合并语义」「聚合成 JSON」「序列化查询本身」这五件，
Polars **一件都没有**。

### 小结

1. **取值有两种语义**：`json_extract` / `->` 给 JSON 原文（带引号），
   `json_extract_string` / `->>` 给裸文本，`json_value` 名字像取值、给的是 JSON 原文。
2. **`json_extract_path` 的数组是并列路径**，不是嵌套路径 —— 写 `['$.user','$.user.city']`
   不会得到「user 里再找 city」。
3. **Polars 必须先知道 schema**：少写一个字段，那个字段**整条消失**；DuckDB 不用声明。
4. **`ignore_errors=true` 不是「跳过坏行」** —— 坏行还在，整行变 NULL，行数不变。
5. **合并的三兄弟语义相反**：`merge_patch` 的 null = 删、`deep_merge` 的 null = 保留；
   `merge_patch_diff` 的第二个参数是**目标**，而且目标里有 null 时补丁回放不回去。
6. **`read_json` 一个函数吃两种格式**（Polars 要两个）；`read_ndjson` 喂数组文件不报错但只给 1 行。
7. **json 扩展整个函数面 57 个，demo 一个不漏**（55 个用起来 + 2 个证明用不了）；
   换到 Polars，**41 个要自己补**。

## 索引与点查

`uv run python src/index_demo.py` 用同一批 500 万行客户数据造**两份**：一份按主键排序，一份随机打乱行序
（整行置换，两份文件里同一个 `customer_id` 的其余列完全一样，可以对账）。
为什么要两份：Parquet 的 row group 自带 min/max 统计，排好序时谓词一推就能整组跳过；
「有没有索引」的收益会被这个因素完全盖住，所以必须分开造。

**场景 1：点查（`customer_id = 3,000,000`）**

| 数据布局 | 实现 | 中位数 (ms) | 最快 (ms) |
| --- | --- | --- | --- |
| 排序 | DuckDB 表 · 无索引 | 0.94 | 0.91 |
| 排序 | DuckDB 表 · 有 ART 索引 | **0.87** | **0.84** |
| 排序 | Polars · 扫 Parquet | 6.09 | 5.96 |
| 排序 | Polars · 已在内存 | 2.06 | 1.77 |
| 打乱 | DuckDB 表 · 无索引 | 3.80 | 3.24 |
| 打乱 | DuckDB 表 · 有 ART 索引 | 0.90 | 0.86 |
| 打乱 | Polars · 扫 Parquet | 40.75 | 36.89 |
| 打乱 | Polars · 已在内存 | 1.87 | 1.69 |

八个变体结果完全一致 ✅。三条结论：

1. **索引的收益，取决于数据排没排序。** 排好序：DuckDB 0.94 ms（无索引）vs 0.87 ms（有索引）—— 没差别，
   row group 统计已经把范围缩到一组了；打乱后：3.80 ms → 0.90 ms（**4.2×**）—— 这才是索引真正的用武之地。
2. **排不排序，对 Polars 的影响比 DuckDB 还大**：扫 Parquet 6.09 ms → 40.75 ms（**6.7×**）。
3. **但 Polars 的慢不是「没索引」的锅**：数据已经在内存里时 Polars 1.87 ms vs DuckDB 0.90 ms ——
   差距在「读 Parquet」这一层，不在「点查」这一层。

所以别拿「DuckDB 有索引、Polars 没有」当结论：排好序时 DuckDB **无索引** 0.94 ms 就已经比 Polars 扫文件 6.09 ms 快 6.5×。
真正的工程动作是**按点查的键排序落盘**，而不是想办法造索引。

**场景 2：索引的适用边界**（实测出来的，不是文档抄的）

| 过滤条件 | 实际算子 | 扫了几个 row group | 走索引了吗 |
| --- | --- | --- | --- |
| 等值 `= K` | Index Scan | 0/50 | ✅ 是 |
| `IN`（不连续的 3 个值） | Index Scan | 0/50 | ✅ 是 |
| `IN`（连续的 3 个值） | Sequential Scan | 50/50 | — 否 |
| 范围 `>= K`（中部，命中 200 万行） | Sequential Scan | 50/50 | — 否 |
| 范围 `> n-1000`（尾部，命中 1000 行） | Index Scan | 0/50 | ✅ 是 |
| `BETWEEN` 中部 1000 行 | Sequential Scan | 50/50 | — 否 |
| `BETWEEN` 尾部 1000 行 | Index Scan | 0/50 | ✅ 是 |
| `BETWEEN` 尾部 10000 行 | Sequential Scan | 50/50 | — 否 |
| 列上的表达式 `+ 0` | Index Scan | 0/50 | ✅ 是 |
| 列上的表达式 `abs()` | Index Scan | 0/50 | ✅ 是 |
| 转成字符串比较 `::VARCHAR` | Sequential Scan | 50/50 | — 否 |
| `OR` 两个等值 | Sequential Scan | 50/50 | — 否 |
| 低基数列等值 | Sequential Scan | 50/50 | — 否 |

- **等值一定走索引**：`= K`、不连续的 `IN` 都会走 ART 索引。
- **范围不一定**：只有范围落在主键空间的**两端**、且命中行数很少（实测阈值在 5000 行左右，500 万行表 ≈ 0.1%）时才走索引。
  同样 1000 行，落在尾部走索引，落在中部却全表扫 —— 优化器只能靠 min/max 统计估选择性，中部的区间它估不准。
- **连续的 `IN` 会被改写成范围**：`IN (K, K+1, K+2)` → `>= K AND <= K+2`，于是按范围的规则判断，索引就丢了。
  不连续的值（`IN (K, K+7, K+100)`）保持等值形式，索引还在。
- 常量表达式会被折叠（`customer_id + 0 = K` → `customer_id = K`），照样能用索引；但 `::VARCHAR` 就彻底用不了了。
- `OR` 两个等值、在低基数列上建索引，都不走索引（后者是另一个大坑：低基数列的索引既救不了点查，还白白拖慢写入）。

**`EXPLAIN` 和 `EXPLAIN ANALYZE` 对索引的结论是相反的**：

```
EXPLAIN（逻辑计划）        EXPLAIN ANALYZE（实际执行）
│ Type: Sequential Scan   │ Type: Index Scan
│ Filters: customer_id…   │ Row Groups Scanned: 0 / 50
```

想确认索引到底用没用上，**只能看 `EXPLAIN ANALYZE` 的「Row Groups Scanned」**。

**场景 3：索引的代价**（500 万行单列 ART 索引）

| 项 | 数值 |
| --- | --- |
| 建索引耗时 | 493 ms |
| 库文件体积 | 78.5 MB → 117.3 MB（+38.8 MB，+49%） |
| 插入 50 万行 | 无索引 98 ms vs 有索引 271 ms（**2.8× 慢**） |

索引是**写放大**：每插一行都要维护索引。批量灌数据的场景，正确做法是「先灌完再建索引」，而不是边写边维护。

**场景 4：Polars 没有索引，点查的几种写法**（同一份内存里的 DataFrame）

| 写法 | 中位数 (ms) | 最快 (ms) | 命中行数 |
| --- | --- | --- | --- |
| 全表过滤 `filter`（1 个键） | 1.91 | 1.85 | 1 |
| 全表过滤 `is_in`（100 个键） | 8.27 | 5.99 | 100 |
| 哈希 join semi（100 个键） | 5.89 | 5.17 | 100 |
| 手工二分（100 个键，含建索引） | 297.00 | 282.85 | 100 |
| 手工二分（100 个键，复用索引） | 13.02 | 12.06 | 100 |
| 哈希 join semi（1000 个键） | 6.29 | 5.88 | 1,000 |
| 全表过滤 `is_in`（1000 个键） | 4.29 | 3.99 | 1,000 |
| 手工二分（1000 个键，复用索引） | 178.92 | 126.20 | 1,000 |

八种写法结果一致 ✅。取舍：

- 查 1 个键 → `filter` 最省事。Polars 没有索引可建，别硬造。
- 查 N 个键 → `is_in` 和哈希 join 一个量级（5~9 ms）—— 都是「把键集做成哈希表 + 扫一遍主键列」，成本大头是那一次扫描。
- 手工二分 → 查 100 键 13 ms、查 1000 键 179 ms，**随键数线性增长**。原因很直接：
  `is_in` / join 是 Rust 里向量化的，`search_sorted` 是 Python 循环；而且前面还有一次性建索引的成本（排序 500 万行约 284 ms）。
  👉 所以在 Polars 里手工造索引是**亏的**：要查很多键就直接 join。

顺带一个 Polars 2.2 的坑 —— `is_in` 传什么参数，三种写法结果一样但告警不同：

| 写法 | 命中 | 废弃警告 |
| --- | --- | --- |
| `is_in(python list)` | ✅ | 无 |
| `is_in(pl.Series)` | ✅ | ⚠ **有** |
| `is_in(pl.Series.implode())` | ✅ | 无 |

脚本里用 `pl.Series(...).implode()`：语义明确，且不告警。

**场景 5：真正决定点查快慢的，是数据布局**

| 文件 | row group 总数 | 统计能命中的组数 | 必须真读的比例 |
| --- | --- | --- | --- |
| 排好序 | 25 | 1 | **4%** |
| 打乱 | 25 | 25 | **100%** |

Parquet 每个 row group 自带主键列的 min/max 统计，谓词一推就能整组跳过。**Polars 没有索引，
但靠 Parquet 自带的统计拿到了和索引一样的效果。** 数据排好序 → 一个 row group 只覆盖一段主键区间 → 25 组里只读 1 组；
数据打乱 → 每组的区间都是 `[1, N]` → 25 组全得读。

DuckDB 的 `CREATE INDEX` 干的其实是同一件事 —— 排序落盘 = 免费索引。

## 金额与 Decimal

`uv run python src/decimal_demo.py` 用 100 万笔金额（最小单位 0.0001 元）比两个引擎算钱的行为。

**0.1 + 0.2：两边的默认类型就不同**

| 写法 | 结果 | 类型 |
| --- | --- | --- |
| DuckDB `0.1 + 0.2` | `0.3` | DECIMAL(3,1) |
| DuckDB `0.1::DOUBLE + 0.2::DOUBLE` | 0.30000000000000004 | DOUBLE |
| Polars `0.1 + 0.2` | 0.30000000000000004 | Float64 |

DuckDB 的数值字面量默认是 DECIMAL —— 算术全程走定点；Polars 默认 Float64。
**但只要有一边是 DOUBLE，DuckDB 也一样飘**（实测两列都是 DOUBLE 时 `a+b = 0.30000000000000004`）——
「DuckDB 算钱准」只在**列本身是 DECIMAL** 时成立。

**百万笔求和：反直觉的一条 —— Polars 的浮点求和比 DuckDB 的 `SUM(DOUBLE)` 更准**

| 路径 | 结果 | 与精确值之差 |
| --- | --- | --- |
| 精确答案（整数单位求和） | 99938829.8636 | 0 |
| DuckDB `SUM(amount::DECIMAL)` | 99938829.8636 | 0 |
| DuckDB `SUM(amount)`（DOUBLE） | 99938829.86360525 | +5.25e-06 元 |
| Polars `sum(amount)`（Float64） | 99938829.8636 | **0** |
| Python 逐行累加 | 99938829.86360525 | +5.25e-06 元 |

DuckDB 的 `SUM(DOUBLE)` 和 Python 逐行累加**结果完全一样** —— 说明它走的是朴素累加，没有做补偿。

**但「恰好精确」不能当结论。** 换成对抗数据（`(1e16, 1.0, -1e16, 1.0) × 1000`，精确答案 2000.0）：

| 路径 | 2.0.0 | 2.0.1 | 绝对误差（2.0.1） |
| --- | --- | --- | --- |
| DuckDB `SUM(v)` | 1.0 | 1.0 | 1999 |
| Polars `sum(v)` | 1985.0 | 1985.0 | 15 |
| DuckDB `fsum` | 1.0 | **2000.0** | **0** |
| DuckDB `sumKahan` | 1.0 | **2000.0** | **0** |
| Python `math.fsum` | 2000.0 | 2000.0 | 0 |

Polars 的 `sum` 明显更准 —— 但**两边都是错的**，Polars 只是错得少一点。
这不是「Polars 更对」的结论，而是「两边都不该拿浮点算钱」。

> ⚠️ **2.0.1 改了 DuckDB 这两个补偿求和函数的实现** —— 2.0.0 上 `fsum` / `sumKahan`
> 给的是 **1.0**（跟朴素 `SUM` 一个数，**补偿等于没做**），2.0.1 上给的是精确答案 **2000.0**。
> 所以「DuckDB 浮点求和不准」这句话得收窄到 **`SUM(DOUBLE)`** 这一条路；
> `fsum` / `sumKahan` 现在能给出精确答案，跟 Python 的 `math.fsum` 对得上。

**分组求和 vs 一次求和：本来就是两个数**

| 路径 | 结果 | 与精确值之差 |
| --- | --- | --- |
| 精确答案（整数单位求和） | 99938829.8636 | 0 |
| DuckDB 一次 `SUM` | 99938829.86360525 | +5.25e-06 |
| DuckDB 先分组再汇总 | 99938829.86359999 | -1.49e-08 |
| Polars 一次 `sum` | 99938829.8636 | 0 |
| Polars 先 `group_by` 再汇总 | 99938829.8636 | 0 |

> 两边都**先按分组键排了序**再汇总 —— 不排序的话末位会飘（见下）。

分组前后 DuckDB 差 5.26e-06 元、Polars 差 0 元 —— **「一次求和」和「分组求和再汇总」本来就是两个数**。
这次分组路径反而更接近精确值，那是运气：两者的误差符号和量级都不一样，
**没有任何理由指望分组能抵消或修好误差**。
实用结论：两种口径的报表对不上是正常的，要对齐就得统一口径（都用整数或 DECIMAL）。

**同一个浮点查询连跑两遍，给的数可能不一样 —— 这比「谁更准」更实用**

不排序的分组求和，连跑 5 次（`decimal_demo.py` 实测）：

| | 2.0.0 | 2.0.1 | 原因 |
| --- | --- | --- | --- |
| DuckDB | 好几个不同的末位 | **每次都一样** | 并行分块的归约次序：2.0.0 不固定，2.0.1 固定了 |
| Polars | 好几个不同的末位 | 好几个不同的末位 | `group_by` 的**输出行顺序**不保证 |

→ 这就是**「对账必须用容差」的硬理由**：连 DuckDB 自己跟自己都对不上（「精确相等」这个判据在浮点上根本不成立）。
→ `SET threads=1` 能让 DuckDB 两版都稳 —— 说明确实是并行归约次序的问题，不是算法本身。

**Polars 想要精确金额：三条路**

| 写法 | 求和结果（元） | 耗时 | 保证精确 |
| --- | --- | --- | --- |
| Float64（默认） | 99938829.8636 | 0.23 ms | ❌ |
| Int64 存最小货币单位 | 99938829.8636 | 0.24 ms | ✅ |
| `pl.Decimal(18,4)` | 99938829.8636 | 5.49 ms | ✅ |

Polars **有** Decimal dtype，聚合、算术、group_by 都支持（很多人以为不支持），代价是慢约 **24×**
（按表里这两个数算；脚本另用「最快一次」的口径给的是 25.1×）。
推荐还是 Int64 存最小货币单位：一样精确，聚合更快，和 Arrow / Parquet / 下游系统的兼容性也更好。

**溢出的表现正好相反**：DuckDB 抛 `ConversionException` / `OutOfRangeException`；Polars 的 Float64 静默给 `inf`。

**DECIMAL 存进 Parquet 是安全的**：物理类型 `decimal128(18,2)`，两边来回转不丢精度 ✅。

对账口径：浮点求和顺序不同，末位必然有差异 —— 用相对容差 1e-9 比（`common.compare_frames` 的 `rtol`），别用精确相等。

## NULL 与三值逻辑

`uv run python src/null_demo.py` 用同一张 6 行小表（NULL 放在关键位置）比两边的三值逻辑。

**1. `NULL = NULL` 是 UNKNOWN，不是 TRUE** —— 两边一致，过滤时 UNKNOWN 和 FALSE 一样被丢掉。
找「null 安全相等」：DuckDB `IS NOT DISTINCT FROM`，Polars `(a == b).fill_null(True)`（**别忘了 fill_null**）。

**2. 连接键为 NULL：两边默认都不匹配**（SQL 标准行为）。
留的口子：DuckDB `ON e.k IS NOT DISTINCT FROM r.k`，Polars `join(nulls_equal=True)`
（Polars 2.x 里这个参数叫 `nulls_equal`，2.0 之前叫 `join_nulls`，传旧名字直接报 `ArgumentRemovedError`）。

**3. 聚合函数遇到 NULL：有一处两边不一样**

| 指标 | DuckDB | Polars | 一致？ |
| --- | --- | --- | --- |
| `COUNT(*)` | 1 | 1 | ✅ |
| `COUNT(v)` | 0 | 0 | ✅ |
| `SUM(v)` | **NULL** | **0** | ❌ |
| `AVG(v)` | NULL | NULL | ✅ |

SQL 里 SUM 无行 = NULL，Polars 里 sum 无值 = 0 —— 这是本 demo 唯一一个两边默认行为直接冲突的聚合函数，
对账时「拿两个引擎的 SUM 相减」会算出 NULL 还是 0，取决于你怎么写。

**4. `COUNT(DISTINCT)` 算不算 NULL**：SQL 标准忽略 NULL；Polars 的 `n_unique()` 把 NULL 当成一个值（3 vs 2）—— **静默**的差异。
对齐：Polars 用 `drop_nulls().n_unique()`。

**5. `GROUP BY` 里的 NULL 自成一组** —— 两边一致，不和其他值混在一起。

**6. `NOT IN` 里有 NULL：DuckDB 返回空集，Polars 不是**

| 写法 | DuckDB | Polars |
| --- | --- | --- |
| `k IN (1, NULL)` | `[1, 4]` | `[1, 4]` |
| `k NOT IN (1, NULL)` | **`[]`** | `[2, 6]` |
| `k NOT IN (1)` | `[2, 6]` | `[2, 6]` |

`NOT IN (1, NULL)` 展开成 `k <> 1 AND k <> NULL`，第二个条件对任何行都是 UNKNOWN —— **一行都不返回**。
「查不在白名单里的」用 `NOT IN`，一旦白名单里有 NULL，整个查询静默返回空。两边都不报错 —— 这正是最危险的地方。
对齐办法：DuckDB 侧改用 `NOT EXISTS (SELECT 1 FROM 白名单 WHERE k = 白名单.k)`，或者先把白名单里的 NULL 过滤掉。

**7. 除以零**：DuckDB 默认报错（`TRY(...)` 或关掉开关可以拿到 NULL），Polars 整数除给 null、浮点除给 inf。

**8. 函数名**：DuckDB 有 `COALESCE` / `IFNULL`，**没有 `NVL`**（别按 Oracle 的习惯写）；Polars 对应 `coalesce(...)` / `fill_null(...)`。

## JOIN 全景

`uv run python src/join_demo.py` 用两张带 NULL 键的小表，再加一份真实数据（100 万订单 × 2 万用户）。

**七种连接的行数全部一致** ✅ —— 连接语义本身两边一样：

| 连接类型 | DuckDB 行数 | Polars 行数 |
| --- | --- | --- |
| INNER / LEFT / RIGHT / FULL | 2 / 4 / 4 / 6 | 2 / 4 / 4 / 6 |
| SEMI / ANTI | 2 / 2 | 2 / 2 |
| CROSS（无连接键，笛卡尔积） | 12 | 12 |

**但输出列的结构不一样 —— 这是最容易忽略的坑**

| 引擎 / 写法 | 列 |
| --- | --- |
| DuckDB `ON` | `['k', 'lv', 'k', 'rv']` ← **两个 k** |
| DuckDB `USING` | `['k', 'lv', 'rv']` |
| DuckDB `CROSS JOIN` | `['k', 'lv', 'k', 'rv']` ← 同样两个 k |
| Polars `inner` / `left` | `['k', 'lv', 'rv']` |
| Polars `right` | `['lv', 'k', 'rv']` ← 右表列排在前面 |
| Polars `full` | `['k', 'lv', 'k_right', 'rv']` ← 多一列 |
| Polars `cross` | `['k', 'lv', 'k_right', 'rv']` ← 跟 `full` 同一个套路 |

FULL OUTER 的**行内容**其实一致（6 行逐行对得上）：DuckDB 的 `USING` 把两边的键合并进一列 `k`，Polars 保留两列 ——
匹配上的行 `k` 和 `k_right` 相同，只在左边出现的行 `k_right` 是 NULL，反之亦然。**是同一行数据，只是列结构不同。**

这些差异在**按列名取数**时不会报错，只会让结果悄悄少一列或多一列。
顺带一提：字符串列的 Arrow 类型也不一样 —— DuckDB 导出 `string`（32 位偏移），Polars 导出 `large_string`（64 位偏移）。

**连接键类型不一致：一个偷偷转，一个直接拒绝**

左边 k 是整数 `[1,2,3]`，右边 k 是字符串 `['1','02','2']`：

- DuckDB → **成功**，比较时把**字符串那一侧转成了整数**（数值优先于字符串）
- Polars → `SchemaError: datatypes of join keys don't match`，干脆不连

危险在 DuckDB 这一侧，而且不是「少匹配」，是「**多匹配**」：`'02'` 和 `'2'` 转成整数后**都变成 2**，
左边的 k=2 于是同时匹配上右边的两行 —— **行数被悄悄放大**。
如果字符串那侧有转不成整数的值（`'abc'`），DuckDB 要到**连接时**才抛 `ConversionException` —— 脏数据到这一步才暴露。

选型建议：**连接键的类型必须先对齐**，不要指望引擎帮你转。

**重复键：连接会把行数放大，金额跟着翻倍**

左表 1 行 k=1、金额 10，右表 k=1 出现了两次 → 连接后 2 行、`SUM` 变成 20。
两边行为一致，但这正是要小心的地方：**两个引擎都会老老实实地放大，谁也不会提醒你**。
「订单表 join 用户维表」一旦维表的 user_id 重复，每笔金额都会被算两遍。
防御：连接前检查右表键的唯一性；或者用半连接（`SEMI` / `how='semi'`）做存在性检查 —— 半连接不放大行数。

**真实数据上的性能（100 万订单 × 2 万用户，按 tier 聚合）**

| 口径 | DuckDB | Polars |
| --- | --- | --- |
| 端到端（读 parquet + 连接 + 聚合） | 31.0 ms | 48.3 ms |
| 内存内（连接 + 聚合） | 8.9 ms | 25.3 ms |

两种口径要分开看：端到端那两行**都**包含读 parquet 的时间，口径一致可以直接比 —— 这一档 DuckDB 更快（约 1.6×）。
内存内那两行把读 parquet 排除在外，只反映纯连接 + 聚合的成本（DuckDB 走 Arrow 零拷贝注册，Polars 走自己的内存布局）—— 这一档反过来是 Polars 更快（约 2.8×）。

结果对账 ✅ 一致（4 个 tier；销售额是 Float64，两边累加顺序不同，末位有 1e-6 量级的绝对差、相对误差 ~1e-14 —— 见 `decimal_demo.py`）。

## 数据倾斜：key 分布不均的时候谁更抗造

`uv run python src/skew_demo.py` —— 别的 demo 造的数据 key 分布基本都是均匀的，
就算订单那种也只是维度权重有点差别。可真实业务里 key 是长尾的：一个超级大客户、
一张爆款商品、一个爬虫账号，就能吃掉一半的行。**倾斜不是「数据脏」，是常态。**

这个 demo 刻意控制住两个变量，让对比只反映「分布」：**行数一样、key 的个数也一样**。
后者是关键 —— 如果倾斜的那份 key 更少，聚合本身就更便宜，倾斜的效应直接被盖住，
量出来的是「基数效应」不是「倾斜效应」。

下面所有数字来自 **4 次串行运行**（`--rows 2000000 --repeat 5`，即 200 万行 / 20 万个 key），
**逐格取中位数** —— 这台机器是共享的，同一格在不同次运行里能差 10% 以上，
取中位数比挑某一次稳。机器状态：8 核，load1 在 2.9~4.3 之间浮动（四次都标成「空闲」）。

### 1. 倾斜长什么样

| 分布 | 热 key 占比 | 最大组行数 | 不同 key 数 | 前 10 组占 |
| --- | --- | --- | --- | --- |
| 均匀 | 0% | 28 | 199,992 | 0.0% |
| 轻倾斜 10% | 10% | 200,000 | 199,979 | 10.0% |
| 重倾斜 40% | 40% | 800,000 | 199,502 | 40.0% |

「前 10 组占」是重点：均匀时 10 个 key 加起来只占 0.01%（可以忽略），
重倾斜时前 10 个 key 就吃掉 40%。

### 2. GROUP BY：热点组贵不贵

口径：两边都把分组结果物化成 Arrow（`{key, 组行数, 组内 sum}`），不走 Python 对象 ——
否则量到的是「建 Python 列表」的代价，不是聚合的代价。

| 分布 | DuckDB | Polars | Polars/DuckDB |
| --- | --- | --- | --- |
| 均匀 | 34.0 ms | 35.8 ms | 1.05× |
| 倾斜 10% | 31.0 ms | 36.8 ms | 1.19× |
| 倾斜 40% | 24.1 ms | 40.2 ms | 1.67× |

**GROUP BY 基本不怕倾斜。** 聚合的代价跟「有多少行」有关，跟「怎么分布」关系不大 ——
热 key 的行多，只是让一个组变大了，总工作量没变。DuckDB 那边甚至更快
（34.0 ms → 24.1 ms，0.71×），因为它用 perfect hash + radix 分区把组打散到不同分区，
热组再大也只压在一个分区上；Polars 也基本持平（35.8 ms → 40.2 ms，1.12×）。

### 3. JOIN：探针侧倾斜 vs build 侧倾斜

JOIN 有两侧，倾斜落在哪一侧，结果完全不一样：

- **探针侧**（事实表里热 key 占大头，维度表每个 key 一行）→ 大量事实行去撞同一个维度行。
  这是现实里最常见的倾斜。
- **build 侧**（维度表里热 key 自己就重复了很多行）→ 撞上的那个维度行带着一长串，
  输出行数直接爆炸。

口径：两边都 join 完只算一个标量 `sum(f.v * d.tag)`，不物化 join 的输出
（输出可能上千万行）。标量用到了两边的列，所以 join 一行都省不掉 —— 量的是 join 本身。

| 场景 | 输出行数 | DuckDB | Polars | Polars/DuckDB |
| --- | --- | --- | --- | --- |
| 均匀 | 2,000,000 | 19.4 ms | 20.5 ms | 1.06× |
| 探针侧倾斜 40% | 2,000,000 | 19.9 ms | 18.9 ms | 0.95× |
| build 侧：热 key 重复 50 | 21,600,000 | 35.8 ms | 101.5 ms | 2.84× |
| build 侧：热 key 重复 200 | 81,600,000 | 92.2 ms | 344.8 ms | 3.74× |

**JOIN 才怕倾斜，而且怕的是 build 侧。** 维度表里热 key 自己重复成串时，
每次撞上去都要把整串走一遍 —— 这才是性能悬崖。输出行数从 200 万涨到 8160 万，
DuckDB 慢了 4.8 倍，Polars 慢了 16.8 倍。退化斜率上 DuckDB 明显更平。

维度表里的重复 key（一个客户多张卡、一个商品多个 SKU）在真实数据里非常常见 ——
所以「我的 join 怎么这么慢」的答案往往是**右表有重复键**，而不是数据有倾斜。

探针侧倾斜（事实表热、维度表干净）两边都扛得住 —— 那种情况不用怕。

### 4. 热点过滤：查那一个超级大客户

「把那个占了四成数据的客户查出来」—— 现实里最常被抱怨慢的一条 SQL。

| | DuckDB | Polars |
| --- | --- | --- |
| 热 key 占 800,000 行（40%） | 4.1 ms | 3.5 ms |

它慢不慢，跟倾斜无关，跟**能不能只读那部分**有关：这条查询注定要读掉四成的数据，
谁都快不到哪去。倾斜真正的问题是**它把别的查询也拖慢了**（整表扫描时热点行挤在少数分区里），
以及 build 侧的重复键（见上一节）。

### 5. 怎么治

SQL 层面只有三条路 —— **预聚合**（把热 key 的结果提前算好）、**加盐**
（把热 key 拆成 N 个子 key，再合并）、**改数据模型**（别让维度表里同一个 key 重复）。
两个引擎都**不提供「自动倾斜处理」**：DuckDB 的 perfect hash 和 radix 分区扛了一部分，
但那是算法层面的缓解，不是「帮你把倾斜拆开」。

### 6. 对账：倾斜只改变代价，不改变结果

- GROUP BY 的结果：✅ —— 199502 行 × 3 列全部一致
- JOIN 的结果：✅ —— DuckDB 9195158.840806523 ~ 9195158.840806726（四次运行略有出入，
  浮点累加顺序不同）vs Polars 9195158.840806954 ~ 9195158.840806957（四次里三次完全一样）

两个引擎算出来的值必须一模一样。这也是为什么性能差异才值得单独测：
**结论对了，才轮到比谁快。**

## 写入路径与事务

`uv run python src/write_demo.py` 比「写出去」这件事的两边差异。

**1. 写同一个路径：两边都是静默覆盖；覆盖写的安全性还不一样**

DuckDB 第一次 199 字节、第二次 199 字节；Polars 第一次 579 字节、第二次 579 字节 —— 都是覆盖，**都不是追加**，也都不会提示你。
增量场景里这是坑：以为在追加，其实把上一批数据冲掉了。

写失败时两边都保住了旧文件（错误发生在真正写文件之前）。
但**「覆盖写」的安全性不一样**（实测写入过程中目录里出现过的文件名）：

| 引擎 | 覆盖已有文件时目录里出现 | 语义 |
| --- | --- | --- |
| DuckDB | `['tmp_x.parquet', 'x.parquet']` | 先写临时文件再 rename —— **原子替换** |
| Polars | `['x.parquet']` | 直接写目标路径 |

DuckDB 的读者要么看到完整的旧文件，要么看到完整的新文件；Polars 写到一半进程被杀，会留下一个半截的 parquet。
（补充：DuckDB 写**新文件**时也是直接写，临时文件只在「替换已有文件」时才用 —— 「第一次写」和「覆盖写」的安全性并不完全一样。）

**2. 事务：DuckDB 有，Polars 没有**

DuckDB（`.duckdb` 文件，单连接）：`BEGIN` + `INSERT` 后 2 行 → `ROLLBACK` 后 1 行 → 再 `COMMIT` 后 2 行。**真的完整的 ACID 事务**，还带 WAL 文件。

DuckDB 还有一个 Polars 没有的能力：**读写并发**。连接 A 开一个事务插入一行（不提交），连接 B 同时读 ——
B 读到 2 行（提交前的快照，没被 A 的未提交写入挡住）。MVCC 快照隔离：读者看到一致的历史版本，不会被写者阻塞。
这对「一边持续落库、一边跑分析」的场景很关键。

Polars 的 `DataFrame` / `LazyFrame` **没有事务 API** —— 没有 BEGIN / COMMIT / ROLLBACK。
能做的只是把几个 DataFrame 在内存里 `pl.concat` 起来，那是「拼数据」不是「事务」：没有隔离级别，没有回滚点，
更没有和文件系统写入绑定的原子性。要在 Polars 侧做出同等效果，只能靠「写新文件 + 原子替换 + 读者重试」。

**3. 类型往返**：纳秒时间戳不丢（DuckDB 2.0 有 `TIMESTAMP_NS`），Decimal 无损（decimal128）。
两处要留意：DuckDB 的 `TIMESTAMP` 本身就是**微秒**精度（Polars 是纳秒，parquet 里各存各的）；
`TIMESTAMPTZ` 落到 Polars 会被**规范化成 UTC**，原来的 +08 偏移没了。

**4. 写一百万行 parquet（orders.parquet，1,000,000 行 × 10 列）**

| 口径 | 写法 | 耗时 | 文件大小 |
| --- | --- | --- | --- |
| 端到端 | DuckDB `COPY (SELECT … FROM read_parquet) TO` | 253.6 ms | 21,069,324 B |
| 端到端 | Polars `read_parquet + write_parquet` | 87.0 ms | 17,140,306 B |
| 内存内 | DuckDB `COPY orders_mem TO` | 86.4 ms | 21,068,853 B |
| 内存内 | Polars `DataFrame.write_parquet` | **57.8 ms** | 17,140,306 B |
| 内存内 | Polars `LazyFrame.sink_parquet` | 58.4 ms | 17,140,306 B |

文件内部结构也不同：

| 文件 | 压缩 | row group 数 | 每组行数 | 大小 |
| --- | --- | --- | --- | --- |
| DuckDB COPY | SNAPPY | 9 | 122,880 | 21,068,853 B |
| Polars write_parquet | ZSTD | 8 | 125,000 | 17,140,306 B |
| Polars sink_parquet | ZSTD | 8 | 125,000 | 17,140,306 B |

原因很直白：**默认压缩算法不一样** —— DuckDB 默认 SNAPPY，Polars 默认 ZSTD，ZSTD 在这份数据上压得更狠（小 18.6%）。
内存内纯写这一档 Polars 也更快：57.8 ms vs DuckDB 86.4 ms（1.5×）。
row group 的切法也不同（DuckDB 按 122880 行 = 内部块大小的倍数，Polars 按 125000 行）——
row group 是并行读的最小单位，切法会影响点查和扫描的并行度。
要对齐就显式指定：DuckDB `COMPRESSION ZSTD`，Polars `write_parquet(compression='snappy')`。

## 压缩与编码：parquet 文件到底该存成什么样

`uv run python src/compress_demo.py` —— `write_demo` 说过「两边的默认压缩不一样」
（DuckDB 默认 SNAPPY、Polars 默认 ZSTD），但它只用订单数据量了一次就收尾。
这个脚本接着往下问五个问题：那个差距到底有多大？压缩参数该怎么选？zstd 的级别是不是越大越省？
文件内部谁更省？行组大小怎么定？

下面所有数字来自 **4 次串行运行**（`--rows 500000 --repeat 3`），**逐格取中位数** ——
这台机器是共享的，同一格在不同次运行里能差 10% 以上，取中位数比挑某一次稳。
（**文件体积是确定性的，4 次跑出来完全一样**；会抖的只有毫秒数。）
机器状态：8 核，load1 在 1.9~3.0 之间浮动（四次都标成「空闲」）。产出文件在 `data/compress_demo/` 下。

### 1. 默认压缩差多少，取决于数据形态

| 数据形态 | DuckDB 默认 | Polars 默认 | Polars 小 | DuckDB 用的 |
| --- | --- | --- | --- | --- |
| 数字为主 | 5,416,283 B | 3,346,619 B | 38.2% | SNAPPY |
| 长字符串为主 | 8,299,070 B | 2,656,588 B | 68.0% | SNAPPY |

两边用的都是**自己的默认值**：DuckDB = SNAPPY，Polars = ZSTD。差距的大小由数据可压缩性决定 ——
数字为主的表 SNAPPY 也压得动，ZSTD 再省一点；长字符串为主的表 ZSTD 的优势被放大，
SNAPPY 基本压不动。

所以「Polars 写的文件小 X%」这个结论**换个数据集就是另一个数** ——
`write_demo` 在 100 万行订单上量到的是 19%，这里两张表是 38% 和 68%。
**要给结论就得连数据形态一起说。**

### 2. 压缩矩阵：体积、写入时间、读取时间

数据：日志形态，500,000 行 × 3 列（含一条长字符串列）。

口径：写入只写 parquet（数据已在内存里，不把读文件算进去）；读取是整个文件读进内存
（DuckDB 走 Arrow，Polars 走 `read_parquet`），**两边读的是同一个文件**，
量的是「谁读这个文件更快」。

| 写的是 | 压缩 | 体积 | 写入 | DuckDB 读 | Polars 读 |
| --- | --- | --- | --- | --- | --- |
| DuckDB | snappy | 8,299,070 B | 52.6 ms | 24.0 ms | 13.3 ms |
| DuckDB | gzip | 4,717,293 B | 323.5 ms | 31.4 ms | 15.9 ms |
| DuckDB | zstd L1 | 2,431,540 B | 48.9 ms | 21.5 ms | 14.9 ms |
| DuckDB | zstd L2 | 2,412,942 B | 56.2 ms | 20.9 ms | 14.4 ms |
| DuckDB | zstd L3 | 2,589,551 B | 56.4 ms | 21.5 ms | 15.0 ms |
| DuckDB | zstd L6 | 2,119,008 B | 135.3 ms | 21.4 ms | 14.6 ms |
| DuckDB | zstd L9 | 2,263,512 B | 199.7 ms | 21.6 ms | 14.5 ms |
| Polars | snappy | 8,397,807 B | 26.1 ms | 20.5 ms | 12.2 ms |
| Polars | gzip | 4,898,960 B | 135.2 ms | 30.6 ms | 15.9 ms |
| Polars | zstd L1 | 2,449,130 B | 23.7 ms | 23.6 ms | 12.9 ms |
| Polars | zstd L2 | 2,480,404 B | 24.1 ms | 21.5 ms | 12.6 ms |
| Polars | zstd L3 | 2,656,588 B | 29.2 ms | 21.2 ms | 14.1 ms |
| Polars | zstd L6 | 2,215,208 B | 98.8 ms | 22.4 ms | 13.4 ms |
| Polars | zstd L9 | 2,233,741 B | 163.9 ms | 21.8 ms | 14.9 ms |

三点结论：

- **gzip 三头都不占优**（DuckDB 侧写的文件）：体积 4,717,293 B、写入 323.5 ms、读回 31.4 ms。
  只有「对方只认 gzip」这种理由才值得选它。
- **两个引擎的默认值差距**：DuckDB 的 SNAPPY 是 8,299,070 B / 写入 52.6 ms，
  Polars 的 ZSTD L3 是 2,656,588 B / 写入 29.2 ms —— 文件小 68.0%，写入还快 1.8×。
  这是**默认值**的差距，不是算法的差距。要对齐就显式指定：
  DuckDB `COPY … TO … (FORMAT PARQUET, COMPRESSION zstd, COMPRESSION_LEVEL 3)`、
  Polars `write_parquet(compression='zstd', compression_level=3)`。
- **读回速度跟压缩算法基本无关** —— 同一个文件两边读的时间都在一个量级，
  真正的差别在**体积**：文件小，IO 少，这才是压缩的收益所在。
  （文件都在 page cache 里，所以解压的差别被摊平了；真到冷盘上，小文件的优势只会更明显。）

> 注意 DuckDB 的 `COMPRESSION_LEVEL` **只认 zstd** —— 给 gzip 传会报
> `Compression level is only supported for the ZSTD compression codec`，
> 而 Polars 那边 gzip 是能设级别的（1~9）。同一个概念，两边的开关范围不一样。

### 3. zstd 的级别，不是越大越省

同一份数据，只改 zstd 的级别。口径：**写入时间只量一遍**（写文件本身就是这一步做的）——
高级别写一次就要好几秒，跑多遍纯属浪费。

| 级别 | DuckDB | Polars | pyarrow | DuckDB 写入 |
| --- | --- | --- | --- | --- |
| 1 | 2,431,540 | 2,449,130 | 2,737,320 | 66.1 ms |
| 2 | 2,412,942 | 2,480,404 | 2,783,701 | 68.7 ms |
| 3 | 2,589,551 | 2,656,588 | 2,946,933 | 67.0 ms |
| 4 | 2,621,143 | 2,674,127 | 2,975,317 | 69.1 ms |
| 5 | 2,590,921 | 2,803,723 | 3,058,106 | 78.0 ms |
| 6 | 2,119,008 | 2,215,208 | 2,491,461 | 142.9 ms |
| 7 | 2,275,242 | 2,235,243 | 2,522,485 | 179.0 ms |
| 9 | 2,263,512 | 2,233,741 | 2,515,282 | 219.6 ms |
| 12 | 2,283,269 | 2,240,641 | 2,520,785 | 402.4 ms |
| 19 | 1,923,787 | 1,994,429 | 2,220,259 | 11060.0 ms |

| 实现 | 最省的级别 | 最不省的级别 | 最好/最差 |
| --- | --- | --- | --- |
| DuckDB | L19 | L4 | 1.36× |
| Polars | L19 | L5 | 1.41× |
| pyarrow | L19 | L5 | 1.38× |

**级别和体积不是单调的。** 上表里「升一级反而更小」的地方到处都是：

- DuckDB 从 L1 升到 L2，文件**反而更小**（2,431,540 → 2,412,942 B）
- Polars 从 L5 升到 L6，文件**反而更小**（2,803,723 → 2,215,208 B）
- pyarrow 从 L5 升到 L6，文件**反而更小**（3,058,106 → 2,491,461 B）

三个**互相独立**的实现都出现这种拐点，说明这不是某个引擎的怪癖，
而是 zstd 的「级别 → 压缩策略」映射本身不单调（不同级别换的是搜索策略和哈希表，
不是同一套策略的强度档位）。

**所以想省空间不能靠「级别调高」去推，得实测** —— 最省的级别落在哪一档是**数据**决定的。
在这份数据上 DuckDB 最省的是 L19，相比 L1 省 20.9%，代价是写入从 66.1 ms 变成
11060.0 ms（167.3×）。**省下的那 20% 空间，未必抵得上多花的那十几秒。**
（换一份数据，最省的级别就会变 —— 这正是「只能实测」的意思。）

### 4. 编码策略：同一份数据，内部结构不一样

数据：500,000 行 × 4 列 —— 递增 id / 高基数随机 / 已排序 / 低基数（8 个取值）。

| 列 | DuckDB 编码 | Polars 编码 |
| --- | --- | --- |
| arange | PLAIN | PLAIN, RLE |
| random | PLAIN | PLAIN, RLE |
| sorted | PLAIN | PLAIN, RLE |
| lowcard | PLAIN_DICTIONARY | PLAIN, RLE, RLE_DICTIONARY |

两边**都按基数挑**编码：低基数列上字典，高基数列不用字典
（对高基数列上字典，字典里存的几乎是几万个不重复的值，纯属负担）。
差别在细节上：

- 字典索引怎么编码：DuckDB 用 PLAIN_DICTIONARY，Polars 用 RLE_DICTIONARY
  （RLE 是把字典下标做行程编码 —— 下标重复多的时候更省）
- 高基数列上 Polars 还挂了个 RLE，DuckDB 是纯 PLAIN

**能手动控制吗**：Polars 侧可以 ——
`write_parquet(use_pyarrow=True, pyarrow_options={'use_dictionary': False})`；
DuckDB 侧**没有这个开关** —— 试过 `SET parquet_use_dictionary=false`，
报 `unrecognized configuration parameter`。它只给压缩算法和级别。
（DuckDB 侧本来也不太需要关：它按基数自己就挑好了。）

### 5. 行组大小：同时决定体积、并行度和点查

row group 是 parquet 的最小并行单位。它定多大，四件事一起变：
全量扫描的并行度（**组数不够就喂不饱多核**）、点查的代价（命中的那个组有多大，
就有多少行要真解码）、文件大小（每组一份元数据 + 统计）、以及统计信息能剪掉多少。

| row group | 体积 | 组数 | DuckDB 全量 | Polars 全量 | 点查（DuckDB / Polars） |
| --- | --- | --- | --- | --- | --- |
| 10,000 | 2,618,591 B | 49 | 15.4 ms | 11.8 ms | 2.8 / 1.3 ms |
| 100,000 | 2,573,514 B | 5 | 21.9 ms | 16.5 ms | 3.5 / 2.7 ms |
| 500,000 | 2,581,031 B | 1 | 80.0 ms | 37.2 ms | 10.1 / 9.6 ms |
| 1,000,000 | 2,581,031 B | 1 | 87.8 ms | 36.3 ms | 10.4 / 9.4 ms |

两头都不能走到头：

- 行组**太大**：组数不够，喂不饱多核 → 全量扫描掉下来（15.4 ms → 87.8 ms）；
  而且点查要解码整个命中的组 → 点查也慢（2.8 ms → 10.4 ms）
- 行组**太小**：组数多到要额外调度，收益递减

文件体积这一项反而是反直觉的：**组越碎，文件略小一点** ——
每组独立压缩，小块里的数据局部性更好；元数据的开销可以忽略。

两边的默认值（DuckDB 122880 行 / Polars 125000 行）落在中间那一档，对百万级数据是合理的。
真要调，看的是**行数 ÷ 行组大小 = 组数够不够核数**。
（`index_demo` 从另一头看这件事：数据排好序时，统计能剪掉多少组。）

### 6. 对账：压缩只影响怎么存，不影响存什么

- DuckDB 读 Polars 写的文件：✅ —— 500000 行 × 3 列全部一致
- Polars 读 DuckDB 写的文件：✅ —— 500000 行 × 3 列全部一致
- 两边读出来的结果互相比：✅ —— 500000 行 × 3 列全部一致

压缩参数换了、编码策略换了、行组大小变了，但**读回来的值一个字节都不差**。

## CSV 读写与往返保真

`uv run python src/csv_demo.py` 比两边读同一份 CSV、写同一份 CSV 的行为。

**1. 类型推断：9 列里 4 列不一致**

| 列里的内容 | DuckDB | Polars |
| --- | --- | --- |
| 日期 `2024-01-01` | **date32[day]** | String |
| 时间戳 `10:20:30` | **timestamp[us]** | String |
| ISO 带 Z | **timestamp[us, tz=…]** | String |
| 布尔 `true/false` | bool | Boolean |
| 前导零 `007` | **string** | Int64 |
| 整列都是空 | string | String |

两处后果最严重：

① **日期和时间戳：DuckDB 自动识别，Polars 默认不识别。** Polars 要显式开 `try_parse_dates=True`；
DuckDB 想关掉自动识别反而得手动指定列类型 —— 它的默认行为偏向「尽量解析」。

② **前导零：DuckDB 保守地当字符串，Polars 推成整数。** `'007'` → DuckDB `'007'`、Polars `7` ——
邮政编码、身份证、订单号、门店编码读进来就毁了，而且**不会报错**。
修法：Polars 侧显式 `schema_overrides={'v': pl.String}`。

**2. 采样窗口：类型推断只看了一部分数据**

两个引擎都只采样一部分行做推断（DuckDB `sample_size = 20480` 行，Polars `infer_schema_length = 10000` 行），
区别在于**窗口之外的值怎么处理**：

| 浮点出现的位置 | DuckDB | Polars |
| --- | --- | --- |
| 第 20001 行（窗口内） | 推断成 double，读对 | 推断成 i64 后**直接报错** |
| 第 30001 行（窗口外） | 推断成 int64，**1.5 被静默读成 2** | **直接报错** |

DuckDB 那个「1.5 → 2」在真实数据里就是金额被四舍五入掉了 —— 不报错、不警告，数据就是错的。
**报错是好事，安静地改数才是坏事。**
修法：DuckDB `read_csv(path, sample_size=-1)`，Polars `read_csv(path, infer_schema_length=None)`；或者干脆两边都显式指定 schema。

**3. 坏行：列数不齐时两边各是什么表现**

文件是 `a,b,c` 表头 + 一行只有 2 列 + 一行 3 列：

- DuckDB 的自动嗅探**把分隔符猜错了**（猜成 `|`），于是把表头整行当成一个列名，数据全部错位，而且**一声不吭**
- Polars 补 NULL，结果是对的

两边都有「跳过坏行」的开关（`ignore_errors=true`），但那是在你已经知道有坏行时才用的 —— 默认行为才是要防的那个。
最省心的解法：**固定 schema，别让引擎猜**（DuckDB `columns={…}, auto_detect=false` / Polars `schema=…`）。

**4. 写出：同样的数据，两边写出来的字节一样吗？**

**逐字节相同** ✅ —— 含分隔符/引号/换行的字段用双引号包起来、内部 `"` 转义成 `""`、
浮点用最短往返表示（`0.1+0.2` 写成 `0.30000000000000004`）、NULL 写成空字段。

但**默认值相同不代表可以互换** —— 只要有一边改了分隔符或 NULL 表示，另一边的默认读取就对不上。写和读要用同一套约定。

**5. 往返保真：写出去的字节一样，读回来却不一样**

写出去的 CSV：`'code,day,amt\n007,2024-01-01,10.5\n008,2024-02-01,\n10086,2024-03-01,0.30000000000000004\n'`

| 列 | DuckDB | Polars（默认） | 一致？ |
| --- | --- | --- | --- |
| `code` | `'007'`（字符串） | `7`（整数） | ❌ 前导零丢了 |
| `day` | `date` 对象 | `'2024-01-01'`（字符串） | ❌ 要显式开 `try_parse_dates` |
| `amt` | `0.30000000000000004` | `0.30000000000000004` | ✅ |

**CSV 的字节层面两边完全一致，但读回来的语义不一致。**
往返保真不能只看「文件写出来对不对」，还得看「读回来还是不是同一批数据」。

## 日期时间与时区

`uv run python src/tz_demo.py` 比两边的时间类型、时区语义和夏令时处理。

**1. 类型是两维的**：精度（DATE / µs / ns）× 时区（naive / aware）。
DuckDB 用三个类型名（`TIMESTAMP` / `TIMESTAMP_NS` / `TIMESTAMPTZ`）表达，Polars 用 `Datetime(time_unit, time_zone)` 一个 dtype。

**2. 精度：往微秒转是四舍五入，不是截断**

`TIMESTAMP_NS '2024-01-01 00:00:00.123456789'` 转成 `TIMESTAMP` → `2024-01-01 00:00:00.123457`；
`.999999999` 转过去直接变成 `00:00:01`。DuckDB 的 `TIMESTAMP` 是微秒精度，要保纳秒就用 `TIMESTAMP_NS`（Polars 侧是 `Datetime('ns')`）。

> ⚠️ **2.0.1 把 `epoch_us(TIMESTAMP_NS)` 的取整改成了截断**（2.0.0 是跟着 cast 一起四舍五入），
> 而 `::TIMESTAMP` 的 cast 还是四舍五入 —— 于是**同一个瞬间，两条路差 1 微秒**：

| 时间戳 | `epoch_us(ns)` | `epoch_us(ns::TIMESTAMP)` | 差 |
| --- | --- | --- | --- |
| `00:00:00.123456789` | 1704067200123456 | 1704067200123457 | 1 |
| `00:00:00.999999999` | 1704067200999999 | 1704067201000000 | 1 |
| `00:00:00.500000500` | 1704067200500000 | 1704067200500001 | 1 |

要跟老结果对齐，先想清楚走的是哪条路。

> 🐛 **顺带一个 2.0.1 的回归：`epoch_ms` 在非微秒的时间类型上直接抛异常。**
>
> | 时间类型 | `epoch_ms` | `epoch_us` | `epoch_ns` |
> | --- | --- | --- | --- |
> | `TIMESTAMP` | 1704067200123 | 1704067200123456 | 1704067200123456000 |
> | `TIMESTAMPTZ` | 1704067200000 | 1704067200000000 | 1704067200000000000 |
> | `TIMESTAMP_MS` | ❌ `ConversionException` | 1704067200123000 | 1704067200123000000 |
> | `TIMESTAMP_NS` | ❌ `ConversionException` | 1704067200123456 | 1704067200123456789 |
> | `TIMESTAMP_S` | ❌ `ConversionException` | 1704067200000000 | 1704067200000000000 |
>
> 报错原文是 `Conversion Error: Unimplemented type for cast (INT64 -> INT64)` ——
> **2.0.0 上这几个都能正常算**。这条不是新语义，是**能算的变成了不能算**。
> 绕法：先 cast 成 `TIMESTAMP`，或者改用 `epoch_us` / `epoch_ns`。
> （截至 2026-12，2.0.1 仍是最新发布版，这条还没修。）

**3. 会话时区会改变 TIMESTAMPTZ 的显示文本，epoch 不变**

| 会话时区 | 显示 | epoch_ms |
| --- | --- | --- |
| Asia/Shanghai | 2024-01-01 12:00:00+08 | 1704081600000 |
| UTC | 2024-01-01 04:00:00+00 | 1704081600000 |
| America/New_York | 2023-12-31 23:00:00-05 | 1704081600000 |

瞬间没变，变的只是显示。但导出成文本 CSV 时导出的是**显示值** —— 同一份数据在不同机器上导出来是不一样的。
另外 `epoch_ms()` 永远按 UTC 解释（与会话时区无关），`to_timestamp()` 返回 TIMESTAMPTZ（按会话时区显示）。

**4. naive 和 aware 直接比较：答案取决于会话时区**

| 会话时区 | naive = aware |
| --- | --- |
| Asia/Shanghai | **True** |
| UTC | **False** |
| America/New_York | **False** |

同一句 SQL，换个会话时区结论直接反过来，而且**不报错**。Polars 直接抛 `SchemaError`。
这不是「谁更对」的问题 —— 是 DuckDB 会在你换机器、换连接池配置后悄悄改掉比较结果，而 Polars 会当场拦下来。

**5.「贴标签」「换显示」是两件事**

- 贴标签：认为这个本地时间**属于**某个时区 → DuckDB `AT TIME ZONE`（作用在 naive 上）/ Polars `replace_time_zone`
- 换显示：瞬间不变，换个时区显示 → DuckDB `AT TIME ZONE`（作用在 aware 上）/ Polars `convert_time_zone`

**名字一样，方向相反** —— DuckDB 靠输入类型区分，Polars 拆成两个方法。照名字翻译最容易错的就是这里。
（贴标签之后两边的瞬间对得上：epoch 1704128400000 ✅）

**6. 夏令时：一个静默选，一个直接报错**

| 情况 | DuckDB | Polars |
| --- | --- | --- |
| 02:30 **不存在**（2024-03-10，纽约） | 静默**往后挪 1 小时** | `ComputeError`，可用 `non_existent='null'` |
| 01:30 **出现两次**（2024-11-03，纽约） | 静默选**第二次**（EST） | `ComputeError`，可用 `ambiguous='earliest'/'latest'` |

静默的那一边在跨时区的排班、账期、日志对齐里会直接算错；报错的那一边至少不会悄悄错。

**7. Parquet 往返：DuckDB 一律写成 UTC，Polars 保留自己的时区**

| 写的一方 | 写出的物理类型 |
| --- | --- |
| DuckDB（aware） | `timestamp[us, tz=UTC]` |
| Polars（aware） | `timestamp[us, tz=Asia/Shanghai]` |

瞬间都保住了，丢的是「原来是在哪个时区记的」—— 想留就自己多存一列。

顺带一个 DuckDB 的环境依赖：**2.0.0** 上直接把 `TIMESTAMPTZ` 转成 Python 对象需要 **pytz**
（没装会报 `InvalidInputException: Required module 'pytz' failed to import`）；走 Arrow 那条路不需要。
**2.0.1 换成标准库 `zoneinfo` 了** —— 跟 Polars 一样，不再多一个依赖（实测 `TIMESTAMPTZ` 直接取回 Python 对象得到 `datetime(..., tzinfo=zoneinfo.ZoneInfo('Asia/Shanghai'))`）。

**8. 截断与分桶：哪个方法对得上哪个**

按天 / 按周（周一起点）/ 按月，两边的 `date_trunc` ↔ `dt.truncate` 结果完全一致 ✅。
一个容易踩的坑：Polars 的 `dt.round` **不是** `time_bucket` 的对应物 —— round 是四舍五入到最近的桶，time_bucket 是向下取整：

```
10:53 落桶：  DuckDB time_bucket(15m) → 10:45
              Polars dt.truncate('15m') → 10:45
              Polars dt.round('15m')     → 11:00
```

星期几的编号两边不一样：Polars `dt.weekday()` 是 ISO（1=周一），DuckDB `dayofweek` 是 0=周日 ——
**只有周日不同**（0 vs 7），这种「大部分对、偶尔错」的差异最容易混过测试（用 DuckDB 的 `isodow` 对齐）。

**9. 运算：月末对齐两边完全一致，真正分叉的是「加一天」**

月末对齐（2024-01-31 加一个月）：naive / aware 四个结果**全部是 2024-02-29**，两边一致 ✅。

夏令时那天「加一天」（2024-03-09 12:00 纽约）：

| 写法 | 结果 |
| --- | --- |
| DuckDB `TIMESTAMPTZ + INTERVAL '1 day'` | epoch 1710090000000（绝对 +24 小时） |
| Polars `+ pl.duration(days=1)` | 2024-03-10 13:00:00-04:00（同样绝对 +24 小时）✅ 一致 |
| Polars `+ dt.offset_by('1d')` | 2024-03-10 **12:00**:00-04:00（日历加一天） |

Polars 的 `+ pl.duration(...)` 是绝对时长、`dt.offset_by(...)` 是日历加减，普通日子一样，跨夏令时差一小时。

**10. 一百万行真实数据**

时间过滤 + 按天分组，182 行 × 3 列逐值一致 ✅。

| 写法 | 耗时 |
| --- | --- |
| DuckDB（`order_ts` 是 timestamp[ns]） | 29.4 ms |
| DuckDB（另存一份 timestamp[us] 的 parquet） | **21.1 ms** |
| Polars（timestamp[ns]） | 19.8 ms |

差在哪：DuckDB 的 `date_trunc` 输出是微秒，作用在 `TIMESTAMP_NS` 列上要先**收窄**；Polars 的 `dt.truncate` 直接在 ns 上做。
所以 DuckDB 在 ns 上比在 us 上慢的那一截（29.4 → 21.1 ms），就是这个收窄的代价。

口径提醒：Polars 的过滤字面量必须显式 cast 成 ns，否则它会把 ns 列降到 us 再比较，边界行的归属可能变；
DuckDB 的 `TIMESTAMP '...'` 会自动加宽到 `TIMESTAMP_NS`，没这个问题。

## 排序稳定性

`uv run python src/order_demo.py` 用 100 万行、只有 1000 个不同排序键的数据（并列极多），看两个引擎的排序到底稳不稳。

**1. NULL 排在哪：两边默认位置相反**

| 引擎 | 升序 | 降序 |
| --- | --- | --- |
| DuckDB 默认 | `1 2 3 NULL NULL` | `3 2 1 NULL NULL` |
| Polars 默认 | `NULL NULL 1 2 3` | `NULL NULL 3 2 1` |
| Polars `nulls_last=True` | `1 2 3 NULL NULL` | `3 2 1 NULL NULL` |

DuckDB 的 `default_null_order = NULLS_LAST`（**升序降序都空最后**）；Polars 的 `nulls_last` 默认 False（**升序降序都空最前**）。
降序时差得更远：DuckDB 空值仍在最后，Polars 空值跑到最前。

**2. NaN 排在哪：它不是 NULL，是最大的数** —— 两边一致：NaN 排在所有数字后面，NULL 再后面。
而且**两边都认为 `NaN = NaN`**（不像 IEEE 754），所以 `x != x` 判断不了 NaN，要用 `isnan()` / `is_nan()`。

**3. 排序稳不稳：同一个查询，重复执行答案可能不一样**

100 万行、排序键只有 1000 个不同取值。看 k=0 的那批行的相对顺序，连跑 5 次 → **跑出了好几种不同的顺序**
（具体几种每次跑都不同，本次实测是 4 种）。

线程数的影响（每个线程数单独测 3 次）：

| threads | 结果 |
| --- | --- |
| 1 | ✅ 稳定（串行排序，顺序固定） |
| 2 / 4 / 8 | ❌ **不保证** —— 5 次重跑实测：2 线程跑出 2 种、4/8 线程跑出 2~3 种（有一次 8 线程反而全一样） |

单线程走串行排序，顺序就是插入顺序；**2 线程起就走并行排序**，合并顺序取决于各线程什么时候把结果交上来 —— 每次都可能不同。
线程数越多，合并的批次越多，撞出不同顺序的机会也越多 —— 但**多线程不一定每次都不稳**，所以别拿「某次跑出来是稳的」当保证。
（这和 `scaling_demo.py` 里「线程数变了结果是否还一致」是同一个根因。）

Polars 侧：`sort()` 的 `maintain_order` 默认 **False**。单列排序实测恰好是稳的，**多列排序就不稳了**；
而 `maintain_order=True` 实测**没有可测量的额外开销**。
DuckDB 的 `preserve_insertion_order` **管不了这个** —— 它管的是表里行的存放顺序，不是并列的排序顺序。

**4. 后果：LIMIT 会取到不同的行**

百万行表 `ORDER BY k LIMIT 5` 连跑 6 次 → **跑出了多种结果**（5 次重跑实测 1~4 种，4 次跑出多种，也有一次 6 次全一样）。
生产里长这样：榜单刷新一次第 10 名换人；翻页时第 21 行永远看不到或者出现两次；「取前 100 条导出」导出的内容每次不一样。
**两个引擎都不报错** —— 这就是它危险的地方。

小榜单上两边一致 —— 但那是**碰巧**（DuckDB 给的 id 顺序恰好也是插入顺序）。

**5. 分页：OFFSET 落在并列档内部时，两边取到的不是同一批行**

40 行、分数每 4 行一档，取 `OFFSET 22 LIMIT 10`：

```
DuckDB  → [20, 22, 24, 25, 26, 27, 28, 29, 30, 31]
Polars  → [22, 23, 24, 25, 26, 27, 28, 29, 30, 31]
```

**6. 字符串和中文排序：两边都是二进制序**（比 UTF-8 字节，不是本地化排序）

`'Apple' < 'apple'`（大写在前，和 MySQL 的 `utf8mb4_general_ci` 不同）；中文按 Unicode 码位排（`'上'=U+4E0A < '北'=U+5317`），**不是拼音**。
这一条两边一致 —— 值得记一笔：**一致的地方不用管，不一致的地方才要命**。

**7. 性能，以及「排序稳定」的代价**

> 口径：同一份代码连跑 5 遍，下面的数是每格取中位数；倍数按表里显示的数字算。

百万行全排序 DuckDB 20.8 ms / Polars 18.8 ms（`maintain_order=True` 18.2 ms）；
Top-N 走专门的 top-N 算子（2.2 ms / 1.9 ms），比全排序快得多 —— 「要前 10 条就别全排」两边都成立。
两边全排序差在 2 ms 以内（20.8 vs 18.8），**这个量级算噪声**；但 Top-N 比全排序快了
**9.5×（DuckDB）/ 9.9×（Polars）**，那是实打实的算子差别 ——
DuckDB 的 `EXPLAIN` 里能看到独立的 **Top N** 算子，
Polars 则把 slice 推进排序算子（计划里是 `SORT BY [slice: (0, 10)]`），**两边都是 top-k，不是排完再切**。

修法只有一个：**排序键要能唯一确定顺序**。

- DuckDB：**没有开关**能让 `ORDER BY` 变稳，只能自己加唯一 tiebreaker（`ORDER BY k, p`）
- Polars：`sort(..., maintain_order=True)`，实测没有额外开销，直接开着

## 多文件与分区表

`uv run python src/partition_demo.py` 用脚本自己造的 parquet 目录（`dt=…/part-0.parquet` 这种 hive 结构），比两个引擎读多文件、写分区。

**1. 读多个文件：两边都支持 glob，用法一致** ✅（200 个文件、20000 行，行数与 `sum(v)` 都对得上）。
DuckDB 的 `read_parquet` 只接**一个**参数（字符串或列表），多文件要写 `read_parquet(['a', 'b'])`。

**2. 文件读取顺序：DuckDB 靠一个开关保序，Polars 没有开关**

DuckDB 的 `preserve_insertion_order`（默认 True）关掉之后，前 5 行的 id **不再保证**是 `[0, 1, 2, 3, 4]`，
而是**换成别的文件里的行**（具体是哪个文件、哪几行，每次跑都不一样 —— 实测见过 `[4000, …]`、`[12000, …]`、`[72000, …]`；
偶尔也会碰巧还是 `[0, 1, 2, 3, 4]`，但那是运气，不是保证）。
**Polars 没有这个开关**，顺序固定按文件名。依赖行序的查询，两边都要显式 `ORDER BY`。

**3. 各文件的列类型不一致：一个自动统一，一个直接报错**

一个文件的 `v` 是 float64、另一个是 int64：

- DuckDB → **自动统一成 DOUBLE**，两个文件都读进来了 —— 整数列会悄悄变成浮点，金额和 ID 要当心
- Polars → `SchemaError: data type mismatch for column v`，以第一个文件的 schema 为准，后面的对不上就中止

Polars 想放行得显式说：`scan_parquet(..., cast_options=pl.ScanCastOptions(integer_cast='allow-float'))`。

**4. 各文件的列名不一致：合并的开关两边都有，但名字不一样**

| 引擎 | 默认 | 放行方式 |
| --- | --- | --- |
| DuckDB | 报错（`schema mismatch in glob`） | `union_by_name=true` → 列并起来，缺的填 NULL |
| Polars | 报错（`extra column in file outside of expected schema`） | `extra_columns='ignore'` **和** `missing_columns='insert'` 两个一起开 |

**5. 没有匹配文件时两边都报错**（不是返回空表）—— 「上游还没写完文件」这种场景，任务会直接失败，而不是安静地返回 0 行。

**6. Hive 分区目录：Polars 传 glob 不认分区列**

同一个目录：

| 写法 | 结果 |
| --- | --- |
| DuckDB `read_parquet('{root}/*/*.parquet')` | 3 行，列 = `id, v, dt`（自动认出分区列 dt） |
| Polars `scan_parquet('{root}/*/*.parquet')` | 3 行，列 = `id, v` ← **没有 dt** |
| Polars `scan_parquet('{root}')`（传目录） | 3 行，列 = `id, v, dt` |
| Polars `scan_parquet(..., hive_partitioning=True)` | 3 行，列 = `id, v, dt` |

**同一个目录，路径写法不同，结果的列就不一样** —— 漏掉这个开关，`WHERE dt = ...` 会直接报「列不存在」。

**7. 分区值的类型：两边都把 `2024-01-01` 推成日期，但过滤方式不同**

- DuckDB `WHERE dt='2024-01-02'` → 隐式转换掉，**不报错**
- Polars `WHERE dt='2024-01-02'` → `InvalidOperationError: cannot compare 'date/datetime/time' to a string value`，得写 `pl.col('dt') == pl.lit(date(2024, 1, 2))`

另外目录名写成 `dt=20240101` 时 DuckDB 会推成 **BIGINT** 而不是 DATE —— 目录名格式决定列类型。

**8. 分区裁剪：两边都会裁，EXPLAIN 里看得见**

```
-- DuckDB
EXPLAIN SELECT * FROM read_parquet('{root}/*/*.parquet') WHERE dt='2024-01-02'
--   Read Parquet
--   File Filters: dt = '2024-01-02'::DATE
--   Scanning Files: 1/3          ← 只开了一个文件

-- Polars
Parquet SCAN [/tmp/.../dt=2024-01-02/part-0.parquet]   ← SCAN 里只剩那一个文件
```

**不相关的分区根本没被打开** —— 这是分区表最值钱的能力。
但**分区裁剪只对「恰好等于分区值」的过滤有效**：写成 `WHERE dt >= DATE '2024-01-02'` 只能裁掉整个前缀，中间的分区照样要读。

**9. 写分区：文件里留不留分区列、文件名怎么起**

| 引擎 | 目录 / 文件名 | 文件里的列 |
| --- | --- | --- |
| DuckDB `COPY … (FORMAT PARQUET, PARTITION_BY (dt))` | `dt=2024-01-01/data_0.parquet` | `['id', 'v']` ← **没有 dt** |
| Polars `write_parquet(dir, partition_by=['dt'])` | `dt=2024-01-01/00000000.parquet` | `['id', 'dt', 'v']` ← **有 dt** |

两边目录名都是 hive 写法，**能互相读**，但**分区列的类型跟着「谁写的」变**：

- Polars 写的目录：文件里的 dt 是 String，Polars 自己读回来是 String，**DuckDB 读回来却是 DATE**（路径上的值盖过了文件里的字符串列）
- DuckDB 写的目录：文件里根本没有 dt，两边都从路径补出来 —— DuckDB 给 DATE，Polars 给 Date

跨引擎写分区时，分区值统一用「yyyy-MM-dd」这种两边都认的格式最省事。

**10. 小文件场景：瓶颈是文件数，不是引擎**

同样 20000 行，200 个文件 vs 1 个文件：

| | DuckDB | Polars |
| --- | --- | --- |
| 200 个小文件 | 8.3 ms | 5.0 ms |
| 1 个大文件 | 1.4 ms | 0.9 ms |

两个引擎都因为「少开 199 个文件」快了一截（DuckDB **5.9×**、Polars **5.6×**）。
这一档 Polars 快约 1.7×，但绝对时间都在个位数毫秒 —— 数据量再大一些差距就被摊薄，别拿这个当选型依据。
**真要提速就合并文件或改用分区表，别指望换个引擎能解决。**

## 窗口函数

`src/window_demo.py`。DuckDB 的 `OVER (...)` 和 Polars 的 `.over(...)` 看着像，语义上却有一串默认不一致 —— 而且都不是「报错」，是「安静地算出另一个数」：默认 frame 随排序键个数变、时间滑窗的左端点闭开不同、小数窗口宽度的取整规则跟着列的类型走。

### 1. 默认 frame 是 RANGE 还是 ROWS

DuckDB 不带 frame 的窗口**默认是 RANGE** —— 排序键相同的并列行会一起算进当前行的窗口。
Polars 的 `cum_sum()` 是逐行累计，等价于 ROWS。

7 行小表，`x` 有并列（`x=2` 有 4 行）：

| 写法 | 累计和 |
| --- | --- |
| DuckDB `ORDER BY x`（单键，不带 frame） | `[10.0, 170.0, 170.0, 170.0, 170.0, 210.0, 280.0]` |
| DuckDB `ORDER BY x` 显式 RANGE | 同上 |
| DuckDB `ORDER BY x, ord`（双键，不带 frame） | `[10.0, 30.0, 60.0, 110.0, 170.0, 210.0, 280.0]` |
| DuckDB `ORDER BY x, ord` 显式 ROWS | 同上 |
| Polars `cum_sum().over(order_by=[x, ord])` | 同上 |

`x=2` 那 4 行在 DuckDB 侧看到的都是 `10+20+30+50+60 = 170`（并列行一起进窗口）；
Polars 那边第二行看到的是 `10+20 = 30`。

**更隐蔽的一点：DuckDB 的默认值会随排序键个数变。**
RANGE frame 只能配单个 ORDER BY 表达式，配多个直接报 `Binder Error: RANGE frames must have only one ORDER BY expression`，
于是「ORDER BY x」和「ORDER BY x, ord」的结果不同 —— 后者退化成 ROWS。
给排序加一个并列打破键，累计口径就悄悄变了。

> **想跟 Polars 对齐，SQL 里必须显式写 `ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW`。**
> 别依赖默认值 —— 它既取决于引擎版本，也取决于你写了一个还是几个排序键。

Polars 侧还有一个同样不报错的坑：`cum_sum()` 不加 `over` 时按当前行序累计，
之后 `sort('x','ord')` 只是搬动带着旧值走的行，累计量不会重算：

```
cum_sum() 不加 over，按当前行序累计: [10.0, 30.0, 60.0, 100.0, 150.0, 210.0, 280.0]
然后再 sort('x','ord')，值不会重算 : [10.0, 30.0, 60.0, 150.0, 210.0, 100.0, 280.0]
```

### 2. frame 家族：ROWS / RANGE / GROUPS

DuckDB 三种 frame 都有；Polars 侧只有 ROWS 口径的表达式。

| frame | 含义 | `1 PRECEDING` 的实测结果 |
| --- | --- | --- |
| `ROWS` | 按行号数 | `[10.0, 30.0, 50.0, 80.0, 110.0, 100.0, 110.0]` |
| `RANGE` | 按值比（`[当前值-1, 当前值]` 里的所有行） | `[10.0, 170.0, 170.0, 170.0, 170.0, 200.0, 70.0]` |
| `GROUPS` | 按组数（并列行算一组） | `[10.0, 170.0, 170.0, 170.0, 170.0, 200.0, 110.0]` |

**Polars 的 DataFrame API 侧**对应的是表达式家族，而不是 frame 子句：

| Polars 表达式 | 对应 SQL |
| --- | --- |
| `cum_sum()` | `ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW` |
| `shift(n).over(...)` | `lag(x, n)` / `lead(x, n)` |
| `rolling_*(...).over(...)` | `ROWS BETWEEN n PRECEDING AND n FOLLOWING` |
| RANGE / GROUPS | **没有现成表达式**，得自己拼 |

**但 Polars 的 SQL 方言（`pl.SQLContext`）在 2.2 补上了 RANGE 带数字偏移** ——
同一份数据、同一个 frame 列表，两边各跑一遍，**16 条里 12 条逐值完全一致**：

| frame | DuckDB | Polars 2.2 |
| --- | --- | --- |
| （默认） | ✅ | ✅ 一致 |
| `ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW` | ✅ | ✅ 一致 |
| `RANGE BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW` | ✅ | ✅ 一致 |
| `GROUPS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW` | ✅ | ✅ 一致 |
| `ROWS BETWEEN 1 PRECEDING AND CURRENT ROW` | ✅ | ✅ 一致 |
| `RANGE BETWEEN 1 PRECEDING AND CURRENT ROW` | ✅ | ✅ **2.2 补上了**（2.1 不支持） |
| `GROUPS BETWEEN 1 PRECEDING AND CURRENT ROW` | ✅ | ❌ `sum with window frame 'GROUPS BETWEEN 1 PRECEDING AND CURRENT ROW' is not supported` |
| `ROWS BETWEEN 1 PRECEDING AND 1 FOLLOWING` | ✅ | ❌ `sum with window frame 'ROWS BETWEEN 1 PRECEDING AND 1 FOLLOWING' is not supported` |
| `RANGE BETWEEN 1 PRECEDING AND 1 FOLLOWING` | ✅ | ✅ 一致 |
| `GROUPS BETWEEN 1 PRECEDING AND 1 FOLLOWING` | ✅ | ❌ 不支持 |
| `ROWS BETWEEN 2 PRECEDING AND 1 FOLLOWING` | ✅ | ❌ 不支持 |
| `RANGE BETWEEN 2 PRECEDING AND 1 FOLLOWING` | ✅ | ✅ 一致 |
| `ROWS BETWEEN CURRENT ROW AND UNBOUNDED FOLLOWING` | ✅ | ✅ 一致 |
| `RANGE BETWEEN CURRENT ROW AND UNBOUNDED FOLLOWING` | ✅ | ✅ 一致 |
| `ROWS BETWEEN 1 PRECEDING AND 1 PRECEDING` | ✅ | ✅ 一致 |
| `RANGE BETWEEN CURRENT ROW AND CURRENT ROW` | ✅ | ✅ 一致 |

规律很干净：

- **RANGE 带数字偏移** —— 2.2 补上了，两边逐值一致；
- **ROWS 带 FOLLOWING** —— 还是不支持；
- **GROUPS 带偏移** —— 还是不支持（`UNBOUNDED` 那种可以）。

另外两条硬限制（Polars 侧报错原文）：

```
RANGE 偏移 + 两个排序键  -> SQLInterfaceError: a RANGE window frame with an offset needs one ORDER BY key
RANGE + INTERVAL 偏移    -> SQLInterfaceError: a RANGE window frame takes a number offset over a number
                                        ORDER BY key and an INTERVAL offset over a date or timestamp key
```

第一条 DuckDB 也是这个限制（两边都报错，只是原文不同）；
第二条 DuckDB 支持 —— **这条还是两边不一样**。

窗口 `EXCLUDE` 子句（把窗口里的某些行踢掉）**两边都没有**：
Polars 侧直接 `sql parser error: Expected: ), found: exclude`（解析不过）。

逐条对账见 `src/polars_sql_demo.py` 场景 3。

### 3. 时间滑动窗口（RANGE + INTERVAL）

「最近 N 天」这种口径，SQL 里对应的是 **RANGE frame + INTERVAL 偏移**：

```sql
sum(v) OVER (ORDER BY d RANGE BETWEEN INTERVAL 2 DAY PRECEDING AND CURRENT ROW)
```

窗口不是「最近 N 条」，是「时间落在 [当前时间-2天, 当前时间] 里的行」——
日期中间有空档时，窗口会**真的收缩**。

6 行小表（日期中间有空档，末尾有一天两行并列）：

| d | v | DuckDB RANGE 2 天 | DuckDB RANGE 4 天 | DuckDB ROWS 前一行 | Polars `rolling_sum_by` 2 天 | Polars 4 天 | Polars 4 天 `closed="both"` |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 2024-01-01 | 1.0 | 1.0 | 1.0 | 1.0 | 1.0 | 1.0 | 1.0 |
| 2024-01-02 | 2.0 | 3.0 | 3.0 | 3.0 | 3.0 | 3.0 | 3.0 |
| 2024-01-05 | 3.0 | 3.0 | **6.0** | 5.0 | 3.0 | **5.0** | 6.0 |
| 2024-01-06 | 4.0 | 12.0 | **14.0** | 7.0 | 12.0 | **12.0** | 14.0 |
| 2024-01-06 | 5.0 | 12.0 | **14.0** | 9.0 | 12.0 | **12.0** | 14.0 |
| 2024-01-10 | 6.0 | 6.0 | **15.0** | 11.0 | 6.0 | **6.0** | 15.0 |

2 天窗口两边一致 ✅；4 天窗口 **❌** —— 01-05 往前 4 天正好是 01-01：

- DuckDB 的 RANGE 是**闭区间** `[t-Δ, t]`，01-01 在窗口里（`1+2+3 = 6`）；
- Polars 的 `rolling_sum_by` 默认 `closed='right'`，是**左开区间** `(t-Δ, t]`，正好落在左端点上的那一行被丢掉（只剩 `2+3 = 5`）。

加 `closed="both"` 之后，Polars 给出的就是 DuckDB 那一列 ✅。

> 差一行，而且**不报错** —— 只有当某行正好落在 `t-Δ` 上时才会差。
> 窗口越宽、数据越稀疏，这种行越常见：这是那种「小数据看不出、上线才发现」的坑。
> 想两边一致，只能让 Polars 加 `closed="both"`（DuckDB 侧改不了这个闭开）。

RANGE 的四条限制（三条报错、一条允许但有前提）：

| 写法 | 结果 |
| --- | --- |
| `ORDER BY d, v RANGE BETWEEN INTERVAL 2 DAY PRECEDING …` | ❌ `Binder Error: RANGE frames must have only one ORDER BY expression` |
| `ORDER BY d RANGE BETWEEN 2.5 PRECEDING …`（DATE 列配小数偏移） | ❌ `No function matches … '-(DATE, DECIMAL(2,1))'` |
| `ORDER BY v RANGE BETWEEN INTERVAL 2 DAY PRECEDING …`（数值列配 INTERVAL） | ❌ `No function matches … '-(DOUBLE, INTERVAL)'` |
| `ORDER BY d RANGE BETWEEN 2 PRECEDING …`（DATE 列配**整数**偏移） | ✅ **允许**，整数被当成「天」，跟 `INTERVAL 2 DAY` 算出来一模一样 |

所以时间滑窗只能配**一个**排序键（想加并列打破键就不行了）；
DATE 列可以配整数偏移（＝天），但小数偏移会炸，数值列配 INTERVAL 也炸。

### 4. EXCLUDE 子句：把窗口里的某些行踢掉

SQL:2011 的 frame 排除子句，DuckDB 四种全支持：
`EXCLUDE CURRENT ROW` / `EXCLUDE GROUP` / `EXCLUDE TIES` / `EXCLUDE NO OTHERS`。

分区 `g='a'`（`x` = 1,2,2,3，`v` = 10,20,30,40，全组和 100）：

| 口径 | 4 行的结果 | 含义 |
| --- | --- | --- |
| 基准（全在窗口里） | `[100, 100, 100, 100]` | —— |
| `EXCLUDE CURRENT ROW` | `[90, 80, 70, 60]` | 踢掉**自己** |
| `EXCLUDE GROUP` | `[90, 50, 50, 60]` | 踢掉**整组**（`x=2` 那两行 = 50） |
| `EXCLUDE TIES` | `[100, 70, 80, 100]` | 踢掉**同值的同伴**，保留自己 |

Polars 侧**没有** EXCLUDE，但三种都能拼出来（7 行全对账 ✅）：

| SQL | Polars 写法 | 结果 |
| --- | --- | --- |
| `EXCLUDE CURRENT ROW` | `sum().over('g') - 自己` | `[90, 80, 70, 60, 130, 120, 110]` ✅ |
| `EXCLUDE GROUP` | `sum().over('g') - 同组和`（`group_by` + `join`） | `[90, 50, 50, 60, 70, 70, 110]` ✅ |
| `EXCLUDE TIES` | `EXCLUDE GROUP` 的结果 + 自己 | `[100, 70, 80, 100, 120, 130, 180]` ✅ |

差的是**写法**不是**能力**：DuckDB 一行写完，Polars 要多一次聚合 + 一次 join。

一个语法限制：`EXCLUDE` **不能挂在命名窗口后面** —— `OVER (w EXCLUDE CURRENT ROW)` 直接
`Parser Error: syntax error at or near "EXCLUDE"`，窗口规格得整段写出来。

### 5. 窗口宽度：参数、表达式，甚至「每行一个宽度」

窗口宽度不一定是写死的常量：

| 写法 | 结果（7 行小表） |
| --- | --- |
| `ROWS BETWEEN 2 PRECEDING AND CURRENT ROW` | `[10.0, 30.0, 60.0, 90.0, 120.0, 150.0, 180.0]` |
| `ROWS BETWEEN ? PRECEDING …`，参数传 1 / 2 / 3 | 与写死 1 / 2 / 3 **逐值一致** ✅ |
| `ROWS BETWEEN (2+1) PRECEDING …` | 与写死 3 一致 ✅ |
| `ROWS BETWEEN (SELECT 3) PRECEDING …` | 与写死 3 一致 ✅ |

DuckDB 真的在算这些表达式，不是当成常量糊弄过去的 —— 换参数就换窗口宽度。
**窗口宽度可以从配置、参数或表里来，不用拼 SQL 字符串**（拼字符串是注入的口子，也是口径失控的源头）。
Polars 侧 `rolling_sum(window_size)` 本来就是个普通参数，天然没有这个问题。

更狠的一条：**偏移可以直接引用列** —— 每行的窗口宽度都不一样：

```sql
sum(v) OVER (ORDER BY ord ROWS BETWEEN w PRECEDING AND CURRENT ROW)  -- w 是列
```

6 行小表（`w` = 0,1,2,1,3,0）：

| ord | v | w | 窗口里的行 | DuckDB | Polars 手拼 |
| --- | --- | --- | --- | --- | --- |
| 1 | 10.0 | 0 | `[10.0]` | 10.0 | 10.0 |
| 2 | 20.0 | 1 | `[10.0, 20.0]` | 30.0 | 30.0 |
| 3 | 30.0 | 2 | `[10.0, 20.0, 30.0]` | 60.0 | 60.0 |
| 4 | 40.0 | 1 | `[30.0, 40.0]` | 70.0 | 70.0 |
| 5 | 50.0 | 3 | `[20.0, 30.0, 40.0, 50.0]` | 140.0 | 140.0 |
| 6 | 60.0 | 0 | `[60.0]` | 60.0 | 60.0 |

两端都能引用列（`w PRECEDING AND w FOLLOWING`）：`[10.0, 60.0, 150.0, 120.0, 200.0, 60.0]`。

Polars 侧 `rolling_*` 的窗口大小**必须是标量**，传列直接
`TypeError: 'Expr' object cannot be interpreted as an integer`。
但一样能算出来：前缀和 + 按行 `gather`（窗口 = 前缀和差），四步，结果逐值一致 ✅。

两个边界，一个报错、一个静默：

- 负数宽度 → `InvalidInputException: Window ROWS PRECEDING expression cannot be negative`（当场报错）
- 小数宽度 → **不报错**，但取整口径跟着**列的类型**走：

| f | DOUBLE 列的偏移 | DECIMAL 列的偏移 | `CAST(f AS INTEGER)` | `CAST(f::DECIMAL AS INTEGER)` |
| --- | --- | --- | --- | --- |
| 0.5 | 0 | **1** | 0 | 1 |
| 1.5 | 2 | 2 | 2 | 2 |
| 2.5 | 2 | **3** | 2 | 3 |
| 3.5 | 4 | 4 | 4 | 4 |
| 4.5 | 4 | **5** | 4 | 5 |

DuckDB 的 DOUBLE→INTEGER 是「四舍六入五成双」（round half to even），
DECIMAL→INTEGER 是「四舍五入、逢五远离零」。
frame 偏移跟着列的类型走 —— **同一个 2.5，写成 DOUBLE 列窗口少一行，写成 DECIMAL 列多一行，两边都不报错**。
（实测偏移 == `CAST(同类型列)` ✅，说明 frame 用的就是该类型的转换规则。）

> 实践上：别拿小数当窗口宽度；要拿，先 `CAST` 成 INTEGER ——
> CAST 和 frame 偏移用的是同一套规则，cast 完就没有歧义了。

### 6. 分区窗口，以及 Polars 侧怎么拼出 RANGE

分区累计两边都能做，口径对齐后结果一致（✅）。分区里有并列值时 RANGE 与 ROWS 照样分叉 ——
分区 `a` 的 `x` 是 1,2,2,3：

| | 实测结果 |
| --- | --- |
| DuckDB RANGE | `x=2` 的两行都看到 `10+20+30 = 60` |
| DuckDB ROWS | 第二行 `10+20=30`，第三行 `10+20+30=60` |

Polars 侧 RANGE 的配方：先 `group_by(分区, 排序键)` 把并列行合成一组 → 对组求和 → 逐组累计 → 贴回原始行。
同一组里的值相等，累计点落在哪一行都一样。代价是多一次聚合 + 一次 join；DuckDB 的 RANGE 是一等公民，不用绕。

**但 2.2 的 Polars SQL 里可以直接写 RANGE 了** —— 不用绕：
`RANGE BETWEEN 1 PRECEDING AND CURRENT ROW` 这类带数字偏移的 frame，
2.1 报 `sum with window frame 'RANGE BETWEEN 1 PRECEDING AND CURRENT ROW' is not supported`，
2.2 **跟 DuckDB 逐值一致**（16 条 frame 里 12 条一致，完整的表见上一节 §2）。

要注意这是**两套 API 的差别**：DataFrame API 侧仍然没有现成的 RANGE 表达式，
得按上面那个配方手拼；SQL 方言侧 2.2 直接能写 —— 但
`ROWS` 带 FOLLOWING、`GROUPS` 带偏移、`RANGE` 带 `INTERVAL` 偏移**仍然不行**。

另外：Polars 的 `over(..., order_by=...)` **不写 `order_by` 时窗口内顺序未定义**，
累计类表达式（`cum_sum`）会直接算错，且不报错。

### 7. 命名窗口

DuckDB 的 `WINDOW w AS (PARTITION BY g ORDER BY x, ord)` 把「分区 + 排序」命名一次，
后面 `sum(v) OVER w`、`rank() OVER w` 反复引用，共用一套 frame，口径改一处就够。

Polars 的 **DataFrame API 没有命名窗口** —— 想共用就得把 `over('g', order_by=[...])` 抄两遍，
改口径时很容易只改一处，然后两边悄悄对不上了。
（**Polars 的 SQL 方言有**：`WINDOW w AS (ORDER BY x)` + `OVER w` 一直都能写，2.1 2.2 都一样。）

**这个场景里累计和对上了、名次没对上**，原因是并列口径：

| | 实测结果（`g='a'`，`x` = 1,2,2,3） |
| --- | --- |
| 累计和 DuckDB / Polars | `[10.0, 30.0, 60.0, 100.0]` / 同上 ✅ |
| 名次 DuckDB | `[1, 2, 3, 4]` |
| 名次 Polars | `[1, 2, 2, 4]` ❌ |

- DuckDB 的 `rank()` 是**按排序键整体数名次**：`ORDER BY x, ord` 里 `(x, ord)` 是**一个**排序键，
  `x` 相同但 `ord` 不同的两行**不算并列**，所以名次是 1,2,3,4；
- Polars 的 `rank('min')` 是**按被排名的那个值**算名次：`x=2` 的两行并列同名次 → 1,2,2,4。

也就是说：**DuckDB 的 rank 是「行序的名次」，Polars 的 rank 是「值的名次」。**
排序键只有一列时两者一致，加了并列打破键就分叉 —— 而「加个唯一 tiebreaker」恰恰是最常见的做法。

三种 rank 口径的对照：

| SQL | 含义 | Polars |
| --- | --- | --- |
| `row_number()` | 每行一个号 | `cum_count().over(...)` |
| `rank()` | 并列同名次，后面**跳号** | `rank('min').over(...)` |
| `dense_rank()` | 并列同名次，**不跳号** | `rank('dense').over(...)` |

Polars 的 `rank()` **默认值是 `average`**（并列取平均名次），DuckDB 没有对应函数 —— 别用默认值。

### 8. QUALIFY

| | DuckDB | Polars |
| --- | --- | --- |
| 写法 | `QUALIFY rank() OVER w = 1` | `with_columns(...)` 再 `filter(...)` |
| 结果 | 2 行 × 4 列 | 2 行 × 4 列 ✅ 一致 |

Polars 有两种等价写法：`with_columns` 造出窗口列再 `filter`（两步，列名可复用），
或直接在 `filter` 的条件里写窗口表达式（一步，能用）。
但在 `filter` 里引用还没造出来的列会报 `ColumnNotFoundError: unable to find column "rn"`。

> 差别不在能不能算，而在 DuckDB 把「窗口结果直接当过滤条件」做成了语法；
> Polars 靠表达式的求值顺序，效果一样，写法和报错方式不一样。

### 9. LAG / LEAD 与 shift

| | DuckDB | Polars |
| --- | --- | --- |
| 往前看一行 | `lag(x)` | `shift(1)` |
| 往后看一行 | `lead(x)` | `shift(-1)` |
| 边界 | 填 NULL | 填 NULL |

7 行 × 5 列全部一致（✅）。

一个容易踩的点：DuckDB 的 `lag`/`lead` 是窗口函数，**必须带 OVER**，否则报错；
Polars 的 `shift()` 不加 `over()` 是在整张表上移位，不分区 —— 语义完全不同但不报错：

```
Polars shift(1) 不加 over： [None, 1, 2, 2, 3, 2, 2]
```

### 10. 窗口变宽，代价怎么变

100 万行（365 个不同日期），三种口径各跑一遍：

| 窗口宽度 | DuckDB ROWS | DuckDB RANGE（单位是**天**） | Polars `rolling_mean` |
| --- | --- | --- | --- |
| 10 | 60.9 ms | 117.9 ms | 16.8 ms |
| 100 | 64.4 ms | 565.2 ms | 19.2 ms |
| 1000 | 69.5 ms | 1272.4 ms | 19.1 ms |

窗口宽 100 倍（10 → 1000）之后：**DuckDB ROWS 只慢了 1.14×**、**Polars 只慢了 1.14×**，
而 **DuckDB RANGE 慢了 10.79×**。

- ROWS 窗口**不随宽度线性变慢**：朴素实现每行都要把窗口里的值重新加一遍（O(n×w)），
  DuckDB 对滑动窗口做了优化，代价主要花在排序和物化上，不是乘窗口宽度。Polars 同理。
- RANGE 是另一个口径 —— 它的宽度单位是**天**：表里只有 365 个不同日期，
  宽度 1000 天时窗口已经覆盖整张表，于是每一行都要扫全表，慢了 10.79× 很正常。
  拿 RANGE 的数字去和 ROWS 比大小没有意义 —— 两边窗口里装的行数根本不是一回事。
- DuckDB 的窗口要自己排 `ORDER BY` 的键，Polars 的 `rolling_*` 走物理序不排 ——
  DuckDB 这边多付了一份排序钱（Polars 侧已预先按 `ts` 排好）。

口径：输入已物化（Parquet 落盘、DuckDB 建表、Polars 读进内存），计时的只有「窗口计算」这一段；
同一宽度下三个实现**交错**跑，各 5 轮取中位数。机器状态：8 核，load1 = 3.6。
DuckDB ROWS 和 Polars `rolling_mean` 都是「最近 N **行**」口径，可以直接比；DuckDB RANGE 是「最近 N **天**」，单列出来。

### 11. 窗口函数的代价

100 万行（region 分区、order_id 排序的累计销售额）：

| 引擎 | 中位数 (ms) | 最快 (ms) |
| --- | --- | --- |
| DuckDB | 107.3 | 91.9 |
| Polars | **35.8** | 27.9 |

Polars 快 **3.00×**（107.3 / 35.8）。口径：输入已物化（Parquet 落盘、DuckDB 建表、Polars 读进内存），
计时的只有「窗口计算 + 结果物化」这一段；两边**交错**跑 5 轮（避免「谁先跑谁吃亏」）。
机器状态：8 核，load1 = 4.3。
窗口函数贵的主因是排序：分区越大，要排的键越多。

## 聚合函数语义

`src/agg_demo.py`。同名聚合函数在两个引擎里返回不同类型、不同数量、甚至不同数值的都有 —— 而且**基本都不报错**。

### 1. 分位数：插值方式不一样，中位数对不上

样本 `[1.0, 2.0, 3.0, 4.0]`：

| 分位 | DuckDB `cont` | DuckDB `disc` | Polars 默认 | Polars `linear` |
| --- | --- | --- | --- | --- |
| 0.25 | 1.75 | 1.0 | 2.0 | 1.75 |
| 0.5 | **2.5** | 2.0 | **3.0** | 2.5 |
| 0.75 | 3.25 | 3.0 | 3.0 | 3.25 |

同一个 q=0.5，DuckDB `quantile_cont` = 2.5，Polars `quantile` = 3.0 —— **直接对账会挂**。
Polars 侧要么显式写 `interpolation="linear"`（对上 `cont`），要么 `interpolation="lower"`（对上 `disc`）。
Polars 支持的插值：`linear` / `lower` / `higher` / `nearest` / `midpoint`。

更隐蔽的一个：**DuckDB 的 `quantile_cont` 会跟着列的类型变**。

| 列类型 | q=0.25 / 0.5 / 0.75 |
| --- | --- |
| `DOUBLE` | `[1.75, 2.5, 3.25]`（线性插值，和 numpy 一致） |
| `DECIMAL(4,1)` | `[1.7, 2.5, 3.2]` ← 插值结果被**截断**回列的精度（scale=1） |

同样的数，只是列的类型不同，25% 与 75% 分位点就各差了 0.05 —— 是**截断**不是四舍五入。

### 2. 众数 mode：一个值，还是所有并列值

| 数据 | DuckDB `mode(x)` | Polars `mode()` |
| --- | --- | --- |
| `(1,1,2)` | `Decimal('1.0')` | `[1.0]` |
| `(1,2,3)`（次数全相同） | `Decimal('1.0')`（随便挑了一个） | `[3.0, 2.0, 1.0]`（全都算众数） |

DuckDB 的 `mode()` 永远返回一个标量；Polars 的 `mode()` 返回一个 Series，装着所有出现次数最多的值，
而且**顺序不保证**（本次是 `[3.0, 2.0, 1.0]`）。
想要 DuckDB 的口径得自己收窄（`mode().first()`），但「挑哪一个」仍然是不确定的。

### 3. arg_max / arg_min：并列时选中哪一行，没保证

`s` 与 `v` 两列，`v` 最大的有并列（`'b'` 和 `'a'` 都是 10.0）：

| 写法 | 结果 |
| --- | --- |
| DuckDB `arg_max(s, v)` | `'b'` |
| Polars `get(arg_max)` | `'b'` |
| Polars `sort_by(v).last()` | `'b'` |

这次两边选的是同一个（都是「碰到第一个就返回」），但**这不是规范保证** —— 输入顺序换成 `('a','b')`，两边都变成 `'a'`。

要稳定就得自己加一个并列打破键，但两个引擎的「打破」方向是**相反**的：

| 写法 | 结果 |
| --- | --- |
| DuckDB `arg_max(s, v ORDER BY ord)` | `'b'`（并列里取排序后的第一行） |
| DuckDB `arg_max(s, v ORDER BY ord DESC)` | `'a'`（取最后一行） |
| Polars `sort_by(['v','ord']).last()` | `'a'`（取最后一行） |

### 4. 字符串聚合：拼出来的顺序不一样

`s = ['b', 'a', 'c']`：

| 写法 | 结果 |
| --- | --- |
| DuckDB `string_agg(s, ',')` | `'b,a,c'`（顺序**未定义**） |
| DuckDB `string_agg(s, ',' ORDER BY s)` | `'a,b,c'`（确定） |
| Polars `implode().list.join(',')` | `'b,a,c'`（保持输入顺序） |

DuckDB 不带 `ORDER BY` 时不保证顺序（SQL 规范就是这样，实际输出取决于执行计划），Polars 的 `implode()` 保证按输入顺序。
拿两边的结果直接比字符串会挂 —— 除非 DuckDB 侧也写 `ORDER BY`，或者两边都排序。

注意 Polars 2.x 的 `implode()` 聚成的是**一个列表**（`['b','a','c']`），不是拼好的字符串 —— 要拿到字符串还得再 `.list.join(',')` 一层。

### 5. 整数求和：DuckDB 升精度，Polars 静默回绕

两个 `4611686018427387904` 相加（结果 `9223372036854775808`，超过 Int64 上限 `9223372036854775807`）：

| 写法 | 结果 | |
| --- | --- | --- |
| DuckDB `sum(x)` | `9223372036854775808`（类型 HUGEINT） | ✅ 对 |
| Polars `sum()` | `-9223372036854775808` | ❌ **静默回绕成了负数** |

DuckDB 把 BIGINT 的 `sum()` 升到 HUGEINT（128 位），所以不会溢出；Polars 的 `sum()` 保持 Int64，溢出后**回绕**，不报错、不警告。
金额类整数求和，Polars 侧要么先转 Int128/Decimal，要么自己检查量级。

### 6. 谁有哪些聚合函数

名单对照（两个引擎都真的调了一遍，不是照着文档抄的）：

| 函数 | DuckDB | Polars |
| --- | --- | --- |
| `product` / 乘积 | ✅ 6.0 | ✅ 6.0 |
| `entropy` / 熵 | ✅ 1.584962500721156 | ✅ **1.0114042647073518** ← 对不上 |
| `kurtosis` / 峰度 | ✅ None | ✅ -1.5 |
| `skewness` / 偏度 | ✅ 0.0 | ✅ 0.0（但 Polars 叫 `skew`） |
| `corr` / 相关系数 | ✅ 0.9979487157886733 | ✅ 0.9979487157886733 |
| `regr_slope` / 回归斜率 | ✅ 0.4426229508196721 | ✅ 0.4426229508196722（参数顺序是反的） |
| `bit_and` / 按位与 | ✅ 0 | ❌ AttributeError |

**`entropy` 是同名不同义的典型**：DuckDB 的是标准的以 2 为底的香农熵（`[1,2,3]` 的理论值 1.584963 ✅）；
Polars 的 `entropy([1,1,1,1])` = 1.386294（常数列的香农熵应该是 **0**），`entropy([0,0,1])` 直接出 **NaN**，
`entropy([7,8,9])` = 1.093390 —— 同样的频次分布换一组数值结果就变。
它算的不是「值频次分布的熵」，两个同名函数不可互换，混用会得到对不上的数。

协方差要当心：Polars 的 `pl.cov` 是**总体**口径（对上 DuckDB 的 `covar_pop`），样本口径得自己乘 `n/(n-1)`。
DuckDB 独有 `regr_*` 这一整族回归统计，Polars 侧没有现成函数。

### 7. Polars 2.2 把三处「静默」变成了「报错」

从 2.1 升到 2.2，有三个地方**从「给你一个值」变成「抛异常」** —— 代码不会算错，
但会**当场崩**。这三处都不是聚合独有的，是同一个方向上的收紧：

| 写法 | Polars 2.1 | Polars 2.2 |
| --- | --- | --- |
| `pl.col("s").mean()`（`s` 是字符串列） | **静默返回 `None`** | ❌ `InvalidOperationError: mean operation not supported for dtype str` |
| `pl.col("s").median()`（同上） | **静默返回 `None`** | ❌ `InvalidOperationError: median operation not supported for dtype str` |
| `pl.col("a").head(pl.col("b"))`（拿列当标量参数） | ❌ `ComputeError: invalid argument to slice; …` | ❌ **`ShapeError`**: `'length' must be a scalar value in 'slice'; …` |
| `pl.from_dicts([{"a":1},{"a":2,"b":3}], infer_schema_length=1)` | **静默丢掉那个多出来的键**（列只剩 `['a']`） | ❌ `ComputeError: extra key in dict 1: "b", consider increasing infer_schema_length, or manually specifying the full schema to ignore extra keys` |

两条要注意的：

1. **第一行是最阴的**：`mean()` 对字符串列返回 `None`，看起来像「这一列没有可平均的值」，
   实际上列里全是字符串 —— **数据读错了，但结果长得像正常的空值**。
   2.2 改成报错，等于把这个坑暴露出来了。
2. **第三行的异常类型变了**：`ComputeError` 和 `ShapeError` 在 Polars 里是**兄弟类**，
   不是父子 —— 只写 `except ComputeError:` 的代码会**漏接** `ShapeError`，异常直接往上抛。
   要接就接 `PolarsError`。

对照一下**没有变**的（免得白查）：

| 写法 | 2.1 | 2.2 |
| --- | --- | --- |
| `pl.col("s").quantile(0.5)`（字符串列） | ❌ `InvalidOperationError` | ❌ `InvalidOperationError`（一样） |
| `pl.col("d").sum()`（`Date` / `Datetime` 列） | ❌ `InvalidOperationError` | ❌ `InvalidOperationError`（一样） |

### 8. 聚合的代价

100 万行，两边做同一件事（count/sum/avg/中位数）：

| 引擎 | 中位数 (ms) | 最快 (ms) |
| --- | --- | --- |
| DuckDB | **18.4** | 12.8 |
| Polars | 24.9 | 22.2 |

DuckDB 快约 **1.35×**（24.9 / 18.4）。口径：输入已物化，计时的只有「分组聚合 + 结果物化」；
中位数的插值口径按上面的结论调成一致。
机器状态：8 核，load1 = 4.3（空闲）。

## 集合运算与去重

`src/setop_demo.py`。DuckDB 有 `EXCEPT` / `INTERSECT` / `UNION`，Polars 2.x **一个都没有** —— 得自己拼，而拼的时候 NULL 的处理是最容易出错的地方。

### 1. EXCEPT / INTERSECT：NULL 参与比较，而且 NULL 相等

`a = [1, 2, NULL]`，`b = [1, NULL, 3]`：

| 写法 | 结果 |
| --- | --- |
| DuckDB `EXCEPT` | `[(2,)]` |
| DuckDB `INTERSECT` | `[(NULL,), (1,)]` |
| DuckDB `EXCEPT ALL` | `[(2,)]` |
| DuckDB `INTERSECT ALL` | `[(1,), (NULL,)]` |

为什么是这个结果：a 里有一个 NULL，b 里也有一个 NULL。集合运算比较的是「值是否相同」，
DuckDB 在这里把两个 NULL 判成相同，所以 NULL 从 a 的结果里被减掉了（`EXCEPT` 里看不到它），又被算进了交集。
对比普通比较：`NULL = NULL` 是 UNKNOWN（不是 true），`IS NOT DISTINCT FROM NULL` 才是「按值判等」—— 集合运算走的是后者那套。

Polars 侧根本没有对应方法（`difference` / `intersection` / `symmetric_difference` / `set_difference` 全部 `False`）。

### 2. Polars 侧怎么补出 EXCEPT / INTERSECT

差集（a 里有、b 里没有的行）：

| 写法 | 结果 | 对得上 DuckDB 吗 |
| --- | --- | --- |
| `join(how="anti")` | `[2, None]` | ❌ |
| `filter(~is_in(...))` | `[2]` | ❌ |
| `join(how="anti", nulls_equal=True)` | `[2]` | ✅ |

交集（两边都有的行）：

| 写法 | 结果 | 对得上 DuckDB 吗 |
| --- | --- | --- |
| `join(how="semi")` | `[1]` | ❌ |
| `filter(is_in(...))` | `[1]` | ❌ |
| `join(how="semi", nulls_equal=True)` | `[1, None]` | ✅ |

三个写法给出三个不同的答案 —— 因为它们对 NULL 的处理各不相同：

- **anti join（默认）**：NULL 不等于 NULL，a 里的 NULL 留在结果里
- **is_in**：NULL 那一行算出来是 null，`filter` 把它当假值丢掉
- **nulls_equal=True**：NULL 当普通值比，NULL 被减掉 —— 这个才对得上 DuckDB

> **Polars 侧要用 `join(..., nulls_equal=True)` 才能复刻 DuckDB 的集合运算语义。**

### 3. UNION 与 UNION ALL：去重时 NULL 怎么算

| 写法 | 结果 |
| --- | --- |
| DuckDB `UNION` | `[(NULL,), (2,), (1,), (3,)]` |
| DuckDB `UNION ALL` | `[(1,), (2,), (NULL,), (1,), (NULL,), (3,)]` |
| Polars `concat().unique()` | `[1, 2, 3, None]` |
| Polars `concat()` | `[1, 2, None, 1, None, 3]` |

两边去重结果一致（✅，排序后比）。`UNION ALL` 两边都是 6 行（✅），重复的 NULL 也都保留。
但如果 Polars 侧忘了 `unique()`，NULL 就会多出一个。

列名不一致时 DuckDB 报 `Binder Error: Referenced column "y" not found in FROM clause!`，
Polars 的 `concat` 要求列名一致，否则报 schema mismatch。

### 4. 按列去重：保留哪一行，没有保证

| 写法 | 结果 |
| --- | --- |
| DuckDB `DISTINCT ON (k) ORDER BY k, v DESC` | `a→20.0`, `b→40.0`（确定） |
| DuckDB `DISTINCT ON (k)`（没有 ORDER BY） | `b→30.0`, `a→10.0`（**留哪行是任意的**） |
| Polars `unique(subset=['k'], keep='first')` | `a→10.0`, `b→30.0`（取当前行序第一行） |

DuckDB 的 `DISTINCT ON` 依赖外层 ORDER BY 决定留哪一行；Polars 的 `unique(subset=..., keep="first")` 留的是**当前行序**里的第一行，
所以必须先 `sort` 到想要的顺序，再 `unique`。

去重的其它口味：

| 写法 | 结果 |
| --- | --- |
| Polars `unique(keep='first')` | `['b', 'a']` |
| Polars `unique(keep='last')` | `['a', 'b']` |
| Polars `unique(keep='none')` | `['b']`（把重复行全删了） |
| DuckDB `SELECT DISTINCT` | 只保留一份（没有 `keep='none'` 这种口味） |

Polars 的 `unique()` 默认**不保证保留原顺序**（`maintain_order` 默认 False），
本次 `first` 返回 `['b','a']`、`last` 返回 `['a','b']`，两次顺序都不一样 —— 那不是保证，
要保留得显式写 `maintain_order=True`。
DuckDB 侧对应写法是 `GROUP BY k` + `min()/max()`，或者窗口函数 `row_number()`。

### 5. 集合运算的代价

左右各 100 万行，右表是左表去掉一些行：

| 引擎 | 中位数 (ms) | 最快 (ms) |
| --- | --- | --- |
| DuckDB `EXCEPT` | 42.9 | 39.1 |
| Polars anti join | **30.3** | 21.7 |

Polars 快 **1.66×**。口径：输入已物化，计时的只有「集合运算 + 结果物化」。
注意 `EXCEPT` 内部要去重，而 anti join 不用 —— 两边干的活并不完全一样。
机器状态：8 核，load1 = 4.3。

## 正则与字符串

`src/regex_demo.py`。两个引擎的正则都是 RE2 风格（没有回溯、线性时间），所以**不支持的东西是一样的**；
真正的差异全在**默认值**上 —— 默认值不一样，又都不报错。

### 1. 两边都不支持的前瞻与反向引用（这点反而是一致的）

| 正则 | 说明 | DuckDB | Polars |
| --- | --- | --- | --- |
| `a(?=b)` | 前瞻：后面必须跟着 b | ❌ `InvalidInputException` | ❌ `ComputeError` |
| `a(?!b)` | 否定前瞻 | ❌ `InvalidInputException` | ❌ `ComputeError` |
| `(a)\1` | 反向引用 | ❌ `InvalidInputException` | ❌ `ComputeError` |
| `(?<=a)b` | 后顾 | ❌ `InvalidInputException` | ❌ `ComputeError` |
| `(?i)ABC` | 内联标志：忽略大小写 | ✅ | ✅ |
| `[[:alpha:]]+` | POSIX 字符类 | ✅ | ✅ |

报错类型不一样，结论一样：前后瞻、后顾、反向引用一律不支持。

### 2. regexp_extract / str.extract：分组编号一致，但「匹配不上」不一样

两边的**分组编号口径一致**：0 = 整个匹配，1 = 第一个括号组（样例 8 行里匹配上 1 行，组 1 两边一致 ✅）。

但匹配不上时表示法不同：

| | 匹配不上时 |
| --- | --- |
| DuckDB `regexp_extract` | `('', '')` —— **空字符串** |
| Polars `str.extract` | `{'g1': None, 'g9': None}` —— **null** |

> 写 `= ''` 和写 `IS NULL` 会得到相反的结果。
> 另外 DuckDB 的组号越界（这里是 9）也返回空串而不是报错。

「找全部」：DuckDB `regexp_extract_all('a1b2c3')` → `['1','2','3']`；
Polars `str.extract_all` → `[['1','2','3']]`（**列表列**，多包了一层）。

### 3. 「整串匹配」和「子串匹配」

样本 `'ORD-2024-001'`，模式 `[A-Z]{3}-[0-9]{4}-[0-9]{3}`：

| 写法 | `'ORD-2024-001'` | `'xxORD-2024-001yy'` |
| --- | --- | --- |
| DuckDB `regexp_full_match` | True | **False** |
| DuckDB `regexp_matches`（子串） | True | True |
| Polars `str.contains`（子串） | True | True |
| Polars `str.contains("^…$")` | True | **False** |

**Polars 2.2 没有 `str.fullmatch`**（`hasattr` 实测 `False`）—— 整串匹配只能自己加 `^` 和 `$` 锚定。
DuckDB 没有 `regexp_contains` 这种「只判断不返回」的名字，用 `regexp_matches`（部分）或 `regexp_full_match`（整串）。

### 4. 替换：只换第一个，还是全换

样本 `'a1b2c3'`，模式 `[0-9]`，替换成 `#`：

| 写法 | 结果 |
| --- | --- |
| DuckDB `regexp_replace`（默认） | `'a#b2c3'`（只换第一个） |
| DuckDB `regexp_replace(..., 'g')` | `'a#b#c#'` |
| Polars `str.replace`（默认 `n=1`） | `'a#b2c3'` |
| Polars `str.replace_all` | `'a#b#c#'` |

默认行为两边一致，但开关的位置不同：DuckDB 在第 4 个参数里传 `'g'`，Polars 用另一个函数名。

「按正则」与「按字面量」：

| 写法 | 结果 |
| --- | --- |
| DuckDB `replace()`（字面量） | `'a-c'` |
| DuckDB `regexp_replace()`（正则） | `'-.c'` |
| Polars `str.replace(literal=True)` | `'a-c'` |
| Polars `str.replace`（默认 = **正则**） | `'-.c'` |

DuckDB 是两个函数分开（`replace` / `regexp_replace`），Polars 是**一个函数 + 默认走正则** —— 照名字翻译会串。

### 5. 切分与位置查找

样本 `'a1b2c'`，按 `[0-9]` 切分：

| 写法 | 结果 |
| --- | --- |
| DuckDB `string_split()` | `['a1b2c']`（字面量） |
| DuckDB `regexp_split_to_array()` | `['a','b','c']`（正则） |
| Polars `str.split()` | `['a1b2c']`（**字面量！**） |
| Polars `str.split(literal=False)` | `['a','b','c']`（正则） |

> **这是最容易踩的一个**：Polars 的 `str.split` 默认 `literal=True`，
> 拿 `'[0-9]'` 去切等于找一个叫 `'[0-9]'` 的子串，切不动。

找位置：

| 写法 | 结果 |
| --- | --- |
| DuckDB `strpos('ORD-2024-001','2024')` | `5`（字面量，**1 起数**） |
| DuckDB `strpos('ORD-2024-001','[0-9]{4}')` | `0`（字面量找 `'[0-9]{4}'`，找不到） |
| DuckDB `regexp_instr` | **不存在**（`CatalogException`） |
| Polars `str.find('[0-9]{4}')` | `4`（**字符偏移，0 起数**）—— 2.2 改的，见下 |

DuckDB 没有正则版的位置查找；Polars 的 `str.find` 走正则。

> ⚠️ **Polars 2.2 把 `str.find` 的偏移口径从「字节」改成了「字符」**（2.1 给的是字节偏移）。
> 同一段文本 `'ORD-2024-001'` 两边都是 4（全是 ASCII，看不出来），
> 但中文上就差开了 —— 见第 7 节。
> 这个变更跟 DuckDB 的 `strpos` 是**同一个方向**（都按字符），
> 只差 1 起 / 0 起这个基准。

### 6. LIKE：通配符与转义

| 值 | DuckDB `LIKE 'a_c'` | DuckDB `LIKE 'a%c'` | DuckDB `ILIKE 'abc'` |
| --- | --- | --- | --- |
| `'abc'` | ✅ | ✅ | ❌ |
| `'a_c'` | ✅ | ✅ | — |
| `'a%c'` | ❌ | ✅ | — |
| `'ABC'` | ❌ | ❌ | ✅ |

`LIKE` 的 `'_'` 匹配**恰好一个字符**（`'abc'` 也匹配 `'a_c'`）。DuckDB 用 `ESCAPE '\'` 转义下划线。
**Polars 没有 LIKE**，常用正则代替 —— 但正则的 `.` 也只匹配一个字符（不是多字节字符），中文上要小心。
大小写：Polars 侧没有 `ILIKE`，只能用 `(?i)` 正则。

### 7. 中文、全角、Emoji：按字符还是按字节

DuckDB `length()` / `strlen()` 与 Polars `str.len_chars()` / `str.len_bytes()` **完全一致**（✅ 8 行全对）：

| 文本 | 字符数 | 字节数 |
| --- | --- | --- |
| `'emoji 😀'` | 7 | 10 |
| `'全角ＡＢＣ'` | 5 | 15 |
| `'小米手机'` | 4 | 12 |
| `'Apple iPhone 15'` | 15 | 15 |

一个 Emoji 在字符口径下算 1 个字符、UTF-8 下算 4 个字节；Python 自己的 `len()` 也是字符数。

**位置口径在 2.2 之后对齐了（这条以前最容易错）**：

| 写法 | Polars 2.1 | Polars 2.2 | DuckDB |
| --- | --- | --- | --- |
| DuckDB `strpos('订单1','1')` | —— | —— | `3`（第几个**字符**，1 起数） |
| Polars `str.find('1')` | `6`（第几个**字节**） | `2`（第几个**字符**，0 起数） | —— |

→ **Polars 2.2 把 `str.find` 从字节偏移改成了字符偏移**，跟 DuckDB 的 `strpos`
对齐了，只差 1 起 / 0 起这个基准。

对照一下同一段文本的两种口径（`'订单1'`）：

```
字节偏移 = 6   （'订' 占 3 字节，'单' 占 3 字节）
字符偏移 = 2
```

**如果你的代码是按 2.1 的字节偏移写的，升级到 2.2 会静默算错位置** ——
不报错，只是数字变了。这个 demo（`regex_demo.py`）把两边的口径并排打出来，
就是为了让这件事在升级前后都能一眼看见。

切片两边倒是都按字符：`substr('订单😀', 2, 2)` 与 `str.slice(1, 3)` 都得到 `'单😀'`。

### 8. 正则的代价

50 万行订单号：

| 引擎 | 中位数 (ms) | 最快 (ms) |
| --- | --- | --- |
| DuckDB | 46.9 | 45.1 |
| Polars | **27.0** | 26.8 |

Polars 快 **1.74×**（46.9 / 27.0）。口径：输入已物化，计时的只有「正则提取 + 结果物化」。
机器状态：8 核，load1 = 4.0。

## 增删改（DML）

`src/dml_demo.py`。DuckDB 是「表」，Polars 是「不可变的 DataFrame」——
这不只是写法差异，它决定了能不能事务、能不能 upsert、能不能原子地改数据。

### 1. 两种数据模型

| | DuckDB | Polars |
| --- | --- | --- |
| 改数据 | `UPDATE` 直接改表，**状态持久** | `with_columns` 返回**新对象**，原对象一点没变 |
| 事务 | 有（`BEGIN`/`COMMIT`/`ROLLBACK`） | **没有事务这个概念** |
| upsert | `ON CONFLICT DO UPDATE` | 没有 |
| 插入单行 | `INSERT` | 没有 `insert_row` |

Polars 侧的 `DataFrame.update` 存在，但 docstring 里写着 **unstable**。

### 2. Polars 的 `DataFrame.update`：一个静默改坏数据的坑

| 坑 | 实测 |
| --- | --- |
| 更新方里有**重复键** | 行数从 4 变成 **5**，id=2 出现了两次 |
| 更新方里有 df 中**不存在的键** | 被**静默忽略**（左连接语义，不是报错） |
| API 稳定性 | docstring 里出现 `unstable` |

DuckDB 那边不会出现这种行数变化：`UPDATE` 只改已有的行，不会复制行；想插新行必须走 `INSERT`，
主键冲突会被约束直接拒掉（`Constraint Error: Duplicate key "id: 3" violates primary key constraint.`）。

### 3. DELETE 和 INSERT：DataFrame API 得拼，SQL 方言 2.2 起直接能写

| 引擎 | 写法 | 结果 |
| --- | --- | --- |
| DuckDB | `DELETE FROM sales WHERE id=3` | 剩 id 1,2,4 |
| DuckDB | `INSERT INTO sales VALUES (...)` | 插回 4 行 |
| Polars（DataFrame API） | `join(how="anti")` | 剩 id 1,2,4 |
| Polars（DataFrame API） | `concat` | 插后 5 行 |
| Polars 2.2（`SQLContext`） | `DELETE FROM sales WHERE id = 3` | ✅ 能跑，context 里那张表**真被改了** |
| Polars 2.2（`SQLContext`） | `INSERT INTO sales VALUES (...)` | ✅ 能跑 |

> **2.2 起 Polars 的 `pl.SQLContext` 里有了 DELETE / INSERT / UPDATE** ——
> 2.1 这类语句一律 `SQLInterfaceError: statement type is not supported`。
> 但它是**「无约束、无事务」的改表**：

> | DuckDB 有 | Polars 2.2 的 SQLContext |
> | --- | --- |
> | 主键约束（插重复 id 报 `ConstraintException`） | ❌ **插重复 id 不报错**，静默多一行 |
> | 事务（`BEGIN` / `COMMIT` / `ROLLBACK`） | ❌ `there are no transactions, and each statement applies as it runs` |
> | `INSERT ... RETURNING` | ❌ 不支持 |
> | `INSERT ... ON CONFLICT` | ❌ 不支持 |
> | `UPDATE ... FROM` | ❌ 不支持 |
> | `DELETE FROM (子查询)` | ❌ `DELETE requires a registered table` |

> 逐条对账见 `src/polars_sql_demo.py`。
> 结论：**「能改表」不等于「DuckDB 那套 DML」** —— 拿来跑分析没问题，
> 拿来当数据库写，还是 DuckDB 稳。

两边的结构要求也一致：Polars `concat` 要求列完全一致（名字和类型都要一致），
否则报 `ShapeError: unable to append to a DataFrame of width 3 with a DataFrame of width 2`；
DuckDB 的 `INSERT` 报 `Binder Error: table "sales" has 3 columns but 1 values were supplied`。
Polars 2.2 的 `SQLContext` 里 `INSERT` 也一样：**列数对不上直接报错** ——
`SQLInterfaceError: INSERT writes 2 columns of table 't', but the query gives 1`。

### 4. upsert：ON CONFLICT DO UPDATE vs 手工拼

| 写法 | 结果 |
| --- | --- |
| DuckDB `INSERT ... ON CONFLICT DO UPDATE` | `[(1,10.0),(2,200.0),(3,300.0),(4,400.0)]` |
| Polars 手工拼（anti join + 左连接 coalesce） | 同上 ✅ |

`DO NOTHING` 口味（DuckDB 有，Polars 拼起来更绕）：

| 写法 | 结果 |
| --- | --- |
| DuckDB `ON CONFLICT DO NOTHING` | `[(1,10.0),(2,20.0)]` |
| Polars 拼（保留原表 + 只并入新键） | 同上 ✅ |

> `DO NOTHING` 的语义是「**冲突的保留旧值，新的照插**」，不是「整批不插」—— 用 `unique(keep='first')` 凑是凑不出来的。

DuckDB 还有一条 Polars 完全没有的路：`UPDATE ... FROM`（拿另一张表来改），
实测 `UPDATE u ... FROM adj` 得到 `[(1,110.0),(2,200.0),(3,600.0),(4,400.0)]`。
Polars 侧只能自己 join 出要改的行再 update ——
**2.2 的 SQL 方言也不行**，它报 `UPDATE does not support the FROM clause`。

### 5. UPDATE 里的子查询：按更新前的快照算一次

| | 值 |
| --- | --- |
| 更新前 `sum(v)` | 499500 |
| 更新后 `sum(v)` | 499999500 |
| 若每行都加上更新前的和 | `499500 + 1000 × 499500 = 499999500` |
| 实测 | ✅ **等于该值** |

这是「**Halloween 问题**」：经典的 `UPDATE ... SET x = x + (SELECT sum(x) ...)` 会因为边算边改而算错。
DuckDB 在这里按更新前的快照算一次，所以结果是对的。
Polars 的 **DataFrame API 侧**没有 UPDATE 语句，等价写法是纯表达式，
天然没有这个问题：`(s + s.sum()).sum()` = 499999500。
（**2.2 的 SQL 方言侧有了 UPDATE**，但那是另一套东西 —— 没有约束、没有事务，
逐条对账见 `src/polars_sql_demo.py`。）

### 6. RETURNING 和事务

`RETURNING` 把改动过的行直接返回，不用再查一遍：

| 写法 | 结果 |
| --- | --- |
| DuckDB `UPDATE ... RETURNING` | `[(1, 106.0)]`（只返回**被改动**的行） |
| DuckDB `DELETE ... RETURNING` | `[(4, 'delta')]` |
| Polars | 所有操作都返回新 DataFrame，天然就是「RETURNING」—— 但语义不同 |

事务实测：

| 序列 | 结果 |
| --- | --- |
| `BEGIN` → `UPDATE` → `ROLLBACK` | `[(1,)]`（改动被丢掉） |
| `BEGIN` → `UPDATE` → `COMMIT` | `[(3,)]`（改动生效） |

Polars 侧带 commit/rollback/transaction 的方法：`[]`。
Polars 的 `LazyFrame` 有 collect/写文件，但那是「**物化**」，不是「事务」——
需要原子性就得自己在外面套（写临时文件 → 原子替换）。

### 7. 改完之后行序还在不在

DuckDB `UPDATE` 10 万行后前 5 行的 `i` = `[0, 1, 2, 3, 4]`（行序保持住了 ✅）。
但 SQL 本身不承诺行序 —— 换个查询计划、换个版本都可能变，所以正式查询一律要带 `ORDER BY`。

Polars 侧结论不一样：行序是数据的一部分，但要小心哪些算子会重排。

| 算子 | 行序 |
| --- | --- |
| 原始 | `['b','a','b']` |
| `group_by` 之后 | `['a','b']` ← **重排了** |
| `update` 之后 | `['b','a','b']` ← 保持 |

> Polars 里「行序」不是查询的副产品，而是要自己用 `sort` 固定的。
> `join` 默认也不保证行序，要固定得显式写 `maintain_order="left"`。

### 8. 批量 UPDATE 的代价

100 万行，其中 1/3 会被改：

| 引擎 | 中位数 (ms) | 最快 (ms) |
| --- | --- | --- |
| DuckDB `UPDATE` | 15.6 | 10.7 |
| Polars 表达式 | **4.4** | 3.8 |

**这两个数字不能直接比大小**：

- DuckDB 的 `UPDATE` 包含**写回存储**：读旧块 → 改 → 写新块（含 WAL）
- Polars 这边只是算出一个新 DataFrame，**没有写回任何东西**
- 表的重建（`CREATE OR REPLACE TABLE`）在计时之外

真正该比的量是「同样的一件事」，而不是「两种模型各自的代价」：
DuckDB 写完的数据在磁盘上，Polars 的结果只在内存里。

## MERGE INTO：一条语句里的改、插、删

`src/merge_demo.py`。上一节的 `UPDATE` / `INSERT` / `ON CONFLICT` 各自管一件事；
当「改一部分、插一部分、删一部分」要在**同一次操作**里发生时，DuckDB 给了一条语句：
`MERGE INTO`。Polars 侧没有对应物 —— 只能拿 `update` + `anti join` + `concat` 手工拼。

这一节的重点不是「能不能写出等价结果」（能，逐行对账是 ✅），
而是**什么时候两边会对不齐** —— 重复键、NULL 键、原子性。

### 1. 基本形：改 + 插

目标表 `tgt`（3 行 × 3 列：`id` / `v` / `note`），源表 `src`（2 行 × 2 列：`id=2` / `id=4`）。

```sql
MERGE INTO tgt USING src ON tgt.id = src.id
WHEN MATCHED THEN UPDATE SET v = src.v
WHEN NOT MATCHED THEN INSERT (id, v) VALUES (src.id, src.v)
```

Polars 侧的对应写法只有一行：

```python
result = target.update(source, on='id', how='full')
```

| 对账 | 结果 |
| --- | --- |
| 合并后的目标表 | 两边都是 4 行 × 3 列 |
| 逐行对账 | ✅ 两侧完全一致 —— 4 行 × 3 列全部一致 |

> `how='full'` 是关键：`how='left'` 只更新匹配的行（源里多出来的键会被丢掉），
> `how='full'` 才把没匹配上的行插进来 —— 这才等价于 MERGE。

### 2. 第三件事：删掉源里已经没有的目标行

```sql
MERGE INTO tgt USING src ON tgt.id = src.id
WHEN MATCHED THEN UPDATE SET v = src.v
WHEN NOT MATCHED BY SOURCE THEN DELETE
```

`WHEN NOT MATCHED BY SOURCE` 是 DuckDB 独有的分支 ——
「目标行在源里找不到对应的」就叫 NOT MATCHED BY SOURCE。

Polars 侧只能拿 `anti join` 补：

```python
gone = target.join(source, on='id', how='anti').select('id')
result = result.join(gone, on='id', how='anti')
```

逐行对账：✅ 两侧完全一致 —— 1 行 × 3 列全部一致。

再看一个「删 + 插」同时发生的场景：结果同样是 ✅ 一致。

> → **删掉的是「合并之前就存在、而源里没有」的目标行**。
> 这一轮刚插进来的行**不受影响** —— MERGE 操作的是合并开始那一刻的目标表快照，
> 不是合并过程中的中间状态。Polars 侧的 anti join 天然也是这个语义
> （拿合并前的 `tgt` 去 anti）。

### 3. 条件分支：`WHEN MATCHED AND`

```sql
MERGE INTO tgt USING src ON tgt.id = src.id
WHEN MATCHED AND src.v > 250 THEN UPDATE SET v = src.v
WHEN MATCHED THEN UPDATE SET note = 'kept'
WHEN NOT MATCHED THEN INSERT (id, v) VALUES (src.id, src.v)
```

规则是「**第一个满足的分支赢**」：`src.v=300 > 250` 的走第一个分支（`v` 改成 300），
`src.v=200` 的落到第二个分支（`note='kept'`，`v` 保持 20）。

Polars 侧**没有**这个能力 —— 得把源拆成两拨，各走各的分支，再拼回去：

```python
hi = source.filter(pl.col('v') > 250)     # 命中第一个分支
lo = source.filter(pl.col('v') <= 250)    # 落到第二个分支
res = target.update(hi, on='id', how='full')
res = res.update(lo.select('id').with_columns(
             pl.lit('kept').alias('note')), on='id', how='left')
new_lo = lo.join(target, on='id', how='anti')   # lo 里的新键还得插
res = pl.concat([res, new_lo.select(target.columns)], how='vertical_relaxed')
```

逐行对账：✅ 两侧完全一致 —— 3 行 × 3 列全部一致。

> 注意 `lo` 那一步为什么只 `select('id')`：`update` 会把「另一个 frame 里同名同列」的值全盖过去 ——
> 如果把 `v` 也带上，id=2 的 `v` 会被改成 200，而 DuckDB 的第二个分支只改 `note`，`v` 应该保持 20。

→ 结果能对齐，但**代价是写法**：DuckDB 一行 `WHEN MATCHED AND`，
Polars 侧要拆源、分支处理、再拼回去 —— 每一步都得自己保证语义。
分支一多（「A 改这个、B 改那个、都不匹配就插」），这套拼法就没有可读性可言了。

### 4. `RETURNING`：改了什么，直接返回

```sql
MERGE INTO tgt USING src ON tgt.id = src.id
WHEN MATCHED THEN UPDATE SET v = src.v
WHEN NOT MATCHED THEN INSERT (id, v) VALUES (src.id, src.v)
RETURNING id, v
```

`RETURNING` 返回的是**受影响的那几行**（更新后的新值 + 插入的行）：

| id | v |
| --- | --- |
| 2 | 200 |
| 4 | 400 |

→ 不用再查一遍表就知道改了什么 —— 这是 MERGE 相对
「UPDATE 一次 + INSERT 一次 + 再 SELECT 一次」最直接的优势。

Polars 侧：`update` 返回的是**整个结果表**，不是「被改动的行」。
想知道到底改了哪些行，得自己拿合并前后做差集 —— 又是一段 DuckDB 那边一句话就能写完的代码。

### 5. 重复键：两个引擎，两种错法（而且 2.0.1 变了一种）

源表里有**两行同一个键**，目标表里也有这个键 —— 该怎么办？

**(a) 重复键命中已有目标行（走 UPDATE 分支）**

目标 id=2 只能被改一次 —— 源里那两行 id=2 都想改它。

**DuckDB 2.0.1 不报错了。** 目标行还是只被改了一次，源里那两行**只有一行生效**，另一行**静默丢掉**：

```
id=1  v=10
id=2  v=300     ← 源里的两行（v=200 / v=300）只有一行生效
```

（2.0.0 上这里是 `InvalidInputException`：「一个目标行不能被影响两次」。**2.0.1 把这个检查去掉了。**）

**但「哪一行生效」没有可依赖的规则** —— 同一份数据，换几种写法构造源表，生效的行就变了（`merge_demo.py` 实测 6 种写法）：

| 源表的写法 | 生效的是哪一行 |
| --- | --- |
| `VALUES (2,200),(2,300)` | v=300（最后一行） |
| `VALUES (2,300),(2,200)` | v=200（最后一行） |
| `VALUES (2,200),(2,300),(2,400)` | v=200（第一行） |
| `VALUES (2,400),(2,300),(2,200)` | v=400（第一行） |
| `UNION ALL (200,300)` | v=300（最后一行） |
| `UNION ALL (300,200)` | v=200（最后一行） |

→ **6 种写法里，2 次取了源里的第一行，4 次取了最后一行 —— 没有可依赖的规则。**
同一张表反复跑是稳的，但**你怎么把源写进去，它就怎么算**。

→ 所以 2.0.1 之后，「源必须唯一」这条规矩得**你自己保证**：
源表先去重（`SELECT DISTINCT ON (key) ...` 或先 `GROUP BY`），再 MERGE。
指望引擎帮你拦，已经指望不上了。

Polars 侧则**静默把目标行复制了**（id=2 出现两次，v 分别是 200 和 300）——
不报错、不警告，行数从 2 变成 3，数据就这么坏掉了。
Polars 自己的 docstring 里写着：

> 'left' will keep all rows from the left table; **rows may be duplicated** if multiple rows
> in the right frame match the left row's key.

**两边的错法不一样，但都很坏**：

| | 行数 | 错在哪 |
| --- | --- | --- |
| DuckDB 2.0.1 | 2 行（不变） | **哪一行的值生效不确定** —— 对账对不上 |
| DuckDB 2.0.0 | — | 报错（这个保护 2.0.1 拿掉了） |
| Polars | 3 行 | 目标行被复制成两行 —— **脏数据** |

**(b) 重复键落到插入分支（目标表里没有这个键）**

| | 结果 |
| --- | --- |
| DuckDB | 插了两行 id=7，**不报错** |
| Polars | 插了两行 id=7，**不报错** |

→ **两个引擎都插了两行，而且都不报错。**
2.0.0 上 DuckDB 那个「不能影响同一行两次」的检查，**只管更新分支，不管插入分支**；
2.0.1 把检查整个去掉了，但插入分支的行为**没变** —— 源里两行都没匹配上，
目标表的两行都是「新增」，不冲突。

目标表换成带 PRIMARY KEY 的 —— 这次被约束拦住了：

```
Constraint Error: PRIMARY KEY or UNIQUE constraint violation: duplicate key "7"
```

→ 所以「源必须唯一」这条规则，**DuckDB 现在只能靠约束兜底**，不是靠 MERGE 自己查。
目标表没有主键的话，两行照样插进去。

### 6. NULL 键：两边一致，但手工拼的那条路走不通

| | 结果 |
| --- | --- |
| DuckDB | 4 行 × 3 列（目标表里出现**两行 `id=NULL`**） |
| Polars | 4 行 × 3 列（同上） |

逐行对账：✅ 两侧完全一致 —— 4 行 × 3 列全部一致。

→ **NULL 键算「没匹配」** —— 两边一致，都把源里那行 `id=NULL` 插了进去，
于是目标表里出现了两行 `id=NULL`（原来那行 + 新插那行）。
这不是 bug，是 `=` 的三值逻辑：NULL = NULL 不是 TRUE。

但手工拼的那条路有个坑 —— 源里那一列**全是 NULL** 时，
Polars 会把它推断成 `Null` 类型，跟目标表的 `Int64` 对不上：

```
左边的 dtype = Null，右边 = Int64
SchemaError: datatypes of join keys don't match - `id`: null on left does not match `id`: i64 on right
(and no other type was available to cast to)
```

→ `SchemaError`：一边是 `null` 一边是 `i64`，join 直接拒绝。
DuckDB 那条路没有这个问题 —— SQL 里 NULL 就是个值，类型照旧是 INT。
也就是说：**DuckDB 能吃的输入，Polars 的手工拼法可能吃不下** ——
而且它报的是**类型错**，不是「你的键有 NULL」，读错误消息的人很难往「键不能是 NULL」上想。

### 7. 插入的列：不给全就报错

目标表 `tgt` 有 3 列（`id` / `v` / `note`）。插入的时候：

| 写法 | 结果 |
| --- | --- |
| `WHEN NOT MATCHED THEN INSERT VALUES (src.id, src.v)` | ❌ `Binder Error: table "tgt" has 3 columns but 2 values were supplied` |
| `WHEN NOT MATCHED THEN INSERT (id, v) VALUES (src.id, src.v)` | ✅ 插入的行 `note` 取默认值 NULL |

Polars 侧的 `update(how='full')` 插进来的行，目标表里源没有的列**一律是 NULL** ——
相当于第二种写法。

### 8. 原子性：一条语句 vs 三步操作

DuckDB：MERGE 是**一条语句**，跑在事务里：

```
合并后（未提交）：[(1, 10), (2, 200), (3, 300)]
ROLLBACK 之后    ：[(1, 10), (2, 20)]
```

→ 撤销得干干净净 —— 因为它就是一条语句，没有中间状态。

Polars 侧：手工复刻是**三步**（`update` → `anti join` → `concat`），
中间任何一步失败，前两步的结果都已经产出了；
而且 Polars **没有事务**这个概念 —— 真要原子性，得自己写临时文件再原子替换（那是另一回事）。

### 9. 代价：一条语句和一次调用，各要多久

目标表 200,000 行 / 源表 200,000 行（一半命中、一半是新键），
重复 5 次，**串行**跑（8 核共享开发机，load1 = 1.9）。

每次测之前都把目标表**恢复成合并前的状态**（恢复动作不计时）——
不然第二轮 MERGE 就没东西可插了，每轮测的就不是同一件事。

| 写法 | 中位数 (ms) | 最快 (ms) |
| --- | --- | --- |
| DuckDB `MERGE INTO`（一条语句） | 25.7 | 23.5 |
| DuckDB `UPDATE ... FROM` + `INSERT`（两条语句） | 23.6 | 22.8 |
| Polars `update(how='full')`（一次调用） | 20.9 | 18.1 |
| Polars 手工三步（`update` + `anti join` + `concat`） | **6.8** | **6.2** |

先对账 —— 代价只有在「算的是同一件事」时才有意义：

| 对账 | 结果 |
| --- | --- |
| Polars `update(how='full')` vs DuckDB MERGE | ✅ 一致 —— 300000 行 × 3 列全部一致 |
| Polars 手工三步 vs DuckDB MERGE | ✅ 一致 —— 300000 行 × 3 列全部一致 |

⚠️ **这几个数字不能直接比大小**：

- DuckDB 的 MERGE 跑在一张**真实的表**上，包含写回（含 WAL）；
  Polars 这边只是**算出一个新的 DataFrame**，一个字节都没落盘。
- 真正该比的是「同一件事」：DuckDB 那边 `UPDATE ... FROM` + `INSERT`（两条语句）
  和 Polars 这边的手工三步 —— 那才是同一个东西的两种写法。

→ 一句话：**MERGE 的价值不在「快」，在「一条语句把三件事绑在一起」** ——
绑在一起才有原子性，才不用自己判断「哪些该更新、哪些该插、哪些该删」。


## Schema 演进

`src/schema_demo.py`。改 schema 在两个引擎里是两件完全不同的事：DuckDB 改的是磁盘上的表，Polars 造的是内存里的新对象。

### 1. ALTER TABLE vs 造新表

| 操作 | DuckDB | Polars |
| --- | --- | --- |
| 加列 | `ALTER TABLE t ADD COLUMN amount DOUBLE DEFAULT 0` | `with_columns(pl.col('id') * 10).alias('id10')` |
| 删列 | `ALTER TABLE t DROP COLUMN amount` | `drop('name')` |
| 改名 | `ALTER TABLE t RENAME COLUMN name TO label` | `rename({'name': 'label'})` |
| 改类型 | `ALTER TABLE t ALTER COLUMN label TYPE VARCHAR` | `with_columns(pl.col('id').cast(pl.Int64))` |

DuckDB 改完表就落盘了，进程退出数据还在；Polars 的 DataFrame 只活在内存里，
除非 `write_parquet` / `write_database`。Polars 侧的 `alter` 类 API：`[]`（一个都没有）。

### 2. 标识符大小写：DuckDB 不敏感，Polars 敏感

| 写法 | 结果 |
| --- | --- |
| DuckDB `SELECT ID, NAME FROM c`（表建的是 `Id`/`Name`） | ✅ 查得到 |
| Polars `df.select("ID")`（列名是 `Id`） | ❌ `ColumnNotFoundError` |
| Polars `df.select("Id")` | ✅ |

DuckDB 的不敏感只针对**标识符**（表名、列名），字符串常量照常区分大小写：`SELECT 'ID' = 'id'` → `False`。

> 迁移时最容易踩的一类：上游给的字段名是 `User_ID` / `user_id` / `USER_ID`，
> DuckDB 一视同仁，Polars 一字不差。写 SQL 和写 Polars 表达式时得**各自记一份**。

### 3. 类型转换失败：报错还是填 NULL

| 写法 | 行为 |
| --- | --- |
| DuckDB `'abc'::INTEGER` | ❌ 报错 |
| DuckDB `TRY_CAST('abc' AS INTEGER)` | ✅ → NULL |
| Polars `cast(pl.Int64)`（默认 strict=True） | ❌ 报错 |
| Polars `cast(pl.Int64, strict=False)` | ✅ → NULL |

两边的「宽松转换」开关都在，但**默认都是报错** —— 这是好事，静默变 NULL 更容易坑人。

### 4. 读一批 schema 不一致的 parquet

三种情况 × 四种配置：

| 情况 | DuckDB 默认 | DuckDB `union_by_name=true` | Polars 默认 | Polars `missing_columns='insert'` |
| --- | --- | --- | --- | --- |
| 后一个文件**少**一列 | ❌ `InvalidInputException` | ✅ 缺的填 NULL | ❌ 报错 | ✅ 缺的填 NULL |
| 后一个文件**多**一列 | ⚠️ **静默丢掉**多出来的那列 | ✅ 并起来 | ❌ 报错 | ❌ 仍报错 |
| 同一列**类型**不同 | ❌ `ConversionException` | ✅ 提升成 VARCHAR | ❌ 报错 | ❌ 仍报错 |

三条要记住的：

1. DuckDB 默认遇到「少一列」会报错，但遇到「多一列」是**静默丢掉**多出来的那列 —— 最危险的不是报错，是不报错。
2. Polars 默认两种情况都报错，并且错误信息会提示该用哪个参数。
3. 两边的「放宽」开关**不是同一个**：DuckDB 是 `union_by_name=true`（一个开关管缺列 + 多列 + 类型），
   Polars 是 `missing_columns='insert'`（只管缺列；多列和类型不一致仍然报错）。

### 5. 拼表：Polars 的 concat 默认严格，DuckDB 会隐式转类型

| 情况 | DuckDB | Polars 默认 | Polars 放宽 |
| --- | --- | --- | --- |
| `INTEGER` + `DOUBLE` | ✅ 自动提升到 DOUBLE | ❌ 报错 | `how="diagonal_relaxed"` ✅ |
| 列名不同 | ✅ 取第一个 SELECT 的列名 | ❌ `schema mismatch` | `how="diagonal"` ✅（缺的填 NULL） |

### 6. 改 schema 的代价

100 万行两列表：

| 操作 | 中位数 (ms) |
| --- | --- |
| DuckDB `ALTER ADD COLUMN` | 4.82 |
| DuckDB `ALTER DROP COLUMN` | **0.53** |
| DuckDB `ALTER COLUMN TYPE` | 4.80 |
| Polars 加常量列 `pl.lit` | **0.15** |
| Polars 加计算列 `v*2` | 1.04 |
| Polars `cast` 一列 | 0.11 |
| Polars `drop` 一列 | 0.11 |

机器状态：8 核，load1 = 4.0。

Polars 加常量列比加计算列快 **6.9×**（1.04 / 0.15），因为 `pl.lit` 是**广播**，底层只存一个标量。

**这两组数字量的不是同一件事**：DuckDB 量的是「持久化改表」（要写元数据、写 WAL，改类型还要重写整列），
Polars 量的是「内存里造一个新表」（不落盘）。

## 时间轴与序列生成

`src/timeseries_demo.py`。生成序列、补齐空档、按粒度截断 —— 这几件事两个引擎都有 API，
但**端点算不算、类型是什么、覆盖到哪**，默认值全不一样。

### 1. 序列的端点算不算 —— 同一句「1 到 5」，三种答案

| 写法 | 终点包含？ | `1` 到 `5` 的结果 |
| --- | --- | --- |
| DuckDB `generate_series(1, 5, 1)` | ✅ **含** | `[1,2,3,4,5]` |
| DuckDB `range(1, 5, 1)` | ❌ 不含 | `[1,2,3,4]` |
| Polars `int_range(1, 6)` | ❌ 不含 | `[1,2,3,4,5]` |
| Polars `date_range(2024-01-01, 2024-01-05, '1d')` | ✅ **含** | 5 个日期 |

三条要记住的：

- DuckDB 内部就有两套：`generate_series` 含终点，`range` 不含。
- Polars 的 `int_range` 不含终点，`date_range` 含终点 —— **同一套 API 里两个口径**。
- 迁移时最容易漏的就是这个差一：`int_range(1, 5)` 只有 4 个数，
  要和 DuckDB 的 `generate_series(1, 5, 1)` 对齐，得写 `int_range(1, 6)`。

### 2. 两边各有哪些时间类型

| DuckDB | Polars |
| --- | --- |
| `DATE` | `Date` |
| `TIMESTAMP` | `Datetime(time_unit='us'\|'ns', time_zone=None)` |
| `TIMESTAMP WITH TIME ZONE` | `Datetime(time_unit='us', time_zone='Asia/Shanghai')` |
| `INTERVAL` | `Duration(time_unit='us')` |

DuckDB 的 `generate_series` 在时间上有个坑：**起点是 DATE 时结果是 TIMESTAMP**（不是 DATE）。
和 DATE 列 JOIN 时会走隐式类型转换，能对上但不报错 —— 别以为两边类型一样。

时区换算（同一个瞬时点，两边都能换算）：

| 写法 | 结果 |
| --- | --- |
| DuckDB `AT TIME ZONE 'UTC'` | `2024-01-01 00:00:00` |
| DuckDB `AT TIME ZONE 'Asia/Shanghai'` | `2024-01-01 08:00:00` |
| Polars `replace_time_zone('UTC')` | `2024-01-01 00:00:00+00:00` |
| Polars `convert_time_zone('Asia/Shanghai')` | `2024-01-01 08:00:00+08:00` |

DuckDB 叫 `AT TIME ZONE`，Polars 叫 `convert_time_zone`；`replace_time_zone` 是「贴标签」，`convert_time_zone` 才是「换显示」。

### 3. 补齐缺失的时间段：upsample 只补「中间」

原始数据只有 `2024-01-01`（v=1）和 `2024-01-04`（v=4）：

| 写法 | 补出来的范围 | 行数 |
| --- | --- | --- |
| DuckDB 生成完整轴 + LEFT JOIN | 01-01 ~ **01-05** | 5 |
| Polars `upsample` | 01-01 ~ **01-04** | **4** |
| Polars 自己 join 一条完整轴 | 01-01 ~ 01-05 | 5 ✅ |

`upsample` 只补了 01-01 到 01-04 **中间**的空档，最后一格 01-05 没有 —— 数据里没有，`upsample` 也不造。

> 两条路：Polars 的 `upsample` 更快（不用自己造轴），但「补齐的时间轴范围」得自己定；
> DuckDB 那边范围本来就是 SQL 的一部分。

### 4. 按粒度截断：month_start 的名字骗人

起点 `2024-03-15 13:45:30`：

| 写法 | 结果 |
| --- | --- |
| DuckDB `date_trunc('month', …)` | `2024-03-01 00:00:00` |
| DuckDB `date_trunc('day', …)` | `2024-03-15 00:00:00` |
| Polars `dt.truncate('1mo')` | `2024-03-01 00:00:00` |
| Polars `dt.truncate('1d')` | `2024-03-15 00:00:00` |
| Polars `dt.month_start()` | `2024-03-01 13:45:30` ← **时分秒还在！** |

`truncate` 会把时分秒清零；`month_start` 只把日期挪到 1 号，时间原样保留。
要「当月第一天零点」得用 `truncate('1mo')`，**别用 `month_start`**。

Date 列上截断，返回类型还不一样：

| | 结果 | 类型 |
| --- | --- | --- |
| DuckDB `date_trunc('month', DATE)` | `2024-03-01 00:00:00` | **TIMESTAMP**（DATE 被提升） |
| Polars `dt.truncate('1mo')` on Date | `2024-03-01` | **Date** |

拿结果去跟 DATE 列 JOIN 时行为会不一样（一个要隐式转换，一个正好匹配）。

### 5. 间隔加减：月份在 Polars 里不是 Duration

起点 `2024-03-15 13:45:30`：

| 写法 | 结果 |
| --- | --- |
| DuckDB `TIMESTAMP + INTERVAL 1 DAY` | `2024-03-16 13:45:30` |
| DuckDB `TIMESTAMP + INTERVAL 1 MONTH` | `2024-04-15 13:45:30` |
| Polars `x + pl.duration(days=1)` | `2024-03-16 13:45:30` |
| Polars `x + pl.duration(months=1)` | ❌ `TypeError: duration() got an unexpected keyword argument 'months'` |
| Polars `x.dt.offset_by('1mo')` | `2024-04-15 13:45:30` |

> 「加一个月」在 Polars 里必须走 `dt.offset_by()` —— Duration 只有天/时/分/秒这些固定单位，
> 月份长度不固定，进不了 Duration。DuckDB 的 `INTERVAL 1 MONTH` 直接就是日历月。

两点之差两边一致：`date_diff('day', '2024-01-01', '2024-03-01')` = 60，
`(b - a).dt.total_days()` = 60。

### 6. 时间轴的代价

100 万行事件（每行一个时间戳）：

**按天聚合**

| 引擎 | 中位数 (ms) | 最快 (ms) |
| --- | --- | --- |
| DuckDB | **12.5** | 9.1 |
| Polars | 22.9 | 19.4 |

DuckDB 快约 **2.2×**（DuckDB / Polars = 0.45×）。

**生成 100 万个小时点的时间轴**

| 引擎 | 中位数 (ms) | 最快 (ms) |
| --- | --- | --- |
| DuckDB `generate_series` | 16.6 | 16.3 |
| Polars `datetime_range` | **3.8** | 3.7 |

Polars 快 **4.34×**（16.5 / 3.8）。口径：输入已物化，计时的只有「按天聚合 + 结果物化」和「生成时间轴」。
注意 DuckDB 的 `generate_series` 是**列表函数**，聚合时还得再 `unnest` 一次，
这里为了两边做同一件事，用 `count(*)` 只测生成本身的成本。

## 时间分桶：同一批时间戳，两边怎么切

`src/temporal_demo.py`。DuckDB 的 `time_bucket` 和 Polars 的 `group_by_dynamic` 都能把时间戳分桶，
**默认参数下逐桶对账完全一致** —— 但 Polars 那一边多了一堆旋钮，
其中三个**静默改数**（`closed` 的两种边界语义 + `every`/`period` 不等）：

| 旋钮 | 取值 | 后果 |
| --- | --- | --- |
| `closed` | `left` / `right` / `both` / `none` | 闭哪一边；`both` 把边界行算两遍，`none` 把行丢掉 |
| `label` | `left` / `right` / `datapoint` | 桶用哪个端点命名 —— **只改名字，不改内容** |
| `every` | 步长 | 相邻窗口之间隔多远 |
| `period` | 宽度 | 每个窗口有多宽（默认等于 `every`） |

没有一个会报错 —— 桶还在，行还在，就是总数不对了。
DuckDB 的 `time_bucket` 只有一种语义，没有这些旋钮。

跟 `时间轴与序列生成` 的分工：那一节讲**时间轴本身怎么生成**（序列、补空档、`month_start` 的名字），
这一节讲**同一批时间戳，两边怎么切**。

### 1. 默认参数：两边一模一样

小数据集故意把点打在桶边界上 —— 边界正是闭区间语义的分水岭：

| 时间 | v |
| --- | --- |
| 2024-01-01 00:00:00 | 0 |
| 2024-01-01 00:00:30 | 1 |
| 2024-01-01 00:01:00 | 2 |
| 2024-01-01 00:01:30 | 3 |
| 2024-01-01 00:02:00 | 4 |
| 2024-01-01 00:07:00 | 5 |

真实总量 = **15**。

```sql
-- DuckDB
SELECT time_bucket(INTERVAL 1 MINUTE, t) AS b, sum(v) FROM ev GROUP BY 1
```

```python
# Polars
df.group_by_dynamic('t', every='1m', period='1m').agg(pl.col('v').sum())
```

| 桶 | DuckDB sum | DuckDB 行数 | Polars sum | Polars 行数 |
| --- | --- | --- | --- | --- |
| 00:00 | 1 | 2 | 1 | 2 |
| 00:01 | 5 | 2 | 5 | 2 |
| 00:02 | 4 | 1 | 4 | 1 |
| 00:07 | 5 | 1 | 5 | 1 |
| **合计** | **15** | 6 | **15** | 6 |

→ ✅ 逐桶对账**完全一致（4 个桶）**。这是好消息 —— 默认参数下两边对得上。
后面几节讲的是「改了旋钮之后会发生什么」。

### 2. closed × label：八种组合，只有一格和 DuckDB 对得上

同一批数据，DuckDB 那一列是基准。Polars 换 `closed` / `label`：

| closed | label | 桶数 | 合计 sum | 和 DuckDB 一样？ |
| --- | --- | --- | --- | --- |
| `left` | `left` | 4 | 15 | ✅ 和 DuckDB 完全一致 |
| `left` | `right` | 4 | 15 | ❌ 桶名不同（桶里的行一样） |
| `right` | `left` | 4 | 15 | ❌ 桶名不同（桶里的行一样） |
| `right` | `right` | 4 | 15 | ❌ 桶名不同（桶里的行一样） |
| `both` | `left` | 5 | 26 | ❌ 总量变了（静默改数） |
| `both` | `right` | 5 | 26 | ❌ 总量变了（静默改数） |
| `none` | `left` | 2 | 4 | ❌ 总量变了（静默改数） |
| `none` | `right` | 2 | 4 | ❌ 总量变了（静默改数） |

→ 默认那组（`closed='left'`、`label='left'`）和 DuckDB 一模一样。
换任何一格，桶的**归属**就变了 —— 有的是总量变了（静默改数），
有的只是桶的**名字**变了（`label='right'`，桶内容没变）。

→ 特别注意 `label`：它只改桶的名字（用左端点还是右端点命名），**不改桶里装了什么**。
看着像变了，其实只是换了个标签 —— 但如果下游拿桶名去 join，这就是实打实的对不上。

### 3. 静默改数 ①：`closed='both'` 把边界行算两遍

| 桶 | DuckDB sum | DuckDB 行数 | Polars `closed='both'` sum | 行数 |
| --- | --- | --- | --- | --- |
| 00:00 | 1 | 2 | 3 | 3 |
| 00:01 | 5 | 2 | 9 | 3 |
| 00:02 | 4 | 1 | 4 | 1 |
| 00:06 | — | — | 5 | 1 |
| 00:07 | 5 | 1 | 5 | 1 |
| **合计** | **15** | 6 | **26** | 10 |

→ DuckDB 合计 15，Polars 合计 26 —— 差了 11。

为什么？看 `00:01:00` 这一行：

- `closed='left'` 时它只属于 `[00:01, 00:02)` 这一个桶；
- `closed='both'` 时它同时属于 `[00:00, 00:01]` 和 `[00:01, 00:02]` —— **两个桶各算它一次**。

→ 而且多出来一个桶：`closed='left'` 没有 00:06 这一桶，`closed='both'` 有
（因为 `00:07:00` 那行同时是 00:06 桶的上界）。
→ **行还是那些行，桶多了一个，总数变大了，没有任何报错。**

### 4. 静默改数 ②：`closed='none'` 把装不下窗口的行丢掉

| 桶 | DuckDB sum | DuckDB 行数 | Polars `closed='none'` sum | 行数 |
| --- | --- | --- | --- | --- |
| 00:00 | 1 | 2 | 1 | 1 |
| 00:01 | 5 | 2 | 3 | 1 |
| **合计** | **15** | 6 | **4** | 2 |

→ DuckDB 合计 15，Polars 合计 4 —— 少了 11。

丢的是哪些行？

| 时间 | v | 去哪了 |
| --- | --- | --- |
| 2024-01-01 00:00:00 | 0 | ❌ 谁的桶都没进 |
| 2024-01-01 00:00:30 | 1 | 进了桶 |
| 2024-01-01 00:01:00 | 2 | ❌ 谁的桶都没进 |
| 2024-01-01 00:01:30 | 3 | 进了桶 |
| 2024-01-01 00:02:00 | 4 | ❌ 谁的桶都没进 |
| 2024-01-01 00:07:00 | 5 | ❌ 谁的桶都没进 |

→ `closed='none'` 的意思是「两个端点都不算」，于是**落在桶边界上的那几行**
`00:00:00`、`00:01:00`、`00:02:00`、`00:07:00` 全都不属于任何窗口，被静默丢掉
（丢掉 4 行，v = [0, 2, 4, 5]）。
→ 这是最危险的一种错法：**不报错，而且剩下的那几个桶看着都正常** ——
DuckDB 4 个桶 → Polars 只剩 2 个（`00:02` 和 `00:07` 直接没了），
6 行只剩 2 行。
**光看剩下的桶根本看不出来少了行**，只能对总量。
→ DuckDB 没有这个旋钮，也就没有这个坑。

### 5. every / period：步长 ≠ 宽度，要么丢行要么重复计

Polars 的窗口是这么排的（官方 docstring 的原话）：

```
[start, start + period)
[start + every,  start + every  + period)
[start + 2*every, start + 2*every + period)
```

也就是：**every 是步长，period 是宽度**（`period` 默认等于 `every`）。
两个相等时就是普通分桶；一旦不等，就分两种情况。
数据：40 条，每 30 秒一条，跨 20 分钟，真实总量 = **780**。

| every | period | 窗口数 | 合计 | 关系 |
| --- | --- | --- | --- | --- |
| `1m` | `1m` | 20 | 780 | 等宽不重叠 ✅ |
| `2m` | `1m` | 10 | 370 | 步长 > 宽度 → **有空档**，中间的行谁都不属于 |
| `1m` | `2m` | 20 | 1559 | 宽度 > 步长 → **重叠**，同一行被算进几个桶 |
| `5m` | `1m` | 4 | 124 | 步长 > 宽度 → **有空档**，中间的行谁都不属于 |

→ `every='5m', period='1m'`：每 5 分钟才开一个 1 分钟的窗口，
中间 4 分钟的行**不属于任何桶** —— 合计从 780 掉到 124。
→ `every='1m', period='2m'`：每个窗口宽 2 分钟、每分钟开一个 ——
窗口重叠，同一行被算两遍，合计翻倍。

→ DuckDB 的 `time_bucket` 只有一种语义：等宽、不重叠。
它没有 `every` / `period` 这一对旋钮，所以也没有这两种坑。
想要重叠窗口，DuckDB 得用窗口函数自己写（下一节）。

### 6. DuckDB 侧的对应物：窗口函数，但方向相反

Polars 的重叠窗口（`every='1m', period='2m'`）是**向前看**：每个桶 = `[t, t + 2 分钟)`。

DuckDB 没有这个函数，最接近的是窗口函数的 RANGE frame —— 但它是**向后看**的：

```sql
SELECT t, sum(v) OVER (ORDER BY t
                 RANGE BETWEEN INTERVAL 1 MINUTE PRECEDING AND CURRENT ROW)
```

| t | v | sum |
| --- | --- | --- |
| 00:00:00 | 0 | 0 |
| 00:00:30 | 1 | 1 |
| 00:01:00 | 2 | 3 |
| 00:01:30 | 3 | 6 |
| 00:02:00 | 4 | 9 |
| 00:07:00 | 5 | 5 |

→ 两个都是「一段时间的滑动和」，但：

- Polars 的 `group_by_dynamic` 是**向前**（含未来），DuckDB 的 RANGE frame 是**向后**（含过去）；
- Polars 的结果里时间戳是**窗口的起点**，DuckDB 的结果里时间戳是**那一行自己的时间**。

→ 所以「Polars 的重叠窗口」在 DuckDB 侧没有一一对应的写法 ——
得自己用窗口函数 + LEAD/LAG 拼。**能力上有，但直觉得多。**

### 7. 滚动窗口：Polars 没有 `by=`，边界行也给得不一样

Polars 2.2 的 `rolling_mean` 签名：

```
rolling_mean(window_size, weights=None, *, min_samples=None, center=False)
```

→ **没有 `by=` 参数** —— 也就是说「按时间列滚动」（每分钟一个窗口，
而不是每 N 行一个窗口）在 Polars 侧没有直接对应物，
只能拿 `group_by_dynamic` + `rolling` 自己拼。

同一条查询（每行看自己 + 前一行）：

| v | DuckDB `avg()` | Polars `rolling_mean(2)` |
| --- | --- | --- |
| 1 | 1.0 | NULL ❌ |
| 2 | 1.5 | 1.5 |
| 3 | 2.5 | 2.5 |
| 4 | 3.5 | 3.5 |
| 5 | 4.5 | 4.5 |

→ **前几行不一样**：DuckDB 的窗口函数把「不满一窗」的部分也算进去
（第一行只有它自己，avg = 1.0）；
Polars 默认 `min_samples=window_size`，不满一窗直接给 NULL。

→ 补一句：Polars 想跟 DuckDB 对齐，得显式写 `min_samples=1`。
写成 `rolling_mean(2)` 的人，拿到的是「开头几行是 NULL」的版本 ——
而 NULL 往下游一传，`avg()` 和 `sum()` 的结果就全变了。

### 8. 指数加权移动平均：Polars 有，DuckDB 根本没这个函数

```python
pl.col('v').ewm_mean(alpha=0.5)
```

| v | ewm_mean(alpha=0.5) |
| --- | --- |
| 1.0 | 1.000000 |
| 2.0 | 1.666667 |
| 3.0 | 2.428571 |
| 4.0 | 3.266667 |
| 5.0 | 4.161290 |

DuckDB：`❌ Catalog Error: Scalar Function with name ewm_mean does not exist!`

→ DuckDB 2.0 **压根没有指数加权移动平均**这个函数（`ewm_mean` / `ewm_std` 都没有）。
要算只能自己写递归 CTE，或者退化成普通移动平均。

→ 这是个**一边倒**的能力差：Polars 有、DuckDB 没有。
和前面几节「两边都有但语义不同」是两种完全不同的问题 ——
后面这种是「移植不过去」，前面那种是「移植过去会算错」。

### 9. 月末边界：这一条两边居然是一致的

日期：2024-01-15、2024-01-31、2024-02-29、2024-03-31

| 桶 | DuckDB `time_bucket(INTERVAL 1 MONTH)` | Polars `group_by_dynamic(every='1mo')` |
| --- | --- | --- |
| 2024-01-01 | sum=3 | sum=3 |
| 2024-02-01 | sum=3 | sum=3 |
| 2024-03-01 | sum=4 | sum=4 |

→ ✅ **完全一致**。「1 月 31 日归到 1 月、2 月 29 日归到 2 月」—— 两边都这么干。
闰年和月末这一类边界，日历型分桶反而是安全的。
（真正会出事的是前面那几节：**闭区间**和**步长/宽度**。）

### 10. 代价：两个规模各跑一遍

两边跑的是同一批数据（时间戳均匀铺在 2,000,000 秒 ≈ 23 天里），
做的是同一件事：**切桶 + 求和 + 把结果物化**。

**小规模（100,000 行）**

| 实现 | 桶数 | 中位数 (ms) | 最快 (ms) |
| --- | --- | --- | --- |
| DuckDB `time_bucket` | 1667 | 8.2 | 7.8 |
| Polars `group_by_dynamic` | 1667 | **2.3** | 1.8 |

→ 桶数一致（1667 vs 1667）—— 分桶结果本身没有差异，同样的时间戳切出同样的桶。
→ 这一档 **Polars 更快**（1.9 ms vs 8.3 ms，Polars 是 DuckDB 的 0.23×）。

**大规模（1,000,000 行）**

| 实现 | 桶数 | 中位数 (ms) | 最快 (ms) |
| --- | --- | --- | --- |
| DuckDB `time_bucket` | 16667 | 29.3 | 25.1 |
| Polars `group_by_dynamic` | 16667 | **15.1** | 14.8 |

→ 桶数一致（16667 vs 16667）。
→ 这一档还是 **Polars 更快**（15.0 ms vs 27.3 ms，Polars 是 DuckDB 的 0.55×）。

但快慢这件事得拆开看 —— 把两边各自拆成几步（大规模）：

| 步骤 | 中位数 (ms) |
| --- | --- |
| DuckDB `count(*)`（全表，不分桶） | 0.59 |
| DuckDB 只算 `time_bucket`，不聚合 | 0.94 |
| DuckDB `time_bucket` + `GROUP BY` + `sum` | 25.18 |
| Polars 只 `sort`，不分桶 | 7.91 |
| Polars `group_by_dynamic` + `agg` | 14.64 |

→ DuckDB 那一侧：**切桶这一步几乎不花时间**
（`count(*)` 0.62 ms → 只算 `time_bucket` 1.05 ms），
大头在后面的哈希聚合：`time_bucket` + `GROUP BY` + `sum` 26.58 ms，
是「只算 `time_bucket`」的 **25.3×**。
→ Polars 那一侧：`group_by_dynamic` 要求输入**已排序**，
光 `sort` 就 9.37 ms —— 占它整个 `group_by_dynamic` + `agg`（14.54 ms）的 **64%**。

→ 也就是说：**这里比的不是「谁的分桶算法更聪明」，
是「谁把切分、排序、聚合合成了更少的步数」**。

→ 顺带一提：**分桶的语义对不对，比分桶快不快重要得多**。
前面那几节的 `closed` / `every` / `period` 改一个参数，总量就变了，
而这一节里两个实现都是对的 —— 快的那个不一定对，对的那个也不一定快。

> 口径：时间戳在 2,000,000 秒里均匀铺开，`repeat = 5` 取中位数；
> 两个规模是同一份数据的 1/10 和 1/1，所以桶数正好差 10 倍（1667 vs 16667）。
> **结论只按实测说**：这两个规模上都是 Polars 快。
> （快慢的原因这一节没有单独拆开量，所以不写「谁为什么快」——
> 唯一拆开量过的是上面那张分解表：Polars 要先 sort，DuckDB 的时间大头在哈希聚合。）

## 近似计算 vs 精确

`src/approx_demo.py`。两个引擎都有 HyperLogLog（distinct 计数）和分位数 sketches。
省内存的代价是「**答案不保证对**」—— 而且错的方向不固定。

### 1. 同一个问题，两个答案

100 万行、全部互不相同 → 正确答案就是 1,000,000：

| 写法 | 结果 | 误差 |
| --- | --- | --- |
| DuckDB `count(DISTINCT id)` | 1,000,000 | 精确 |
| DuckDB `approx_count_distinct(id)` | 982,272 | **-1.77%**（低估） |
| Polars `n_unique()` | 1,000,000 | 精确 |
| Polars `approx_n_unique()` | 1,008,747 | **+0.87%**（高估） |

两个引擎的近似值都不是「精确值的小数版本」，而是**另一个数**。
HLL 是概率结构，**没有「只多不少」的保证** —— 别指望近似值是个上界。

### 2. 误差有多大：换个基数再看一遍

| 基数 | DuckDB 近似值 | Polars 近似值 |
| --- | --- | --- |
| 1,000 | 978（-2.20%） | 1,002（+0.20%） |
| 100,000 | 99,467（-0.53%） | 99,974（-0.03%） |
| 1,000,000 | 982,272（-1.77%） | 1,008,747（+0.87%） |

结论不是「谁更准」，而是：

- 两个引擎的近似 distinct 误差都在**百分之几以内**，量级差不多。
- **方向不固定**：这次 DuckDB 低估、Polars 高估，换个基数可能反过来。
- **误差不随基数单调变小** —— 「基数够大就准」是常见印象，这三组数据不支持。

> 拿近似值做「是否超过某个阈值」的判断要留余量；
> 拿它和另一个近似值比大小则更危险（两个误差可能不同向）。

### 3. 近似分位数：误差是「值」上的，不是「排名」上的

| 分位 | 精确值 | DuckDB 近似 | Polars 近似 |
| --- | --- | --- | --- |
| 0.01 | 10000.0 | 9999 | 9997 |
| 0.1 | 99999.9 | 100000 | 100068 |
| 0.5 | 499999.5 | 504556 | 499854 |
| 0.9 | 899999.1 | 899301 | 899978 |
| 0.99 | 989999.0 | 990000 | 989998 |

近似分位数返回的是一个**具体的值**，但这个值可能不在原始数据里
（DuckDB 的 t-digest 会插值，Polars 的 KLL 返回采样出来的原值）。

这一轮的分位数最大误差（取绝对值）：DuckDB **0.91%**，Polars **0.07%**；
同一批数据上 distinct 计数的最大误差（绝对值）是 **1.77%**。

**sketch 是随机的**：同一个查询连跑两次，数字也会变。
所以别拿两次运行的近似值对账，也别指望某个分位一定比另一个准。

Polars 单独提供 `req_lo` / `req_hi` 两种算法，是给尾部用的 ——
默认的 `auto` 会在分位落在 `[0.05, 0.95]` 之外时自动切算法。

### 4. 分布统计：histogram 和 value_counts

| | DuckDB `histogram(b)` | Polars `value_counts()` |
| --- | --- | --- |
| 返回 | MAP：`{桶: 计数}` | 两列的表：值 + 计数 |
| 本次 | 10 个桶，各 10000 | 10 行，各 10000 |

两边都能给出**精确**的频数分布（DuckDB 的 `histogram` 在高基数时才是抽样近似）。
Polars 没有 `histogram` 函数，但 `value_counts` + `group_by` 一样能用。

想要「精确的 top-k」就别用近似函数 —— 近似函数省的是**内存**，不是时间。

### 5. 值不值：省了多少时间，换了多少精度

500 万行，值域 250 万（每个值平均出现两次），真实基数 2,500,000：

| 实现 | 中位数 (ms) | 结果 | 误差 |
| --- | --- | --- | --- |
| DuckDB `count(DISTINCT)` | 60.0 | 2,500,000 | +0.00% |
| DuckDB `approx_count_distinct` | **5.7** | 2,416,105 | **-3.36%** |
| Polars `n_unique()` | 52.9 | 2,500,000 | +0.00% |
| Polars `approx_n_unique()` | 16.3 | 2,518,495 | +0.74% |

DuckDB 的近似计数比精确快约 **10.1×**（50.5 / 5.0），Polars 的快约 **3.3×**（53.6 / 16.3）。

- 精确计数的成本随**基数**（不是行数）增长，内存放不下就得退化。
- 近似计数是常数内存，代价是答案有误差。
- 两个引擎的近似实现不同（都是 HLL，但参数和修正策略不一样），误差方向也不同 —— 别把两个近似值直接比大小。
- 真要精确，就把基数控制在能放下的范围，别拿近似值凑。

## 数值与算术边界

`src/arith_demo.py`。同一个算式，两个引擎给出**不同的数** —— 而且多数是「静默地不一样」。
这一节讲的是：哪些差异会**算错数**，哪些会**安静地算错**。

### 1. 除法：DuckDB 的 `/` 不是整数除法

| 表达式 | DuckDB | Polars |
| --- | --- | --- |
| `7 / 2` | 3.5 | 3.5 |
| `7 // 2` | 3 | 3 |
| `-7 / 2` | -3.5 | -3.5 |
| `-7 // 2` | **-3** | **-4** |
| `7 % 2` | 1 | 1 |
| `-7 % 2` | **-1** | **1** |

`SELECT typeof(7/2)` 是 **DOUBLE**、`typeof(7//2)` 是 **INTEGER** ——
DuckDB 的 `/` 永远是浮点。从 Postgres/MySQL 迁过来的人最容易在这里错：
Postgres 的 `7/2` 是 `3`，DuckDB 是 `3.5`。

两边的 `//` 和 `%` 对**负数**的定义也不同：

- DuckDB 向**零截断**（跟 C/C++/Java 一致）：`-7//3` = -2，`-7%3` = -1
- Polars 向**下取整**（跟 Python 一致）：`-7//3` = -3，`-7%3` = 2

→ 负数参与整除/取模时，两边的结果**不是差 1 的关系，是完全不同的一套数**。

### 2. 舍入：2.5 到底进位还是平局

| 待舍入值 | DuckDB `round` | Polars `round` |
| --- | --- | --- |
| 0.5 | 1 | **0** |
| 1.5 | 2 | 2 |
| 2.5 | **3** | **2** |
| 3.5 | 4 | 4 |
| -0.5 | -1 | **-0** |
| -1.5 | -2 | -2 |
| -2.5 | **-3** | **-2** |

两边用的是**两套舍入规则**：DuckDB 是**四舍五入（half away from zero）**，
Polars 是**银行家舍入（half to even）**。前者对齐 Excel 的 `ROUND`，后者对齐 Python 内置 `round`。

→ 这不是谁对谁错，是**两边各自对齐了不同的「事实标准」**。
但账单、金额汇总这类场景，差 1 分就是差 1 分 —— 迁移时必须显式选一边。

上取整 / 下取整两边一致（`ceil(-2.1)` = -2，`floor(-2.1)` = -3）。

### 3. 整数溢出：DuckDB 报错，Polars 悄悄绕回

```
DuckDB: SELECT 2147483647 + 1
  -> OutOfRangeException: Out of Range Error: Overflow in addition of INT32 (2147483647 + 1)!

Polars: pl.Series([2147483647], dtype=pl.Int32) + 1
  -> -2147483648        （正确答案 2147483648）
```

Int64 同理（`9223372036854775807 + 1` → `-9223372036854775808`），UInt8 也一样（255 + 1 → 0）。

这是本 demo 里**最危险**的一条：

- DuckDB **报错** —— 错在最早的地方，堆栈直接指到出问题的表达式。
- Polars **静默绕回**（wrap-around）—— 错得很远：加法没错，**求和之后**才发现总额是负的。

实务影响：金额/计数用 Int32 累加，跑到 21 亿就翻负；用 Int64 累加，同一个洞在更远处等着。
想要「溢出即报错」的语义，Polars 侧要么改用 Decimal，要么在写库之前自己检查量级 —— 没有开关能把它变成 DuckDB 那样。

### 4. 除以零：一边报错，一边给你 NULL

| 表达式 | DuckDB | Polars |
| --- | --- | --- |
| `1 / 0` | inf | inf |
| `0.0 / 0.0` | nan | nan |
| `1 // 0` | **InvalidInputException（报错）** | **None** |
| `1 % 0` | **InvalidInputException（报错）** | **None** |

DuckDB 的报错原文：

> Invalid Input Error: Division by zero in expression (1 // 0). Use TRY(...) to return NULL for
> this expression, or SET error_on_division_by_zero=false to return NULL for all divisions by zero.

→ 三种「除零」语义并存：浮点除法两边都给 inf/nan（符合 IEEE 754）；
**整数除法 DuckDB 报错，Polars 给 NULL**。
Polars 的 NULL 会一路传播，最后在某个不相干的地方变成「某列全是空」。

迁移时最容易漏的就是这个：**DuckDB 会当场炸，Polars 会安静地传播** ——
代码在 DuckDB 上跑得好好的，改成 Polars 之后不报错了，但结果是错的。

顺带一提 NaN：两边都认为 `nan = nan` 为 True、`nan > 1` 为 True —— 一致，但**都不是** IEEE 语义。

### 5. 截断取整：DuckDB 有 trunc，Polars 没有

DuckDB 有 `trunc(x)` / `trunc(x, n)`（`trunc(2.7)` = 2，`trunc(-2.7)` = -2）；
Polars **没有**同名函数。最接近的是 `cast(pl.Int64)`（**向零**截断）或 `floor()`（向下）——
负数上两者不一样（`floor(-2.7)` = -3）。

### 6. 算术的代价：取模比加减贵多少

200 万行整数（`sum(v)` 的真值两边一致）：

| 实现 | 中位数 (ms) | 最快 (ms) | 结果 |
| --- | --- | --- | --- |
| DuckDB `sum(v)` | 1.5 | 1.4 | 1,000,001,983,749 |
| DuckDB `sum(v % 7)` | 2.2 | 2.1 | 5,999,986 |
| Polars `sum(v)` | 0.8 | 0.8 | 1,000,001,983,749 |
| Polars `(v % 7).sum()` | 6.9 | 6.9 | 5,999,986 |


口径：输入已物化成 parquet，两边读的是同一份数据；计时的只有「对这一列做一次聚合并求和」
这一步（不含读盘）。重复次数取中位数，机器是共享开发机，单次数字会有抖动。

解读：

- 取模是**不可省的整数运算**，比单纯求和贵一截 —— 差的这部分就是 `%` 本身的成本，两边都要付。
- 真正的差别在**语义**：DuckDB 的 `%` 会检查溢出，Polars 不会。
  Polars 少做的那点检查，换来的是场景 3 里那个静默绕回。
- 所以别为了「快一点」去 Polars 那边省溢出检查 —— 那个洞在 21 亿次累加之后才爆，
  到时候查起来比慢一点贵多了。

## 多维聚合：GROUPING SETS / ROLLUP / CUBE

`src/groupsets_demo.py`。DuckDB 原生支持多维小计；**Polars 的 DataFrame API 完全没有** ——
`group_by` 只有一层，想要「明细 + 小计 + 总计」得自己拼。

> 但别急着下结论：**Polars 的 SQL 方言（`pl.SQLContext`）是有的**，
> ROLLUP / CUBE / GROUPING SETS / GROUPING() 全都支持（2.1 就有，不是 2.2 才有），
> 而且**行数和 DuckDB 对得上** —— 见下面第 6 节。
> 差的是「在哪个 API 上」，不是「有没有这个能力」。

### 1. 先把共同语言定下来

同样的 `GROUP BY region` / `group_by('region')`，两边结果**完全一致**（对账 ✅ 3 行 × 3 列）。
连类型都有小差别（DuckDB 的 `sum(INTEGER)` 是 HUGEINT，落到 Arrow 是 DECIMAL；Polars 保持 Int64），
但数值口径一样。

所以下面所有差异，**都只来自「多级」这两个字**，不是聚合本身的事。

### 2. ROLLUP：一条 SQL 出三层小计

`GROUP BY ROLLUP(region, category)` 在 7 行明细上输出 **11 行** = 7 行明细 + 3 行地区小计 + 1 行总计，
用到的 grouping set 组合是 **3 种**：`[(region, category), (region), ()]`。

- n 个维度列 → **n+1** 个 grouping set（1 列 2 个、2 列 3 个、3 列 4 个）。
- **输出行数由数据决定**（这里是 11 行），不是跟数据无关的固定值。
- **小计行靠 NULL 占位**：地区小计那行 `category` 是 NULL，总计那行两列都是 NULL。

### 3. CUBE：比 ROLLUP 多出来的那一层交叉小计

`CUBE(region, category)` 是 **4** 个 grouping set（`(a,b)`、`(a)`、`(b)`、`()`），
n 个维度列 → **2^n** 个 set。同一张表输出 **15 行** —— 比 ROLLUP 多的 4 行是「品类小计」：
`region` 是 NULL、`category` 有值（每个品类全国总共卖了多少）。ROLLUP 里根本没有这一层。

行数会膨胀：明细 7 行 → ROLLUP 11 行 → CUBE 15 行。维度越多，CUBE 的组数**指数级增长**
（3 个维度 8 组、4 个维度 16 组）—— 所以报表里很少直接用 CUBE，而是先想清楚要哪几组。

### 4. GROUPING SETS：自己点名要哪几组

`GROUP BY GROUPING SETS ((region), (category))` 只要「地区小计」和「品类小计」，
**不要明细、不要总计** —— 输出 7 行、2 组。

它是 ROLLUP / CUBE 的**底层原语**（ROLLUP 就是特殊的 GROUPING SETS）。学会这一种，三种就都懂了。

### 5. GROUPING()：占位 NULL 和真 NULL，长得一模一样

这是本 demo 里**最反直觉**的一条。造一张 `region` 和 `category` 都真有 NULL 的表：

| 层级 | region | category | amount |
| --- | --- | --- | --- |
| 明细 | 华东 | 数码 | 100 |
| 明细 | NULL | 数码 | 50 |
| 明细 | NULL | NULL | 7 |
| 地区小计 | 华东 | NULL | 100 |
| 地区小计 | NULL | NULL | 57 |
| 总计 | NULL | NULL | 157 |

**三行的 region 和 category 都是 NULL**，分别是明细行、地区小计、总计 —— 光看数据分不出来。

用 `WHERE region IS NULL` 去捞小计行更糟：会捞出 **4 行**（2 行明细 + 1 行地区小计 + 1 行总计），
**该排除的明细行一条没排掉**。

`GROUPING(g)` 才能分清（返回 BIGINT 的 0/1）：

| 层级 | `grouping(region)` | `grouping(category)` |
| --- | --- | --- |
| 明细 | 0 | 0 |
| 地区小计 | 0 | 1 |
| 总计 | 1 | 1 |

→ `GROUPING(g)` 回答的是「这行的 g 是**占位符**吗」，不是「g 是不是 NULL」。
真的 NULL 值 → `GROUPING()` = 0（它就是个普通的分组）；小计占位 → `GROUPING()` = 1。

**Polars 的 DataFrame API 没有 `GROUPING()`**。这不是「少个函数」的问题，是**信息本身丢了** ——
占位信息在拼 `concat` 的那一刻就没了，只能自己额外带一列 `level` 标记。
（**Polars 的 SQL 方言有** —— 见下一节 §6。）

### 6. Polars 的 SQL 方言：多级小计一直都有，只是 DataFrame API 没有

「Polars 没有 ROLLUP」这句话只对 `group_by` 那一侧成立。
拿 `pl.SQLContext` 跑**同一条 SQL、同一份数据**，两边逐值对账（实测，9 行明细那张表）：

| 语句 | DuckDB | Polars SQL | 逐值对账 |
| --- | --- | --- | --- |
| `GROUP BY ROLLUP(region, category)` | 11 行 | 11 行 | ✅ 一致 |
| `GROUP BY CUBE(region, category)` | 15 行 | 15 行 | ✅ 一致 |
| `GROUP BY GROUPING SETS ((region), (category))` | 7 行 | 7 行 | ✅ 一致 |
| `GROUP BY GROUPING SETS ((region, category), ())` | 8 行 | 8 行 | ✅ 一致 |

`GROUPING()` 也一样能用来分辨「占位 NULL」：

```
DuckDB -> [('华东', 100, 0), (None, 57, 0), (None, 157, 1)]
Polars -> [('华东', 100, 0), (None, 57, 0), (None, 157, 1)]
```

最后那个 `1` 就是「这行的 region 是小计占位，不是数据里的真 NULL」——
**信息没丢**。

两点要留意：

- **同一 grouping set 内的行序两边不保证一致**（DuckDB 自己的哈希聚合也不保证，
  连跑两遍都可能换顺序）—— 要稳定就自己写 `ORDER BY`。
- 这套能力**2.1 就有了**，不是 2.2 才补的；2.2 补的是 DML、视图、宏这些（见 `polars_sql_demo.py`）。

所以「多级小计」这件事，Polars 侧的成本不是「做不到」，
而是「**在 DataFrame API 上做不到**」—— 你得改写成 SQL，
或者接受手工拼（第 7 节）。

### 7. Polars 侧：手工复刻 ROLLUP

```python
cols     = ["region", "category", "amount"]
detail   = df.group_by(["region", "category"]).agg(pl.col("amount").sum())
subtotal = (df.group_by("region").agg(pl.col("amount").sum())
              .with_columns(pl.lit(None, dtype=pl.String).alias("category")))
total    = (df.select(pl.col("amount").sum().alias("amount"))
              .with_columns(pl.lit(None, dtype=pl.String).alias("region"))
              .with_columns(pl.lit(None, dtype=pl.String).alias("category")))
result   = pl.concat([detail.select(cols), subtotal.select(cols), total.select(cols)],
                      how="vertical")
```

对账上是过的（✅ 11 行 × 3 列全部一致），但代价是：**两次聚合 + 一次 concat + 手工补占位列**，
而且**丢掉了一维信息**（哪些 NULL 是占位）。

「DuckDB 一行 SQL vs Polars 十五行 Python」不是玩笑 —— 每加一个维度，Polars 要多一次 `group_by`。

### 8. 代价：多级小计两边各要多久

| 实现 | 中位数 (ms) | 最快 (ms) | 结果行数 |
| --- | --- | --- | --- |
| DuckDB `GROUP BY region, category` | 17.3 | 13.6 | 30 |
| Polars `group_by(region, category)` | 13.9 | 10.1 | 30 |
| DuckDB `GROUP BY ROLLUP(...)` | 19.2 | 14.5 | 36 |
| Polars 手工复刻 ROLLUP | 20.3 | 19.3 | 36 |

口径：输入已物化成 parquet，两边读的是同一份数据；
计时的只有「分组聚合 + 拿到完整结果表」这一步（不含读盘）。
两边最终产出的都是同一个 `pl.DataFrame`（DuckDB 那边走 Arrow 转换，
Polars 那边是原生的），产出的行数也已经对过账。
前两行做的是**同一件事**（只要明细），可以直接比大小；
后两行产出的**结果集也相同**，但**过程不同**：
DuckDB 一条 SQL 一次扫完，Polars 侧要两次 `group_by` + 一次 `concat`，
所以后两行比的是「为了同样的结果各要付出多少」，不是「同样的活谁快」。
重复次数取中位数，机器是共享开发机，单次数字会有抖动。

**别拿 ROLLUP 的两行去比「算法谁更优」** —— 一个是原生能力，一个是手工模拟，
测的是「要不要自己实现」，不是「实现得好不好」。

真正该记住的是场景 5 那条：**省下来的代码，省不掉信息**。
Polars 侧就算跑得赢，也一样分不出「占位 NULL」和「真 NULL」。

## 透视与重塑：PIVOT / UNPIVOT

`src/pivot_demo.py`。两边都有原生语法，但**输出的东西不是同一个东西** ——
差异不止在列名，还在「没有数据」这件事怎么表示。

### 1. 形状：列名一样，顺序不一样，行序更不一样

| | DuckDB | Polars |
| --- | --- | --- |
| 列名 | 键的**值**：`数码`、`家居`…… | 同左 ✅ |
| 列顺序 | 按键值排序 | 按数据里的出现顺序 |
| 行序 | **不保证** | `maintain_order=True`，是稳的 |

DuckDB 的 `PIVOT` 里没有 `ORDER BY`，行序由聚合算子决定 —— 实测同一连接**连跑 20 次，
会出现十种上下（实测 8~16 种，每次还不一样）的不同地区顺序**。
Polars 加 `sort_columns=True` 就能把列序跟 DuckDB 对上。

→ **DuckDB 侧任何对账都必须先 ORDER BY**（或者排序后再比），否则对出来的差异全是假的。

### 2. 缺失组合：一个填 NULL，一个填 0

| 写法 | 「华东 × 服饰」（数据里没有这个组合） |
| --- | --- |
| DuckDB `USING sum(amount)` | **NULL** |
| Polars `aggregate_function="sum"` | **0** |
| Polars `aggregate_function="max"` | NULL |

3 × 4 = 12 个格子里，**DuckDB 有 5 个空格子，Polars 一个都没有**。

而且 **Polars 的 `pivot()` 没有 `fill_value` 参数** —— 填充值是聚合函数的副产品：
`sum` 填 0，`max` / `first` 填 NULL，你选不了。

这带来的后果不是显示层的差别，是**语义的差别**：

```
WHERE 服饰 IS NOT NULL
  DuckDB: ['华北']
  Polars: ['华东', '华北', '华南']
```

在 DuckDB 那边这个条件是「这个地区卖过服饰」，在 Polars 那边是「这个地区有服饰这一行」——
后者永远为真。报表里「有销量的地区」这种筛选，两边会给出**不同的地区集合**。

### 3. 列的集合：两边都能钉死

DuckDB 用 `PIVOT ... ON category IN (数码, 家居, 服饰, 食品, 美妆)`，
Polars 用 `pivot(on_columns=[...])` —— 都能让「数据里没出现过的美妆」也占一列。

**但列齐了不等于值齐了**：上面那个对账 ❌ 的原因就是「美妆」那一列，DuckDB 给 NULL、Polars 给 0。

### 4. 多列 pivot：列名格式根本对不上

| | 列名 |
| --- | --- |
| DuckDB | `a_x`、`a_y`、`b_x`、`b_y` |
| Polars | `{"a","x"}`、`{"a","y"}`、`{"b","x"}`、`{"b","y"}` |
| Polars `column_naming='combine'` | `v_{"a","x"}`（值名 + 元组） |

这不是能靠参数对齐的 —— Polars 没有「用下划线拼接元组」这个选项，要对上只能自己 `rename`。

**多列 pivot 是「列名格式」这条差异第一次露头的地方**：单列 pivot 时两边列名一样，
多列 pivot 时两边各写各的 → 迁移时凡是用了多列 pivot，**输出表的列名大概率要改**。

### 5. UNPIVOT：DuckDB 自己有两种语法，NULL 行为相反

| 写法 | 12 个格子变成几行 |
| --- | --- |
| DuckDB 简化语法 `UNPIVOT t ON ... INTO NAME c VALUE v` | **7 行**（丢掉 NULL 行） |
| DuckDB 标准语法 `FROM t UNPIVOT INCLUDE NULLS (...)` | **12 行** |
| Polars `df.unpivot(...)` | **12 行** |

简化语法**连 `INCLUDE NULLS` 都写不了**：

```
ParserException: Parser Error: syntax error at or near "INCLUDE"
```

→ **口径要对齐，先看语法**：DuckDB 侧写哪个语法决定了 NULL 的去留；
Polars 侧没有开关，永远是「全留」。

### 6. Polars 2.2 的 SQL 方言：PIVOT 有了，UNPIVOT 还是坏的

前面 1~5 节讲的都是 **DataFrame API**。Polars **2.2 起在 SQL 方言里也有 PIVOT 了**，
而且行为跟 DuckDB 对得上 —— 这跟 `pivot()` 给 0 的老规矩**不一样**：

| 写法 | 「x=2 那一行的 b 列」 |
| --- | --- |
| DuckDB `PIVOT (sum(v) FOR g IN ('a','b'))` | **NULL** |
| Polars 2.2 SQL `PIVOT (sum(v) FOR g IN ('a','b'))` | **NULL** ✅ 与 DuckDB 逐行一致 |
| Polars 2.2 SQL（2.1 时） | ❌ `not yet implemented: w PIVOT(sum(v) FOR g IN ('a', 'b'))` |
| Polars DataFrame `pivot()` | **0**（见场景 2） |

两边 SQL 的输出逐行相同（`[(1, 10.0, None), (2, None, 20.0), (3, 30.0, None)]`）——
**同一套数据，SQL 方言给 NULL、DataFrame API 给 0**。

但 **UNPIVOT 还是不行**：2.2 的两种写法都炸，报错原文还不一样 ——
`UNPIVOT (v FOR name IN (x))` 报 `DuplicateError: duplicate column name 'v'`，
`UNPIVOT (v FOR g IN ('a','b'))` 报 `SQLInterfaceError: UNPIVOT expects column names, found `'a'``
（2.1 两种都是 `not yet implemented`）。要还原长表，Polars 侧仍然只能用 `df.unpivot(...)`。

一句话：**2.2 的 Polars SQL 补上了 PIVOT，但没补上 UNPIVOT** ——
「长表 → 宽表 → 长表」这个往返，在 Polars 侧仍然断在下半场。

### 7. 往返：PIVOT → UNPIVOT 能不能还原

起点是 7 行的长表：

| | 往返后的行数 | 对账 |
| --- | --- | --- |
| DuckDB（简化 UNPIVOT） | 7 行 | ✅ 与原始长表一致 |
| DuckDB（`INCLUDE NULLS`） | 12 行 | 多出来的 5 行是 **NULL** |
| Polars | 12 行 | ❌ 多出来的 5 行是 **0** |

**两边的往返都不完全无损，但丢的东西不一样**：

- DuckDB（简化 UNPIVOT）把缺失的组合**直接扔了** —— 看起来还原了，
  其实是因为它把「没有这条数据」和「这条数据是 0」混为一谈了。
- Polars 把缺失的组合**变成 0 留下来** —— 凭空多出几行零。
- 真正正确的是 DuckDB 的 `INCLUDE NULLS`：12 行里 7 行有值、5 行是 NULL，信息一点没丢。

→ **「填 0」这个默认值是有代价的**：它把三值逻辑（NULL / 0 / 有值）压成了两值逻辑，
往返一次之后你就再也分不清「没数据」和「数据是 0」了。
这是本 demo 里最隐蔽的一条 —— **它不报错，只是默默改了你的数据**。

### 8. 代价：宽表 pivot 的代价

| 实现 | 中位数 (ms) | 最快 (ms) | 结果行数 |
| --- | --- | --- | --- |
| DuckDB `PIVOT`（列集合跟着数据） | 82.3 | 75.1 | 200 |
| Polars `pivot`（列集合跟着数据） | 74.1 | 66.9 | 200 |
| DuckDB `PIVOT ... IN (12 个品类)` | 71.1 | 65.7 | 200 |
| Polars `pivot(on_columns=12 个品类)` | 48.6 | 29.9 | 200 |

口径：输入已物化成 parquet，两边读的是同一份数据；
计时的只有「长表 → 宽表」这一步（不含读盘）；
两边最终产出的都是同一个 `pl.DataFrame`（DuckDB 那边走 Arrow 转换）。
**但两边的输出不是同一个东西**：DuckDB 的缺失组合是 NULL、Polars 的是 0，
所以这四个数字**只能比耗时，不能比结果**，也没有对账可言。
前两行是同一件事（列集合跟着数据走），后两行是同一件事（列集合钉死），
各自内部可比，跨组不可比。
重复次数取中位数，机器是共享开发机，单次数字会有抖动。

**真正该记住的不是谁快，而是这四个数字不能拿来比大小**：
两边输出的内容不一样（NULL vs 0），场景 2 已经证明这会一路影响到 `IS NOT NULL` 过滤和往返。
**口径不对齐，性能数字再好看也没意义。**

## 容错模式与坏数据

`src/fault_demo.py`。同一个开关名 `ignore_errors`，两边**读出来的行数不一样** ——
而且两边都不报任何错。

### 1. 一份脏 CSV 有四种坏法

| 坏法 | 例子 | 属于哪一类 |
| --- | --- | --- |
| 类型不对 | `amount = N/A` | 字段能解析，类型转不过去 |
| 空值 | `amount` 是空的 | 两边都读成 NULL，不算错 |
| 字段数不对 | 多一列 / 少两列 | 行本身的结构不合法 |
| 引号没闭合 | `"引号没闭合` | 解析器在行中间就乱了 |

**这四种错误，容错开关不是一把统一的钥匙。**

### 2. 不给 schema：两边都「悄悄降级」

DuckDB 的 `sniff_csv` 和 Polars 的类型推断**都**把 `amount` 降成文本，
两边**都没报错** —— 但这一列已经不是整数了：

```
DuckDB sum(amount) -> BinderException: No function matches ... 'sum(VARCHAR)'
Polars  sum(amount) -> InvalidOperationError: `sum` operation not supported for dtype `str`
```

一致，但一致得很危险。脏数据上正确的做法是**显式给 schema**，别让推断替你做决定。

### 3. 给了 schema：两边各报各的错

| | 报错 |
| --- | --- |
| DuckDB | `ConversionException`：**第几行** + **原始行长什么样** |
| Polars | `ComputeError`：**哪一列** + **文件里的第几个字节**，行号要自己数 |

实务上的差别：几百万行的文件，DuckDB 的报错能直接定位到行；Polars 只能定位到列，剩下的得自己二分查找。

### 4. ignore_errors：一边跳行，一边置空

同一份 8 行物理数据的 CSV：

| 行数口径 | DuckDB | Polars |
| --- | --- | --- |
| 文件里的物理行数 | 8 | 8 |
| 引擎自己报的「行数」 | `count(*)` → 8 | `height` → 8 |
| **你实际拿到的行数** | **7** | **8** |
| 那一行坏数据 | 整行丢掉 | 保留，`amount` 变成 null |

- **DuckDB 的 `ignore_errors` 是「丢整行」**：坏行连同它其他字段一起消失。
- **Polars 的 `ignore_errors` 是「把坏字段置 NULL」**：行还在。

顺带一个更坑的：**DuckDB 侧的 `count(*)` 单独查走的是 CSV 解析器的物理行数口径**。
实测 `SELECT *` 只有 7 行，`count(*)` 却报 8；加上 `WHERE amount IS NOT NULL` 才是 7。
（这条只对「字段解析成功、类型转换失败」的行成立 —— 字段数不对的行不计入。）
Polars 没这个问题，`df.height` 就是真的行数。

### 5. 对账：Polars 补一刀，两边就对上了

在 Polars 侧再丢一次空行（7 行），跟 DuckDB 对账 **✅ 7 行 × 4 列全部一致**。

但这个补丁有两个前提：

- **这一列本来不能有合法的 NULL** —— Polars 把「值写坏了」和「值本来就是空的」都变成 null，之后分不出来。
- **补的这一刀是额外的开销**（场景 8 量了）。

→ 换句话说：**Polars 的容错是「保数据」，DuckDB 的容错是「保数据 + 记账」**。
想要记账就用 DuckDB 的 `reject_errors`；想要两边结果一样，就得自己补刀。

### 6. 坏行去哪了：store_rejects 与 reject_errors

DuckDB 侧的参数叫 **`store_rejects`**（不是 `store_errors`），
坏行记在 **`reject_errors`** 表里，带行号、列名、原始行、错误类型：

| 行号 | 列名 | error_type |
| --- | --- | --- |
| 3 | None | `TOO MANY COLUMNS` |
| 6 | note | `MISSING COLUMNS` |
| 7 | note | `UNQUOTED VALUE` |

`error_type` 是枚举，7 个取值：`CAST`、`MISSING COLUMNS`、`TOO MANY COLUMNS`、`UNQUOTED VALUE`、
`LINE SIZE OVER MAXIMUM`、`INVALID ENCODING`、`INVALID STATE`。

两个要注意的：

- 这个表在同一个连接里是**累加**的 —— 实测读之前 3 行，再读一次之后 6 行。
  想知道「这一批文件坏了多少行」要用 `rejects_scan` / `scan_id` 过滤，别直接 `count(*)`。
- `SET errors_as_json=true` 只改**抛出来的异常消息**的格式，
  不改表里的 `error_message`（仍是人读文本，如 `Expected Number of Columns: 4 Found: 5`）。
  想要机器可读，得自己解析 `error_type` 那一列。

### 7. 容错的边界

| 情况 | DuckDB | Polars |
| --- | --- | --- |
| 字段数不对 | `ignore_errors` **能兜住**，坏行全记进 `reject_errors` | 照样抛 `ComputeError: found more fields than defined in 'Schema'` |
| 想绕过 | —— | `truncate_ragged_lines=True`，但语义是**截断**（扔掉多出来的值继续读），不是跳过这一行 |
| 引号没闭合 | 记进 `reject_errors` | 解析器级错误，两个开关都救不了 |
| 文件不存在 | `IOException` | `FileNotFoundError` |

→ **容错开关管的是「行内容」，管不了「文件找不到」** —— 加 `ignore_errors` 都不变。

实务上：脏数据能靠 `ignore_errors` 兜住，行格式不统一（列数不一致）得靠上游统一。

### 8. 代价：跳坏行 vs 全量读入

| 实现 | 中位数 (ms) | 最快 (ms) | 读出行数 | amount 求和 |
| --- | --- | --- | --- | --- |
| DuckDB 容错读（流式聚合） | 59.5 | 52.4 | 1,980,000 | 198,000,000,000,000 |
| DuckDB 容错读（CTAS 物化） | 94.0 | 91.0 | 1,980,000 | 198,000,000,000,000 |
| Polars 容错读（`read_csv` 物化） | 47.2 | 40.7 | 2,000,000 | 198,000,000,000,000 |
| Polars 容错读 + 丢空行 | 61.0 | 55.0 | 1,980,000 | 198,000,000,000,000 |

口径：

- 两边读的是**同一个** CSV 文件、同一份 schema、都把 amount 转成整数、
  都用容错模式、最后都做一次求和 —— 同一件事。
  计时的**包含读盘和解析**。文件在第一轮预热后已经在 OS 页缓存里，两边读同一份缓存。
- **四行的执行模型不一样，绝对值不直接可比**，要比的是同组内部的差：
  - 第 1 行是 DuckDB 的「查询式」用法：`read_csv` 流式扫描 + 聚合，不物化整表。
  - 第 2 行是「把 CSV 导成表」的用法：CTAS 落成一张真表，再聚合。
  - 第 3、4 行是 Polars 的「读成 DataFrame」用法：eager 模式必然物化。
  - 第 1 行 vs 第 3 行：一个是流式聚合、一个是物化成 DataFrame 再算，
    **这两个数字不能直接比大小**；真正该比的是第 2 行 vs 第 3 行（都物化）。
  - 第 3 行 vs 第 4 行：多了一遍全列过滤 —— 输出跟 DuckDB 对齐要付的代价。
- 重复次数取中位数，机器是共享开发机，单次数字会有抖动。

- **汇总值一样，行数不一样**：坏行在两边都不贡献数值，所以 `sum` 完全相同；
  但 DuckDB 少了几行、Polars 一行没少 —— **查聚合看不出问题，查行数就看出来了**。
- **那 1% 的坏行，在时间上根本不是主角** —— 真正的差距在两个引擎解析/物化的实现上。
- → 所以这个语义差异**靠 benchmark 是发现不了的，只能靠对账**。
- **「少读 1% 的行」也不等于「更快」**：省掉的是「把坏行放进结果」这一步，
  行还是要解析、还是要判定坏不坏。

## 嵌套类型：LIST / STRUCT / MAP

`src/nested_demo.py`。三种嵌套类型两边都能用，但**「怎么写」完全不同** ——
DuckDB 的类型是**值的语法**，Polars 的类型是**列的声明**。

### 1. 一边是字面量，一边是 dtype

| | DuckDB | Polars |
| --- | --- | --- |
| LIST | `[1, 2, 3]` → `INTEGER[]` | `dtype=pl.List(pl.Int64)` → `List(Int64)` |
| STRUCT | `{'a': 1, 'b': 'x'}` → `STRUCT(a INTEGER)` | `dtype=pl.Struct({...})` → `Struct({'a': Int64, ...})` |
| MAP | `MAP{'k': 1, 'j': 2}` → `MAP(VARCHAR, INTEGER)` | `dtype=pl.Map(pl.String, pl.Int64)` → `Map(String, Int64)` |

DuckDB 写个 `[1,2,3]` 就是 LIST，类型由值推出来，`typeof()` 能随时问。
Polars 必须在构造时就把 dtype 说清楚，而且**没有 `typeof()` 这种运行时反查**的入口。

MAP 两边都最别扭：Polars **光给一个 list of dict 是不够的**，
少写 `dtype=pl.Map(...)` 的话它会变成 Struct，之后 `.map.keys()` 直接报
``InvalidOperationError: `map.keys` requires a Map dtype, got `struct[2]```。

### 2. LIST 函数：能对上的那部分，和对不上的那部分

DuckDB 2.0.1 里有 **93** 个 `list_` / `map_` / `struct_` 开头的函数（运行时现算；2.0.0 是 92 个）；
Polars 把它们收进 `.list` 命名空间。常用的：

| DuckDB | Polars | 说明 |
| --- | --- | --- |
| `list_sum(l)` | `list.sum()` | 空列表：NULL vs 0 |
| `list_avg(l)` | `list.mean()` | |
| `list_len(l)` / `len(l)` | `list.len()` | DuckDB 还有 `len()` 简写 |
| `list_distinct(l)` | `list.unique()` | |
| `list_slice(l, o, n)` | `list.slice(o, n)` | DuckDB 不支持负索引 |
| `list_contains(l, x)` | `list.contains(x)` | NULL 语义不同 |
| `list_transform(l, lambda)` | `list.eval(expr)` | Polars 收的是**表达式** |
| `list_reduce(l, lambda)` | （没有） | Polars 要自己 fold |

三处对不上：

**求和的入口不一样**（最容易敲错的一个）：

```
df['v'].sum()      -> InvalidOperationError: `sum` operation not supported for dtype `list[i64]`
df['v'].list.sum() -> [6, 9]
```

`Series.sum()` 是**整列**求和，撞上 list dtype 直接报错；`Series.list.sum()` 才是「逐个 list 求和」。
这两个名字只差一个 `.list`，报错信息却完全没提 list。

**空列表**：DuckDB `list_sum([])` → **NULL**；Polars `list.sum()` → **0**。
只要有一个 list 是空的，两边的总和就会差一个值 —— 而且 DuckDB 那边是 NULL（**不是 0**），聚合时会把整列污染掉。

**NULL 元素**：DuckDB `list_contains([1,NULL,3], NULL)` → **NULL**（三值逻辑）；
Polars `list.contains(None)` → **True**。

DuckDB 还有个 Polars 没有的能力：lambda 能**内联进 SQL 表达式**。
Polars 的对应物是 `pl.element()` 表达式 —— `list.eval(pl.element() * 2)`，
但它只能作用在列上，条件逻辑得在外面套一层。

### 3. DuckDB 2.0 的 lambda 箭头语法：1.x 迁 2.x 必踩

DuckDB 1.x 的写法 `SELECT list_transform([1,2,3], x -> x*2)` 在 2.0 上是**编译期就炸**：

```
BinderException:
  Binder Error: Deprecated lambda arrow (->) detected. Please transition to the new lambda
  syntax, i.e.., lambda x, i: x + i, before DuckDB's next release.
  Use SET lambda_syntax='ENABLE_SINGLE_ARROW' to revert to the deprecated behavior.
```

正确写法是 **`lambda` 关键字 + 冒号**：`lambda x: x*2`。
还能带第二个参数（下标）：`lambda x, i: x + i` —— 这在 Polars 里没有对应物。

`SET lambda_syntax='ENABLE_SINGLE_ARROW'` 是 DuckDB 留的后门，但报错原文自己也说了
「before DuckDB's next release」。

→ 这一条是**纯粹的破坏性变更**，跟语义对不对没关系：好处是不会静默出错；
坏处是升级当天所有用到 lambda 的查询全挂。改法是机械的，`->` 换成 `lambda ... :`。

Polars 侧**没有这个问题** —— 它压根没有 lambda 语法，从 DuckDB 迁过去反而是简化。

### 4. STRUCT：字段访问和「拆成列」

DuckDB：`s.a` 取字段、`s.*` 摊平成列、`unnest(s)` 摊平成列、`struct_pack(x := 1)` 造结构体。
Polars：`df['s'].struct.field('a')` 取字段、`df.unnest('s')` 摊平成列。

拆成列之后对账 **✅ 2 行 × 3 列全部一致**。

但 `unnest` **一个词两种语义**：

- DuckDB `unnest(struct)` 摊平成**列**（行数不变），`unnest(list)` 炸成**多行**（行数变多）——
  同一个动词，行为两套，写 SQL 时特别容易看串。
- Polars 分得很清：`struct.unnest()` / `list.explode()`。

拆多个 struct 列时，Polars 把字段名**直接铺开，不加前缀** —— 两个 struct 有同名字段时会撞车。

### 5. MAP：键值访问，以及「Polars 的 MAP 得显式声明」

DuckDB 一整套 `map_keys` / `map_values` / `map_extract` / `map_contains` / `map_entries`；
Polars 的 `.map` 命名空间只有 6 个方法，没有 `map_concat`、没有 `map_from_entries`。

`map_entries` 两边形状一模一样，可以直接对账 **✅ 1 行 × 1 列全部一致**。

**键序两边都是插入顺序**，不是排序后的顺序 —— 有些数据库的 MAP 是按键排序的，DuckDB 不是。

→ MAP 是三个嵌套类型里**最难对应**的一个。更实际的迁移路径是把 MAP 当成
「键列 + 值列」拆开存，两边都能用普通算子处理。

### 6. 嵌套类型在 Parquet 里的往返：三种类型都活下来了

这是好消息：LIST / STRUCT / MAP **两个方向都能完整往返**
（DuckDB 写 → Polars 读、Polars 写 → DuckDB 读），对账 **✅ 1 行 × 3 列全部一致**，
MAP 也一样（DuckDB 读回来是真正的 `MAP(VARCHAR, BIGINT)`）。

→ 之前那些「DuckDB 是字面量、Polars 是 dtype」的差异，在文件格式这一层全部消失。
**嵌套类型迁移的最优解常常是：别在内存里折腾类型，直接落 parquet 再读。**
唯一要留意的是**元素类型**（DuckDB 写的 INT32 对上 Polars 的 Int32，但两边自己造数时默认可能不同）。

### 7. 代价：把一个 list 列炸开要花多少时间

| 实现 | 中位数 (ms) | 最快 (ms) | 炸开行数 |
| --- | --- | --- | --- |
| DuckDB `unnest(tags)` | 34.7 | 31.4 | 10,000,000 |
| Polars `explode(tags)` | 97.5 | 96.3 | 10,000,000 |

口径：数据已物化成 parquet，两个引擎读的是**同一个文件**；
计时的这一步包含「读 parquet + 解码 list 列 + 炸开 + 计数」的全过程，不包含造数。
DuckDB 侧走 `unnest()`（SQL 里的行展开），Polars 侧走 `explode()`（DataFrame 方法），
做的**是同一件事**：把每行的 list 拆成多行并数出总行数。
重复次数取中位数，机器是共享开发机，单次数字会有抖动。

炸开 list 列是**行数放大**操作 —— 每个 list 有几个元素，结果表就长几倍。
跟宽表 join 是同一类风险：中间结果可能比输入大一个量级。

如果只是想「每个 list 的元素和」，别炸开 —— DuckDB 的 `list_sum()` 和 Polars 的 `list.sum()`
都是一趟扫完，不产生放大后的中间结果。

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
> 见 `行组裁剪的探针` 那一节（Polars 侧的结论就是那里推翻的）。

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
> `Parquet 元数据内省与行组裁剪` 那一节 —— 那一节讲的是**为什么**能剪，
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

## 采样与随机

`src/sample_demo.py`。DuckDB 的 `USING SAMPLE` **默认不是逐行抽样**，Polars 2.2 **连随机函数都没有**。

### 1. 默认采样在小表上返回 0 行 —— 或者全部

1000 行的表请求 10%，同一句 `SELECT count(*) FROM small USING SAMPLE 10%` 跑 100 次：

| 采样行数 | 出现次数 |
| --- | --- |
| 0 | **84** |
| 1,000 | 16 |

**中间值一个都没有出现过** —— 「100 行」这个正确答案根本不在结果里。

换几个比例（每个跑 20 次）：

| 比例 | 结果 |
| --- | --- |
| 10% | 0 行 ×20 |
| 50% | 0 行 ×14、1,000 行 ×6 |
| 90% | 0 行 ×1、1,000 行 ×19 |
| 100% | 1,000 行 ×20 |

Polars 侧同样的操作**永远给 100 行**（`floor(1000 × 0.1)`）。

→ DuckDB 的默认方法是 **system（块采样）**：1000 行的表只有一个数据块，
整块被选中就是 1000 行，没被选中就是 0 行 —— **必然二选一，不是偶发**。
报表里写「抽 10% 看趋势」，在 DuckDB 上可能拿到 0 行、也可能拿到全量，
而且这两种情况在**同一句 SQL** 下会随机切换，谁也没法从代码上看出区别。

### 2. 三种采样方法：想要确切行数只有一种能给你

10 万行表上请求 10%（目标 1 万），各跑 20 次：

| 采样方法 | 实测行数区间 | 偏差 |
| --- | --- | --- |
| `system`（默认） | 2,048 ~ 18,432 | **+84.3%** |
| `bernoulli` | 9,816 ~ 10,220 | +2.2% |
| `reservoir` | **10,000 ~ 10,000** | **+0.0%** |

1000 行的小表上：

| 采样方法 | 实测行数 | 精确命中目标 100？ |
| --- | --- | --- |
| `system` | 0 ~ 1,000 | ❌ 非 0 即全 |
| `bernoulli` | 85 ~ 119 | ❌ 按二项分布抖动 |
| `reservoir` | 100 ~ 100 | ✅ 每次都是 100 |

- **system**：按数据块抽样，**你没法拿它的行数做任何推断**。
- **bernoulli**：逐行独立掷骰子，行数服从二项分布（σ = √(n·p·(1-p))）。
  1000 行取 10% 时 σ ≈ 9.5（**±28%**），10 万行时 σ ≈ 95（±2.8%）——
  **样本越小行数越不准**，这是统计学不是 DuckDB 的毛病。
- **reservoir**：蓄水池算法，**每次都精确命中目标行数**，是三个里唯一能拿来做「抽 N 行看」的。

Polars 的 `sample(fraction=...)` 属于 reservoir 这一类 → **两边对齐的口径是 reservoir，
不是 DuckDB 的默认值**。

### 3. system 抽的是连续片段，不是分散的随机行

10 万行表（id 就是行号）上实测：

| 采样方法 | 采到的行数 | 连续段数 | 最大间隙 |
| --- | --- | --- | --- |
| `system` | 12,288 | **5** | **30,721** |
| `bernoulli` | 10,066 | 9,054 | 90 |

system 采到的 12,288 行只由 **5 段连续区间**拼成（2,048 / 2,048 / 4,096 / 2,048 / 2,048 行），
段与段之间的间隙高达 30,721 行。bernoulli 采出来的行散在整个表上。

→ 这条比「行数不准」更危险，因为**它不报错**。
把表看成「按时间先后追加的日志表」，system 采到的每一段都是**一个连续的时间窗口**，
中间整段的时间数据一个都没抽到 —— 比例是对的（10%），但抽到的不是「均匀撒在时间轴上的 10%」。

**做统计推断/画分布图，必须显式写 `bernoulli` 或 `reservoir`。**

### 4. 按行数采样

| 写法 | 结果 |
| --- | --- |
| `USING SAMPLE 10 ROWS` | ✅ 10 行（但不保证精确，走默认 system） |
| `USING SAMPLE reservoir(100 ROWS)` | ✅ 100 行 |
| `USING SAMPLE bernoulli(100 ROWS)` | ❌ **ParserException** |
| `df.sample(n=10, seed=42)` | ✅ 10 行（永远精确） |

bernoulli 拒绝离散行数，报错原文就摆在明面上：

> Sample method Bernoulli cannot be used with a discrete sample count, either switch to reservoir
> sampling or use a sample_size

取整规则也不同：999 行取 10%，DuckDB `reservoir` 给 **100** 行（round），Polars 给 **99** 行（floor）。
差一行不致命，但**做行数对账时**得先统一口径。

### 5. 可复现性：`setseed` 管不住采样

| 写法 | 两次是否一致 |
| --- | --- |
| DuckDB `setseed(0.42)` + `random()` | ✅ 一致 |
| DuckDB `setseed(0.42)` + `USING SAMPLE 10%` | ❌ **不一致** |
| DuckDB `USING SAMPLE 10% (bernoulli, 42)` | ✅ 一致（连选中的 id 集合都一样） |
| Polars `df.sample(seed=42)` | ✅ 一致 |

→ 想要「可复现」，两边的钥匙**不在同一个地方**：

- DuckDB 的 `SELECT setseed(0.42)` 作用在 **`random()` 这类随机函数**上，
  对 `USING SAMPLE` **完全无效**。采样要复现，种子得写在**方法后面** ——
  这是 2.0 才有的语法，1.x 没有。
- Polars 的种子直接跟着调用走（`df.sample(..., seed=42)`），
  另有全局的 `pl.set_random_seed(42)`，管的是 shuffle 之类。

迁移时最容易漏的是 DuckDB 这条：**照抄 `setseed` 以为整个查询可复现**，
结果采样那一段每次都不一样 —— 而且它自己不会告诉你。

### 6. 随机函数：Polars 2.2 里一个都没有

| | DuckDB | Polars 2.2 |
| --- | --- | --- |
| `random()` | ✅ | ❌ 表达式层和 Series 层都没有 |
| `rand()` | ❌ `CatalogException: Scalar Function with name rand does not exist!` | ❌ |

Polars 侧想生成随机数只能退回 numpy：`np.random.default_rng(42).random(1000)`。

分布本身两边一致（20 万个 [0,1) 均匀数分 10 个桶，逐桶对账 ✅ 容差 5%），
差别在**能不能在查询内部用**：

- DuckDB 把随机数做成**一等公民**：`ORDER BY random()`、`CASE WHEN random() < 0.1` 都能写，
  整个查询在引擎内部完成。
- Polars 做不到「一行 SQL 里的随机条件」这种写法。

→ **随机数从「引擎内部」搬到了「Python 进程里」**，能做的事一下子少了一截。

### 7. 代价：采样并没有比全表扫描便宜多少

| 实现 | 中位数 (ms) | 最快 (ms) | 结果 | 性质 |
| --- | --- | --- | --- | --- |
| DuckDB `count(*)`（元数据） | 0.6 | 0.6 | 2,000,000 行 | 不扫表 |
| DuckDB `count(*) WHERE v>0` | 1.2 | 1.2 | 1,999,998 行 | 基准 |
| DuckDB `system 10%` | 0.8 | 0.8 | 190,464 行 | 采样 |
| DuckDB `bernoulli 10%` | 4.9 | 4.8 | 199,691 行 | 采样 |
| DuckDB `reservoir 10%` | 28.4 | 27.8 | 200,000 行 | 采样 |
| Polars `filter(v>0).height` | 1.0 | 0.9 | 1,999,998 行 | 基准 |
| Polars `sample(fraction=0.1)` | 5.7 | 5.0 | 200,000 行 | 采样 |

口径：输入已物化成 parquet，两边读的是**同一个文件**；
DuckDB 侧先 `CREATE TABLE ... AS SELECT * FROM read_parquet(...)`，
Polars 侧先 `pl.read_parquet(...)` —— 数据都已驻留内存。
计时的只有「扫描 / 采样」这一步，**不含读盘**。
两边的「真扫全表」基准是**同一件事**：扫完所有行、过滤 v>0、计数
（DuckDB 是 `count(*) WHERE v>0`，Polars 是 `filter(v>0).height`），两边结果相同。
重复次数取中位数，机器是共享开发机，单次数字会有抖动。
⚠️ 两边做的**不是同一件事**：DuckDB 侧采样在引擎内部完成（采完直接在引擎里聚合），
Polars 侧的 `sample()` 会**真的构造出一个新的 DataFrame**（把 10% 的行物化到 Python 侧）。
所以跨引擎的那两行**不能直接比大小**；真正该比的是**同一引擎内部**
「采样」与「真扫全表」的比值。

- DuckDB 的 `count(*)`（不带 WHERE）走**元数据优化**，根本不扫表 ——
  所以它那一行**不能当成「全表扫描」的基准**，真基准是带 WHERE 的那一行。
- system 采样是全场最快的：没被选中的块直接跳过，连数据都不用读 ——
  这就是场景 1/3 那两个坑的来源，**便宜是拿「统计上不可信」换的**。
- bernoulli 要逐行掷骰子，reservoir 还要维护一个跟样本一样大的蓄水池 ——
  在 DuckDB 侧这两个方法**比同引擎的全表扫描还贵**。
  → **最精确的那个方法（reservoir）反而最贵**，精确性是要付钱的。

→ 所以「先采样再过滤」并不能加速查询：采样的开销和读全表是同一个量级，
唯一例外是 system，而它恰恰是统计上不可信的那个。
**在 DuckDB 里采样是「给下游一个更小的数据集」的手段，不是查询加速手段。**
真想少读数据，条件过滤（`WHERE`）配合 zone map 才是正道。

## 约束与完整性

`src/constraint_demo.py`。DuckDB 的约束是**声明式的、写在 DDL 里、跟着文件走**；
Polars 2.2 **没有约束这个概念** —— 不是「不一样」，是「压根没有」。

### 1. DuckDB 会当场拒绝：五种约束的真实报错原文

| 约束 | 报错 |
| --- | --- |
| PRIMARY KEY | `Duplicate key "id: 1" violates primary key constraint.` |
| UNIQUE | `Duplicate key "v: 10" violates unique constraint.` |
| NOT NULL | `NOT NULL constraint failed: c_nn.v` |
| CHECK | `CHECK constraint failed on table "c_ck" with expression CHECK((v > 0))` |
| FOREIGN KEY | `Violates foreign key constraint because key "id: 999" does not exist in the referenced table` |

**报错里带着具体的键值**：主键冲突告诉你哪个键、值是多少；CHECK 失败会把**表达式本身**打出来
（不用回去翻 DDL）；NOT NULL 精确到列名，外键精确到缺失的键。

关键在于：**这些错误发生在写入的那一刻** —— 坏数据根本没有落盘的可能，
也就没有「下游发现数据不对」的那一天。UPDATE 也一样被拦（不是只在 INSERT 时看）。

约束登记在系统表里查得到（`duckdb_constraints()`）。

### 2. Polars 2.2 里一个约束 API 都没有

```
df.assert_unique()      -> AttributeError: 'DataFrame' object has no attribute 'assert_unique'
df.assert_no_nulls()    -> AttributeError: ...
df.assert_null_count()  -> AttributeError: ...
df.validate()           -> AttributeError: ...
```

DataFrame / Series / Expr 上带 `assert` 的方法：**一个都没有**。

Polars 给的是**检查用的原语**，不是**断言**：`is_duplicated()` / `null_count()` / `n_unique`。
把它们拼成约束是你自己的活儿，失败时报的是**你自己抛的异常**
（脚本里是 `ValueError: 主键冲突：id = [2, 2, 3, 3, 3]`）——
报错内容、报错时机、要不要报错，全都归你，也就意味着**可能压根不报错**。

对账：两边各自找出「哪些 id 重复了」，结果 **✅ 2 行 × 2 列全部一致**
→ **查坏行的能力两边都有**（算法一样，结果一样）；差的是**谁替你查、什么时候查**。

一个容易踩的坑：`is_duplicated()` 在 DataFrame 和 Series 上含义不同 ——
`df.is_duplicated()` 判的是**整行**重复（表里 id 明明重复了，它却全 False），
`df['id'].is_duplicated()` 才是判这一列。

→ 迁移时最危险的不是「API 名字对不上」，是**「少写一行代码，坏数据就静默进去了」**。

**⚠️ 2.2 的 SQL 方言让这件事变得更隐蔽**：Polars 的 SQL 现在**能写**
`create table pk (id integer primary key)` —— 语法照收，**可约束根本不生效**，
重复的 id 照样插得进去（DuckDB 那边当场抛
`Constraint Error: Duplicate key "id: 1" violates primary key constraint.`）。
实测见 `src/polars_sql_demo.py` 场景 2 —— 这不是「不支持」，是**「假装支持」**，
比 DataFrame API 侧「压根没有」更危险。

### 3. DuckDB 的约束活在文件里，Polars 的检查活在一次调用里

DuckDB 侧：约束写进 `.duckdb` 文件，**换个连接照样拦**（换进程、换机器也一样）。

Polars 侧：检查只是**你调了一次的那个函数**。脚本里演示了第二条**没有调用检查**的写入路径 ——
坏数据就这么进去了。

→ 差别的本质是**约束存在哪一层**：

- DuckDB 的约束在**存储层**，跟着文件走，你没法「绕过」它（除非故意去改表定义）。
- Polars 的检查在**调用层**，这次调用了、下次忘了，约束就凭空消失，**没有任何痕迹**。

实务上的差别：**DuckDB 是一次投入、长期生效**（写进 DDL 就行）；
**Polars 是每个写入点都要重复投入**，而且加漏了没人知道。
表有 5 个写入路径，你就要写 5 遍检查 —— 忘了第 5 遍，第 5 个路径就开始产坏数据。

### 4. 序列：DuckDB 的 nextval vs Polars 的 with_row_index

DuckDB 侧：

```sql
SELECT nextval('s')                -- 1
SELECT nextval('s'), nextval('s')  -- 2, 3
SELECT currval('s')                -- 3
CREATE SEQUENCE s_step START 10 INCREMENT 5   -- 10, 15, 20 …
CREATE SEQUENCE s_cyc START 1 MINVALUE 1 MAXVALUE 3 CYCLE
```

序列还能直接当列的默认值（`DEFAULT nextval('s')`）—— 插入的人**根本不需要知道 id 这件事存在**。
而且它是**跨连接**的：连接 1 取到 100 → 关掉 → 重连后取到 101。

Polars 侧**没有序列**。最接近的两样东西 `df.with_row_index('id')` 和 `pl.int_range(0, df.height)`
给的都是**当批次的行号**：从 0 开始、每次调用都从头数 —— 既不全局唯一，也不持久。

→ 差别不在「能不能生成 ID」，在「**谁来保证不重复**」。
DuckDB 的 `nextval()` 是**引擎保证的全局唯一**；Polars 侧要全局唯一就得自己维护 offset，
而那个 offset 的一致性**完全没有引擎替你兜底**。

迁移时最容易出错的一步：把 `DEFAULT nextval('s')` 换成 `with_row_index()`，
看着「id 有了」，但**重跑一次批次 id 就全变了** —— 外键、增量同步、幂等写入全靠 id。

### 5. 代价：约束的钱花在索引上，不在检查上

写入侧（每次先 DELETE 再 INSERT，计时只覆盖 INSERT）：

| 实现 | 中位数 (ms) | 最快 (ms) | 结果 |
| --- | --- | --- | --- |
| DuckDB INSERT 无约束 | 16.7 | 14.8 | 2,000,000 行 |
| DuckDB INSERT + NOT NULL | 16.5 | 13.9 | 2,000,000 行 |
| DuckDB INSERT + CHECK | 15.6 | 15.2 | 2,000,000 行 |
| DuckDB INSERT + **PRIMARY KEY** | **887.5** | 878.4 | 2,000,000 行 |
| Polars `write_parquet`（无校验） | 33.1 | 29.8 | 2,000,000 行 |
| Polars `write_parquet` + 查唯一性 | 156.9 | 151.8 | 重复 id 0 个 |

写入侧的计时**包含读 parquet**：INSERT 的语句体里就是 `read_parquet(...)`，
所以 DuckDB 那几行的数字 = 读盘 + 写入 + 约束校验（+ 索引维护）。
Polars 那两行 = 写一个 parquet 文件（数据早就读进内存了，**不含读盘**）。
每次 INSERT 前都先 DELETE（不计时），保证表是空表、约束检查不被已有数据干扰。

查询侧（同一个查询，跑在有约束和没约束的表上）：

| 查询 | 无约束 (ms) | PRIMARY KEY (ms) |
| --- | --- | --- |
| `count(*)` | 0.67 | 0.78 |
| `sum(v)` | 1.18 | 1.23 |
| `where id = ?` | 0.77 | 0.68 |
| `group by id` | 525.92 | 533.38 |

查询侧的计时不含读盘（表已经在 DuckDB 里了）。

四张表的列名、列类型、列顺序完全一致，**只差约束子句**（脚本里把 `CREATE TABLE` 语句打出来可自核）。

- **NOT NULL 和 CHECK 几乎是免费的** —— 只是逐行比一个条件，没有额外的数据结构要维护。
- **PRIMARY KEY 贵一大截**，贵在**索引**上，不在「检查重复」上：每插一行都要更新一棵 ART 索引树。

→ 「加约束」的真实成本模型是：**要不要索引**，而不是「要不要检查」。
只想要「数据别写错」→ NOT NULL + CHECK 几乎不要钱；
想要「能按 id 快速查、能防重复」才需要付 PRIMARY KEY 的钱。

⚠️ Polars 那两行跟 DuckDB 那几行**不是同一件事**：
DuckDB 的 INSERT 是「往**带约束的表**里写」，约束校验和索引维护都在计时里；
Polars 的 `write_parquet` 是「写一个文件」，**没有任何校验**，
第二行只是额外跑了一次**事后**的唯一性查询（不在写入路径上）。
所以这两组的数字**不能直接比大小**。

查询侧基本不受影响（`count(*)` / `sum(v)` / 点查 / group by 在有约束和没约束的表上耗时基本一样）——
**约束是写入时的代价，不是查询时的代价**。

### 6. 能力对照

| 能力 | DuckDB | Polars 2.2 |
| --- | --- | --- |
| 主键 / 唯一 / 非空 / CHECK / 外键 | ✅ 建表时声明 | ❌ 无 API，手工拼 |
| 写入时强制检查 | ✅ 引擎自动 | ❌ 得自己记得调 |
| 约束随文件持久化 | ✅ 换进程也在 | ❌ 检查是一次调用 |
| 全局唯一自增 ID | ✅ `CREATE SEQUENCE` | ❌ 无，只能手工 offset |
| 坏行定位 | ✅ 报错带键值 | ✅ 手工查（结果一致） |

→ 实务上的选择很明确：

- 数据要落库、要跨进程共享、要长期可靠 → **用 DuckDB 管约束**，把 Polars 当计算层。
- 数据只在内存里转一圈、错了重跑就行 → Polars 自己拼检查也够用，
  但要接受「检查只在你记得写的时候才存在」。

最后一句提醒：约束的价值不在「拦住一次坏数据」，在于**让坏数据连数据库都进不去**。
这个差别，只有真正的存储层才给得起。

## 存在性查询与半连接

`src/exists_demo.py`。这一段的结论只有一句，但它是 SQL 里最容易出事的一处：
**`NOT IN` 和 `NOT EXISTS` 在有 NULL 时不是一回事**。

### 1. 先把三件事对齐

左表 `l`（id = 1, 2, 3）、右表 `r`（id = 2, 4）：

| 语义 | DuckDB | Polars | 结果 |
| --- | --- | --- | --- |
| 在右表里找得到 | `WHERE EXISTS (...)` | `join(how='semi')` | `[2]` |
| 在右表里找不到 | `WHERE NOT EXISTS (...)` | `join(how='anti')` | `[1, 3]` |
| 成员判定（不筛行） | `id IN (SELECT id FROM r)` | `is_in(r['id'])` | `[False, True, False]` |

- **半连接只保留左表的列** —— 两边都一样，右表的列拿不到，要带过来得再 JOIN 一次。
- **半连接不会放大行数** —— 右表键重复时，普通 JOIN 会把左表每行放大到 3 行，
  半连接则每行最多出现一次。做「存在性判断」时这是必须的语义。
- **成员判定不筛行**，它给每一行打一个 TRUE / FALSE / NULL 标记。

### 2. 右表混进一个 NULL，`NOT IN` 一行都不剩

左表 `l`：id = 1, 2, 3, NULL；右表 `r`：id = 2, 4, **NULL**（只多了这一个 NULL）：

| 写法 | 结果 |
| --- | --- |
| `WHERE id NOT IN (SELECT id FROM r)` | `[]` |
| `WHERE NOT EXISTS (SELECT 1 FROM r WHERE r.id = l.id)` | `[1, 3, NULL]` |
| `WHERE id IN (SELECT id FROM r)` | `[2]` |
| `WHERE id IS NOT NULL AND id NOT IN (SELECT id FROM r)` | `[]` |
| `WHERE id NOT IN (SELECT id FROM r WHERE id IS NOT NULL)` | `[1, 3]` |

- **`NOT IN` 塌成空集**：右表里只要有**一个** NULL，`x NOT IN (2, 4, NULL)` 在三值逻辑下
  既不是 TRUE 也不是 FALSE，是 UNKNOWN；`WHERE` 只放行 TRUE → 一行都不剩。
  注意它连左表那行 id=NULL 也没放过。
- **`IN` 反而没事**：`x IN (2, 4, NULL)` 对没匹配上的 x 是 UNKNOWN，被 WHERE 滤掉；
  有匹配的还是 TRUE 照样留下 —— 命中的行一个不少。问题**只出在 `NOT IN`**（以及 `NOT = ANY`）。
- **「加个 `id IS NOT NULL` 补救」救不回来**：NULL 在**右表**里，滤左表没用。
  真能用的只有两条：改成 `NOT EXISTS`，或者把右表的 NULL 显式滤掉。
- Polars 的 `join(how='anti')` 对齐的是 **NOT EXISTS**（实测 `[1, 3, NULL]`）；
  `filter(~is_in(r['id']))` 给 `[1, 3]`，**不等价于 NOT IN**。

### 3. 三值逻辑在 SELECT 列表里长什么样

左表 id = 1, 2, 3, NULL，右表 id = 2, 4, NULL：

| id | IN | NOT IN | ANY | ALL |
| --- | --- | --- | --- | --- |
| 1 | NULL | NULL | NULL | FALSE |
| 2 | TRUE | FALSE | TRUE | FALSE |
| 3 | NULL | NULL | NULL | FALSE |
| NULL | NULL | NULL | NULL | NULL |

- 判定结果是 **TRUE / FALSE / NULL（UNKNOWN）** 三种。右表带 NULL 时，
  没匹配上的行拿到的不是 FALSE 而是 NULL。
- **`WHERE` 里 NULL 判定和 FALSE 判定没区别**（都被滤掉），
  **但在 `SELECT` 列表里区别很大**：换成 `CASE WHEN ... THEN 1 ELSE 0 END`
  会把 UNKNOWN 当成 0 算进去；而 `count(m)` 又会把 NULL 直接跳过 ——
  实测 `count(*)`=4、`count(m)`=1、`sum(CASE WHEN m THEN 1 ELSE 0 END)`=1，
  同一列、换个聚合方式数字就变了。
- `ANY` 是「存在一个相等」，`ALL` 是「全部相等」：右表为空时 `ANY` 是 FALSE、`ALL` 是 TRUE
  （空集上 ALL 恒真），而 `NOT IN` 相反 —— 空子查询时它把所有行都放出来。
- `id = ALL (...)` 在右表带 NULL 时几乎全是 NULL，因为「NULL = NULL」在 SQL 里不是 TRUE。

### 4. 执行计划：相关子查询被改写成了半连接

| 写法 | DuckDB 改写出来的连接类型 |
| --- | --- |
| `WHERE EXISTS (...)` | `Join Type: SEMI` |
| `WHERE NOT EXISTS (...)` | `Join Type: ANTI` |
| `WHERE id IN (子查询)` | `Join Type: SEMI` |
| `WHERE id NOT IN (子查询)` | `Join Type: MARK` |
| `SELECT` 列表里的 `id IN (子查询)` | `Join Type: MARK` |

DuckDB 2.0 里相关子查询**不是**逐行执行的相关循环：优化前是 `Dependent Join`，
优化后变成 `Comparison Join` + `Join Type: SEMI`，物理计划才落成 `Hash Join`。

- 同一个 `IN`，放在 `WHERE` 里是 SEMI、放在 `SELECT` 列表里是 MARK ——
  差别不是写法上的洁癖，是「要不要保留 UNKNOWN」决定的。
- `MARK` 出现在 `NOT IN` 时还多一个 `NOT SUBQUERY` 过滤器。
- 注意节点名是 `Join Type: SEMI` 这种**连接类型**，不是一个叫 `MARK_JOIN` 的独立算子。

### 5. Polars 的 `is_in` 不复现 SQL 的三值逻辑

| id | DuckDB `IN` | Polars `is_in` |
| --- | --- | --- |
| 1 | NULL | FALSE |
| 2 | TRUE | TRUE |
| 3 | NULL | FALSE |
| NULL | NULL | NULL |

对账结果（左边 DuckDB，右边 Polars）：

| 对照 | 结果 |
| --- | --- |
| `EXISTS` ↔ `join(how='semi')` | ✅ 1 行 × 1 列全部一致 |
| `NOT EXISTS` ↔ `join(how='anti')` | ✅ 2 行 × 1 列全部一致 |
| 带 NULL 的 `NOT EXISTS` ↔ `anti` | ✅ 3 行 × 1 列全部一致 |
| 带 NULL 的 `NOT IN` ↔ `~is_in` | ❌ 行数不一致：duckdb=0, polars=2 |

- **半连接这一族两边完全对齐**，带不带 NULL 都一致。迁移时用半连接对半连接可以放心。
- **`NOT IN` 这一族对不上**：Polars 的 `is_in` 只回答「在不在」，把 UNKNOWN 直接压成了 FALSE。
- → **迁移规则**：`NOT IN (子查询)` 一律改成 `NOT EXISTS`；
  `IN (子查询)` 在 `WHERE` 里两边等价，但要拿布尔列（放 `SELECT` 列表里）
  就得自己补 UNKNOWN —— Polars 侧没有现成的三值逻辑。
- Polars 2.x 里 `is_in` 对「同 dtype 的 Series」会发 DeprecationWarning，
  要写 `r['id'].implode()` 才回到旧行为。

### 6. 代价：五种写「在不在」的方式

数据：左表 2,000,000 行，右表约十分之一（每 10 个 id 命中 1 个）。

| 实现 | 中位数 (ms) | 最快 (ms) | 命中行数 |
| --- | --- | --- | --- |
| DuckDB `EXISTS` 相关子查询 | 10.0 | 9.9 | 200,000 |
| DuckDB `IN (子查询)` | 9.4 | 8.7 | 200,000 |
| DuckDB `SEMI JOIN` | 10.2 | 8.4 | 200,000 |
| Polars `join(how='semi')` | 9.3 | 7.6 | 200,000 |
| Polars `filter(is_in(...))` | 6.0 | 5.7 | 200,000 |

口径：两个 parquet 在计时前已物化 —— DuckDB 侧是内存表 `big_l` / `big_r`，
Polars 侧是内存里的 DataFrame，所以计时**不含读盘**。
五行做的**是同一件事**：数出左表里有多少行能在右表找到对应的 id，
右表在两边都是同一份数据（约左表的十分之一），没有 NULL。
DuckDB 侧的子查询每次都要重新扫右表建哈希表，Polars 侧的 `is_in` 每次
也要把右表打包成 list —— 两边都付了「准备右表」这笔钱，账是平的。

解读：

- **DuckDB 那三行的差距很小** —— 优化器已经把 `EXISTS` 和 `IN` 都改写成了同一个半连接，
  `EXISTS` 并没有「多跑一遍子查询」。如果你的 EXPLAIN 里 `EXISTS` 真的落成了
  `Dependent Join`，那才要担心。
- 所以在 DuckDB 上，写 `EXISTS` 还是写显式 `SEMI JOIN` **不影响性能**，只影响可读性 ——
  显式写 `SEMI JOIN` 能让「这里是半连接、不会放大行数」这件事写进 SQL 里。
- **Polars 那两行走的不是一条路**：`join(how='semi')` 是哈希半连接，
  要把右表建成哈希表、再按左表的行序吐出来；`is_in` 是「右表做成一个集合、逐行查表」
  —— 它不做连接，只做成员判定，所以不用管列、也不用管行序。
- 真正的结论不是「谁快」，而是**两边都要先把右表压成一份可查的结构**；
  而且它是**每次查询都要重建**的 —— DuckDB 侧重建的是哈希表，Polars 侧重建的是那个集合。

## 递归 CTE 与迭代计算

`src/recursive_demo.py`。DuckDB 有 `WITH RECURSIVE`，Polars 没有 ——
但**这不是「一个能做、一个不能做」的差别**，而是「谁来数层数」的差别。

### 1. 层级遍历：一句 SQL vs 一段 Python 循环

组织架构表（9 个节点、4 层），DuckDB 的写法：

```sql
WITH RECURSIVE chain(id, name, depth, path) AS (
  SELECT id, name, 0, name FROM emp WHERE mgr IS NULL      -- 锚点
  UNION ALL                                                 -- 迭代
  SELECT e.id, e.name, c.depth+1, c.path || ' > ' || e.name
  FROM emp e JOIN chain c ON e.mgr = c.id                    -- 递归项
) SELECT * FROM chain
```

Polars 侧是一段 Python 循环：每一轮 join 出下一层，再拼回去。

对账：✅ **9 行 × 4 列全部一致**，连 `depth` 列的类型都一致（两边都是 INT32）。

→ 能力差距在这里还看不出来（两边都能做对）。真正拉开差距的是下一节：路径不止一条的时候。

### 2. 路径枚举：递归的行数是路径数，不是节点数

DAG（8 个节点、9 条边，交付组有两个上级）→ 递归吐出了 **9 条路径**。

换成「斐波那契阶梯」（节点 i 的上级是 i-1 和 i-2）：

| 层数 | 递归出的路径数 |
| --- | --- |
| 5 | 12 |
| 10 | 143 |
| 15 | 1,596 |
| 20 | 17,710 |
| 25 | 196,417 |

→ 深度只涨了 5，路径数涨了一个数量级。递归 CTE 本身没问题，
但它把「路径」这件事**显式物化**出来了，组合爆炸是数据结构的性质，不是引擎的锅。

Polars 的逐层 join 同样能枚举出全部路径（✅），但代价是**循环次数和路径数一起涨**，
Python 侧要一遍遍 concat。

→ **实践建议**：能用「祖先-后代对」表达的问题（谁能影响谁），
别去枚举路径 —— 场景 4 的传递闭包就是干这个的，行数少得多。

### 3. 执行模型：EXPLAIN 里那个 `Rec CTE` 节点

物理计划里有一个 `Rec CTE` 节点，它下面挂着一个 `Rec CTE Scan` ——
那是「上一轮的结果」被物化出来的地方，每一轮迭代都从这张临时表读，再算出下一轮。

`EXPLAIN ANALYZE` 里同一个节点叫 `Recursive CTE`（带 `Recursive CTE Scan`）；
静态计划里是缩写 `Rec CTE`。

`explain_output='all'` 给三份计划，能看到优化的过程：
优化前根节点是 `CTE`（里面套着一个 `Rec CTE`），优化后根节点是 `Projection`，
到物理计划 `Rec CTE` 直接当根 —— 而且 `Comparison Join` 在物理阶段换成了 `Hash Join`。
`Rec CTE Scan` 只在物理计划里出现：它是运行时物化的那张临时表。

→ 代价的形状由此确定：**迭代轮数 = 数据的层数**。
层数少（宽而浅的树）就快，层数多就慢 —— 而且每轮都要把中间结果物化一遍。

### 4. `UNION ALL` 还是 `UNION`：差别就是「会不会收敛」

传递闭包（谁是谁的祖先，含自己）：

| 写法 | 行数 |
| --- | --- |
| `UNION ALL`（不去重） | 26 |
| `UNION`（跨轮去重） | 25 |

其中不同的 (祖先, 后代) 组合有 25 对 —— `UNION ALL` 多出来的 1 行就是重复的推导路径。
对账 DuckDB `UNION` 闭包 ↔ Polars 闭包：✅ **25 行 × 2 列全部一致**。

→ `UNION` / `UNION ALL` 的区别在这里是**能不能停下来**的区别：

- `UNION ALL`：每轮输出全部追加，不管跟之前重不重复。
- `UNION`：**跨轮去重** —— 算出来的值集合没变就不再产生新行，
  于是递归变成了「求不动点」，可以停下来。

→ **迁移规则**：从别的方言搬过来的递归 CTE，第一件事是确认 `UNION` 还是 `UNION ALL` ——
Postgres 里 `UNION`（去重）是默认，`UNION ALL` 要手写；反过来抄很容易抄反，
而**抄反的后果不是结果错，是跑不完**。

### 5. 反直觉：数据里有环时，递归不会自己停

| 情况 | 实测 |
| --- | --- |
| `UNION ALL` + 环 | 跑满 3 秒阈值仍未结束，被 `interrupt()` 中断 |
| `UNION`（去重）+ 环，输出列不变 | 收敛，结果 `[(1,), (2,)]` |
| `UNION`（去重）+ 环，输出列每轮都变（带 depth） | 跑满 3 秒阈值仍未结束，被 `interrupt()` 中断 |

→ 这是本 demo 里**最危险**的一条：

- **DuckDB 2.0 的递归 CTE 没有内置的迭代次数上限。**
  上面第一行实测：带环的 `UNION ALL` 递归跑满了本 demo 自己设的 3 秒窗口还没停
  （这不是 DuckDB 的超时 —— 引擎压根没有这个机制）。
  换成真业务数据就是**一条跑不完的查询**，而且它不会报错、不会超时，
  只会一直占着 CPU 和内存。
- 唯一沾点边的 `max_expression_depth` 跟这事**没关系** ——
  它管的是解析器里的表达式嵌套深度，不是递归轮数。
- `UNION` 能收敛，是因为去重之后**值集合不再变化**。
  但只要输出列里带一个每轮都变的东西（比如 depth），去重就失效了，照样跑不完。
- → **实践建议**：递归 CTE 里**自己写上限** —— 在递归项上加 `WHERE c.depth < 100`
  （拿层级/步数当护栏），或者用 `UNION`（去重）+ 不变的输出列，让它自己收敛。
- Polars 侧反而更好防：循环是你自己写的，`for _ in range(1000)` 或者
  `if level.height == 0: break` 都是现成的护栏。

### 6. Polars 的两种替代写法

对账：逐层 join ✅ 9 行 × 4 列全部一致；`map_elements` ✅ 9 行 × 4 列全部一致。
`depth` 列的类型：DuckDB Int32 / 逐层 join Int32 / **`map_elements` Int64**。

- **逐层 join**：Python 开销是「层数」级别的 —— 一层一次向量化 join，中间结果是 DataFrame。
- **`map_elements`**：Python 开销是「节点数 × 树高」级别的 ——
  每个节点都要沿 mgr 一路走到根，每一步都是一次 Python 字典查找和循环。
  好处是它**天然是个函数**，不用管循环、不用管收敛；坏处是完全没法向量化。
- → **选型**：层级浅、节点多 → 逐层 join；层级深、节点少 → `map_elements`；
  层级和数据都大 → 回到 DuckDB。

### 7. 代价

| 实现 | 中位数 (ms) | 最快 (ms) | 行数 |
| --- | --- | --- | --- |
| DuckDB `WITH RECURSIVE`（UNION ALL） | 66.5 | 64.7 | 2,000,000 |
| DuckDB `WITH RECURSIVE`（UNION 去重） | 612.9 | 544.7 | 2,000,000 |
| Polars 逐层 join 循环 | 346.9 | 332.4 | 2,000,000 |
| Polars `map_elements` | 9029.2 | 8968.5 | 2,000,000 |

内存放大：这棵树高 20 层

| 列 | 字符数 |
| --- | --- |
| `name`（每个节点一个名字） | 22,888,896 |
| `path`（每个节点一整条路径） | 454,530,759 ≈ `name` 的 **19.9 倍** |

（Polars 逐层 join 算出来的 `path` 列同样是 454,530,759 个字符。）

口径：树在计时前已物化 —— DuckDB 侧是内存表 `tree`，
Polars 侧是内存里的 DataFrame，所以计时**不含读盘**。
四行做的**是同一件事**：算出每个节点的 depth 和 path，
输出同样多的行（表里「行数」那列），结果也逐行相同。
两行 DuckDB 的区别只有 `UNION ALL` 和 `UNION`（去重），
这棵树里每条路径都不同，所以去重不会改变结果，只改变代价。
计时不含建树，也不含 Polars 侧 DataFrame 的第一次读入。
重复次数取中位数，机器是共享开发机，单次数字会有抖动。

解读：

- **DuckDB 的递归 CTE 只迭代「树高」次** —— 轮数只跟深度有关，跟节点数无关。
- **两行 DuckDB 的差值就是「去重」的代价** —— `UNION` 要维护一个已经见过的值的集合，
  每一轮都要往里查、往里插。场景 4 里说 `UNION` 换来的是「会收敛」，这里就是它的账单。
- **Polars 逐层 join 的轮数跟 DuckDB 一样**，但每一轮都要过一遍 Python。
- **`map_elements` 是「每个节点一次 Python 调用」**，总代价是 O(节点数 × 树高)；
  逐层 join 是 O(树高) 次向量化 join —— 两行的差距就是「每节点一次」的代价。
- **内存放大在 path 列上**：递归 CTE 每轮都要把上一轮的 path 物化一遍，
  树越深放大越狠（换成一条链会放大成平方级）。
  → 深度信息能预计算就预计算，别在递归里一路拖着字符串走。

## 视图、宏与持久化对象

`src/ddl_demo.py`。这一段问的是「哪些东西活得比一个进程长」——
DuckDB 的答案和 Polars 的答案几乎不重叠。

### 1. 视图：存进 `.duckdb` 文件，重连之后还在

```sql
CREATE VIEW v_big AS SELECT id, region, amount FROM sales WHERE (amount >= 100);
```

关掉连接、重新打开同一个 `.duckdb` 文件，再查 —— 结果一致，
`duckdb_views()` 里还有同名视图：**视图是数据库级的，不是连接级的**。

Polars 侧最接近「视图」的是 LazyFrame，但它跟 DuckDB 的视图差着两样东西：
**只在内存里、进程退出就没了**。
（Polars 2.2 有 `LazyFrame.serialize()`，能存下的是**执行计划**，
不是一段你能读懂、能改的 SQL 文本，也没法在数据库里注册。）

> **2.2 起 Polars 的 SQL 方言里也有 `CREATE VIEW` 了** —— 但它**只活在那个 `SQLContext` 里**：
>
> ```
> create view v as select 42 as z -> [(42,)]
> 换个 context 查 v -> SQLInterfaceError: relation 'v' was not found
> ```
>
> 有名字了，但**没有持久性** —— 还是活不过那个 Python 对象。
> 宏也一样：`create macro m(x) as x + 1` 能建、`select m(1)` 能调，
> 换个 context 就 `unsupported function 'm'`。

### 2. 反直觉：视图存的是「配方」不是「结果」

查 `v_big` 的执行计划，再把视图的 SQL 原样展开手写一遍，看两次的计划 ——
**两段计划逐字符相同**（`True`），计划里提到 VIEW 的地方 **0 处**，
只有一行 `Filters: amount >= 100.0` —— 视图里那句 WHERE 被**原样贴进**了查询计划。

→ **DuckDB 的视图不是「存下来的结果」，是「存下来的 SQL 文本」。**
每次查它，底下的表都要重新扫一遍 —— 视图**不省任何计算**，只省打字。
所以「建了视图查询就快了」是错觉：DuckDB 里快的是**物化成一张真表**（场景 5）。

Polars 的 LazyFrame 恰恰相反：它是**惰性计划**，collect 之前一行都不算，
但也没有名字 —— 两边都是「配方」，DuckDB 的配方能存进文件，Polars 的不能。

### 3. 宏：带参数的 SQL 函数，同样能落盘

| 宏 | 形态 | 实测 |
| --- | --- | --- |
| `add_tax(x, rate)` | 标量宏 | `add_tax(100, 0.1)` → 110.0 |
| `add_bonus(x, bonus=10)` | 标量宏 + 默认参数 | `add_bonus(5)` → 15，`add_bonus(5, 99)` → 104 |
| `tbl_top(n)` | 表宏（返回一张表） | 能直接参与 JOIN |

宏混在 `duckdb_functions()` 里，用 `function_type` 区分（`macro` / `table_macro`）——
DuckDB 2.0 没有 `duckdb_macros()` 这张表。重连之后宏还在。

Polars 对应的是**普通 Python 函数**：区别是 Python 函数活在一个进程里，
没有名字、不能被 SQL 文本引用；而 DuckDB 的宏写在 `.duckdb` 文件里，任何连接都能调。

> 2.2 起 Polars 的 SQL 方言里也有 `CREATE MACRO` 了（`create macro m(x) as x + 1` →
> `{'Response': 'CREATE MACRO m'}`，`select m(1)` → 2）——
> 但同样**只活在那个 context 里**：换个 context 调 `m` 就
> `SQLInterfaceError: unsupported function 'm'`。

### 4. 序列：`nextval` 的号是连续的，跨连接接着往下发

同一个连接里连发两个号：1, 2；`duckdb_sequences()` 里 `last_value=2`。
关掉连接、重连，再 `nextval` 一次 → **3**（号存在数据库文件里，重连不会从头开始）。

Polars 侧没有序列，也没有 `nextval`。要一列连续 ID 的常见两种做法
（`df.with_row_index('n')`、`pl.int_range(1, n+1)`）都只是**当场算出来的一个列**，
不是数据库对象：没有「下一个号」的概念。

### 5. DuckDB 2.0 没有物化视图

```
CREATE MATERIALIZED VIEW mv AS SELECT count(*) c FROM sales
-> ParserException: Parser Error: syntax error at or near "MATERIALIZED"
```

解析器在 `MATERIALIZED` 这个词上就断了 —— 不是「不支持」而是「不认识」，
连这串 token 都不是语法。

替代方案：直接物化成一张真表（CTAS）或者 `COPY ... TO parquet`（覆盖写，不是追加），
刷新逻辑要自己写。DuckDB 没有「这是物化视图」的标记 —— 物化之后视图和表就分不出来了。

### 6. 反直觉：DuckDB 2.0 其实**有**触发器 —— 但只实现了子集

| 触发器 | 结果 |
| --- | --- |
| `AFTER INSERT ... FOR EACH STATEMENT` | ✅ 能建，插一行后 audit 表里有 1 条 |
| `BEFORE ... FOR EACH ROW` | ❌ `NotImplementedException: BEFORE FOR EACH ROW triggers are not yet supported` |

触发器也能在 `duckdb_triggers()` 里看到，重连之后还在 —— 也是数据库级的持久对象。

→ 所以「DuckDB 不支持触发器」这句话在 2.0 上是**不准确**的 ——
准确的说法是：**只实现了触发器的一个子集**。
Polars 连这个子集都没有 —— 不是「功能少一点」，是整个「数据库替你执行」这件事在 Polars 里不存在。

### 7. 持久化的边界

| 对象 | 落在哪 | 重连后还在吗 |
| --- | --- | --- |
| `CREATE TABLE` / `VIEW` | `.duckdb` 文件 | 在 |
| `CREATE MACRO` / `SEQUENCE` | `.duckdb` 文件 | 在 |
| `CREATE TRIGGER` | `.duckdb` 文件 | 在 |
| Python UDF | 连接内存 | **不在**（重连后 `CatalogException: Scalar Function with name py_double does not exist!`） |
| `SET memory_limit` / `threads` | 连接内存 | **不在** |

→ **写进 catalog 的东西跨进程，写进连接状态的东西不跨进程。**

选宏还是选 Python UDF，就看你想让它活多久：宏是纯 SQL 表达式，跨进程跨连接都能用，
别的工具（CLI、DBeaver）也能调；Python UDF 能做宏做不了的事（调 HTTP、读文件、跑正则引擎），
但它绑在这个进程上 —— 而且 DuckDB 对 Python UDF 是**逐行**调用的，
慢得不是一个量级 —— 这才是它真正的代价，不是「不能持久化」。

### 8. 代价：视图每次重算，物化算一次

| 实现 | 定义成本 (ms) | 单次查询 (ms) | N 次总计 (ms) |
| --- | --- | --- | --- |
| DuckDB 视图 | 0.6 | 9.1 | 45.8 |
| DuckDB 物化表 (CTAS) | 8.1 | 0.6 | 11.0 |
| Polars LazyFrame | 0.0 | 13.3 | 66.7 |
| Polars 物化 parquet | 17.3 | 0.6 | 20.1 |

对账（5 次重复后取最后一次结果）：DuckDB 视图 vs DuckDB 物化表 / Polars LazyFrame /
Polars 物化 parquet —— 三次都是 **✅ 7 行 × 3 列全部一致**。

**回本点**：物化表定义一次要 8.1 ms，每次查询比视图省 7.7 ms ——
查 2 次以后，物化才比视图划算。

口径：输入是同一份 parquet（200 万行），四种实现算的是同一个聚合
（按 region 分组、过滤 amt > 100、算条数和求和），结果已对账一致。
「定义成本」= 建一次对象的时间；「单次查询」= 拿到结果一次的时间，
两边都**包含读 parquet**。「N 次总计」= 定义成本 + 单次查询 × 重复次数，取中位数。
Polars LazyFrame 的「定义成本」接近 0，是因为它本来就是惰性的 ——
表达式只被记下来，一行数据都还没算。
DuckDB 的物化表存在 `.duckdb` 文件里、Polars 的物化写在 parquet 文件里 —— 两者是对等的。

解读：

- **视图不省计算，只省打字。** 视图那一行的「单次查询」跟 LazyFrame 那一行是同一量级。
- 真正省时间的是**物化**：把「扫 + 过滤 + 聚合」做一次存下来，之后每次查询只剩下读结果。
- 所以「要不要物化」是个纯算术题：**物化成本 ÷ 每次省下的时间 = 回本点**。
  查得少就别物化，查得多就值得。
- DuckDB 2.0 没有 `CREATE MATERIALIZED VIEW` 这条命令，
  但上面这四行数字说明：**这件事你本来就得自己做** ——
  在别的数据库里你靠一条 DDL 声明，在 DuckDB 里你靠一张真表。

## 数据库对象：生成列、注释、临时表

`src/object_demo.py`。`attach_demo.py` 讲了 catalog（有哪些库、怎么跨库查），
`ddl_demo.py` 讲了 DDL 语法。这一层还有个东西没单独讲过：
**CREATE 出来的东西本身带哪些属性、由谁保证、活多久**。

### 1. 生成列：引擎强制的派生列

DuckDB 的 `y INTEGER GENERATED ALWAYS AS (x * 2)`：

```sql
CREATE TABLE gen (x INTEGER, y INTEGER GENERATED ALWAYS AS (x * 2));
```

| 操作 | DuckDB 实测 |
| --- | --- |
| `INSERT INTO gen (x) VALUES (5)` | `[(5, 10)]` —— 只给基列，生成列自动算 |
| `INSERT INTO gen VALUES (9, 99)` | ❌ `BinderException: table "gen" has 1 columns but 2 values were supplied` |
| `UPDATE gen SET x = 7` | `[(7, 14)]` —— **自动重算** |

引擎自己也记着这列是「生成的」（`duckdb_columns()` 里查得到）：

| 列 | 类型 | `is_generated` | `generation_expression` |
| --- | --- | --- | --- |
| `x` | INTEGER | False | NULL |
| `y` | INTEGER | **True** | `CAST((x * 2) AS INTEGER)` |

Polars 侧只有 `with_columns`，那是**你自己**算的：

```
with_columns(x * 2)          -> [{'x': 1, 'y': 2}, {'x': 2, 'y': 4}, {'x': 3, 'y': 6}]
之后改基列 x = x + 10         -> [{'x': 11, 'y': 2}, {'x': 12, 'y': 4}, {'x': 13, 'y': 6}]
```

→ `x` 变成 11/12/13，`y` 还是 2/4/6 —— **不重算，也不报错**。

Polars 命名空间里跟生成列有关的东西是**零**（`pl` 顶层和 `pl.Expr` 里含 `generat` 的符号都是空）。

> 这不是「谁功能多」的问题，是**不变量由谁负责**的问题：
> DuckDB 拦得住你（插不进去、改了自动重算），Polars 拦不住 —— 派生列过期了还不报错。

### 2. 生成列存在哪：不落盘，读的时候现算

`PRAGMA storage_info('gen2')` 看这张表在磁盘上到底存了什么：

| 列 | 落盘的段类型 | 段数 | 是不是生成列 |
| --- | --- | --- | --- |
| `x` | INTEGER, VALIDITY | 23 | 否 |
| `y` | **（一个段都没有）** | 0 | **是** |

→ 生成列**连一个 segment 都没有** —— 它不是存出来的，是每次读的时候按 `x * 2` 现算的。

约束也不能随便加：

| 语句 | 实测 |
| --- | --- |
| `CREATE INDEX idx_gen2 ON gen2(y)` | 允许 |
| `ALTER TABLE gen2 ALTER COLUMN y SET NOT NULL` | ❌ `BinderException: Binder Error: Unsupported constraint for generated column!` |

代价实测（两张表行数、列类型都一样，只差「`y` 是存出来的还是现算的」；
计时只包住 `SELECT sum(y)` 这一句，两边**交错**跑）：

| 行数 | 普通列（存好的） | 生成列（现算的） | 中位比值 | 最小比值 |
| --- | --- | --- | --- | --- |
| 200,000 | 0.748 / 0.630 ms | 0.898 / 0.691 ms | 1.20× | 1.10× |
| 1,000,000 | 0.664 / 0.624 ms | 0.741 / 0.731 ms | 1.12× | 1.17× |
| 2,000,000 | 0.812 / 0.801 ms | 0.936 / 0.934 ms | 1.15× | 1.16× |

（每格是「中位数 / 最小值」，毫秒）

- 三档的**绝对差**（生成列多花的 CPU）：0.150 / 0.078 / 0.124 ms，
  折算成每行：0.75 / 0.08 / 0.06 ns；
- 比值三档都落在 **1.12×~1.20×** —— 生成列**确实慢一截**，而且**没有随行数变差**；
- 行数翻了 10×，多出来的时间只从 0.150 ms 变到 0.124 ms ——
  说明多出来的是**每次查询的固定开销**，不是每行都要付的 CPU。

> 口径：这个 demo 全程跑在**内存库**上（`duckdb.connect()` 不给路径），
> 所以量到的是 CPU + 内存带宽，**没有磁盘 I/O** —— 落盘场景的代价要另算，
> 别把这个数字当「从磁盘读」的数字。

> **空间省了，CPU 花了 —— 但花的不是「每行多算一遍」那种钱。**
> 多出来的是**每次查询的固定开销**（零点几毫秒），行数翻十倍它基本不动。
> 真正要算账的是**读得比写得多**的场景：每扫一遍就多付一遍。
>
> 生成列适合「派生规则稳定、读得少」的列；
> 要是这张表被反复扫，存的还是算的，得自己拿这个数算账。

### 3. COMMENT ON：挂在对象上的注释

能注释哪些对象？逐个试：

| 对象 | 实测 |
| --- | --- |
| 表 | 允许 |
| 列 | 允许 |
| 视图 | 允许 |
| 索引 | 允许 |
| **schema** | ❌ `NotImplementedException: Not implemented Error: Adding comments to schemas is not implemented` |
| **库（DATABASE）** | ❌ `NotImplementedException: Not implemented Error: Adding comments to databases is not implemented` |

→ 表 / 列 / 视图 / 索引能挂；**schema 和库挂不上**，引擎自己回「not implemented」——
注释这一层也是半截的。

注释存到哪去了 —— `duckdb_tables()` / `duckdb_columns()` / `duckdb_views()` 都带 `comment` 列，
**注释是「可查询的元数据」，不是塞在旁边的备注**：

| 对象 | `comment` |
| --- | --- |
| 表 `t1` | 订单表 |
| 列 `t1.a` | 主键 |
| 列 `t1.b` | NULL |
| 视图 `v1` | 一个视图 |

**注释会不会写进 .duckdb 文件？** 会。往 `.duckdb` 文件里写一张带注释的表，关掉连接、重开：

```
重开连接后读回来：[('写进文件了吗',)]
```

→ **写进文件了** —— 注释跟着数据一起持久化，重开还在。

Polars 侧：`pl.DataFrame` 没有 `comment` 属性，`pl` 顶层和 `pl.Expr` 里含 `comment` 的符号都是空。
DataFrame 是内存里的一个**值**，没有「对象元数据」这一层。

### 4. TEMP TABLE：会话级的对象

临时表住在哪个库？

| 库 | schema | 表 | `temporary` | `internal` |
| --- | --- | --- | --- | --- |
| `temp` | `main` | `tmp` | **true** | false |

→ 它是个**正经的表对象**，能查、能 join、能建索引 —— 只是活在一个会话里。

| 问题 | 实测 |
| --- | --- |
| 落盘吗？ | **不落盘** —— 重开连接后：持久表 1 行，临时表 **0 张** |
| 别的连接看得见吗？ | **看不见** —— 另一个连接查 `duckdb_tables()`：0 张 |

Polars 侧最接近的东西是 `pl.SQLContext`：

```python
ctx = pl.SQLContext()
ctx.register("df", pl.DataFrame({"a": [1, 2]}))
ctx.execute("create table t as select 1 as a")
ctx.execute("show tables")   # -> [{'name': 'df'}, {'name': 't'}]
```

→ 表**活在一个 Python 对象里**：对象在，表就在；对象没了，表也没了。
生命周期跟 DuckDB 的「连接」对上了，但作用域从「整个数据库」缩到了「一个对象」。

但有个关键差别：DuckDB 的临时表**能被别的 SQL 语句看见**（能 join、能子查询）；
Polars 的 `SQLContext` 表**只在你自己 execute 的那几句 SQL 里可见** —— 它不是全局注册表。

### 5. 小结：对象这一层，谁有什么

| 能力 | DuckDB | Polars |
| --- | --- | --- |
| 生成列（引擎强制） | 有：`GENERATED ALWAYS AS (...)` | ❌ 没有，只能 `with_columns` 自己算 |
| 生成列的不变量 | 引擎保证：插入不给、更新自动重算 | 靠自觉：改基列派生列不跟着变 |
| 生成列存不存 | **不存**，读时现算（有实测代价） | 存不存由你决定 |
| 注释（表/列/视图/索引） | 有：`COMMENT ON ... IS '...'` | ❌ 没有 |
| 注释（schema / 库） | ❌ 引擎说 not implemented | ❌ 没有 |
| 注释存不存 | **写进 .duckdb 文件**，重开还在 | 没有这层 |
| 临时表 | 有：`CREATE TEMP TABLE`，会话级 | 最接近的是 `pl.SQLContext` 里的表 |
| 临时表落盘吗 | 不落盘 | 本来就没有「落盘」这回事 |
| 对象元数据能查吗 | 能：`duckdb_tables()` 等带 `comment` 列 | 没有 catalog 可查 |

**实务建议**：

- 派生列的口径是业务规则 → 放 DuckDB 的生成列里，引擎帮你守住；
  放 Polars 就得自己保证每次重算（或者干脆别派生）；
- 数据字典（列是干什么的）→ DuckDB 的 `COMMENT ON` 写进文件，比在 README 里维护一张表可靠；
- 中间结果别急着建表 → DuckDB 用 `CREATE TEMP TABLE`，不落盘、连接关了自动消失；
  Polars 侧就写成个 Python 变量（LazyFrame 甚至可以不物化）。

## 调引擎与改配置：表函数、CALL、会话设置

`src/config_demo.py`。`object_demo.py` 讲了「CREATE 出来的东西」，这一层是**引擎本身怎么被调用、怎么被调**：

| | DuckDB | Polars |
| --- | --- | --- |
| 造数据 | `FROM range(10)` | `pl.select(pl.int_range(10))` |
| 调引擎 | `CALL pragma_version()` | —— |
| 写 SQL | `con.sql("select ...")` | `pl.sql("select ...")` |
| 改配置 | `SET threads=2`（连接级） | `POLARS_MAX_THREADS=2`（进程级） |

### 1. 表函数：不建表也能产生数据

DuckDB 的表函数直接放在 `FROM` 后面：

| 写法 | 实测结果 |
| --- | --- |
| `FROM range(3)` | `[(0,), (1,), (2,)]` |
| `FROM generate_series(1, 5, 2)` | `[(1,), (3,), (5,)]` |
| `FROM unnest([1, 2])` | `[(1,), (2,)]` |
| `FROM query('select 42 as z')` | `[(42,)]` |
| `FROM glob('*.csv')` | 文件名列表 |
| `FROM read_csv('a.csv')` | 直接读文件 |
| `FROM duckdb_tables()` | catalog 里的表 |

→ 这些是**表函数**：不需要先建表，输入零行，直接产生一张表。
`glob()` 给文件列表、`read_csv()` 直接读文件、`duckdb_tables()` 给 catalog。

Polars 侧功能上大体对得上（造序列 / 拆数组 / 读文件），但**形态不一样**：

| Polars 写法 | 实测结果 |
| --- | --- |
| `pl.select(pl.int_range(3))` | `[0, 1, 2]` |
| `pl.col('a').explode()` | `[{'a': 1}, {'a': 2}]` |
| `pl.scan_csv('a.csv').collect()` | `(2, 2)` |

DuckDB 的表函数能进 `FROM`、能被规划器当成一张表；
Polars 侧是表达式，**不能出现在 FROM 位置**。
`pl.glob` 也不存在（DuckDB 有 `FROM glob('*.csv')`）。

### 2. CALL：同一个表函数，放到语句位置

| 语句 | 实测结果 |
| --- | --- |
| `CALL range(3)` | `[(0,), (1,), (2,)]` |
| `CALL pragma_version()` | `[('v2.0.1', '8d78114e90', 'Cyanoptera')]` |
| `CALL unnest([1, 2])` | `[(1,), (2,)]` |
| `CALL duckdb_tables()` | catalog 里的表 |
| `CALL dbstat('t')` | ❌ `CatalogException: Catalog Error: Table Function with name dbstat does not exist!` |
| `CALL no_such_function()` | ❌ `CatalogException: Catalog Error: Table Function with name no_such_function does not exist!` |
| `CALL pragma_database_list()` | ❌ `CatalogException: Catalog Error: Table Function with name pragma_database_list does not exist!` |

→ 报的是 **CatalogException**，说的是「表函数不存在」—— **不是「语法错误」**。
说明 `CALL` 走的是 catalog 解析，跟 `FROM` 位置是同一条路。

Polars 侧没有 `CALL` 这个语句，也没有「语句位置调表函数」这个概念 ——
能调的东西都是 Python 函数（`pl.scan_csv` / `pl.read_parquet` / ...）。

### 3. Polars 自带的 SQL：能写，但不是 DuckDB 的 SQL

`pl.SQLContext` —— 表**真建得出来**：

```
ctx.execute('create table t as select 1 as x') -> [{'Response': 'CREATE TABLE t'}]
ctx.execute('show tables')                     -> [{'name': 'df'}, {'name': 't'}]
ctx.execute('select * from t')                 -> [{'x': 1}]
```

→ 这不是「回了个字符串」而已 —— 表建出来了，`show tables` 查得到。

但全局 `pl.sql()` **每次都是新上下文**：

```
pl.sql('create table g ...') 之后再 pl.sql('select * from g')
  -> SQLInterfaceError: relation 'g' was not found
```

→ 全局的 `pl.sql()` 是**一次性**的：每次调用都新建一个空上下文。
想让表活下来，必须自己攥着一个 `SQLContext` 对象。

方言也不一样 —— 逐个试 DuckDB 常见的写法（**全局 `pl.sql()`**，每次都是新上下文）：

| 语句 | Polars 2.1 | Polars 2.2 |
| --- | --- | --- |
| `select 42` | OK `[{'literal': 42}]` | OK `[{'literal': 42}]` |
| `insert into t values (2)` | ❌ `SQLInterfaceError: statement type is not supported` | ❌ `SQLInterfaceError: relation 't' was not found` —— **语句类型支持了**，只是全局上下文里没这张表 |
| `drop table t` | ❌ `table 't' does not exist` | ❌ 同上（全局看不见 `SQLContext` 里的表） |
| `show tables` | OK，返回 `[]` | OK，返回 `[]` |
| `select current_setting('threads')` | ❌ `unsupported function 'current_setting'` | ❌ 同左 |
| `pragma version` | ❌ `statement type is not supported` | ❌ `` `PRAGMA` statements are not supported `` |
| `describe select 1` | OK，但给的是**逻辑计划**（`{'Logical Plan': 'DF ["literal"]; PROJE…'}`） | OK，给的是**真的字段描述**（`{'column_name': 'literal', 'column_type': 'INTEGER'}`） |

→ 「Polars 支持 SQL」这句话**在 2.2 之后不再是「只能跑 SELECT」**了 ——
但全局 `pl.sql()` 依然只是个一次性入口。

同一个上下文里（自己攥着 `SQLContext` 对象），2.2 补了一大块：

| 语句 | Polars 2.1 | Polars 2.2 |
| --- | --- | --- |
| `insert into t values (2)` | ❌ `statement type is not supported` | ✅ **OK，表里真多了一行** |
| `create view v as select 42 as z` | ❌ `statement type is not supported` | ✅ OK（`{'Response': 'CREATE VIEW v'}`） |
| `select * from v` | —— | ✅ OK（`[{'z': 42}]`） |

**但它没有主键、没有事务、没有 RETURNING、没有 ON CONFLICT** ——
拿它当数据库写，还是 DuckDB 稳。逐条对账见 `src/polars_sql_demo.py`。

#### 2.1 → 2.2 到底补了什么（逐条实测，报错原文照抄）

这张表是本项目里**最该收藏的一张**：左边两列是同一条语句在两个 Polars 版本上的结果，
右边是 DuckDB 2.0.1 的对照 —— 「❌」后面的文字是**引擎吐出来的原文**，不是转述。

| 能力 | Polars 2.1 | Polars 2.2 | DuckDB 2.0.1 |
| --- | --- | --- | --- |
| `INSERT` / `UPDATE` / `DELETE` | ❌ `statement type is not supported` | ✅ 能改表 | ✅ 在事务里 |
| `CREATE VIEW` / `DROP VIEW` | ❌ `statement type is not supported` | ✅ | ✅ catalog 级持久 |
| `DESCRIBE` | ❌ `statement type is not supported` | ✅ 给真的字段描述 | ✅ |
| `CREATE MACRO` | ❌ `statement type is not supported` | ✅ | ✅ |
| 查询参数 `$1` / `$name` | ❌ 连 `params=` 这个参数都没有 | ✅ | ✅（写法是 `?`） |
| `COPY TO` | ❌ `statement type is not supported` | ✅ | ✅ |
| `COPY FROM` | ❌ `statement type is not supported` | ✅ 能跑（会撞类型推断） | ✅ |
| `PIVOT (sum(v) FOR g IN (...))` | ❌ `not yet implemented` | ✅ **跟 DuckDB 逐值一致** | ✅ |
| `UNPIVOT` | ❌ `not yet implemented` | ❌ 语法能过，一执行就炸 | ✅（两种语法） |
| `UNNEST ... WITH ORDINALITY` | ❌ `UNNEST table alias requires 1 column name, found 2` | ✅ | ✅ |
| `POSITIONAL JOIN` | ❌ `unsupported SQL join constraint` | ✅ | ✅ |
| `LATERAL` | ❌ `` `LATERAL` clause is not supported `` | ✅ | ✅ |
| `RANGE` frame 带数字偏移 | ❌ `sum with window frame 'RANGE BETWEEN 1 PRECEDING AND CURRENT ROW' is not supported` | ✅ | ✅ |
| `ROWS` frame 带 FOLLOWING | ❌ | ❌ | ✅ |
| `GROUPS` frame 带偏移 | ❌ | ❌ | ✅ |
| 窗口 `EXCLUDE` | ❌ 解析不过 | ❌ 解析不过 | ✅ |
| `percentile_cont` / `percentile_disc` | ❌ `unsupported function 'percentile_cont'` | ✅ | ✅ |
| `regexp_substr` / `regexp_matches` | ❌ `unsupported function 'regexp_substr'` | ✅ | ✅ |
| `GROUPING SETS` / `ROLLUP` / `CUBE` / `GROUPING()` | ✅（2.1 就有） | ✅ | ✅ |
| `QUALIFY` / `FILTER (WHERE)` / `GROUP BY ALL` / `ORDER BY ALL` | ✅（2.1 就有） | ✅ | ✅ |
| `MERGE INTO` / `ALTER TABLE` | ❌ | ❌ `supported only for catalog tables` | ✅ |
| 事务 `BEGIN` / `ROLLBACK` | ❌ | ❌ `there are no transactions, and each statement applies as it runs` | ✅ |
| `RETURNING` | ❌ | ❌ | ✅ |
| `ON CONFLICT` | ❌ | ❌ | ✅ |
| `UPDATE ... FROM` | ❌ | ❌ | ✅ |
| 主键 / 唯一 / 非空约束 | ❌ | ❌ **语法收，约束不生效** | ✅ 报错拦住 |
| 按连接禁读文件 | ❌ | ✅ `allow_file_reads=False` | ❌ 没有对应开关 |

三条要记住的：

1. **补上的比没补上的多** —— 2.2 的 Polars SQL 从「只能跑 SELECT」变成了「大部分能跑」。
2. **但补的方向是「能执行」，不是「能保证」** —— 事务、约束、`RETURNING`、`ON CONFLICT` 一个没补。
3. **约束那一行最阴**：`create table pk (id integer primary key)` **照收不误**，
   可重复的 id 照样插得进去 —— DuckDB 会当场抛
   `Constraint Error: Duplicate key "id: 1" violates primary key constraint.`。
   **这不是「不支持」，是「假装支持」**。

还有一处**类型**变了（不算新功能，但升版本必须重查）：

| SQL | Polars 2.1 | Polars 2.2 | DuckDB |
| --- | --- | --- | --- |
| `length('abc')` | `UInt32` | **`Int64`** | `BIGINT` |
| `strpos('abc','b')` | `UInt32` | **`Int64`** | `BIGINT` |
| `position('b' in 'abc')` | `UInt32` | **`Int64`** | `BIGINT` |

→ 2.2 跟 DuckDB 对齐了。**UInt32 是 32 位无符号**，字符串要是超长，
`length()` 会溢出；2.1 上就已经有这个风险，2.2 没有了。

跟 DuckDB 的差别摆一起：

| 维度 | DuckDB | Polars |
| --- | --- | --- |
| 表存在哪 | catalog 里，`duckdb_tables()` 查得到 | `SQLContext` 对象里，`show tables` 查得到 |
| 生命周期 | 跟着连接 / 跟着数据库文件 | 跟着那个 Python 对象 |
| 全局入口 | `con.sql()`，连接级 | `pl.sql()` 存在，但每次都是新上下文 |
| DML | insert / update / delete 都支持 | 2.2 起有，但**无约束、无事务** |
| 系统函数 | 167 个设置 + 几百个函数 | 少很多，`current_setting` 就没有 |

### 4. 配置：连接级 vs 进程级

DuckDB 一共有 **167 个设置**，全部能列出来（`duckdb_settings()`）：

> **2.0.1 比 2.0.0 少了 3 个**（2.0.0 是 170 个）：新增 5 个
> （`http_retry_quota_throttled` / `http_retry_throttled_wait_ms` / `logging_sink` /
> `parquet_can_have_nan` / `parquet_use_page_index`），
> 去掉 8 个（`delim_join_as_cte` / `error_on_division_by_zero` /
> `experimental_metadata_reuse` / `force_column_metadata_reuse` / `legacy_disable_null_type` /
> `logging_storage` / `regex_match_operator_semantics` / `table_function_identifier_conversion`）。
>
> ⚠️ 注意 **`error_on_division_by_zero` 从列表里消失了，但功能还在** ——
> `SET error_on_division_by_zero=false` 仍然照常生效（`1 // 0` 返回 NULL），
> 只是不再出现在 `duckdb_settings()` 里。别因为列表里没有就以为这个开关被删了。

| 名称 | 值 | 说明 |
| --- | --- | --- |
| `threads` | 8 | 设置查询执行时要使用的线程数量 |
| `memory_limit` | 视机器而定（本机 100.3 GiB） | 内存使用量的软限制 |
| `preserve_insertion_order` | true | 保留插入顺序（禁用流式查询） |
| `default_null_order` | NULLS_LAST | NULL 值的默认排序顺序 |
| `TimeZone` | 视机器而定（本机 Asia/Shanghai） | 当前时区 |

`SET` 是**连接级**的：

```
本连接 SET threads=2 之后 current_setting('threads') -> 2
另一个连接读到的是                                  -> 8
RESET threads 之后 -> 8
```

→ 另一个连接**不受影响** —— 配置跟着连接走，不跟着进程走。`RESET` 还能还原回默认值。

但校验很松：

| 语句 | 实测 |
| --- | --- |
| `SET threads=999` | **接受**，当前设置里就写着 999（**上界不校验**） |
| `SET threads=-5` | ❌ `SyntaxException: Syntax Error: Must have at least 1 thread!` |
| `SET no_such_setting=1` | ❌ `CatalogException: Catalog Error: unrecognized configuration parameter "no_such_setting"` |

Polars 侧：执行配置是**进程启动时**的环境变量。

```
改之前 pl.thread_pool_size() -> 8
运行中改 os.environ['POLARS_MAX_THREADS'] = '2'
改之后 pl.thread_pool_size() -> 8        ← 纹丝不动
换个进程、启动时就设上：子进程输出 -> 2
```

→ **启动前设才有效。** 这是两种完全不同的配置模型：
DuckDB 连接级（运行时可改、可读回、可还原），
Polars 进程级（启动时定死，运行时改不动，也读不回配置本身）。

Polars 的 `pl.Config` 呢？它有 **25 个 setter**，全是这一类：
`set_tbl_formatting` / `set_tbl_rows` / `set_tbl_width_chars` / `set_tbl_cell_padding` /
`set_tbl_hide_column_data` / `set_tbl_hide_dtype` / `set_tbl_hide_header` / `set_tbl_hide_index` /
`set_tbl_hide_row_count` / `set_tbl_width_chars` / `set_fmt_str_lengths` / `set_tbl_precision` /
`set_tbl_float_precision` / `set_tbl_round_decimals` / `set_tbl_auto_num_to_ljust` /
`set_tbl_auto_str_to_ljust` / `set_tbl_align_header` / `set_tbl_column_header_align` /
`set_tbl_dataframe_shape` / `set_tbl_total_rows` / `set_tbl_convert_string` / `set_effective_color` /
`set_tbl_footnote` / `set_tbl_styles` / `set_tbl_dataframe_shape`。

→ 全是**表格打印格式**（列宽、小数位、对齐方式……），跟执行性能没关系。
真正管执行的那个（线程数）藏在环境变量里，而且没有对应的「读回当前配置」接口 ——
唯一的窗口是 `pl.thread_pool_size()`。

`pl.current_setting` / `pl.pragma` / `pl.set_config` 也都不存在。

设置 threads 到底有没有用？拿一个能并行的聚合试试（20 万行，97 个分组，**交错**跑 3 轮）：

| 线程数 | 中位数 | 最小值 |
| --- | --- | --- |
| `threads=1` | 1.87 ms | 1.87 ms |
| `threads=8` | 1.38 ms | 1.38 ms |

比值 **1.36×** —— 设置是**真的生效**的，不是摆设；
只是 DuckDB 把它做成了连接级的开关，
Polars 那边的对应物在环境变量里、而且只能在启动时定。

### 5. 小结：调引擎与改配置，谁有什么

| 能力 | DuckDB | Polars |
| --- | --- | --- |
| 表函数（FROM 位置） | 有：`range` / `generate_series` 等 | 有对应函数，但不是表函数 |
| 表函数（CALL 位置） | 有：`CALL range(3)` | ❌ 没有 `CALL` 概念 |
| 自己写 SQL | `con.sql(...)`，完整方言 | `pl.sql()`，**方言小得多**（2.2 补了一大块，见 §3） |
| SQL 里建表 | 建在 catalog 里，别的语句能看见 | `SQLContext` 里能建；全局建完就丢 |
| SQL 里 INSERT | 支持 | ✅ 有（2.2 起，但无约束、无事务） |
| SQL 里视图 / 宏 | 支持，catalog 级持久 | ✅ 有（2.2 起，但只活在那个 context 里） |
| SQL 里约束 | 主键 / 唯一 / 非空都报错拦住 | ❌ **语法收，约束不生效** |
| 系统函数 / 设置 | 几百个函数 + 167 个设置 | 少很多，`current_setting` 就没有 |
| 配置的作用域 | **连接级**：别的连接不受影响 | **进程级**：整个进程共享 |
| 配置什么时候能改 | 运行时随时改，`RESET` 能还原 | **只能启动时**（环境变量） |
| 配置能不能读回 | 能：`current_setting()` 能读 | 只有 `pl.thread_pool_size()` |

四个必须记住的实测结论：

1. **表函数是「零行输入的表」。** `FROM` 位置和 `CALL` 位置是同一个函数的两种用法，
   引擎报的是 `CatalogException`（表函数不存在），不是语法错误。
2. **Polars 也有 SQL，但不是 DuckDB 的 SQL。** `SQLContext` 里 `create table` 是真建表；
   但全局 `pl.sql()` 每次都是新上下文，建完就丢；`current_setting` 不支持。
3. **2.2 补的是「能执行」，不是「能保证」。** DML、视图、宏、参数、PIVOT 全有了，
   事务、约束、`RETURNING`、`ON CONFLICT` 一个没补 ——
   而且约束那条最坑：**语法照收，一个都不拦**。
4. **配置的作用域和时机都不一样。** DuckDB 连接级（运行时可改、可读回、可 `RESET`）；
   Polars 进程级（环境变量，**启动时定死**）。这一条在「一个进程要跑多个不同配置的查询」时最要命 ——
   DuckDB 开两个连接就行，Polars 只能起两个进程。

**实务建议**：

- 造序列、拆数组、读文件 → DuckDB 写成 `FROM range(...)` 一行；
  Polars 侧写成表达式，注意它不能出现在 FROM 位置；
- 要写 SQL 逻辑 → DuckDB 侧是完整方言；Polars 侧的 `pl.sql()` 只当「跑个 SELECT」用，别指望它有 catalog；
  真要用 Polars 的 SQL，**自己攥着一个 `SQLContext`**，别用全局入口；
- 要改表 → DuckDB 侧的事。Polars 2.2 的 DML 能跑，但**它不替你把关任何一条约束**；
- 要按连接调参 → DuckDB 的 `SET`；Polars 侧只能改环境变量**并重启进程** —— 这条要写进部署脚本里。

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

## 类型系统全景对照

`uv run python src/type_demo.py`。别的 demo 都在比「同一件事谁更快」，
这个比的是更靠下的东西：**你往 DuckDB 里塞的每一个值，能不能原样落到 Polars 里**（反过来也一样）。

三个层次：类型全集 → Parquet 往返会不会变型 → 隐式转换规则。
表里的每一个类型名都是**跑出来的**（DuckDB 的清单来自 `duckdb_types()`，Polars 的来自 `pl.datatypes`，
parquet 的物理类型和逻辑标注来自 pyarrow 读出来的 schema），不是抄文档。

### 1. 两边各有哪些类型

DuckDB **41** 个逻辑类型，Polars **30** 个具体 dtype。

「宽度阶梯」是对得上的：

```
DuckDB  TINYINT / SMALLINT / INTEGER / BIGINT / HUGEINT
Polars  Int8    / Int16    / Int32    / Int64    / Int128
DuckDB  UTINYINT / USMALLINT / UINTEGER / UBIGINT / UHUGEINT
Polars  UInt8    / UInt16    / UInt32   / UInt64   / UInt128
```

差口气的地方集中在**高级类型**：DuckDB 的 UUID / BIT / GEOMETRY / VARIANT / BIGNUM，
Polars 一个对应物都没有（ENUM 有个近似物，但排序规则不一样，见下面那节）。
逐一对位的总表里统计下来是：**对位 24 个，近似 6 个，没有对位 8 个**。

### 2. Parquet 往返会变型

同一张表，DuckDB 写成 parquet，然后两边各自读回来（「DuckDB 读回」是自问自答，
「Polars 读回」才是互操作的真相）：

| DuckDB 原类型 | parquet 物理类型 | parquet 逻辑标注 | DuckDB 读回 | Polars 读回 | 判定 |
| --- | --- | --- | --- | --- | --- |
| TINYINT | INT32 | `Int(8,true)` | TINYINT | Int8 | ✅ 对位 |
| BIGINT | INT64 | `Int(64,true)` | BIGINT | Int64 | ✅ 对位 |
| UTINYINT | INT32 | `Int(8,false)` | UTINYINT | UInt8 | ✅ 对位 |
| **HUGEINT** | DOUBLE | — | DOUBLE | Float64 | ❌ 断了 |
| **UHUGEINT** | DOUBLE | — | DOUBLE | Float64 | ❌ 断了 |
| DECIMAL(18,2) | INT64 | `Decimal(18,2)` | DECIMAL(18,2) | Decimal(18,2) | ✅ 对位 |
| DECIMAL(38,0) | FIXED_LEN_BYTE_ARRAY | `Decimal(38,0)` | DECIMAL(38,0) | Decimal(38,0) | ✅ 对位 |
| VARCHAR | BYTE_ARRAY | `String` | VARCHAR | String | ✅ 对位 |
| BLOB | BYTE_ARRAY | — | BLOB | Binary | ✅ 对位 |
| **UUID** | FIXED_LEN_BYTE_ARRAY | `UUID` | UUID | **Binary** | ❌ 断了 |
| **ENUM** | BYTE_ARRAY | `String` | **VARCHAR** | String | ❌ 断了 |
| **BIT** | BYTE_ARRAY | `String` | **VARCHAR** | String | ❌ 断了 |
| DATE | INT32 | `Date` | DATE | Date | ✅ 对位 |
| TIME | INT64 | `Time(us)` | TIME | Time | ✅ 对位 |
| TIMESTAMP | INT64 | `Timestamp(us)` | TIMESTAMP | Datetime(us) | ✅ 对位 |
| TIMESTAMPTZ | INT64 | `Timestamp(us,UTC)` | TIMESTAMPTZ | Datetime(us,UTC) | ✅ 对位 |
| BOOLEAN | BOOLEAN | — | BOOLEAN | Boolean | ✅ 对位 |

（demo 的输出里有完整的 24 行，这里只列有代表性的 17 个。）

**Parquet 往返的主要坑不是「类型没了」，是「类型悄悄变了」。**

- **HUGEINT / UHUGEINT** —— parquet 没有 128 位整数这个位置，DuckDB 只能落成 DOUBLE，
  **精度在落盘那一刻就没了**。实测：`123456789012345678901234567890` 落盘再读回来，
  回到整数域一算是差了 **1,023,514,970,834**。注意在浮点域里比是「相等」的
  —— 两个值都变成同一个 double，只有回到整数域才看得出差了多少。这正是它危险的地方。
  头朝另一头：Polars 的 Int128 写进 parquet，**DuckDB 读回来是 BLOB**（16 字节，值对、类型不对）。
- **UUID** —— parquet 用 16 字节定长 + `UUID` 标注存，DuckDB 认得，Polars 读成**裸字节**（值能还原，类型语义没有）。
- **ENUM** —— parquet 不存枚举定义，只存字符串，**DuckDB 自己也读不回来**。
- **BIT** —— 位串没有 parquet 类型，退化成字符串。

**INTERVAL 是硬伤**：DuckDB 的 interval parquet（FIXED_LEN_BYTE_ARRAY + `Interval` 标注）
Polars **整个文件都读不了** —— 报的是 `PanicException`（Rust 层的 unwrap 失败），
`except BaseException` 能接住，但这不是「读不出这一列」，是**这个文件读不了**。
绕法：读之前先把 interval 列转成字符串或秒数。

顺带一个好消息：Polars 读 DuckDB 的 parquet 时，**列名、列序、值的类型都保住了**
（TINYINT 读回来还是 Int8，不是 Int32）—— 这靠的是 parquet 的 `Int(bitWidth=8)` 逻辑标注，不是靠猜。

### 3. 隐式转换规则

同一句表达式，两边给不给同一个答案：

| 表达式 | DuckDB | Polars |
| --- | --- | --- |
| `'1' = 1`（字符串跟数字比） | True | True |
| `'1' + 1`（字符串加数字） | ❌ BinderException | ❌ TypeError |
| `1 \|\| 'x'`（数字拼字符串） | `1x` | `1x`（`pl.concat_str`） |
| `CAST('123abc' AS INTEGER)`（严格） | ❌ ConversionException | ❌ InvalidOperationError |
| `TRY_CAST('123abc' AS INTEGER)`（宽松） | None | None |
| `true` 转成整数 | 1 | 1 |
| `DECIMAL(18,2) + DOUBLE` | 2.23 | 2.23 |
| `DECIMAL(38,0)` 乘 10 溢出 | ❌ OutOfRangeException | ❌ ComputeError |

读法：

- **比较两边一致**：`'1' = 1` 两边都给 True（都做隐式转换）。
- **算术两边一致地拒绝**：`'1' + 1` 两边都报错 —— 这一条最重要：两边都不会给你一个「看起来对」的结果。
- **转数值的严格程度其实是对齐的**：严格模式两边都报错，宽松模式两边都给空。
  真正的差别只在**异常类型**（`ConversionException` vs `InvalidOperationError`）—— 按类型 catch 的代码要改。
- **DECIMAL + DOUBLE**：两边都提升到浮点（2.23）。金额场景里这一步就把精确性丢了 —— 两边一样，但一样地危险。

→ **跨引擎搬数据，Parquet 只保证「值」不保证「类型」**：能带过去的只有 parquet 的逻辑标注
（`Int(bitWidth)` / `Decimal` / `UUID` / `Date`…），没标注的列到了对面就是猜的。
**128 位整数、UUID、枚举这三个是最容易在迁移中静默变形的**，真要传，落成字符串或 `Decimal(38,0)` 最稳。

## ENUM / Categorical：三种枚举，三种脾气

`uv run python src/enum_demo.py`。三个东西长得像，脾气完全不一样：

| | DuckDB `ENUM` | Polars `Enum` | Polars `Categorical` |
| --- | --- | --- | --- |
| 值域 | **写死在类型里** | **写死在类别表里** | **跟着数据走**，来什么收什么 |
| 未知值 | 报错 | 报错 | **默默多一个类别** |
| 排序 | **物理码**（声明顺序） | **物理码**（声明顺序） | **字典序** |
| 转整数 | **没有直接办法** | `.cat.physical()` | `.cat.physical()` |

### 1. 排序 —— 最大的坑

数据 `['b', 'a', 'c']`，**声明顺序故意 ≠ 字典序**（只有这样才能把「按物理码排」和「按字符串排」区分开）：

| 怎么排 | 结果 |
| --- | --- |
| DuckDB `ORDER BY e`（ENUM） | `['b', 'a', 'c']` |
| DuckDB `ORDER BY e::VARCHAR`（按字符串） | `['a', 'b', 'c']` |
| Polars `Enum.sort()` | `['b', 'a', 'c']` |
| Polars `Categorical.sort()` | `['a', 'b', 'c']` |

→ **DuckDB 的 ENUM 和 Polars 的 Enum 排序结果一样**（都是物理码序），
而 **Polars 的 Categorical 跟它们都不一样**（字典序）。
迁移的时候按「名字像的」对，掉坑里 —— DuckDB ENUM ↔ Polars Enum 是一对，
DuckDB ENUM ↔ Polars Categorical **不是**。

实践上的后果：用 ENUM 存「状态」「等级」这类**有业务顺序**的值（低 → 中 → 高），
得**故意把声明顺序写成业务顺序**；同一批数据在 DuckDB（ENUM）和 Polars（Categorical）里排出来顺序不同，
`LIMIT` 还会因此取到**不同的行**。

### 2. cast 不对等

DuckDB 的 ENUM **没法直接转成整数** —— `e::INTEGER` 报的是「Could not convert string 'b' to INT32」，
它想按字符串转，不是按物理码转。能拿到的只有 `e::VARCHAR` 和 `enum_range(...)`，
想要物理码得自己绕 `list_position(enum_range(...), e)`。
Polars 侧一行 `.cat.physical()` 就给。

反过来有个更实用的差别：**报错的含义不一样**。Polars 的 `cast(pl.Int32)` 直接报错并提示你用 `.cat.physical()`，
DuckDB 的 `::INTEGER` 报的是「转不了这个字符串」—— 排查时容易看岔。

### 3. 未知值：报错、报错、还是默默多一个类别

往枚举里塞一个不在名单里的值（比如 `'z'`）：

| | 结果 |
| --- | --- |
| DuckDB ENUM | ❌ ConversionException（3 行，没插进去） |
| Polars Enum | ❌ InvalidOperationError |
| Polars Categorical | ✅ `['a', 'z']` —— **默默收下**，给 `'z'` 编了个新物理码 **1** |

Categorical 这一条最危险：值看着没丢，但**类别列表变了**。
如果你按物理码 join（或者把码存成整数列），新类别会跟老类别对不上。

### 4. 物理码是「字符串缓存里的序号」，不是字符串的身份

这是最隐蔽的一层。在一个新进程里按顺序 cast（每一步都留着上一步的对象）：

```
['b','a','c'] → 码 [0, 1, 2]   （b=0, a=1, c=2）
['b']         → 码 [0]         （'b' 已经在缓存里了，位置不变）
['z']         → 码 [3]         （新字符串，接在缓存后面）
['c','b','a'] → 码 [2, 0, 1]   （**不是** [0, 1, 2]！'b' 早就占着 0，'a' 占着 1）
```

同一个进程里，上一批对象被回收之后：`['b','a','c']` 拿到 `[0, 1, 2]`，
再 cast `['z']` 拿到 `[0]` —— **从 0 重新开始**。

最后看跨进程 —— 同一个 `'z'`，两个进程给两个码：

```
进程甲（只见过 z）        → [0]
进程乙（见过 a, b, c, z） → [0, 1, 2, 3]
```

→ **物理码只在「同一个进程、同一个缓存还活着」的时候有意义。**
跨进程、跨文件就不能直接用了 —— 把物理码存进数据库当主键，等于存了一串随机数。

### 5. 往返：Polars 自己保得住，跨引擎保不住

Polars 自己写的文件，自己读回来 —— **保住了**，连物理码都保住了（写出去 `[0, 1, 2]` → 读回来 `[0, 1, 2]`）：

```
parquet 读回 → Schema({'e': Enum(categories=['b', 'a', 'c']), 'c': Categorical})
Arrow IPC 读回 → Schema({'e': Enum(categories=['b', 'a', 'c']), 'c': Categorical})
```

靠的是 Arrow 的字段元数据：`_PL_ENUM_VALUES2` / `_PL_CATEGORICAL2`。
所以「Arrow 往返掉成普通 String」这个说法**在 Polars 2.2 上不成立** ——
只要 Arrow 的字段元数据一起走，Enum 和 Categorical 都活得好好的。

但**跨引擎就不行了**：DuckDB 读 Polars 的 parquet，类型 → `['VARCHAR', 'VARCHAR']`，
**枚举定义整个没了**。DuckDB 自己写的 ENUM 也一样（写 parquet 时就变成 VARCHAR 了，
读回来是 VARCHAR，连自己都不认识自己的枚举了）。

DuckDB 自己的 `.duckdb` 文件里 → `ENUM('b', 'a', 'c')`（枚举定义还在）。

→ **ENUM 只在 DuckDB 自己的数据库文件里保得住。** 一旦落成 parquet（或者交给别的引擎），
它就是个普通字符串 —— 枚举的价值（值域约束 + 排序规则）全没了。

## BLOB / 二进制：字节、编码、base64

`uv run python src/blob_demo.py`。DuckDB 把 VARCHAR 和 BLOB 分得很开，
Polars 侧是 `String` 和 `Binary` 两个 dtype —— 两边都叫「二进制」，但**默认行为不一样**。

### 1. BLOB 字面量的 `\x` 陷阱

DuckDB 的 BLOB 字面量写成 `'\xDEADBEEF'::BLOB`。直觉上它应该是 4 个字节（DE AD BE EF）。**不是。**

```
值       = b'\xdeADBEEF'
字节数   = 7
hex      = DE414442454546
```

**7 个字节。** 原因是 DuckDB 的转义规则：`\x` 后面只跟**两个**十六进制位。
所以 `\xDE` 变成了 1 个字节 0xDE，剩下 `ADBEEF` 是 6 个普通 ASCII 字符
（hex 里 `41 44 42 45 45 46` 就是 `'ADBEEF'`）。
要 4 个字节得把每个字节都写全：`'\xDE\xAD\xBE\xEF'::BLOB` → 4 字节。

→ **别拿 `hex()` 的输出长度去推字节数，反过来也一样。** 靠谱的办法是 `octet_length()`。

### 2. 四个编解码函数，别搞混

| 函数 | 干什么 | 结果 |
| --- | --- | --- |
| `encode(VARCHAR) → BLOB` | **UTF-8 编码** | `b'\xe4\xb8\xad\xe6\x96\x87'` |
| `decode(BLOB) → VARCHAR` | **UTF-8 解码** | `中` |
| `base64(BLOB)` / `to_base64(BLOB)` | base64 编码 | `aGVsbG8=` |
| `from_base64(VARCHAR)` | base64 解码 | `b'hello'` |
| `hex(BLOB)` | 十六进制（**大写**） | `00FF` |
| `unhex(VARCHAR)` / `from_hex(VARCHAR)` | 十六进制解码 | `b'\x00\xff'` |

**最大的坑：`encode` / `decode` 在 DuckDB 里是 UTF-8 编解码，不是 base64。**
别的系统（Python 的 `base64.b64decode`、Java 的 `Base64`、PostgreSQL 的 `decode(x, 'base64)`）
里 `decode` 经常指 base64 解码 —— 在 DuckDB 里 `decode('aGVsbG8=')` 返回的是**原样的字符串** `'aGVsbG8='`，
要 base64 解码得用 `from_base64()`。

Polars 的 base64 在 **`.bin` 命名空间**里（不在 `.str` 里），两点要注意：

```python
pl.Series([b"abc", b"\x00\xff"]).bin.encode("base64")   # ['YWJj', 'AP8=']
pl.Series([b"abc", b"\x00\xff"]).bin.encode("hex")       # ['616263', '00ff']
pl.Series(["aGVsbG8="]).cast(pl.Binary).bin.decode("base64")   # [b'hello']  ← 必须先 cast
```

1. **`.bin.decode()` 只吃 Binary 输入** —— base64 文本得先 cast 成 Binary，直接调会报 `SchemaError`。
2. **hex 大小写相反**：Polars 给**小写**，DuckDB 给**大写**（`00ff` vs `00FF`）。

base64 的**内容**两边倒是一致的（`AP8=`，跟 Python 标准库也对得上）。
另外 base64 里的 `=` 补位符在 URL 里要换成 `%3D` —— 两边都没有内置的 URL-safe base64。

### 3. VARCHAR ↔ BLOB 的 cast 是**另一套语义**

DuckDB 里 **cast 和 encode/decode 是两条不同的通道**。cast 那条通道实测下来是：
**只吃 ASCII，而且把 `\xNN` 当转义解开**。

| 表达式 | 结果 |
| --- | --- |
| `'abc'::VARCHAR::BLOB` | `b'abc'` |
| `'\x41'::VARCHAR::BLOB` | `b'A'`（**1 个字节**，不是 4 个字符 `\x41`） |
| `'中文'::VARCHAR::BLOB` | ❌ ConversionException（Invalid byte encountered） |
| `'a\nb'::VARCHAR::BLOB` | ❌ ConversionException（Invalid hex escape code） |
| `'\xFF'::BLOB::VARCHAR` | `\xFF`（**4 个字符**） |
| `'\xE4\xB8\xAD'::BLOB::VARCHAR` | `\xE4\xB8\xAD`（转义，不是 UTF-8 解码） |

所以 `length(blob::VARCHAR)` **不等于** `octet_length(blob)`：
`length('\xFF'::BLOB::VARCHAR)` = **4**，`octet_length('\xFF'::BLOB)` = **1**。
真要 UTF-8 解码，用 `decode(blob)`。

**Polars 这边完全不一样：Binary → String 是硬解，非法 UTF-8 直接报错。**

```
Binary([b'abc', b'\x00\xff']).cast(pl.String)               → ❌ ComputeError: invalid utf8
Binary([b'abc', b'\x00\xff']).cast(pl.String, strict=False) → ❌ ComputeError: invalid utf8
```

`strict=False` 也救不了。DuckDB 那边同样的字节是**转义**成 `'\x00\xff'`、不报错 ——
**同一个坏字节，一边当错误处理，一边当数据处理**，迁过去很容易对不上。
Polars 侧真要转，得自己写 `b.decode('utf-8', errors='replace')`。

### 4. 长度、比较、排序：量的不是同一件事

- **长度**：DuckDB **没有** `length(BLOB)`，只有 `octet_length(BLOB)`（字节数）；
  `length()` 是字符数（`length('中文')` = 2）。
  Polars 那边 `.str.len_bytes()` 只吃 String，Binary 得用 `.bin.size()`。
- **比较**：BLOB 按**字节**比，VARCHAR 按字符比。
  注意 `'\xFF'::BLOB = '\xFF'` 是 **True** —— VARCHAR 那边的 `\xFF` 是 4 个字符，
  转成 BLOB 时又被解成 1 个字节 0xFF。这条链路一路都在解转义，别当成「取字节」。
- **排序**：两边都是**字节序**，这一条是对齐的
  （`ORDER BY` → `[b'\x01', b'A', b'B']`，Polars `.sort()` → 同）。
- **工具函数覆盖范围不一样**：DuckDB 的 BLOB 上**没有** `contains` / `substring`
  （都得 `BinderException`），得先 `to_base64()` 或 `hex()` 落到 VARCHAR 上再处理；
  Polars 的 `.bin` 命名空间里 `size` / `contains` / `get` / `slice` 全都有。
  → **二进制处理的活写在 Polars 侧更顺**，DuckDB 那边得自己绕一圈。

### 5. 往返：两边都保得住二进制

**二进制这一环是整个 demo 里对齐得最好的** —— 值和类型语义都保得住，只有类型名不一样。

DuckDB 写的 BLOB 列，Polars 读回来是 `Binary`（值对，类型名不一样）。
parquet 的物理类型值得看一眼：

```
列 b: physical=BYTE_ARRAY, logical=None
列 s: physical=BYTE_ARRAY, logical=String
```

**VARCHAR 和 BLOB 在 parquet 里是同一个物理类型（BYTE_ARRAY）**，区别只在 logical annotation 上：
VARCHAR 带 `String`，BLOB **什么都不带**。DuckDB 读回来靠这个 annotation 还原成 BLOB 还是 VARCHAR；
别的引擎（比如 Polars）不看 annotation —— 它一律读成 `Binary`。

## UUID：原生类型 vs 自己模拟

`uv run python src/uuid_demo.py`。DuckDB 有**原生 UUID 类型**，Polars **没有 UUID dtype**
（30 个 dtype 里一个都没有）。

### 1. DuckDB 侧：原生类型

```
typeof(gen_random_uuid()) = UUID
```

**四个生成函数**（实测都存在）：`gen_random_uuid()` / `uuid()` / `uuidv4()`（版本 4）
和 `uuidv7()`（版本 7）。`uuid_extract_version()` 能把版本号抠出来 ——
这是**类型层面**的信息，字符串模拟（Polars 侧）得自己解析文本。

宽度固定 **16 字节**（转成 VARCHAR 是 36 个字符）。排序可用，按**字节**（大端十六进制）排。
当主键也行 —— 插重复的会被 `ConstraintException` 挡下来。

### 2. Polars 侧：三种模拟方式

| 模拟方式 | 存什么 | 代价 |
| --- | --- | --- |
| String | 36 字符文本 | 能直接看、直接 join；但占内存，而且**大小写敏感** |
| UInt128 | 128 位整数 | 排序跟字节序一致；但转回文本只剩十进制数，横杠得自己拼 |
| Binary | 16 字节原始字节 | 最省内存、排序也对；但没法直接看 |

实测内存（1,000 行，`DataFrame.estimated_size()`）：

| 形态 | 字节数 | 每行 |
| --- | --- | --- |
| String | 36,000 | **36.0 字节/行** |
| Binary | 16,000 | 16.0 字节/行 |
| UInt128 | 16,000 | 16.0 字节/行 |

→ **String 是 Binary 的 2.25 倍** —— UUID 列多的时候差别很显眼。

UInt128 还有一个代价：**转回去就不是 UUID 了** ——
`UInt128.cast(pl.String)` → `113059749145936325402354257176981405696`（十进制数，横杠没了）。

Polars **没有生成 UUID 的函数**（`dir(pl)` 里带 uuid 的：`[]`），只能走 Python 标准库；
要批量的话得自己写 `pl.Series([str(uuid.uuid4()) for _ in range(n)])` —— Python 循环，比 DuckDB 慢得多。

### 3. 最大的坑：大小写

同一个 UUID，两种写法：

```
550e8400-e29b-41d4-a716-446655440000
550E8400-E29B-41D4-A716-446655440000
```

**DuckDB 的 UUID 类型把它们认成同一个值**（`::UUID = ::UUID` → True），
但 DuckDB 的 `::VARCHAR` **保留输入时的大小写**（值是同一个，文本长得不一样）。

于是有了这个差别：

| | 结果 |
| --- | --- |
| DuckDB `count(DISTINCT x::UUID)` | **1** |
| DuckDB `count(DISTINCT x::VARCHAR)` | **2** |
| Polars String 的 `n_unique()` | **2** |

→ **同一个 UUID，Polars 侧算成两条记录。** 后果不是「多了一行」这么轻：

- `unique()` / `distinct()` 去不掉重 —— 主键列会出现重复值。
- `group_by(uuid)` 会拆成两个组，每组一半。
- `join` 会**多出一行**（一对多），行数对不上。

**规矩：UUID 一进系统就统一成小写。** DuckDB 那边靠 UUID 类型兜着（大小写两种写法都认），
Polars 那边得自己 `str.to_lowercase()` —— 或者干脆用 **Binary 模拟**，16 个字节没有大小写这回事。

### 4. 排序：一致，但只有 v7 有时间序

同一批 1000 个 UUID，四种排法**完全一致**（DuckDB UUID 序 == Polars String / Binary / UInt128 序）——
排序这件事不是问题（前提是 UUID 文本是规范的小写）。

`uuidv7()` 的前 48 位是**毫秒时间戳**，所以按 UUID 排 ≈ 按创建时间排。实测：

```
连着生成 300 个 uuidv7，全落在同一个毫秒里  →  这个毫秒内排序 == 生成顺序？ False（同毫秒内是随机的）
每个之间 sleep 3 ms                            →  生成顺序 == 排序结果？ True
```

（这两行跟机器速度有关 —— 机器一慢，300 个 uuidv7 就跨到好几个毫秒去了。
demo 每次都现场打印这两个 True/False，上面是本机这次的结果。）

→ `uuidv4()` 是随机的 —— 按它排序跟时间无关，B+ 树索引会一直裂；
`uuidv7()` 前缀带时间 —— 索引不裂。**主键用 UUID 的话优先选 v7。**

### 5. 往返：路径是通的

```
DuckDB 写 parquet → 列 id: physical=FIXED_LEN_BYTE_ARRAY, logical=UUID
                    Polars 的 dtype → Binary（16 字节，值是大端原字节）
Polars 写 parquet → DuckDB 的类型 → BLOB（没有 UUID 的 logical annotation）
                    但 SELECT id::UUID FROM read_parquet(...) → 550e8400-e29b-41d4-a716-446655440000
```

→ **迁移的路径是通的**：Polars 侧存 `Binary(16)` → parquet → DuckDB 读成 BLOB → 补一次 `::UUID`。
反过来 DuckDB 写 UUID → Polars 拿 Binary(16)，要变回文本得自己拼横杠
（16 个字节不是合法的 UTF-8，`b.decode('utf-8')` 直接报错 —— 只能走 hex 这一条路）。

### 6. cast 和约束

| 表达式 | 结果 |
| --- | --- |
| `uuid::VARCHAR` | `550e8400-e29b-41d4-a716-446655440000` |
| `uuid::BLOB` | `b'U\x0e\x84\x00\xe2\x9bA\xd4\xa7\x16DfUD\x00\x00'` |
| `varchar::UUID` | `550e8400-e29b-41d4-a716-446655440000` |
| `uuid::BIGINT` / `uuid::HUGEINT` | ❌ ConversionException（**Unimplemented type for cast**） |

**UUID 转不了整数** —— 128 位塞不进 64 位。
（Polars 那边用 UInt128 模拟的话**能**存下这 128 位 —— 这是模拟方案唯一比原生的强的地方，
但也只是「存得下」，别指望它有 UUID 那种类型约束。）

约束方面：UUID 主键插重复 → `ConstraintException`；Polars 那边**没有主键约束**，
唯一性得自己保证（`is_duplicated()` 查一遍）。

### 7. 落地建议

| 场景 | 选谁 | 理由 |
| --- | --- | --- |
| DuckDB 内部的主键 | UUID 类型 + `uuidv7()` | 有类型约束、能排序、索引不裂（v7） |
| Polars 侧存 ID 列 | **Binary(16)** | 最省内存，排序跟 DuckDB 一致，没有大小写问题 |
| 要给人和别的系统看 | String（**小写**） | 能直接读；必须统一小写，否则同一个 UUID 算两个 |
| 要能跟 DuckDB 对账 | 两边都存小写文本 | DuckDB 侧 `::UUID` 贴回去，Polars 侧 `str.lower()` |

## 量词与相关子查询：SQL 的一等公民

`uv run python src/quantifier_demo.py`。这一节讲四件 DuckDB 有、Polars 没有的东西：
**量词**（`= ANY` / `> ALL`）、**相关标量子查询**、**LATERAL**、**CROSS JOIN UNNEST**。

前两件有「凑得出来的写法」（只是要自己维护三值逻辑），后两件 Polars 侧连语法都没有 ——
但也不是完全没法写。这一节最后有六种写法的代价对比。

### 1. 量词：六个形式，一张三值逻辑的真值表

DuckDB 支持六个量词（实测都能用）：

```sql
x = ANY  (S)   -- 存在 s ∈ S，使 x = s
x <> ANY (S)   -- 存在 s ∈ S，使 x <> s
x = ALL  (S)   -- 对每个 s ∈ S，都有 x = s
x <> ALL (S)   -- 对每个 s ∈ S，都有 x <> s
x > ALL  (S)   -- 对每个 s ∈ S，都有 x > s
x < ANY  (S)   -- 存在 s ∈ S，使 x < s
```

外层 `t`：x = 1, 2, 3, 5, NULL；内层 `s`：v = 2, NULL —— 那个 NULL 是本节的主角：

| 量词 | x=1 | x=2 | x=3 | x=5 | x=NULL |
| --- | --- | --- | --- | --- | --- |
| `x = ANY (s)` | NULL | TRUE | NULL | NULL | NULL |
| `x <> ANY (s)` | TRUE | NULL | TRUE | TRUE | NULL |
| `x = ALL (s)` | FALSE | NULL | FALSE | FALSE | NULL |
| `x <> ALL (s)` | NULL | FALSE | NULL | NULL | NULL |
| `x > ALL (s)` | FALSE | FALSE | NULL | NULL | NULL |
| `x < ANY (s)` | TRUE | NULL | NULL | NULL | NULL |

读这张表：

- **命中就是 TRUE**：x=2 时 `x = ANY(s)` 是 TRUE（2 命中了），哪怕 s 里还有一个 NULL —— ANY 是「有一个成立就算成立」。
- **没命中就是 NULL**：x=1、3、5 的 `= ANY` 全是 NULL —— 「1 = 2」是 FALSE、「1 = NULL」是 UNKNOWN，ANY(FALSE, UNKNOWN) 还是 UNKNOWN。
- **ALL 比 ANY 更容易变成 NULL**：`x = ALL(s)` 只有 x=2 那行是 TRUE，其余全是 NULL —— 只要 s 里有 NULL，ALL 就塌成 UNKNOWN。

空集上的量词（SQL 标准的规定，不是 DuckDB 的怪癖）：

```
1 = ANY(∅)       -> FALSE
1 = ALL(∅)       -> TRUE
1 > ALL(∅)       -> TRUE
1 > ANY(∅)       -> FALSE
NULL > ALL(∅)    -> TRUE
```

→ ANY 在空集上是 FALSE，ALL 在空集上是 TRUE；连 `NULL > ALL(∅)` 都是 TRUE —— 空集上的全称量词根本不看比较本身。

**量词除了吃子查询，还能吃数组 —— 这里 2.0.1 跟 2.0.0 不一样**：

| 写法 | 2.0.0 | 2.0.1 |
| --- | --- | --- |
| `2 = ANY(ARRAY[1,2,3])` | TRUE | TRUE |
| `2 = ALL(ARRAY[2,2])` | TRUE | TRUE |
| `2 = ANY(ARRAY(SELECT …))` | ❌ `Binder Error` | TRUE |
| `2 = ALL(ARRAY(SELECT …))` | ❌ `Binder Error` | TRUE |
| `2 = ANY(ARRAY(SELECT …))`（含 NULL） | ❌ | NULL（UNKNOWN） |

→ **数组字面量 `ARRAY[…]` 两版都能用；`ARRAY(SELECT …)` 只有 2.0.1 能用**
（2.0.0 的报错是 `Cannot compare values of type INTEGER_LITERAL and BIGINT[] in IN/ANY/ALL clause`）。
→ 带 NULL 那个给 NULL，跟子查询形式一个口径 —— **三值逻辑对数组和子查询一视同仁**。

### 2. Polars 的 `is_in` 只回答「在不在」，不回答 UNKNOWN

| x | DuckDB `= ANY` | Polars `is_in` |
| --- | --- | --- |
| 1 | NULL | FALSE |
| 2 | TRUE | TRUE |
| 3 | NULL | FALSE |
| 5 | NULL | FALSE |
| NULL | NULL | NULL |

`<> ALL` 那一侧同样对不上：

| x | DuckDB `<> ALL` | Polars `~is_in` |
| --- | --- | --- |
| 1 | NULL | TRUE |
| 2 | FALSE | FALSE |
| 3 | NULL | TRUE |
| 5 | NULL | TRUE |
| NULL | NULL | NULL |

这不是「Polars 少了个功能」，是**两个引擎的答案模型不一样**：

- DuckDB 走 SQL 标准的三值逻辑：TRUE / FALSE / **UNKNOWN**。
- Polars 的 `is_in` 是**两值**的：它只问「在不在」，探针是 NULL 时给 NULL，**子集里有 NULL 一概不影响** —— 它把 UNKNOWN 直接压成了 FALSE。

后果很具体：`WHERE x = ANY(s)` 在 DuckDB 里会滤掉那些 UNKNOWN 行，在 Polars 里 `filter(is_in(...))` 也会滤掉 FALSE 行 —— 这一处碰巧一样；
但一旦这个判定进了 `SELECT` 列表（要的是布尔列，不是筛行），两边给的列就**逐行不同**。

→ **迁移规则**：量词判定如果要留在结果里，DuckDB 侧先 `COALESCE(x = ANY(s), FALSE)` 把它压成两值，两边才对得上；要保留 UNKNOWN 就得自己维护三值（见下一节）。

### 3. 「改写成 max/min」这个流传很广的做法是有坑的

常见的迁移建议：

```sql
x > ALL(子查询)  ⟶  x > (SELECT max(v) FROM 子查询)
x = ALL(子查询)  ⟶  x = min(v) AND x = max(v)
x = ANY(子查询)  ⟶  x IN (子查询)
```

这三条**只在子查询没有 NULL、且非空时成立**。带一个 NULL 就全塌：

| 场景 | DuckDB | Polars 直译 | 对不对 |
| --- | --- | --- | --- |
| `x > ALL(s)`，x = 3 | NULL | TRUE | ❌ |
| `x = ALL(s)`，x = 2 | NULL | TRUE | ❌ |
| `x = ANY(s)`，x = 1 | NULL | FALSE | ❌ |

三个错法各有各的错法：

- `x > ALL` 直译成 `x > max()`：max **忽略 NULL**，所以 s=(2,NULL) 时 max=2，`3 > 2` 是 TRUE —— 而 DuckDB 的答案是 UNKNOWN（因为 `3 > NULL` 是 UNKNOWN）。**一个确定答案换掉了一个 UNKNOWN**，两边从此对不上。
- `x = ALL` 直译成 `x = min() AND x = max()`：s=(2,NULL) 时 min=max=2，`2 = 2 AND 2 = 2` 是 TRUE —— 而 DuckDB 的 `2 = ALL((2,NULL))` 是 UNKNOWN。
- `x = ANY` 直译成 `is_in`：把 UNKNOWN 压成了 FALSE（上一节已经见过）。

空集时又错一次 —— `ALL` 在空集上是 TRUE，`max(∅)` 是 NULL：

```
DuckDB  1 > ALL(∅)                 -> TRUE
Polars  1 > max(∅)（max = None）    -> NULL   ❌
```

那怎么改才对？先补一条 SQL 三值逻辑的规矩：**AND 里面 FALSE 支配 UNKNOWN** —— FALSE ∧ UNKNOWN = FALSE。所以 `x > ALL(S)` 的答案是：

```
存在非 NULL 的 s ≥ x        → FALSE（有一个比较是 FALSE，整句就 FALSE）
S 为空                      → TRUE（空集上的全称量词恒真）
S 里有 NULL（且没人 ≥ x）   → UNKNOWN
否则                        → TRUE
```

注意第二条：**「有 NULL 就一定是 UNKNOWN」是错的** —— 如果同时还有一个 s ≥ x 让比较变成了 FALSE，结果是 FALSE，不是 UNKNOWN。上面 `x > ALL(s)，x = 1` 那行 DuckDB 给的就是 FALSE，不是 NULL。

Polars 侧照着写（demo 里是 `pol_gt_all`）：

```python
pl.when(x.is_null())          .then(None)              # x 是 NULL → NULL
    .when(x <= 非NULL的最大值)  .then(False)             # 有人 ≥ x → FALSE
    .when(S 里有 NULL)        .then(None)              # 否则 UNKNOWN
    .otherwise()              .then(True)              # 否则 TRUE
```

用正确改写再对一次账（左边 DuckDB，右边 Polars）：

| 量词 | 结果 |
| --- | --- |
| `x = ANY(s)` | ✅ 逐行一致（NULL / TRUE / NULL / NULL / NULL） |
| `x > ALL(s)` | ✅ 逐行一致（FALSE / FALSE / NULL / NULL / NULL） |

干净子集（没有 NULL）时，粗改写是对的：s=(2,4) 时 DuckDB `x > ALL` ↔ Polars `x > 4` ✅ 逐行一致。

→ 所以「max/min 改写」不是错的，是**有前提的**：前提是子查询不带 NULL 且非空。迁移前先确认这两条。

### 4. 相关标量子查询：优化器会把它改写成 join

不相关的标量子查询（每个外层行都拿到同一个值）在 DuckDB 里只算一次，Polars 侧就是 `s["v"].max()` 广播成标量。

**相关**标量子查询（内层引用外层的 x，每行结果不同）：

```sql
SELECT x, (SELECT max(v) FROM s WHERE s.v < t.x) AS m FROM t ORDER BY x NULLS LAST
```

结果：x=1 → NULL，x=2 → NULL，x=3 → 2，x=5 → 2，x=NULL → NULL。

这条 SQL 在 DuckDB 里**不是**「外层每行跑一次内层」。`EXPLAIN` 出来的计划长这样（节选）：

```
│ CTE Name: __duckdb_delim_18        │
╭─ Nested Loop Join ────────────────╮
│ Join Type: INNER                  │
│ Conditions: v < x                 │
```

→ 优化器把相关标量子查询**改写成了一个 delim join**：① 先建一个 `__duckdb_delim_N` 的 CTE，把外层的取值集合装进去；② 拿它跟内层做一次 Nested Loop Join（条件就是那个相关条件 `v < x`）；③ 再把结果聚合回标量。

所以「相关子查询慢」是个过时经验 —— DuckDB 2.0 把它变成连接了（代价见第 7 节）。

Polars 侧怎么写同一个查询：

- **手工 join**（cross + filter + group_by，再 left join 回外层补 NULL）—— 语义最容易对账，代价是连接本身。对账结果：✅ 5 行 × 2 列全部一致。
- **`join_asof`** —— 如果查的是「不小于 x 的最近一行」，Polars 有专门的函数：x=1 → NULL，x=2 → 2，x=3 → 2，x=5 → 4，x=NULL → NULL。**但边界不一样**：它匹配的是 `v <= x`（含等号），而 DuckDB 那个写的是 `v < x`（不含等号）—— x 正好等于某个 v 时两边对不上，DuckDB 侧写 `s.v <= t.x` 才和 `join_asof` 对齐。

### 5. LATERAL：两种口味，行数完全不同

LATERAL 的意思是「右边这个子查询可以看到左边这一行的值」。它有两种口味：

**① 子查询是聚合（count/max）—— 永远返回一行，外层行不会消失**：

```sql
SELECT t.x, l.c FROM t, LATERAL (SELECT count(*) AS c FROM s WHERE s.v < t.x) l
```

x=1 → 0，x=2 → 0，x=3 → 1，x=5 → 1，x=NULL → **0**（不是 NULL —— `s.v < NULL` 没有一行为真，count 数出来是 0）。

**② 子查询不是聚合 —— 返回 0..N 行，外层行会被丢掉**（像 INNER JOIN）：

```sql
SELECT t.x, l.v FROM t, LATERAL (SELECT s.v FROM s WHERE s.v < t.x) l
```

只有 x=3 → v=2 和 x=5 → v=2 两行 —— **x=1 和 x=2 整个消失了**。这是 LATERAL 最容易吓人的地方：它到底是 LEFT 还是 INNER，取决于子查询返回几行。

Polars 侧：**没有 LATERAL**。三种替代写法，各对应一个场景：

| 写法 | 适合什么 | 代价 |
| --- | --- | --- |
| `join_asof` | 「取不小于/不大于的最近一行」这类形状 | 向量化、无 NULL 语义问题 —— **首选**；但边界是 `<=`，且只能算「最近的一行」 |
| `map_elements` / `map_batches` | 任意逻辑 | LATERAL 的**字面翻译**，代价是每行进一次 Python |
| 手工 join + group_by | 把相关条件拆成普通连接 | 语义最容易对账，代价是连接本身 |

`map_elements` 那版长这样（每行拿 x 去 Python 有序列表里二分一次）：

```python
def lookup(x):
    if x is None:
        return None
    i = bisect.bisect_right(vals, x) - 1
    return vals[i] if i >= 0 else None

df.with_columns(pl.col("x").map_elements(lookup, return_dtype=pl.Int64).alias("m"))
```

→ 注意边界：`bisect_right` 找的是 `v <= x`，要 `v < x` 得用 `bisect_left`。DuckDB 那条写的是 `<`。

对账：LATERAL(count) ↔ cross join + group_by ✅ 5 行 × 2 列全部一致。

### 6. `CROSS JOIN UNNEST` ↔ `explode()`：一个丢行，一个留行

`lists` 表：

| id | tags | other |
| --- | --- | --- |
| 1 | `['a','b']` | `['x','y','z']` |
| 2 | `['c']` | `['w']` |
| 3 | `[]` | `[]` |
| 4 | NULL | NULL |

DuckDB 的 `UNNEST` 在 SELECT 列表里：

```sql
SELECT id, unnest(tags) AS t FROM lists
```

→ id=1 → 'a'，id=1 → 'b'，id=2 → 'c' —— **id=3（空列表）和 id=4（NULL 列表）两行都消失了。**

Polars 的 `df.explode("tags")`：id=1 → 'a'，id=1 → 'b'，id=2 → 'c'，id=4 → NULL
→ id=3（空列表）**同样消失**（两边一致 ✅）；但 id=4（NULL 列表）**留下来了，值是 NULL** —— DuckDB 那边这行没了 ❌

对账：`UNNEST ↔ explode()` ❌ 行数不一致（duckdb=3，polars=4）。
→ 迁移规则：Polars 侧在 explode 前先把 NULL 列表过滤掉 —— `df.filter(pl.col("tags").is_not_null()).explode("tags")`。

顺带两个实测：

- DuckDB 的 SELECT 列表里写**两个** UNNEST，它们是**并排拉链**，不是笛卡尔积：id=1 的 tags 有 2 个、other 有 3 个，**按短的那个补 NULL**，拉成 3 行（不是 6 行）。
- `UNNEST` 也能写在 FROM 里（等价于 CROSS JOIN LATERAL UNNEST），行数跟 SELECT 列表里的一样（空列表 / NULL 列表都丢行）。

**还有一个静默错位的坑**：

```python
df.with_columns(pl.col("tags").explode())   # ❌ 别这么写
```

explode 之后的列本身是 `['a', 'b', 'c', None]`（4 个值），可是**行数还是 4** —— Polars 把新列**按位置**贴回原表，于是 id=2 拿到了 'b'（其实是 id=1 的第二个值）。
**不报错、不警告，只是数据悄悄错位了。** → 展开改变行数时，必须用 `df.explode(...)`（或 `.select(...)`），**绝不能塞进 `with_columns`**。

### 7. 代价：同一个「每行查一次」，六种写法

外层 100,000 行（x = 0..99999），内层 1,000 行（v = 0, 13, 26, …），
任务：每行 x 算出 `max(v) WHERE v <= x` —— 六种写法做的是**同一件事**，
用的也是同一个不等号（`<=`），所以结果逐行相同（下面单独对账）。

| 写法 | 中位数 (ms) | 最快 (ms) |
| --- | --- | --- |
| DuckDB 相关标量子查询 | 268.7 | 265.3 |
| DuckDB LATERAL | 278.3 | 270.5 |
| DuckDB 手工 join + group_by | 1919.7 | 1905.3 |
| Polars cross join + group_by | 1511.6 | 1388.4 |
| Polars `join_asof` | **0.7** | 0.7 |
| Polars `map_elements`（Python 逐行） | 33.5 | 33.2 |

口径：两个 parquet 在计时前已物化（DuckDB 侧是内存表 `big_t` / `big_s`，Polars 侧是内存里的 DataFrame），所以计时**不含读盘**；重复 5 次取中位数，机器是 8 核共享开发机（本次 load1 = 3.0）。
内层表固定 1,000 行 —— 不是偷懒，是因为这个查询的代价主要来自**范围连接**（每行 x 都要看一遍 `v <= x` 的候选），内层越大越接近平方级，两边都会慢得没法看。

结果对账（都是 `max(v) where v <= x`）：`cross join + group_by` / `join_asof` / `map_elements` 三种 Polars 写法 ✅ 100000 行 × 2 列全部一致。

解读：

- **DuckDB 的相关标量子查询并不慢** —— 优化器改写成 delim join 之后，它比「手工把相关条件拆成普通 join」**快 7.2 倍**（1919.7 / 265.3）：拆开写的那条要先物化整个范围连接的结果，再聚合回去。→ 迁移时**别把相关子查询手工拆开**，DuckDB 那边留着原样最好。
- **LATERAL 和相关标量子查询基本同价**（DuckDB 把 LATERAL 也改写成连接了），所以「LATERAL 慢」也是个过时经验。
- **Polars 的 cross join 走的是同一条路**（范围连接），代价是 DuckDB 手写 join 的 **0.79 倍** —— 因为 Polars 不用把结果再聚合回标量；但 **`join_asof` 是另一个算法**：排序归并，线性，所以快了**两个数量级以上**（268.7 / 0.7 ≈ 384 倍）—— 代价是它只能算「最近的一行」，而且匹配的是 `<=`。
- **`map_elements` 是 LATERAL 的字面翻译**，慢在「每行进一次 Python」；但只要你的查找逻辑是「对有序数组二分」，它其实很划算 —— 比 DuckDB 的范围连接快得多。
- → 落到实践：**先看能不能改写成 join_asof / 排序归并**（最省），不行再手工 join + group_by（语义最稳），最后才是逐行进 Python（最灵活、最慢）。

## SQL 语法糖对照：八条糖逐条对账

`uv run python src/sql_sugar_demo.py`。这一节把八条常用语法糖逐条对一遍，
每条都跑一次、逐值对一次账。

**先说结论**：这八条糖**不是能力差距**。八条里有四条是逐行逐列完全对上的，
剩下四条的差别全部来自**默认值**或**空集语义** —— 写上对应的参数就能对上。

### 1. `GROUP BY ALL` —— 键是推出来的，不是写出来的

DuckDB 的 `GROUP BY ALL` 的意思是「按**所有没有被聚合的列**分组」：

```sql
SELECT region, channel, sum(amount) AS total FROM sales GROUP BY ALL
```

只聚合了 amount，所以分组键 = region、channel 两列 —— **不是** (region, channel, amount)。

三个坑：

1. **DuckDB 的 ALL 不是「按所有列」** —— 被聚合的列不参与分组。
2. **NULL 也参与分组**（NULL 自成一组），两边一致。
3. **全 NULL 组的 sum 不一样**：那一组只有一行、而那一行的 amount 是 NULL —— DuckDB 的 `sum` 给 **NULL**，Polars 的 `sum` 给 **0**（语义差异表里的第 21 条）。

对账：`GROUP BY ALL ↔ group_by([...])` ❌ —— 列 `total` 第 3 行 NULL 不一致（None vs 0.0）。
把 NULL 语义补回去（`pl.when(...).then(...).otherwise(None)`）之后：✅ 4 行 × 3 列全部一致。
→ 分组和列序本来就对得上，差的只是那一个全 NULL 组的 sum。

### 2. `ORDER BY ALL` —— 按所有列排，NULL 排在哪儿要另外说

`ORDER BY ALL` 本身两边没有语义差别，**差别在 NULL 的位置**：

| 引擎 | 升序默认 | 降序默认 |
| --- | --- | --- |
| DuckDB | **NULLS LAST** | **NULLS LAST** |
| Polars | **NULLS FIRST** | **NULLS FIRST** |

两个引擎的默认值**正好相反，而且两个方向都相反**。Polars 侧写上 `nulls_last=True` 才和 DuckDB 一致。

对账：`ORDER BY ALL ↔ sort([...], nulls_last=True)` ✅ 5 行 × 3 列全部一致。

### 3. `SELECT * EXCLUDE (...)` —— 去掉几列

Polars 侧是 `drop()`：删掉的列**从结果里消失**，位置自动收紧。

对账：`EXCLUDE ↔ drop()` ✅ 5 行 × 2 列全部一致 —— **包括列的顺序**（剩下的列保持原来的相对顺序）。

### 4. `SELECT * REPLACE (expr AS col)` —— 原地改一列

Polars 侧是 `with_columns()` —— 注意它是**覆盖同名列，位置不动**，不是删掉再追加到末尾。

对账：`REPLACE ↔ with_columns()` ✅ 5 行 × 4 列全部一致 —— **包括列的位置**。
（这跟 `with_columns` 追加**新**列不同 —— 新列会追加到末尾。）

`EXCLUDE` 和 `REPLACE` 一起用也对得上：DuckDB 列序 `['region','channel','amount']`，Polars 列序相同。

### 5. 聚合的 `FILTER (WHERE ...)` —— 最容易写错的一个

`sum(x) FILTER (WHERE c)` 的意思是「只对满足 c 的行求和」，**但分组还在**：
没有任何一行满足条件的组，聚合结果是 NULL（count 是 0）。

Polars 的三种写法，结果各不相同：

| 写法 | 行数 | 空组的 sum | 对不对 |
| --- | --- | --- | --- |
| ① 先 filter 再 group_by | 4 → **2** | —— | ❌ **把整个组弄丢了** |
| ② agg 里面用 `.filter()` | 4 | **0** | ❌ 分组保留，但 sum 语义不对 |
| ③ `when/then` | 4 | **0** | ❌ 同上 |
| ④ `when/then` + `otherwise(None)` | 4 | **NULL** | ✅ 4 行 × 3 列全部一致 |

- ① 「华北」和「华南」这两组没有 app 渠道的行，先 filter 之后这些组根本不存在，**行数比 DuckDB 少**。
- ② ③ 分组都在，但 `sum` 的空集语义和 DuckDB 不同：DuckDB 的 `sum` 对零行给 **NULL**，Polars 的 `sum` 给 **0**；而 `count` 两边都是 0 —— 这个是对的。

→ **迁移规则**：① 那个写法**不能用**（丢组），除非你本来就不想要那些组；② ③ 可以用，但 `sum` 要自己补 NULL 语义；要是只是要**计数**（count / count_if），② ③ 两边完全一致，直接用。

还有一个类型上的小差别：DuckDB 的 `sum(int)` 是 **HUGEINT**（Arrow 里显示成 `decimal[38,0]`），Polars 的 `sum()` 保持输入类型（i64）。对账前两边都转成 Int64 才不会在类型上打架。

### 6. `IS [NOT] DISTINCT FROM` —— NULL 安全的比较

Polars 侧是 `eq_missing()` / `ne_missing()`。

对账：`IS [NOT] DISTINCT FROM ↔ eq_missing/ne_missing` ✅ 4 行 × 4 列全部一致 —— **包括 NULL 的位置**。
这是全套糖里对得最准的一对：`eq_missing` 的意思是「相等，NULL 也算相等」，`ne_missing` 是「不等，NULL 也算不等」。

对照一下**不用**这两个函数会怎样（普通 `==` / `!=`）：a=4, b=NULL 那行给的是 **null**，不是 false —— 普通 `==` 遇到 NULL 给 NULL（不是 TRUE），所以「两个 NULL 一样吗」这道题，SQL 的 `IS NOT DISTINCT FROM` 答「一样」，Polars 的 `==` 答「不知道」。

### 7. `NULLS FIRST` / `NULLS LAST` —— 默认位置两边不一样

两个引擎的默认值（实测，不是查文档）：

```
DuckDB  升序 → NULLS LAST     降序 → NULLS LAST
Polars  升序 → NULLS FIRST    降序 → NULLS FIRST
```

不写就静默不一样 —— 这一条语义差异表里也记着（第 8 条）。

Polars 侧要**显式**写 `nulls_last=True`（降序同理，它也只有这一个开关）：

```python
df.sort("region")                                        # 升序，NULL 在前（DuckDB 那样要写 nulls_last=True）
df.sort("region", descending=True, nulls_last=True)      # 降序，NULL 在后
```

对账（两边都排成 NULLS LAST）：升序 ✅ 5 行 × 2 列全部一致，降序 ✅ 5 行 × 2 列全部一致。

注意 Polars 的 `sort()` **只有 `nulls_last` 一个开关**（没有 `nulls_first`），而且它是给**所有排序列**用的同一个值。
想按列分别设置 NULL 位置，DuckDB 那边可以直接写 `ORDER BY a NULLS FIRST, b NULLS LAST`，Polars 侧就只能
在排序键上做文章（或者干脆在 SQL 侧排好再读回来）。

### 8. 八条糖的总账

| 糖 | DuckDB | Polars | 对齐程度 |
| --- | --- | --- | --- |
| `GROUP BY ALL` | `GROUP BY ALL` | `group_by([...])` | 键要自己写全；sum 的空集是 0 不是 NULL |
| `ORDER BY ALL` | `ORDER BY ALL` | `sort([...])` | NULL 位置要自己写 |
| `SELECT * EXCLUDE (...)` | `EXCLUDE (a, b)` | `drop('a','b')` | **完全一致** |
| `SELECT * REPLACE (...)` | `REPLACE (e AS a)` | `with_columns(...)` | **完全一致，列位置也一致** |
| 聚合 `FILTER (WHERE ...)` | `sum(x) FILTER (WHERE c)` | agg 内 `.filter()` / when-then | 分组保留；sum 的空集是 0 不是 NULL |
| `IS NOT DISTINCT FROM` | `IS NOT DISTINCT FROM` | `eq_missing()` | **完全一致** |
| `IS DISTINCT FROM` | `IS DISTINCT FROM` | `ne_missing()` | **完全一致** |
| `NULLS FIRST / LAST` | `ORDER BY x NULLS LAST` | `sort(nulls_last=...)` | 两边默认值相反 |

→ 结论跟「能力差距」那组正好相反：

- **八条糖里有四条是逐行逐列完全对上的** —— `EXCLUDE` ↔ `drop`、`REPLACE` ↔ `with_columns`、`IS [NOT] DISTINCT FROM` ↔ `eq_missing` / `ne_missing`；
- 剩下四条的差别**全部来自默认值或空集语义**（NULL 的位置、NULL 的分组、空集的 sum），**不是「Polars 做不到」** —— 写上对应的参数就能对上；
- 真正的能力差距在别处 —— 量词、相关标量子查询、LATERAL、全文本搜索（见 `src/quantifier_demo.py` 和 `src/fts_demo.py`）。

→ 迁移时的通用做法：**两边都把默认值写死**。DuckDB 侧写 `NULLS LAST`、Polars 侧写 `nulls_last=True`；DuckDB 侧写 `GROUP BY r, c`、Polars 侧写 `group_by(['r','c'])`；空集求和两边都要显式补 NULL 语义。别指望默认值对得上 —— 这一组里**没有一条默认值是对得上的**。

顺带一提：`QUALIFY` 不在这张表里 —— 它已经在 `src/window_demo.py` 里演示过了，Polars 侧对应的是「先 `with_columns` 算窗口，再 `filter`」。

## 全文本搜索：DuckDB 有扩展，Polars 没有

`uv run python src/fts_demo.py`。这是本项目里**唯一一条真正的能力差距** ——
量词、LATERAL 那些是「没有等价物，但有能凑的写法」，
全文本搜索是「连凑都没法凑」。

DuckDB 的 `fts` 扩展能给一张表建**倒排索引**，然后用 BM25 打分做全文检索：

```sql
PRAGMA create_fts_index('docs', 'id', 'content');
SELECT id, fts_main_docs.match_bm25(id, 'parquet') AS score
FROM docs
WHERE fts_main_docs.match_bm25(id, 'parquet') IS NOT NULL
ORDER BY score DESC;
```

**Polars 没有任何等价物** —— 不是「功能弱一点」，是**根本没有这一层**：
没有倒排索引、没有 BM25、没有文档频率统计、没有分词器。

### 1. 两边能用的 API 清单（实测）

DuckDB 侧，`duckdb_extensions()` 自带这张元数据表，查它**不需要联网**：

| 扩展 | 已安装 | 安装方式 | 说明 |
| --- | --- | --- | --- |
| `fts` | False | `NOT_INSTALLED` | Adds support for Full-Text Search Indexes |
| `icu` | True | `STATICALLY_LINKED` | 时区和排序规则 |
| `json` | True | `STATICALLY_LINKED` | JSON 操作 |

→ `fts` 是 `NOT_INSTALLED`，意味着要用得先 `INSTALL fts` 下载，**这一步要联网**；
对照组 `icu` / `json` 是 `STATICALLY_LINKED` —— 编译进二进制里，装都不用装。

装扩展之前，`duckdb_functions()` 里跟 FTS 相关的函数是 **0 个**（装了才有 `match_bm25` 这类函数）。

Polars 侧 —— 字符串命名空间一共 **47** 个方法，其中跟 FTS 相关
（`bm25` / `fts` / `token` / `idf` / `index` / `invert`）的有 **0 个**：

```
contains  contains_any  count_matches  decode  encode  ends_with  escape_regex  extract
extract_all  extract_groups  extract_many  find  find_many  head  join  json_decode
json_path_match  len_bytes  len_chars  normalize  pad_end  pad_start  replace  replace_all
replace_many  reverse  slice  split  split_exact  splitn  starts_with  strip_chars
strip_chars_end  strip_chars_start  strip_prefix  strip_suffix  strptime  tail  to_date
to_datetime  to_decimal  to_integer  to_lowercase  to_time  to_titlecase  to_uppercase  zfill
```

→ DuckDB 那边是「装个扩展就有」，Polars 这边是「自己从零写」。

### 2. Polars 侧只有「硬扫」：能搜到，不能排序

语料是 8 篇中英混排的文档。Polars 能做的三件事：

**① `str.contains` —— 「有没有这个词」**

```
str.contains('parquet')                    -> id []          ← 一条都不命中
str.to_lowercase().str.contains('parquet') -> id [3, 6]
```

两个坑：

- 默认**大小写敏感** —— 语料里写的是 `Parquet`，`contains('parquet')` 一条都不命中；
- 参数是**正则**不是字面量 —— `contains('a.b')` 会连 `axb` 一起命中，要按字面匹配得加 `literal=True`。

**② `str.contains_any` —— 「这几个词里有没有一个」（OR 语义）**

```
contains_any(['parquet','BM25'])                 -> id [4, 7]
to_lowercase().contains_any(['parquet','bm25'])  -> id [3, 4, 6, 7]
```

这个函数**没有** `literal` 参数 —— 它是**字面子串**匹配，所以 `['c++']` 这种含正则元字符的词也不会出问题。

**③ 自己倒排 —— `split` + `explode` + `group_by`**

```
词 → 文档 id
bm25       -> [4, 7]
dataframe  -> [2]
duckdb     -> [1, 3, 5]
idf        -> [7]
parquet    -> [3, 6]
polars     -> [2, 3]
rust       -> [2]
sql        -> [5]
tf         -> [7]
```

**中文这里露馅了**：正则是按**非单词字符**切的，中文之间没有空格，所以一整串中文变成了**一个词**：

```
不需要先转格式
全文检索需要倒排索引
内存友好
```

→ 不做分词的话，倒排表对中文基本没用。DuckDB 的 fts 扩展自带分词器，Polars 侧要自己接分词器，或者用 `jieba` / `pkuseg` 这类外部库先切好。

**→ 能搜到，但少了三样东西**：

1. **没有排序**：BM25 会给每篇文档一个分数，排序后「最相关的在前」；硬扫只能给一个布尔列，想要排序就得自己定规则。
2. **没有打分**：BM25 考虑词频、逆文档频率、文档长度；倒排表里只有「哪些文档含这个词」，没有权重。
3. **多词查询不是 AND**：`contains_any` 是 OR 语义，真要 AND 得自己过滤后取交集。

还有一样 DuckDB 有、Polars 没有的东西：**索引**。DuckDB 的 fts 扩展在表上建的是**倒排索引**，查一个词是 O(命中数)；Polars 的 `str.contains` 是**每行扫一遍**，O(总行数)。

### 3. 不装扩展的话，Polars 侧的硬扫有多贵

50,000 篇文档上，「找出正文里含 `parquet` 的文档」这个查询：

| 写法 | 中位数 (ms) | 最快 (ms) |
| --- | --- | --- |
| Polars `str.contains`（硬扫） | **15.0** | 13.5 |
| Polars `split+explode+group_by`（倒排） | 87.1 | 84.9 |

口径：两个都是「找出正文里含 `parquet` 的文档」，返回命中条数；数据都在内存里，计时不含读盘，重复 5 次取中位数。

注意倒排那种写法**每次查询都要重建整张倒排表** —— DuckDB 的 fts 扩展是**建一次、查很多次**，这是它真正的价值。

→ 所以在没有扩展的 Polars 侧，全文检索的现实选择只有三个：

1. 语料不大 → `str.contains` 硬扫，简单够用；
2. 语料大且查得频繁 → **自己把倒排表物化成一张表**（或者干脆换到有 FTS 的引擎）；
3. 需要相关度排序 → DuckDB 的 BM25 是现成的，Polars 侧得自己实现 TF-IDF / BM25。

### 4. 装上扩展之后

加 `--extension` 会真的 `INSTALL fts; LOAD fts;`，然后建索引、跑 BM25、两边比结果和代价：

```bash
uv run python src/fts_demo.py --extension --rows 20000
```

这一步**需要联网下载扩展**；离线环境下那一节会打印「当前环境不可用」然后跳过，不影响其余部分。

这一节会打印的东西：DuckDB 侧装上之后 `duckdb_functions()` 里多出来的 FTS 函数清单、`PRAGMA create_fts_index` 的建索引耗时、
三个查询（单个英文词 / 英文词 + 中文 / 纯中文）的 BM25 分数和排序结果，以及跟 Polars 侧硬扫的结果对比和代价对比。

> 口径提醒：BM25 那一侧**多算了分数**，Polars 那一侧只判断命中与否 ——
> 这不是纯粹的引擎速度对比，是「能力差 + 代价差」的总账。
> 建索引的时间**不计入**查询耗时（它是一次性成本，脚本里单独打）。

## 时间戳与日期的边界：能表示到哪一年，越界时谁报错

`uv run python src/bounds_demo.py`

`tz_demo.py` 讲的是**精度和时区** —— 值算出来对不对。这个 demo 讲的是**边界** —— 值大到某个程度之后会发生什么。

边界问题的麻烦在于：**它平时不出事，出事的时候已经晚了。**

### 1. 各类型能表示到哪一年

DuckDB 2.0 的时间类型全是**整数计数**，不是日历：`TIMESTAMP` 数微秒、`TIMESTAMP_MS` 数毫秒、`TIMESTAMP_S` 数秒、`TIMESTAMP_NS` 数纳秒，`DATE` 数天。计数用 int64（`DATE` 用 int32），所以上界就是「整型能数到哪」。

| DuckDB 类型 | 内部计数 | 能存进去的最后一个值 | 再走一步 |
| --- | --- | --- | --- |
| `TIMESTAMP` | int64 微秒 | 294247-01-10 04:00:54.775806 | `ConversionException` |
| `TIMESTAMP_MS` | int64 毫秒 | 294247-01-10 04:00:54.775 | `ConversionException` |
| `TIMESTAMP_S` | int64 秒 | 294247-01-10 04:00:54 | `ConversionException` |
| `TIMESTAMP_NS` | int64 纳秒 | **2262-04-11 23:47:16.854775806** | `ConversionException` |
| `DATE` | int32 天 | 5881580-07-10 | `ConversionException` |

脚本**每次运行都把这张表现场验一遍**：左边那个值必须能写进去，右边那个值（多走一个单位）必须报错。哪天 DuckDB 换了实现，这里会打印 ❌，而不是继续拿一张过期的表糊弄人。

上界就是「整型最大值**减一**」—— 那一格留给了 infinity / NaT：

```
epoch_us(TIMESTAMP 上界)       = 9223372036854775806   (微秒)
epoch_ns(TIMESTAMP_NS 上界)    = 9223372036854775806   (纳秒)
date_diff(TIMESTAMP DATE 上界) = 2147483646            (天)
```

### 2. 「2262-04-11 溢出」说的是哪个类型

**不是 `TIMESTAMP`，是 `TIMESTAMP_NS`。**

「2262 年 4 月 11 日」是 **int64 纳秒**的上界。DuckDB 的 `TIMESTAMP` 是微秒，能一路数到 **294247 年** —— 两者差了几十万年，差的不是「年」，是**一个单位**。

Polars 侧：`Datetime('ns')` 的上界是 **2262-04-11 23:47:16.854775**，而不是 `23:59:59.999999999` —— 因为转成 Python 对象时 Python 的 `datetime` 只到微秒。

所以「2262 溢出」这个说法**只在 ns 这一档成立**：两边的 `TIMESTAMP` / `Datetime('us')` 都远够不着 2262。

### 3. 越界时谁报错 —— 这条比边界本身更要命

| | DuckDB | Polars |
| --- | --- | --- |
| 异常 | `ConversionException` | **`PanicException`** |
| 继承链 | `ConversionException < Exception < BaseException` | `PanicException < **BaseException** < object` |
| `isinstance(e, Exception)` | `True` | **`False`** |
| `except Exception:` 接得住吗 | ✅ 接得住 | ❌ **接不住** |

Polars 越界抛的 `PanicException` 直接继承 `BaseException`，**不是 `Exception`** —— 外面那层 `except Exception:` 形同虚设，异常会一路冒到最外层。**写 `try/except Exception` 兜底的代码，在这里是兜不住的。**

而且 panic 发生在**转 Python 对象**那一步，不是 `cast` 那一步：

```python
pl.Series([2**63 - 1]).cast(pl.Datetime("us"))   # 成功，拿到一个合法 Series
s.to_list()                                        # ← 炸在这里
```

数据一直躺在那儿没事，直到有人想把它看一眼。

### 4. DuckDB 在 Python 端的静默降级

DuckDB 的值域（294247 年）比 Python `datetime`（9999 年）大得多。值超出 Python 范围时，**DuckDB 的 Python 驱动不报错** —— 它把这一列**降级成字符串**返回：

| 值 | 类型 |
| --- | --- |
| `TIMESTAMP '1999-01-01 00:00:00'` | `datetime.datetime(1999, 1, 1, 0, 0)` |
| `TIMESTAMP '294247-01-10 04:00:54.775806'` | **`str`** `'294247-01-10 04:00:54.775806'` |
| `DATE '5881580-07-10'` | **`str`** `'5881580-07-10'` |

类型是**按列**变的：一列里只要有一个越界值，整列在 Python 侧就是 `str`，后面 `.dt.year` 之类全部 AttributeError。

走 Arrow 通道就不一样了 —— Arrow 表本身是好的，但 `to_pylist()` 时直接抛 `OverflowError`，不静默。**同一个值，两条通道两种行为**：Python 驱动降级（静默），Arrow 转 Python 对象报错（吵但安全）。值在引擎里始终是对的，出问题的永远是 Python 这一端。

### 5. Parquet 往返：读得进来，一打印就炸

DuckDB 写出一个上界值 → Polars 读 parquet **成功**，dtype 还对（`Datetime(time_unit='us')`）→ `print(df)` 才炸：

```
print(df)          → PanicException: invalid or out-of-range datetime
df['t'].to_list()  → PanicException: `NaiveDateTime + TimeDelta` overflowed
```

这就是「边界值」最麻烦的地方：**写入端不报错 → 管道一路畅通 → 到了展示/导出那一环才炸。**

### 6. 纳秒存住了，显示不出来

| | DuckDB | Polars |
| --- | --- | --- |
| 内部存的是 | `epoch_ns` = 1577836800123456789 | `cast(pl.Int64)` = 1577836800123456789 |
| 转成微秒时 | **引擎里四舍五入**（.123456789 → .123457），纳秒真丢了 | **转 Python 时截断**，内部 int64 纳秒**还在** |

两边都只显示到微秒，但**原因不同**。所以「拿 ns 当 key」在两边都得自己算：DuckDB 端用 `epoch_ns(...)`，Polars 端用 `cast(pl.Int64)`（ns 列）或 `cast(pl.Datetime('us'))`（统一到微秒）。

### 7. naive 的纪元换算：两边完全一致（好消息）

| | DuckDB | Polars | |
| --- | --- | --- | --- |
| naive `2020-01-01 00:00:00` | `epoch_ms` = 1577836800000 | `dt.epoch('ms')` = 1577836800000 | ✅ 一致（都按 UTC） |
| aware `2020-01-01 00:00:00+08:00` | `epoch_ms` = 1577808000000 | `dt.epoch('ms')` = 1577808000000 | ✅ 一致 |

naive 当 UTC 处理，两边**不打架** —— 分歧不在这里。真正会分叉的是「naive 存进去、aware 读出来」这种混用，那是 `tz_demo.py` 的内容。

### 8. 越界不只发生在「写入」，发生在「算」的时候

表里存的都是合法值，一句算术就把结果推出了范围：

```
TIMESTAMP 上界 + 1 微秒     → 报错：Conversion Error: Date and time not in timestamp range
DATE 上界 + 1 天           → 报错：Conversion Error: Date and time not in timestamp range
9999-12-31 + 1 天（对照组）  → 正常：10000-01-01 23:59:59
```

对照组那行值得注意：DuckDB 算得出 `10000-01-01 23:59:59`，但 **Python 自己**的 `datetime` 到 9999-12-31 就到头了（`datetime(10000, 1, 1)` → `ValueError: year 10000 is out of range`）。**引擎能算出来的值，Python 端接不住。**

而 `make_date()` 的越界行为又是另一回事 —— **不报错，静默给别的值**：

```
make_date(2147483647) → 9999-12-31      ← 静默
make_date(2147483646) → 5881580-07-10
```

## 排序规则与中文排序：DuckDB 有 COLLATE，Polars 没有

`uv run python src/collation_demo.py`

`order_demo.py` 讲的是**怎么写 ORDER BY**（NULLS FIRST、ORDER BY ALL、分页）。这个 demo 讲的是**按什么规则排** —— 排序的规则本身。

排序规则这件事平时看不出来，一碰到这几类数据就露馅：**中文**（「上海」在「北京」前面还是后面？）、**大小写**（`Apple` 和 `apple` 谁在前？算同一个吗？）、**重音**（`École` 和 `école` 呢？）。

### 1. 默认排序：两边逐行一致

DuckDB 的 `VARCHAR` 默认按 **UTF-8 字节序**排，Polars 的 `sort()` 按 **Unicode 码点序**排 —— 对 UTF-8 来说这是**同一件事**（UTF-8 是保序编码）。19 个中英混排的词逐行对得上：✅。

细节也在这个顺序里：大写全排在小写前面（`'Apple' < 'apple'`）；带重音的那一组整体排在 ASCII 之后（`'École'` 是 U+00E9 > `'z'`），组内还是大写在前；中文按**码点**排（`'上海'` U+4E0A < `'中文'` U+4E2D < `'北京'` U+5317）。

**默认排序两边没有分歧** —— 后面几节讲的是 DuckDB 多出来的那些能力。

### 2. 中文按码点还是按拼音 —— 用本项目自带的数据实测

`orders.parquet` 的 `region` / `category` / `channel` 三列都是中文，直接拿来对账：

| 列 | DuckDB 默认（码点） | DuckDB `zh_cn`（拼音） | Polars 默认 |
| --- | --- | --- | --- |
| `region` | 华东 / 华中 / 华北 / 华南 / 西南 | **华北 / 华东 / 华南 / 华中 / 西南** | 华东 / 华中 / 华北 / 华南 / 西南 |
| `category` | 家居 / 数码 / 服饰 / 美妆 / 运动 / 食品 | **服饰 / 家居 / 美妆 / 食品 / 数码 / 运动** | 家居 / 数码 / 服饰 / 美妆 / 运动 / 食品 |
| `channel` | app / web / 小程序 / 门店 | **门店 / 小程序 / app / web** | app / web / 小程序 / 门店 |

默认排序两边一致；一旦有人加一句 `COLLATE "zh_cn"`，DuckDB 这边的行序就变了，而 **Polars 根本没有 `COLLATE` 这个概念**。

这就是「中文排序」真正的风险：**不是排错，是排的规则不一样，而两边都不报错。**

### 3. DuckDB 自带 144 个 ICU 排序规则

DuckDB 的 ICU 扩展是 **STATICALLY_LINKED**（编译进二进制），这些排序规则**装都不用装**：`pragma_collations()` 返回 **144** 个，其中中文相关的有 6 个（`zh` / `zh_cn` / `zh_hk` / `zh_mo` / `zh_sg` / `zh_tw`）。

同一个词表换排序规则：

```
码点序       ['Apple', 'ZZZ', 'Zebra', 'apple', …, '上海', '中文', '北京', …]
zh_cn（拼音） ['北京', '橙子', '广州', '苹果', '上海', '深圳', '香蕉', '中文', …]
zh_tw（笔画） ['上海', '广州', '中文', '北京', '苹果', '香蕉', '深圳', '橙子', …]
```

用一组笔画数递增的汉字看「笔画」是什么意思。这组样本是**故意挑的** —— 笔画数在码点序上恰好不减（一 1 丁 2 丂 2 七 2 万 3 丈 3 三 3 上 3 下 3 不 4 世 5 丘 5），所以两种排法在这组样本上结果相同。别把它当成「笔画序 == 码点序」，换个样本就会分开。

**同一个 collation 名字，选哪个会决定完全不同的顺序。** `zh_cn` 和 `zh_tw` 都是 ICU 的标准 locale，**选错不会报错**，只会给你错的顺序。

DuckDB 还自带两个不是 ICU 的 collation：`NOCASE`（大小写不敏感）、`NOACCENT`（重音不敏感）。两个坑：

- `COLLATE NOCASE NOACCENT` **写不出来** → `Parser Error: syntax error at or near "NOACCENT"`（想要「大小写和重音都不敏感」得用 ICU 的 locale，比如 `en_US`）
- ICU 只能用 locale 名，不能用完整的 Unicode locale id → `Catalog Error: Collation with name und-u-co-pinyin does not exist!`

### 4. `COLLATE` 不只管排序：`=` / `DISTINCT` / `GROUP BY` 都跟着变

这是最容易被忽略的一点 —— `COLLATE` 改的是**比较语义**，不只是顺序。测试数据 `apple` / `Apple` / `APPLE` / `banana`：

| | 默认 | `COLLATE NOCASE` |
| --- | --- | --- |
| `count(DISTINCT s)` | 4 | **2** |
| `DISTINCT s` | 4 个值 | **['apple', 'banana']** |
| `s = 'apple'` 的行数 | 1 | **3** |

加上 `COLLATE NOCASE` 之后，apple / Apple / APPLE **合并成了一个值** —— 这就是「大小写不敏感的唯一键」在 DuckDB 里的写法。

但 `GROUP BY s COLLATE NOCASE` **写不出来**：

```
Binder Error: column "s" must appear in the GROUP BY clause or must be part of an aggregate function.
```

DuckDB 的 binder 认为分组键变了，于是抱怨「s 必须出现在 GROUP BY 里」。想按大小写不敏感分组，得自己写 `GROUP BY lower(s)`，或者用列级 COLLATE。

顺带一提：DuckDB 的 NOCASE 是**稳定排序**（折叠后并列的值保持输入顺序），Polars 的 `sort()` 默认**不保证**稳定，要稳定得传 `maintain_order=True`。

### 5. 列级 COLLATE：建表时就定下比较语义

`COLLATE` 不只能写在 `ORDER BY` 后面 —— 建表时就能给这一列定一个 collation，**这个列上所有的比较都按它来**：

| | 普通列 | `VARCHAR COLLATE NOCASE` |
| --- | --- | --- |
| `count(DISTINCT s)` | 4 | **2** |
| `WHERE s = 'apple'` | 1 | **3** |
| `GROUP BY s` 的组数 | 4 | **2** |
| `ORDER BY s` | APPLE / Apple / apple / banana | **apple / Apple / APPLE / banana** |

同一份数据、同样四句话，**只有一列的声明不同**，结果全变了。JOIN 那一侧也一样：

```
coll.s  = other.k 的连接数 = 3      ← 一边有 collation
plain.s = other.k 的连接数 = 1      ← 一边没有
```

**连接条件里哪一列带 collation 会影响结果** —— 这跟「NULL 参与连接」一样，是那种「不报错但结果不一样」的坑。

Polars 侧**完全没有这个概念** —— 没有列级 collation，也没有 `COLLATE` 关键字。想要同样的效果，只能自己在每个查询里写 `lower(s)`。

### 6. Polars 侧的出路：`icu_sort_key`

Polars 没有 `COLLATE`，但 DuckDB 把 ICU 的**排序键**算出来了 —— `icu_sort_key(str, collator)`。拿这个键去排，顺序能**一字不差**地复现：

```
DuckDB  COLLATE "zh_cn"    → ['北京', '橙子', '广州', '苹果', '上海', '深圳', '香蕉', '中文', …]
Polars  按 icu_sort_key 排  → ['北京', '橙子', '广州', '苹果', '上海', '深圳', '香蕉', '中文', …]
                          → ✅ 完全一致
```

所以 Polars 侧的路子是：**问 DuckDB 要排序键，自己排** —— 排序规则住在 DuckDB 那边，结果在 Polars 这边用。

但这条路有个**必须知道的坑**：`icu_sort_key` 只认 **ICU 的 locale 名**。给它 DuckDB 自带的 `NOCASE` / `NOACCENT`，它**不报错** —— 但也**不生效**，返回的是默认（root）排序键：

```
icu_sort_key(_, NOCASE   ) → ['2B01050105', '2B010501DC', …]
icu_sort_key(_, NOACCENT ) → ['2B01050105', '2B010501DC', …]
icu_sort_key(_, und      ) → ['2B01050105', '2B010501DC', …]
icu_sort_key(_, en_US    ) → ['2B01050105', '2B010501DC', …]   ← 跟上面三行完全一样
icu_sort_key(_, zh_cn    ) → ['A601050105', 'A6010501DC', …]   ← 这行才是真的按 locale 算的
```

于是按 NOCASE 键排出来的顺序，跟 `ORDER BY s COLLATE NOCASE` **对不上**：

```
DuckDB  ORDER BY s COLLATE NOCASE    → ['apple', 'Apple', 'banana', 'Zebra', 'zebra', 'ZZZ', …]
Polars  按 icu_sort_key(_, 'NOCASE')  → ['apple', 'Apple', 'banana', 'école', 'École', 'zebra', …]
                                     → ❌ 不一致
```

结论要分清楚：**ICU 的 locale（zh_cn / en_US …）能一字不差复现**；**DuckDB 自带的 NOCASE / NOACCENT 复现不了**，而 `icu_sort_key` 还**不给你报错** —— 这是最坑的地方。另外这条路要求旁边有个 DuckDB，不是纯 Polars 方案。

Polars 自己的 `sort()` 有什么参数：

```
Expr.sort       = ['descending', 'nulls_last']
DataFrame.sort  = ['by', 'more_by', 'descending', 'nulls_last', 'multithreaded', 'maintain_order']
```

**没有 collation、没有 locale，没有任何排序规则相关的参数。**

### 7. 大小写折叠：`lower()` 两边不是同一个函数

DuckDB 的 `lower()` 和 Polars 的 `str.to_lowercase()` 都认 Unicode，大部分字母结果一样 —— 但**土耳其语的那个点 I** 上不一样，而且**长度都不一样**：

| 原文 | DuckDB `lower()` | 长度 | Polars `to_lowercase()` | 长度 | |
| --- | --- | --- | --- | --- | --- |
| `ÄÖÜ` | äöü | 3 | äöü | 3 | ✅ |
| `ÉCOLE` | école | 5 | école | 5 | ✅ |
| `İSTANBUL` | istanbul | 8 | i̇stanbul | **9** | ❌ |
| `İ` | i | 1 | i̇ | **2** | ❌ |
| `ß` | ß | 1 | ß | 1 | ✅ |

`İ`（U+0130）在两边变成了两个**不同的字符串**：DuckDB 给 1 个码点的 `'i'`，Polars 给 2 个码点的 `'i' + U+0307`。实测 `length(lower('İSTANBUL'))`：DuckDB = **8**，Polars = **9**。

这不只是「显示不一样」—— **长度不一样**。拿 `lower(x)` 当去重键的话，DuckDB 那边 `'İstanbul'` 和 `'istanbul'` 是**同一个键**，Polars 那边是两个**不同的键**。

这就是「大小写规则」的真正含义：**它不只是排序时用的大小写不敏感，还是你拿来生成 key 的那个函数的语义**。两者必须对得上，否则去重结果不同。

### 8. 排一次序要花多少钱

`orders.parquet`，1000000 行，`region` 有 5 个不同值（本机实测，**串行跑**）：

| 写法 | 用时 (ms) |
| --- | --- |
| DuckDB 读 parquet + `ORDER BY region`（默认，码点） | 455.7 |
| DuckDB 读 parquet + `ORDER BY region COLLATE "zh_cn"` | 486.8 |
| Polars 读 parquet + `sort("region")`（默认，码点） | 255.0 |
| Polars 问 DuckDB 要排序键再自己排（拼音） | **293.4** |

**ICU 排序比默认排序贵 1.07×**（486.8 / 455.7）—— 排序规则是**现成的**，代价只是排序时多算一个键。

**出乎意料的一点**：Polars 侧「问 DuckDB 要排序键再自己排」这条路（293.4 ms）**和纯 Polars 排序（255.0 ms）基本一样快**，甚至比 DuckDB 自己那句 `ORDER BY ... COLLATE`（486.8 ms）还快。原因多半是 DuckDB → Arrow 的交接本身很便宜 —— 排序的活儿让给了 Polars。

结论按测出来的数字说：

- **要拼音排序 → 用 DuckDB**：一句 `ORDER BY`，代价只有默认排序的 1.x 倍；
- **Polars 侧也有一条不慢的路**：让 DuckDB 出排序键，Arrow 交接过来自己排；
- **纯 Polars（完全不碰 DuckDB）→ 只能是码点序**，想拼音就得自己实现一套排序规则。

> 口径：1000000 行、`region` 只有 5 个不同值，所以这部分时间大头是**读 parquet**，排序本身占的比重不大 —— 真实场景里「基数高的字符串列」上排序的占比会大得多。

## Unicode 文本：肉眼一样，字节可以不一样

`src/unicode_demo.py`。两个引擎都把字符串当 UTF-8 字节序列处理，**存得下、读得出** ——
但「看起来是同一个字符串」这件事，两边都会判成**不是同一个**。

这一层的风险不在「存不下」，在「看起来是同一个」。

### 1. 肉眼一样，字节不一样

两串长得一模一样的「é」：

```
预组合   é          字节 = b'\xc3\xa9'    码点 = U+00E9
分解形   e+U+0301   字节 = b'e\xcc\x81'   码点 = U+0065 U+0301
```

（第二种是 `e` 后面跟一个组合尖音符 U+0301 —— 终端里长得一样，字节多一个。）

Python 里 `PRE_E == DEC_E` → `False`。

两边都认为它们不是同一个串，而且长度不一样：

| 样本 | DuckDB 相等？ | DuckDB `length()` | DuckDB `strlen()` | Polars `len_chars` | Polars `len_bytes` |
| --- | --- | --- | --- | --- | --- |
| 预组合 | False | 1 | 2 | 1 | 2 |
| 分解形 | False | 2 | 3 | 2 | 3 |

→ **两个引擎的口径是一样的**：
`length()` / `len_chars()` 数的是**码点**（不是人看到的字），
`strlen()` / `len_bytes()` 数的是 **UTF-8 字节**。
预组合 1 码点 2 字节，分解形 2 码点 3 字节 —— 两边数出来完全一致。

→ 麻烦不在「数得对不对」，在于**相等判断只看字节**：
DuckDB 里 `'é' = 'é'` → `False`（左边预组合、右边分解形）。
所以下面这组数据，在两个引擎眼里是**两个不同的键**。

### 2. 静默漏匹配：去重多一个、join 少一半

一张「用户输入」表和一个「字典」表，逻辑上是同一个词，
但用户敲进去的是分解形、字典里存的是预组合形。

`inp` = [预组合 é, 分解形 e+U+0301]，`dict` = [预组合 é]

| 指标 | DuckDB | Polars | 说明 |
| --- | --- | --- | --- |
| `count(DISTINCT k)`（原始） | 2 | 2 | 两个键 —— 其实是一个词 |
| `count(DISTINCT nfc(k))` | 1 | 1 | 规范化后并成一个 |
| `JOIN ... ON k = k` | 1 | 1 | 只匹配上 1 行，漏了一半 |
| `JOIN ... ON nfc(k) = nfc(k)` | 2 | 2 | 两行都匹配上 |

→ **两个引擎在这里是一样错的** —— 都按字节比，都漏了一半。
这不是「谁更好」的问题，是**两边都需要显式规范化**。

→ 而且两边**都提供** NFC 规范化（第 3、4 节实测过），
所以这一类问题可以靠「两边都套同一个 NFC」根治。

→ 注意去重那行：规范化前 2 个键、规范化后 1 个键。
拿原始串当字典键，**同一份用户数据会多出一倍的条目**。

### 3. 规范化工具箱：两边各有什么

先把 DuckDB 里跟「规范化 / 重音 / grapheme」沾边的函数全捞出来：

```
collate_noaccent      icu_collate_noaccent  json_normalize
left_grapheme         length_grapheme        nfc_normalize
normalized_interval   right_grapheme         strip_accents
substring_grapheme    unicode                variant_normalize
```

（`json_normalize` / `variant_normalize` / `normalized_interval` 是同名不同义的，
`unicode` 是个取码点的辅助函数 —— 真正相关的是下面这几个。）

逐个试：

| 想要的规范化形式 | DuckDB 的写法 | 结果 | Polars 的写法 | 结果 |
| --- | --- | --- | --- | --- |
| NFC（预组合） | `nfc_normalize` | ✅ U+00E9 | `str.normalize("NFC")` | ✅ U+00E9 |
| NFD（分解） | `nfd_normalize` | ❌ Catalog Error | `str.normalize("NFD")` | ✅ U+0065 U+0301 |
| NFKC（兼容+预组合） | `nfkc_normalize` | ❌ Catalog Error | `str.normalize("NFKC")` | ✅ U+00E9 |
| NFKD（兼容+分解） | `nfkd_normalize` | ❌ Catalog Error | `str.normalize("NFKD")` | ✅ U+0065 U+0301 |

→ **DuckDB 2.0 只有 NFC**（NFD / NFKC / NFKD 都不存在，报 Catalog Error）；
**Polars 四种全有**。

→ 两边唯一的交集是 **NFC**。第 4 节会拿一批样本实测：
这唯一的一条公共路径，两边的输出是不是真的逐样本一样。

→ 另外 DuckDB 自带 grapheme 家族（第 7 节）：

| 函数 | 有没有 |
| --- | --- |
| `length_grapheme` | ✅ 有（`length_grapheme('abc')` = `3`） |
| `left_grapheme` | ✅ 有（`left_grapheme('abc', 2)` = `ab`） |
| `right_grapheme` | ✅ 有（`right_grapheme('abc', 2)` = `bc`） |
| `substring_grapheme` | ✅ 有（`substring_grapheme('abc', 1, 2)` = `ab`） |

Polars 2.2 的 `str` 命名空间一共 48 个方法，
里面带 `grapheme` 的有 **0** 个（一个都没有）。

→ **grapheme 是 DuckDB 独有的能力**，Polars 侧完全没有对应物。

### 4. NFC 是唯一的公共路径 —— 实测逐样本一致

拿一批「同一串字符的不同形态」当样本：
拉丁带重音、组合形、预组合形、谚文、天城文、连字、带圈数字、罗马数字。

- 样本数 = **14**
- DuckDB `nfc_normalize` 与 Polars `normalize('NFC')` 不一致的 = **0**

→ ✅ **逐样本一致，没有一个不一样。**
所以要跨两个引擎做「同一个字符串」的比较，
**两边都套 NFC 就能对上** —— 这是唯一有实测支撑的公共路径。

→ 但注意这条结论的**适用面**：它只覆盖 NFC。
下一节要看兼容性分解（NFKC/NFKD）—— 那一路只有 Polars 有。

### 5. 兼容性分解：只有 Polars 有，DuckDB 补不了

NFC 只解决「同一串字符的不同写法」；
**兼容性分解（NFKC / NFKD）解决的是「长得像但根本不是同一个字符」**：
① → 1、ﬁ → fi、Ⅻ → XII —— 这类在 NFC 下**永远不会**被统一。

| 输入 | 含义 | DuckDB `nfc_normalize` | Polars NFC | Polars NFKC | NFKC 变了没 |
| --- | --- | --- | --- | --- | --- |
| ① | 带圈数字一 | U+2460 | U+2460 | U+0031 | ✅ 变了 |
| ② | 带圈数字二 | U+2461 | U+2461 | U+0032 | ✅ 变了 |
| Ⅻ | 罗马数字十二 | U+216B | U+216B | U+0058 U+0049 U+0049 | ✅ 变了 |
| ﬁ | 连字 fi | U+FB01 | U+FB01 | U+0066 U+0069 | ✅ 变了 |
| ² | 上标二 | U+00B2 | U+00B2 | U+0032 | ✅ 变了 |
| ㎏ | 兼容单位 kg | U+338F | U+338F | U+006B U+0067 | ✅ 变了 |
| é | 预组合 | U+00E9 | U+00E9 | U+00E9 | — 一样 |
| e+U+0301 | 分解形 | U+00E9 | U+00E9 | U+00E9 | — 一样 |

→ 这 8 个样本里有 **6** 个被 NFKC 改了写。
而 DuckDB 侧**没有 `nfkc_normalize` 这个函数**（第 3 节实测过 Catalog Error）。

→ 后果是实打实的：拿「带圈数字」和「普通数字」当同一个键，
Polars 侧（NFKC 之后）是一个键，DuckDB 侧永远是两个。

实测 `['①', '1']` 的不同键个数：

| 做法 | 不同键个数 |
| --- | --- |
| DuckDB（只有 NFC） | 2 |
| Polars `normalize('NFC')` | 2 |
| Polars `normalize('NFKC')` | 1 |

→ **要跨引擎对齐「兼容字符」这一层，Polars 侧得做 DuckDB 侧做不到的事。**
没有第二条路：要么两边都接受「① 和 1 是两个键」，
要么 DuckDB 侧在进 DuckDB 之前先在 Python 侧规范化好。

### 6. DuckDB 的 strip_accents 不等于 NFKD + 去组合标记

听起来像是「去掉重音」，实际做的事比这少得多 ——
而且和 Polars 那条路的结果不一样。

Polars 侧没有 `strip_accents`，能凑出来的等价物是：

```python
str.normalize('NFKD').str.replace(r'\p{M}', '', literal=False)
```

| 输入 | 含义 | DuckDB `strip_accents` | Polars NFKD+去标记 | 两边一样？ |
| --- | --- | --- | --- | --- |
| é | 预组合带尖音符 | U+0065 | U+0065 | ✅ 一样 |
| e+U+0301 | 分解带尖音符 | U+0065 | U+0065 | ✅ 一样 |
| ü | 预组合 | U+0075 | U+0075 | ✅ 一样 |
| ğ | 带下钩 | U+0067 | U+0067 | ✅ 一样 |
| ı | 无点小写 i | U+0131 | U+0131 | ✅ 一样 |
| ø | 带斜杠 o | U+00F8 | U+00F8 | ✅ 一样 |
| ß | 德语小写 sharp s | U+00DF | U+00DF | ✅ 一样 |
| ﬁ | 连字 fi | U+FB01 | U+0066 U+0069 | ❌ 不一样 |
| ① | 带圈数字一 | U+2460 | U+0031 | ❌ 不一样 |
| Ⅻ | 罗马数字十二 | U+216B | U+0058 U+0049 U+0049 | ❌ 不一样 |

→ 10 个样本里，两边结果相同的只有 **7** 个。

→ 差在哪：

- DuckDB 的 `strip_accents` 是**拉丁字母的重音剥离器**：
  é→e、ü→u、ğ→g 都会动；但 **ı、ø、ß、ﬁ、①、Ⅻ 原样不动**。
- Polars 那条路先做 NFKD（兼容性分解），所以 **ﬁ→fi、①→1、Ⅻ→XII**；
  再去组合标记，所以 é→e、ü→u。

→ 所以「拿 `strip_accents` 当去重键」这件事，两边给出的键集合不一样：

| 做法 | `['①', '1']` 处理后的不同键个数 |
| --- | --- |
| DuckDB `strip_accents` | 2 |
| Polars NFKD + 去标记 | 1 |

→ **别把这两个函数当成同一个东西**。DuckDB 那个是「拉丁重音剥离」，
Polars 那条是「兼容分解 + 剥标记」，覆盖面大得多，
但也**破坏得更多**（连字、带圈数字、罗马数字都被拆开了）。

### 7.「一个字」是几个：grapheme cluster

一个用户看到的字，可能由好几个码点拼出来：

| 样本 | 构成 | 码点 |
| --- | --- | --- |
| 家庭 emoji | 4 个 emoji + 3 个零宽连接符（U+200D） | U+1F468 U+200D U+1F469 U+200D U+1F467 U+200D U+1F466 |
| 国旗 | 2 个区域指示符 | U+1F1E8 U+1F1F3 |
| 肤色 | 1 个 emoji + 1 个肤色修饰符 | U+1F44D U+1F3FD |
| 天城文 | 4 码点拼成合体字 | U+0915 U+094D U+0937 U+093F |
| 组合符 | e + U+0301 | U+0065 U+0301 |
| 汉字 | 两个汉字 | U+4E2D U+6587 |

数「用户看到几个字」，得按 **grapheme cluster** 数，不能按码点数。

| 样本 | 码点数 | DuckDB `length_grapheme` | Polars `len_chars` | 两边差 |
| --- | --- | --- | --- | --- |
| 家庭 emoji | 7 | 1 | 7 | ❌ 差 6 |
| 国旗 | 2 | 1 | 2 | ❌ 差 1 |
| 肤色 | 2 | 1 | 2 | ❌ 差 1 |
| 天城文 | 4 | 1 | 4 | ❌ 差 3 |
| 组合符 | 2 | 1 | 2 | ❌ 差 1 |
| 汉字 | 2 | 2 | 2 | ✅ 数字相同 |

→ DuckDB 的 `length_grapheme` 数的是**用户看到的字**：
家庭 emoji = 1、国旗 = 1、肤色修饰 = 1、天城文合体字 = 1。

→ **Polars 2.2 没有任何 grapheme 函数**（第 3 节实测过）：
它只有 `len_chars`（码点数）和 `len_bytes`（字节数），
上面那一列 Polars 的数字全是码点数 —— 家庭 emoji 算 7 个。

→ 所以「这个昵称显示几个字」这种问题：
**DuckDB 能答，Polars 答不了**（只能答「几个码点」，那不是同一个问题）。

### 8. 截断到 2 个字：一边切碎 emoji，一边切不动

「取前两个字符」在有 emoji 的文本上很容易出事。样本 = 家庭 emoji（7 码点，1 个字）：

| 写法 | 结果（码点） | 码点数 | 是不是完整的字 |
| --- | --- | --- | --- |
| DuckDB `substring(s, 1, 2)` | U+1F468 U+200D | 2 | ❌ 切碎了 |
| DuckDB `left(s, 2)` | U+1F468 U+200D | 2 | ❌ 切碎了 |
| DuckDB `substring_grapheme(s, 1, 2)` | U+1F468 U+200D U+1F469 U+200D U+1F467 U+200D U+1F466 | 7 | ✅ 完整 |
| DuckDB `left_grapheme(s, 2)` | 同上（7 个码点） | 7 | ✅ 完整 |
| Polars `str.slice(0, 2)` | U+1F468 U+200D | 2 | ❌ 切碎了 |
| Polars `str.head(2)` | U+1F468 U+200D | 2 | ❌ 切碎了 |

→ DuckDB 的 `substring` / `left` 按**码点**切，
家庭 emoji 被切成「U+1F468 + 一个零宽连接符」—— 半个 emoji，渲染出来是方块。

→ DuckDB 的 `substring_grapheme` / `left_grapheme` 按**字**切，
要 2 个字就给你 2 个字（这串本来就只有 1 个字，7 个码点一个不少）。

→ **Polars 侧两个写法都按码点切**，出来的结果和 DuckDB 的 `substring` 一样：

- `str.slice(0, 2)` = U+1F468 U+200D
- `str.head(2)` = U+1F468 U+200D

—— 也就是说 **Polars 没有「按字截断」这条路**。

→ 这不是「Polars 少个函数」这么轻：**「取前 N 个字」在 Polars 侧要么做不到，
要么拿 `len_chars` 近似 —— 而近似出来的是码点数，emoji 会被切碎。**

### 9. 大小写映射会改长度（这次是 upper）

`collation_demo.py` 第 7 节讲过 `lower()`：
DuckDB `lower('İ')` = `'i'`（1 个码点），Polars = `'i'` + U+0307（2 个码点）。
这一节看 **upper**，分歧的形态不一样 —— 不是「多了个组合标记」，
而是**一个字符变成两个字符**。

| 输入 | 含义 | DuckDB `upper()` | 长度 | Polars `to_uppercase()` | 长度 | 一样？ |
| --- | --- | --- | --- | --- | --- | --- |
| ß | 德语小写 sharp s（U+00DF） | U+1E9E | 1 | U+0053 U+0053 | 2 | ❌ 不一样 |
| ﬁ | 连字 fi（U+FB01） | U+FB01 | 1 | U+0046 U+0049 | 2 | ❌ 不一样 |
| İ | 带点大写 I（U+0130） | U+0130 | 1 | U+0130 | 1 | ✅ |
| ǅ | 小写的带车刀 dz（U+01C5） | U+01C4 | 1 | U+01C4 | 1 | ✅ |
| ẞ | 大写 sharp s（U+1E9E） | U+1E9E | 1 | U+1E9E | 1 | ✅ |

→ `ß` 的完整大写映射是 **'SS'**（两个字符），`ﬁ` 的是 **'FI'**。
DuckDB 用的是**简单映射**，只给 `'ẞ'`（U+1E9E，仍是 1 个字符）、`ﬁ` 原样不动；
Polars 用的是**完整映射**，真的给 `'SS'`（2 个字符）、`'FI'`（2 个字符）。

→ 长度变了意味着：**同一列里 `ß` 和 `ss` 在 DuckDB 侧是两个键，
在 Polars 侧（upper 之后）会撞成一个键。**
拿 `upper(x)` 当去重键，两边的去重结果就不一样。

→ 顺带：Polars 还有 `to_titlecase`，DuckDB **一个 titlecase 函数都没有**：

| 写法 | 结果 |
| --- | --- |
| DuckDB `initcap` | ❌ Catalog Error: Scalar Function with name initcap does not exist! |
| DuckDB `title` | ❌ Catalog Error: Scalar Function with name title does not exist! |
| DuckDB `to_titlecase` | ❌ Catalog Error: Scalar Function with name to_titlecase does not exist! |
| Polars `to_titlecase('istanbul ßeta')` | `'Istanbul Sseta'` |

### 10. 代价：200,000 行字符串规范化各要多久

用 `orders.parquet` 的列拼一条中文长文本，再叠上重音拉丁字母和 emoji。

- 数据源：`orders.parquet`，1,000,000 行
- 实际取用 200,000 行，每行一条中文长文本（含重音字母和 ZWJ emoji）
- 口径核对：NFC 之后的总长度 DuckDB = 3,600,000，Polars = 3,600,000，一致 = True

| 写法 | 做什么 | 中位数 (ms) | 最快 (ms) |
| --- | --- | --- | --- |
| DuckDB `sum(length(s))` | 只测基线（不规范化） | 3.5 | 3.2 |
| Polars `sum(len_chars)` | 只测基线（不规范化） | 2.4 | 2.2 |
| DuckDB `nfc_normalize` | NFC 规范化 | 116.5 | 115.5 |
| Polars `normalize('NFC')` | NFC 规范化 | **120.8** | 120.5 |
| DuckDB `strip_accents` | 剥拉丁重音 | 115.9 | 114.7 |
| Polars NFKD + 去组合标记 | NFKD 再剥标记 | 120.7 | 119.2 |

→ **NFC 两边基本一个量级**：DuckDB 116.5 ms vs Polars 120.8 ms
（各自的基线是 3.5 / 2.4 ms，规范化本身大约是基线的 **33.3× / 50.3×**）

→ **strip_accents 那两行不是一回事，别拿它们比速度**：
DuckDB 115.9 ms 做的是「拉丁重音剥离」，
Polars 120.7 ms 做的是「NFKD 分解 + 剥标记」——
后者多做一整趟分解，而且**输出的字符串也不一样**（第 6 节）。

→ 口径说明：200,000 行、每行一条含中文 + 重音字母 + ZWJ emoji 的文本；
测的是「规范化 + 取长度 + 求和」整条链路，两边的求和结果一致，
所以比的是时间不是不同的活儿。

### 小结

1. **肉眼一样不等于字节一样**：预组合 é 和分解形在两个引擎眼里都是两个不同的键 ——
   去重多一个、join 漏一半，**两边一样错**。
2. **两边都支持 NFC，实测逐样本一致** —— 这是唯一的跨引擎安全路径。
   规范化之后再去重、再 join，结果才对得上。
3. **DuckDB 只有 NFC**：NFD / NFKC / NFKD 都不存在（Catalog Error）。
   ①→1、ﬁ→fi、Ⅻ→XII 这类兼容字符，DuckDB 侧补不了。
4. **`strip_accents` ≠ NFKD + 去组合标记**：DuckDB 那个是拉丁重音剥离器，
   ﬁ/①/Ⅻ/ø/ß 原样不动；Polars 那条路把兼容字符也拆开了 —— 两边给出的键集合不一样。
5. **grapheme 是 DuckDB 独有的能力**：`length_grapheme` / `substring_grapheme` /
   `left_grapheme` / `right_grapheme` 都有，Polars 2.2 一个都没有 ——
   「取前 N 个字」在 Polars 侧做不到。
6. **大小写映射会改长度**：`upper('ß')` 在 DuckDB 侧是 `'ẞ'`（1 字符），
   在 Polars 侧是 `'SS'`（2 字符）。拿 `upper(x)` 当去重键，两边结果不同。

→ 一句话：**Unicode 这层的风险不在「存不下」，在「看起来是同一个」。**
两边的共同解法是「比较前先 NFC」；两边各自缺的函数
（DuckDB 缺 NFKD，Polars 缺 grapheme）得看业务是否真的用到。

## 数学函数语义：同一个 log()，两个底数

`uv run python src/math_demo.py`

迁移 SQL 的时候最容易抄错、也最难发现的一类差异：**同名函数，含义不同**。

### 1. `log()` 的底数不一样

DuckDB 的 `log(x)` 是 **log10**，Polars（和 Python `math.log`）的 `log(x)` 是**自然对数**：

| x | DuckDB `log(x)` | Polars `log(x)` |
| --- | --- | --- |
| 1 | 0.0 | 0.0 |
| 10 | 1.0 | 2.302585092994046 |
| 100 | 2.0 | 4.605170185988092 |
| 1000 | 3.0 | 6.907755278982137 |
| exp(1) | 0.4342944819032518 | 1.0 |

跟确切答案（Python 的 `math`）比：x = 10/100/1000/exp(1) 四行，DuckDB 全对，Polars 全错 —— 差的倍数是 ln(10) ≈ 2.3026。

**为什么这个坑特别难发现**：不报错（两边都是 DOUBLE）、不改类型（schema 对账是通的）、结果「看起来正常」（自然对数也是一条正常的曲线，画出来甚至更平滑）。而且**错的方向一致**：所有数都偏小，所以「阈值筛选」这类逻辑会系统性地多选中一批行。

> DuckDB 的 `log` ≈ PostgreSQL 的 `log10`，**不是** PostgreSQL 的 `log`。从 Postgres 迁到 DuckDB（或者反过来）的人会以为两边一致 —— 实测不一致。Polars 这边跟 Python 内置一致，反而是「多数派」。

### 2. 迁移对照表

| DuckDB 写法 | DuckDB 实际含义 | Polars 写法 | 两边有同名函数吗 |
| --- | --- | --- | --- |
| `log(x)` | log10(x) | `log(x)` | ✅ 有（含义不同） |
| `log10(x)` | log10(x) | `log10(x)` | ✅ 有 |
| `ln(x)` | ln(x) | `log(x)` | ✅ 有 |
| `log(b, v)` | 以 b 为底的 v 的对数 | `log(v) / log(b)` | ❌ 没有 |
| `log2(x)` | log2(x) | `log(x) / log(2)` | ❌ 没有 |
| `log1p(x)` | —— | `log1p(x)` | ❌ 没有 |
| `cbrt(x)` | cbrt(x) | `cbrt(x)` | ✅ 有 |
| `factorial(n)` | factorial(n) → HUGEINT | —— | ❌ 没有 |
| `gamma(x)` | gamma(x) | —— | ❌ 没有 |
| `lgamma(x)` | lgamma(x) | —— | ❌ 没有 |

逐个验一遍（x = 1000、b = 10）：

| 表达式 | DuckDB | Polars | 一致吗 |
| --- | --- | --- | --- |
| `ln(1000)` ↔ `log(1000)` | 6.907755278982137 | 6.907755278982137 | ✅ 一致 |
| `log10(1000)` | 3.0 | 2.9999999999999996 | ❌ 不一致 |
| `log(10, 1000)` ↔ `log(1000)/log(10)` | 3.0 | 2.9999999999999996 | ❌ 不一致 |
| `log2(1024)` ↔ `log(1024)/log(2)` | 10.0 | 10.0 | ✅ 一致 |

三条要记住的：

1. **`log` 在 DuckDB 是 log10、在 Polars 是 ln** —— 抄过去必错。DuckDB 的 `ln` 写成 Polars 的 `log`；DuckDB 的 `log` 写成 Polars 的 `log10`。
2. Polars **没有** `ln`（它的 `log` 本身就是 ln），也**没有**双参数的 `log(b, v)`。
3. 用除法凑出来的底数（`log(v)/log(b)`）**精度不如原生函数** —— 上面那张表里 `log10(1000)` 差的就是这 1 个 ULP。

另外，DuckDB 双参数 log 的**参数顺序**跟数学课本是反的：

```
DuckDB log(10, 1000)  = 3.0                 ← 以 10 为底，1000 的对数
DuckDB log(1000, 10)  = 0.3333333333333333  ← 以 1000 为底，10 的对数
```

跟 PostgreSQL 的 `log(b, x)` 同序（先底数后真数），跟数学课本上的 `log_x(y)` 相反 —— 抄错一次就差了一个倒数。

### 3. 浮点精度：`log10(1000)` 不是精确的 3

| x | DuckDB `log10(x)` | Polars `log10(x)` | DuckDB 偏差 | Polars 偏差 |
| --- | --- | --- | --- | --- |
| 10 | 1.0 | 1.0 | 0 ULP | 0 ULP |
| 100 | 2.0 | 2.0 | 0 ULP | 0 ULP |
| 1000 | 3.0 | 2.9999999999999996 | 0 ULP | **1 ULP** |
| 10000 | 4.0 | 4.0 | 0 ULP | 0 ULP |
| 100000 | 5.0 | 5.0 | 0 ULP | 0 ULP |
| 1000000 | 6.0 | 5.999999999999999 | 0 ULP | **1 ULP** |

（ULP = unit in the last place，双精度在该数量级上的最小间隔。）

`log10(1000) = 3.0` 在 DuckDB 里是**真的等于 3.0**（不是约等于）：`DuckDB log10(1000) = 3.0` 相等判定 True，`Polars log10(1000) = 3.0` 相等判定 **False**。

**这 1 个 ULP 在实务里会咬人**：

- 「取整后再比」：`floor(log10(x))` —— DuckDB 给 **3**（千位），Polars 给 **2**（百位）；
- 「等值分组」：`GROUP BY log10(x)` 把本该同组的行分到了两组；
- 「精确等于」的断言：`WHERE log10(x) = 3.0` 两边命中行数不同。

> 所以「两边数值一致」这句话要打个折扣：数学函数返回的是**近似值**，两个引擎的舍入点不同，最后一位对不上是常态。**不要用浮点数学函数的结果做等值判断** —— 两个引擎都别这么用。

### 4. 定义域边界：这一族两边完全一致

| 表达式 | DuckDB | Polars | 一样吗 |
| --- | --- | --- | --- |
| `log(0)` | -inf | -inf | ✅ |
| `log(-1)` | nan | nan | ✅ |
| `ln(0)` | -inf | -inf | ✅ |
| `sqrt(-1)` | nan | nan | ✅ |
| `pow(-8, 1/3)` | nan | nan | ✅ |

都是 IEEE 754 的行为：`log(0)` = **-inf**（不报错，也不是 0），`log(-1)` / `sqrt(-1)` = **nan**。

顺带一个坑：同一个表达式，**Python 给的是复数**：

```
Python (-8.0) ** (1/3)  ->  (1.0000000000000002+1.7320508075688772j)
Polars pow(-8, 1/3)    ->  nan
DuckDB pow(-8, 1/3)    ->  nan
```

负数的分数次幂要单独处理，别指望三个地方一致。（DuckDB 和 Polars 都有 `cbrt`，对负数都给正确的实数立方根：`cbrt(-8)` = -2.0 —— 别拿 `pow(x, 1/3)` 当立方根。）

### 5. NaN 与 inf：静默，但不会自己消失

IEEE 754 说「NaN 参与任何比较都是 false」，**两个引擎都没照 IEEE 做**：

| 表达式 | DuckDB | Polars |
| --- | --- | --- |
| `nan > 0` | **True** | **True** |
| `nan < 0` | False | False |
| `nan = nan` | **True** | **True** |
| `nan != nan` | False | False |

两边都把 NaN 当成「比任何数都大」，而且 `nan = nan` 判成 True。所以 **`WHERE log(x) > 0` 不会把 nan 行滤掉** —— 实测两边都命中 1 行，都不报错。

> 结论要反着记：**NaN 会「混进去」，而不是「被滤掉」**。想把它挡在外面，得显式写 `WHERE NOT isnan(x)`（DuckDB）/ `WHERE ~pl.col('x').is_nan()`（Polars）。

溢出边界两边也一致（IEEE 754 双精度上限约 1.8e308）：

| 表达式 | DuckDB | Polars | 一样吗 |
| --- | --- | --- | --- |
| `exp(709)` | 8.218407461554972e+307 | 8.218407461554972e+307 | ✅ |
| `exp(709.7)` | 1.6549840276802644e+308 | 1.6549840276802644e+308 | ✅ |
| `exp(710)` | **inf** | **inf** | ✅ |
| `exp(-800)` | 0.0 | 0.0 | ✅ |

**inf 是「静默」的**：两边都不报错，inf 会顺着 `+ - *` 传播，最后拿去算平均值可能得到 nan 而不是报错。想让它炸得自己检查：`isfinite(x)` / `isinf` / `isnan`（DuckDB）、`is_finite()` / `is_infinite()` / `is_nan()`（Polars）。

> 提醒：这里说的 inf 是**浮点溢出**（IEEE 754），两边一致。整数溢出是另一回事（DuckDB 报错、Polars 静默绕回，见 `数值与算术边界`）；DuckDB 还有第三种（`DOUBLE` → `DECIMAL`、超长的 `factorial` 报 Out of Range）。三种别混。

### 6. 三角函数与 π：两边逐位相同

| 表达式 | DuckDB | Polars | 一样吗 |
| --- | --- | --- | --- |
| `sin(pi)` | 1.2246467991473532e-16 | 1.2246467991473532e-16 | ✅ |
| `cos(pi)` | -1.0 | -1.0 | ✅ |
| `tan(pi)` | -1.2246467991473532e-16 | -1.2246467991473532e-16 | ✅ |
| `cos(pi/2)` | 6.123233995736766e-17 | 6.123233995736766e-17 | ✅ |

π 是无理数，双精度只能存一个近似值，所以 `sin(pi)` **不是 0**。两边逐位相同 —— 实务影响是 `sin(pi) == 0` 这种判断永远不成立，要判断「角度在整数圈上」得用容差（`abs(sin(pi())) < 1e-12`）。

> 三角函数这一族**没有语义差异**。差异集中在**函数命名**（log / ln / log2 / log1p）上，不在数学本身。

### 7. 函数集合对不齐

候选 32 个数学函数名逐个查两边：

| 函数名 | DuckDB | Polars |
| --- | --- | --- |
| `log` / `log10` / `exp` / `pow` / `sqrt` / `cbrt` | ✅ | ✅ |
| `degrees` / `radians` / `sin` / `cos` / `tan` | ✅ | ✅ |
| `sinh` / `cosh` / `tanh` / `abs` / `sign` | ✅ | ✅ |
| `ln` / `log2` / `power` / `factorial` / `gamma` / `lgamma` | ✅ | ❌ |
| `asin` / `acos` / `atan` / `atan2` / `even` / `trunc` / `pi` | ✅ | ❌ |
| `log1p` / `erf` / `erfc` | ❌ | ✅ |

- DuckDB 有 **29** 个（独有 13 个），Polars 有 **19** 个（独有 3 个），两边都有 16 个。
- 值得注意：**Polars 有 `log1p`，DuckDB 没有** —— 这次是 Polars 领先，DuckDB 侧得自己写 `ln(1+x)`。
- `factorial` 的返回类型是 **HUGEINT**（不是 DOUBLE）：`factorial(20)` = 2432902008176640000，用 DOUBLE 存会丢精度。负数会**报错**（`OutOfRangeException`），不是返回 nan。

### 8. 代价：跑得一样快，所以更不会有人发现算错了

200 万行正数（本机实测，**串行跑**，重复取中位数）：

| 实现 | 中位数 (ms) | 最快 (ms) | 结果 |
| --- | --- | --- | --- |
| DuckDB `log10(v)` | 5.9 | 4.6 | 9441288.0397 |
| DuckDB `log(v)` ← 其实是 log10 | 6.0 | 5.8 | 9441288.0397 |
| DuckDB `ln(v)` | 3.8 | 3.7 | 21739369.0989 |
| Polars `log10(v)` | 13.5 | 13.2 | 9441288.0397 |
| Polars `log(v)` ← 其实是自然对数 | 13.1 | 13.0 | 21739369.0989 |

> 口径：输入已物化成 parquet，两边读同一份数据；计时的只有「对这一列做对数再求和」这一步（不含读盘）。

**耗时看不出任何区别** —— 对数都是硬件级的一两条指令。也就是说：性能监控、跑批时长、profile 上**没有任何线索**提示你算错了；唯一能发现问题的只有「拿已知答案对账」。

最后两行的**结果**才是重点：DuckDB 的 `log(v)` 和 `log10(v)` 结果相同，Polars 的 `log(v)` 跟它们差 ln(10) 倍 —— 性能表上这两行长得一模一样，这正是「静默算错」的可怕之处。

> 实务建议：**迁移时把数学函数列成一张对照表逐个核**，不要靠「跑起来没报错」来判断迁移对了。

## 字符串相似度与编辑距离：DuckDB 有 8 个，Polars 有 0 个

`uv run python src/similarity_demo.py`

跟 `fts_demo.py` 同一类问题：**能力差距**，而不是语义差异 —— 但这一节还多一件事：
**DuckDB 在 2.0.0 → 2.0.1 之间改了这 8 个函数的语义**（字节级 → 字符级），
而且改得**静默**。

### 1. API 清单：DuckDB 8 个，Polars 0 个

DuckDB 里标着 `text_similarity` 分类的函数有 **8** 个：

| 函数 | 返回类型 | 管什么事 |
| --- | --- | --- |
| `levenshtein` | BIGINT | 编辑距离（插入/删除/替换） |
| `damerau_levenshtein` | BIGINT | 编辑距离，**允许换位**（无限制） |
| `editdist3` | BIGINT | 编辑距离，允许**一次**相邻换位（OSA） |
| `hamming` | BIGINT | 逐位不同的个数（要求等长） |
| `mismatches` | BIGINT | 同上 |
| `jaro_similarity` | DOUBLE | 相似度 0~1 |
| `jaro_winkler_similarity` | DOUBLE | 相似度 0~1（**公共前缀加权**） |
| `jaccard` | DOUBLE | 集合相似度 0~1 |

Polars 侧：字符串命名空间一共 **48** 个方法，其中跟相似度/编辑距离相关的有 **0** 个；整个 Expr API（225 个方法）里也是 **0** 个。

> 不是「弱一点」，是**这一层不存在**。要用只能自己写。

「换位」这件事三个函数给出不同答案：

```
levenshtein('CA','ABC')         = 3
editdist3('CA','ABC')           = 3
damerau_levenshtein('CA','ABC')  = 2
```

拼写纠错一般要用 `damerau_levenshtein`。Jaro 与 Jaro-Winkler 的区别在**公共前缀加权**：`jaro('DIXON','DICKSONX')` = 0.7667，`jaro_winkler` = 0.8133。

边界行为：`hamming` / `mismatches` 要求两边等长（不等长直接 `InvalidInputException`），`jaccard` 要求至少 2 个字符；`levenshtein(NULL,'a')` 返回 NULL（不报错）。

### 2. 2.0.1 上这 8 个函数**按 UTF-8 字符算**（2.0.0 上是按字节算的）

一个中文字占 3 个字节、一个 emoji 占 4 个字节。如果函数按字符算，差一个字就是 1；按字节算，就是 3 / 4。

下表是 `similarity_demo.py` 的实测输出 —— 它同时跑 DuckDB 内置函数和两个 Python 参考实现（一个按字符、一个按字节），逐值对账：

| a | b | DuckDB | 字符级参考 | 字节级参考 | 跟谁一致 |
| --- | --- | --- | --- | --- | --- |
| 无线蓝牙耳机 | 蓝牙无线耳机 | 4 | 4 | 10 | ✅ 字符级 |
| 无线蓝牙耳机 | 无线蓝牙耳機 | 1 | 1 | 2 | ✅ 字符级 |
| 中文 | 中 | 1 | 1 | 3 | ✅ 字符级 |
| 中文 | 中中 | 1 | 1 | 3 | ✅ 字符级 |
| a中 | 中a | 2 | 2 | 2 | 两个都一样 |
| 🐱🐶 | 🐱 | 1 | 1 | 4 | ✅ 字符级 |
| é | e | 1 | 1 | 2 | ✅ 字符级 |
| kitten | sitting | 3 | 3 | 3 | 两个都一样 |
| abc | abd | 1 | 1 | 1 | 两个都一样 |

Jaro 家族和 `jaccard` 也是字符级：

| a | b | DuckDB | 字符级 | 字节级 |
| --- | --- | --- | --- | --- |
| a中 | 中a | 0.0000 | 0.0000 | 0.8333 |
| 无线蓝牙耳机 | 蓝牙无线耳机 | 0.8889 | 0.8889 | 0.9074 |
| kitten | sitting | 0.7460 | 0.7460 | 0.7460 |

`jaccard` 也一样（它算的是「元素集合」的 Jaccard 系数）：`'无线蓝牙'` vs `'无线蓝牙耳机'` → DuckDB **0.6667** = 字符级，字节级是 0.7857。

### 3. ⚠️ 版本之间变了语义：同一段 SQL，两个版本两个数

**2.0.0 上这 8 个函数全部按 UTF-8 字节算**，2.0.1 全改成了按字符算：

| a | b | 2.0.0 | 2.0.1 | 差多少 |
| --- | --- | --- | --- | --- |
| 无线蓝牙耳机 | 蓝牙无线耳机 | 10 | 4 | +6 |
| 中文 | 中 | 3 | 1 | +2 |
| 🐱🐶 | 🐱 | 4 | 1 | +3 |
| é | e | 2 | 1 | +1 |

**同一个阈值 `levenshtein <= 2`，两个版本判出来的集合不一样，而且不报错、不告警。**
升级前后的结果要能对上，只能自己把数据重跑一遍对账。

> **这一条不是「改了语义」，是「把实现改对了」。**
> DuckDB 自己的函数说明，两个版本里**都**写着 "Characters" ——
> `jaccard` 的原文是「Characters of different cases (e.g., `a` and `A`) are considered different」。
> 也就是说 **2.0.0 的实现跟它自己的文档对不上**（文档说字符、实现算字节），
> 2.0.1 是把实现改成了文档一直声称的样子。
> 但对已经在 2.0.0 上跑出结果的人来说，效果是一样的：**数字变了**。

**为什么曾经是字节**：编辑距离的实现是「两个等长数组的 DP」，按字节做最省事 —— 不用管 Unicode 的码点宽度，也不用担心组合字符。对英文（1 字母 1 字节）完全没问题，对中文就变成了「一个汉字 = 3 次编辑」。

### 4. 真实用例：中文商品名去重，2.0.1 上跟字符级语义完全对上

拿 `无线蓝牙耳机 降噪版` 当基准，逐个比（levenshtein）：

| 商品名 | DuckDB 2.0.1 | 字符级距离 | 2.0.0 的距离 | `<= 2` 命中？2.0.1 | `<= 2` 命中？2.0.0 |
| --- | --- | --- | --- | --- | --- |
| 无线蓝牙耳机 降喑版 | 1 | 1 | 2 | ✅ 命中 | ✅ 命中 |
| 无线蓝牙耳机 降暗版 | 1 | 1 | 3 | ✅ 命中 | ❌ 漏掉 |
| 无线蓝牙耳机 降燥版 | 1 | 1 | 3 | ✅ 命中 | ❌ 漏掉 |
| 无线蓝牙耳机降噪版 | 1 | 1 | 1 | ✅ 命中 | ✅ 命中 |
| 蓝牙无线耳机 降噪版 | 4 | 4 | 10 | ✗ 没中 | ✗ 没中 |
| 无线蓝牙耳机 降噪版 Pro | 4 | 4 | 4 | ✗ 没中 | ✗ 没中 |
| 无线蓝牙耳机 降噪版 2 | 2 | 2 | 2 | ✅ 命中 | ✅ 命中 |
| 便携式投影仪 1080P | 11 | 11 | 27 | ✗ 没中 | ✗ 没中 |
| 机械键盘 87键 青轴 | 11 | 11 | 24 | ✗ 没中 | ✗ 没中 |
| 人体工学椅 网布 | 9 | 9 | 23 | ✗ 没中 | ✗ 没中 |
| 空气炸锅 5L | 9 | 9 | 25 | ✗ 没中 | ✗ 没中 |
| 保温杯 500ml 不锈钢 | 12 | 12 | 25 | ✗ 没中 | ✗ 没中 |
| 智能手表 GPS 心率 | 11 | 11 | 21 | ✗ 没中 | ✗ 没中 |
| 跑步机 家用 可折叠 | 9 | 9 | 27 | ✗ 没中 | ✗ 没中 |
| 扫地机器人 自动集尘 | 10 | 10 | 26 | ✗ 没中 | ✗ 没中 |

整份商品名列表（23 条）上跑下来：**2.0.1 用 `levenshtein <= 2` 判近似重复命中 5 条，字符级语义下应该命中 5 条 —— 一个不多一个不少。**
同一个阈值在 2.0.0 上只命中 **3** 条，漏了 2 条。

**2.0.0 上为什么会漏** —— 看这三个错别字的 UTF-8 字节：

```
噪  = U+566A  ->  E5 99 AA
喑  = U+5591  ->  E5 96 91
暗  = U+6697  ->  E6 9A 97
燥  = U+71E5  ->  E7 87 A5
```

「噪」和「喑」的**首字节相同**（E5），只差后 2 个字节 → 距离 2；「噪」和「暗」「燥」的首字节就不同 → 差 3 个字节 → 距离 3。

**同一条阈值，对三个语义上完全等价的错别字，给出了两个不同的答案**：命中一个、漏掉两个。阈值定 2 也不对、定 3 也不对 —— 因为**字节距离不是「差几个字」的可靠代理**。2.0.1 上这三个错别字的距离全是 1，一次编辑，符合直觉。

反过来也成立 —— 距离小不代表语义上近：

- `无线蓝牙耳机 降噪版` vs `无线蓝牙耳机 降噪版 2` → 距离 **2**（多了「 2」两个字符，是**另一个商品**，却被 `<= 2` 判成重复）；
- `无线蓝牙耳机 降噪版` vs `蓝牙无线耳机 降噪版` → 距离 **4**（只是把「无线蓝牙」和「耳机」调了个位置；2.0.0 的字节级距离是 **10** —— 移动在字节层面是「删掉 + 插进去」，代价翻倍）。

> 阈值这件事**跟字节级还是字符级无关**，是阈值本身的问题：字符级距离 2 以内，两边确实只差 1 个字，但「多一个后缀」也正好差 2 个字。想要阈值真正有意义，得看**差的是不是同一处**，不能只看距离。

### 5. Polars 侧只能手写，代价是 27.8×

20000 对「原串 + 改了一个字的串」（本机实测，**串行跑**）：

| 实现 | 中位数 (ms) | 最快 (ms) | 结果 |
| --- | --- | --- | --- |
| DuckDB `levenshtein`（内置，字符级） | 22.5 | 22.4 | 20000.0000 |
| DuckDB `jaro_similarity`（内置，字符级） | 7.4 | 7.2 | 19168.2406 |
| Polars `map_elements` 手写（字符级） | 625.2 | 623.4 | 20000.0000 |
| Polars `map_elements` 手写（字节级） | 1652.4 | 1650.4 | 33792.0000 |

> 口径：输入已物化成 parquet，两边读同一份数据；计时的只有「算这一列距离」这一步（不含读盘），重复取中位数。

Polars 手写比 DuckDB 内置慢 **27.8×**（625.2 / 22.5）。原因有三层：

- DuckDB 的 `levenshtein` 是**向量化**的 C++ 实现，一列算一列，线程池铺开；
- `map_elements` 是**逐行**调用 Python 函数，每次都要跨一次 Python ↔ Rust 边界；
- 手写的 DP 本身还是 O(n·m) 的 Python 双层循环。

所以「Polars 没有内置相似度函数」的代价不是「写起来麻烦」，是**慢一个数量级** —— 数据量小的时候无所谓，几百万对就是分钟级的差别。

**顺带一条好消息**：2.0.1 之后，Polars 侧手写的**字符级**实现**第一次跟 DuckDB 内置函数对得上**（2.0.0 上中文全是「❌ 不一致」，因为那时 DuckDB 按字节）。要是你的目标是**跟 2.0.0 的老结果对上**，那 DuckDB 2.0.1 的内置函数**给不出**字节级的数了 —— 只能自己在 SQL 里按字节算，或者把 2.0.0 的结果先存下来当基线。

**Polars 侧的现实选项**：

1. `map_elements` + Python 函数 —— 简单，但慢（上面这个）；
2. 用 Polars 的 Rust 扩展（`polars-plugin` / `py-polars` 插件）自己写 —— 快，但要多一门 Rust 工具链；
3. 换到 DuckDB 那边算 —— 这就是本项目在做的事；
4. 实在需要字符级语义、又不想写 Rust：`str.split('')` 能把字符串拆成字符列表（实测可以），可以基于它做向量化的比较 —— 但**编辑距离本身还是得自己写**，拆字符只是省掉编码那一步。

### 6. 英文对照：字符级和字节级在英文上完全重合

英文的坑要小得多 —— 1 个字母 = 1 个字节，字符级和字节级完全重合：

| a | b | DuckDB | 字符级 | 字节级 |
| --- | --- | --- | --- | --- |
| wireless earbuds | wireless earbud | 1 | 1 | 1 |
| portable projector | portable projectors | 1 | 1 | 1 |
| mechanical keyboard | mechanical keyboards | 1 | 1 | 1 |
| air fryer 5l | air fryer 5L | 1 | 1 | 1 |

> 三个数完全一样，所以字节级这个坑在英文数据上看不出来 —— 这就是为什么这个差异能活这么久：**英文语料上一切正常，一换中文就全错**。

另外注意大小写：`levenshtein('air fryer 5l','air fryer 5L')` = 1 —— 大小写不同算**一次编辑**，不会自动忽略大小写。想忽略得自己先 `lower()`（两边都这样，没有内置的 insensitive 版本）。

## Parquet 元数据内省与行组裁剪：zonemap 在哪儿，剪掉了多少

`uv run python src/parquet_meta_demo.py`

Parquet 不是「一坨二进制」—— 它把文件切成一组一组的 **row group**，每个 row group 是一块独立可读的数据，而且**每一列的每一块都自带 min/max 统计**。这些统计就是 **zonemap**，查询时引擎拿谓词一推，就能整组整组地跳过。

这个 demo 分两条线：**内省**（文件里到底写了些什么元数据）和**裁剪**（这些统计在查询时到底起了多大作用）。

### 1. 覆盖面：DuckDB 5 个元数据表函数，Polars 3 个函数

DuckDB 里跟 parquet 有关的表函数有 9 个，其中**元数据**的有 5 个：`parquet_schema` / `parquet_file_metadata` / `parquet_metadata` / `parquet_kv_metadata` / `parquet_full_metadata`。

Polars 侧 parquet 相关的公开函数就这些：`read_parquet` / `scan_parquet` / `read_parquet_schema` / `read_parquet_metadata`（标着 experimental，只给文件级的自定义键值对）/ `scan_parquet(...).collect_schema()`。

把两边摊开对：

| 想知道的元数据 | DuckDB | Polars |
| --- | --- | --- |
| schema（类型名） | `parquet_schema()` | `read_parquet_schema()` |
| parquet 层的原始类型（INT64 / BYTE_ARRAY / repetition_type / logical_type） | `parquet_schema()` | ❌ |
| 文件级：行数 / 行组数 | `parquet_file_metadata()` | ❌ |
| 文件级：写入方 / footer 大小 | `parquet_file_metadata()` | ❌ |
| 文件级：自定义键值对 | `parquet_kv_metadata()` | `read_parquet_metadata()` |
| 行组级：min/max（zonemap） | `parquet_metadata()` | ❌ |
| 行组级：压缩 / 编码 | `parquet_metadata()` | ❌ |
| 行组级：数据页偏移 | `parquet_metadata()` | ❌ |

> **Polars 缺的是「行组级」这一整层** —— 拿不到「第 3 个行组的 min/max 是多少」，也拿不到「这个文件一共有几个行组」，连文件级的行数、行组数、footer 大小都拿不到。想要行组级信息就得自己引 PyArrow（`pq.read_metadata(path)`），那就不是 Polars 的能力了。

`parquet_metadata()` 一共 37 列（2.0.0 是 33 列，2.0.1 新加了 `column_index_offset` / `column_index_length` / `offset_index_offset` / `offset_index_length` 四列 —— **列索引和偏移索引的位置**，也就是 Parquet 里那两种索引在文件中的字节位置），关键的几列是 `row_group_id` / `path_in_schema` / `row_group_num_rows` / `compression` / `encodings` / `stats_min` / `stats_max` / `min_is_exact` / `max_is_exact` / `bloom_filter_offset`。

**一个要纠正的误解**：`sniff_parquet` 这个函数**不存在**。

```
SELECT * FROM sniff_parquet('…');
-- Catalog Error: Table Function with name sniff_parquet does not exist!
```

DuckDB 2.0 只有 `sniff_csv`（给 CSV 猜 schema 和分隔符用的）。Parquet 的 schema 在文件头里写死了，用 `parquet_schema` 查就行，根本不需要「猜」。

### 2. zonemap 长什么样

`parquet_metadata()` 的粒度是**行组 × 列**。排好序那份文件里，`v` 列的行组统计：

| 行组 | 行数 | stats_min | stats_max | 压缩 | 编码 |
| --- | --- | --- | --- | --- | --- |
| 0 | 20,480 | 0 | 20479 | SNAPPY | PLAIN |
| 1 | 20,480 | 20480 | 40959 | SNAPPY | PLAIN |
| 2 | 20,480 | 40960 | 61439 | SNAPPY | PLAIN |
| 3 | 20,480 | 61440 | 81919 | SNAPPY | PLAIN |
| 4 | 20,480 | 81920 | 102399 | SNAPPY | PLAIN |

**每个行组覆盖一段互不重叠的 v 区间** —— 这就是 zonemap：`(min, max)` 之外的值，这个行组里根本不可能有。

打乱那份文件里，同样的列：

| 行组 | 行数 | stats_min | stats_max |
| --- | --- | --- | --- |
| 0 | 20,480 | 0 | 999961 |
| 1 | 20,480 | 29 | 999946 |
| 2 | 20,480 | 15 | 999987 |

**每一组的区间都盖住了整个 [0, N)** —— 区间信息等于没有。

### 3. 裁剪是怎么发生的：`EXPLAIN ANALYZE` 的「Row Groups Scanned」

DuckDB 的 `EXPLAIN ANALYZE` 会直接报出扫了几个行组。两份数据内容完全一样，只是落盘时的行组布局不同：

| 文件 | 谓词 | 扫了几个行组 | 剪掉了 |
| --- | --- | --- | --- |
| 排好序 | `WHERE v = 500000` | **1 / 49** | 48/49 省掉 |
| 打乱 | `WHERE v = 500000` | **49 / 49** | 0/49 省掉 |
| 排好序 | `WHERE v = 0` | 1 / 49 | 48/49 省掉 |
| 打乱 | `WHERE v = 0` | **1 / 49** | 48/49 省掉 |
| 排好序 | `WHERE v = 999999` | 1 / 49 | 48/49 省掉 |
| 打乱 | `WHERE v = 999999` | **1 / 49** | 48/49 省掉 |
| 排好序 | `WHERE v BETWEEN 500000 AND 500010` | 1 / 49 | 48/49 省掉 |
| 打乱 | `WHERE v BETWEEN 500000 AND 500010` | 49 / 49 | 0/49 省掉 |

**但打乱的那份不是「一个都剪不掉」—— 这里有个反直觉的地方**：查全局最小值（v = 0）和全局最大值（v = N-1）时，**打乱的那份也只扫 1 个行组**。原因：装着 0 的那个行组，它的 `stats_min` 恰好就是 0；装着 N-1 的那个行组，它的 `stats_max` 恰好就是 N-1。

> 也就是说：**打乱的数据不是完全不能剪，只是只有极值能剪。**「值在中间」的普通点查，照样得扫全部 49 个行组。

三个值得注意的地方：

1. **范围查也受益**：排好序时 `BETWEEN` 只扫覆盖那段区间的行组。
2. **剪枝靠的是区间，不是「排序」本身** —— 打乱那份剪不动，是因为每组的区间都是 [0, N)；排好序那份剪得动，是因为每组区间互不重叠。
3. **剪掉的是「读 + 解压」，不是「过滤」** —— 被跳过的行组连数据页都不用碰，这才是省时间的大头。

顺带看一眼逻辑计划：`EXPLAIN` 里写的是 `PARQUET_SCAN` + `Filters: v = 100000`，**看不出**有没有剪枝 —— 真正扫了几个行组只有 `EXPLAIN ANALYZE` 知道。（`索引与点查` 那节也踩过这个坑：`EXPLAIN` 说走 Seq Scan，实际有没有用索引要看 `EXPLAIN ANALYZE`。）

> 顺带提醒一句：**「计划里写着 `Filters:`」≠「reader 跳过了数据」** ——
> 前者是计划层面，什么谓词都能塞进去；后者要统计能证明才行
> （`id % 2 = 0` 计划里有 `Filters:`，但 8 个行组一个都没剪）。
> 三个 reader 的读盘对账表在 `查询计划：EXPLAIN 与投影裁剪` 那一节；
> 「到底跳没跳过那个行组」怎么直接量，见 `行组裁剪的探针` 那一节。

### 4. Polars 侧：只有一个开关，看不到过程

Polars 的 `scan_parquet` 有个 `use_statistics` 参数（默认 True），但**不告诉你**剪掉了多少 —— 没有等价的「Row Groups Scanned」。在这个接口上，能看到的只有「快了多少」。

100 万行 / 49 个行组（本机实测，**串行跑**，四种组合**交替**跑 9 轮取中位数；
下面这张表是同一份代码连跑 5 遍后的中位数）：

| 文件 | use_statistics | 中位数 (ms) | 最快 (ms) |
| --- | --- | --- | --- |
| 排好序 | True | **1.3** | 1.1 |
| 排好序 | False | 3.5 | 2.7 |
| 打乱 | True | 3.3 | 2.8 |
| 打乱 | False | 3.5 | 2.9 |

排好序那份**开着快了 2.7 倍**（3.5 / 1.3）（49 个行组里 48 个能被 min/max 直接排除）；打乱那份**开不开基本没差别**（3.3 vs 3.5 ms，比值 1.06×）—— 49 个行组的 min/max 挨个比了一遍，结果一个也剪不掉，但反正整个文件都得读，那份检查的钱小到测不出来。

> 「基本没差别」不是猜的：这一档的单次样本分别落在 **2.6~6.0 ms** 和 **2.7~7.4 ms** 之间（5 轮重跑的合计区间），
> 1.06× 的比值比样本本身的抖动还小 —— **比值小于噪声，就只能写「没差别」**。
>
> ⚠️ 这一条是被**重测**改掉的：先前按「先跑完 True 的 9 次、再跑 False 的 9 次」分组测，
> 后跑的那组会吃到前一组刚把 page cache 焐热的便宜，读出来是「False 反而快 1.3 倍」。
> 改成**交替**测之后，结论回到「没差别」。**谁先跑谁吃亏** —— 分组测出来的快慢是假的。

> **机制是同一个**（zonemap 剪枝），只是 Polars 不告诉你内部发生了什么。

> ⚠️ 但「不告诉你」≠「测不了」：「不告诉你」说的是**没有计数器**，
> 不是**没有观测办法**。把行组的数据页弄坏、看报不报错，就能直接测出 Polars 到底跳没跳那个行组。
> 实测结论：**Polars 会剪**（`use_statistics=True`），`use_statistics=False` 才不剪。
> 见 `行组裁剪的探针` 那一节。

### 5. 代价：剪枝到底值多少时间

100 万行 / 49 个行组 / 40 MB 文件（本机实测，**串行跑**，七种实现**交替**跑）：

| 实现 | 中位数 (ms) | 最快 (ms) | 结果 | 扫了几个行组 |
| --- | --- | --- | --- | --- |
| DuckDB 排好序 · 点查 | **4.0** | 3.9 | 32 | **1 / 49** |
| DuckDB 打乱 · 点查 | 7.0 | 6.6 | 32 | 49 / 49 |
| DuckDB 排好序 · 全表扫 | 15.9 | 14.6 | 32,000,000 | 49 / 49 |
| Polars 排好序 · 点查 `use_statistics=True` | 3.1 | 2.9 | 32 | — |
| Polars 排好序 · 点查 `use_statistics=False` | 7.2 | 4.7 | 32 | — |
| Polars 打乱 · 点查 `use_statistics=True` | 6.1 | 4.9 | 32 | — |
| Polars 排好序 · 全表扫 | 15.7 | 12.9 | 32,000,000 | — |

> 口径：两边读同一份文件；表里的数是同一份代码连跑 5 遍后每格取中位数；查的都是 payload 列的总长度（**逼引擎真的去读数据页** —— 用 `count(*)` 的话在 parquet 上是元数据优化，根本不读数据，拿它当基准等于拿「没读」跟「读了」比）；计时的只有「这一条查询」本身，七种实现**交替**跑，取中位数。共享开发机，单次数字会有抖动，看趋势。

**剪枝省的是「读 + 解压」的钱**：排好序的点查只需要解开 1 个行组，打乱的点查要解开全部，全表扫更是要解开全部行组的全部行。差别不在「过滤」，在「压根没读那部分数据」。

### 6. 跟 `index_demo.py` 的关系：两条路，同一个结论

|  | `index_demo.py` | `parquet_meta_demo.py`（这个） |
| --- | --- | --- |
| 问的问题 | 要不要建 ART 索引 | 文件里到底写了什么元数据 |
| 看数据的角度 | 查询结果 + EXPLAIN ANALYZE | `parquet_metadata()` 的原始输出 |
| 剪枝的证据 | 「Row Groups Scanned」那一行 | `stats_min` / `stats_max` 本身 |
| Polars 侧 | 用 is_in / 哈希 join 代替索引 | 只有一个 `use_statistics` 开关 |
| 落点 | 排序落盘 = 免费索引 | zonemap 就是那个「免费索引」本体 |

**两条路是同一个工程动作的两面**：

- `index_demo.py` 说：「排好序落盘，就不需要索引」；
- 这个 demo 说：「排好序落盘，每个行组的 min/max 就互不重叠，查询时能整组跳过」。

同一件事：**排好序**。一个从「要不要建索引」看，一个从「索引到底长什么样」看。

**两条路的成本差别**：

- **ART 索引**：要额外占磁盘，写入要维护（写放大），而且只对 DuckDB 有效 —— 索引存在 `.duckdb` 文件里，parquet 文件本身还是那个 parquet；
- **zonemap**：**写文件的时候就免费带上了**，零额外成本，任何引擎读 parquet 都能用 —— 这就是它比索引强的地方。

> 所以顺序永远是：**先排好序落盘（免费），不够再考虑索引（要钱）。**

顺带说一句：`index_demo` / `parquet_meta_demo` / `partition_demo` 讲的其实是同一件事的三个面 —— **「让数据物理上挨在一起」，比在逻辑上建结构更划算。**

## 行组裁剪的探针：把「跳没跳过」变成「报没报错」

`src/prune_probe_demo.py`。前面说过一句「Polars 没有 IO 计数器，这层测不了」——
**这句话是错的**。探针不需要计数器：把某个行组的数据页**弄坏**，
reader 跳过它就不报错，读了它就报错 ——「跳没跳过」变成了一个是非题。

### 1. 探针原理：用 parquet 自己的布局当把手

parquet 文件里每个列块都记着自己的字节位置（这些数字来自 `parquet_metadata()`）：

| 列块 | 数据页偏移 | 压缩字节数 |
| --- | --- | --- |
| rg0 · `id` | 4 | 508,904 |
| rg0 · `v` | 508,908 | 507,614 |
| rg1 · `id` | 1,016,522 | 508,172 |
| rg1 · `v` | 1,524,694 | 507,225 |
| … | | |

`data_page_offset` 是这个列块第一个数据页在文件里的字节位置，
`total_compressed_size` 是它有多长。把这段区间全换成 `0xFF`：

- **footer / 元数据一点没动** —— 文件在「目录」层面还是合法的；
- 数据页的页头解不开了 —— 谁碰这段字节谁报错。

于是「reader 有没有读这个行组」变成一个**是非题**：

```
跳过了   → 没碰这些字节 → 不报错
没跳过   → 碰了这些字节 → 报错
```

这把尺子对三个引擎是同一把 —— 不需要任何引擎自报家门，
也不需要「读盘字节数」这种只有 DuckDB 报得出的计数器。

### 2. 对照组：文件没坏的时候，七种读法都得对

100 万行 / 8 个行组 / 7,999,526 字节：

| 读法 | 值 |
| --- | --- |
| DuckDB `sum(id) WHERE id < 100` | 4950 |
| DuckDB `sum(id)` 全读 | 499,999,500,000 |
| DuckDB `sum(v)`（另一列，不碰 `id`） | 999,999,000,000 |
| Polars `sum(id) WHERE id < 100` | 4950 |
| Polars 同上，但 `use_statistics=False` | 4950 |
| pyarrow `pq.read_table` | 1,000,000 行 |
| pyarrow `pyarrow.dataset` | 100 行 |

（`id < 100` 的和 = 4950 = 0+1+…+99。）

这一节是**必须**的：不然后面那些「报错」分不清是文件坏了、还是查询本身就写错了。

### 3. 逐行组对账：一个一个弄坏，看谁跳过了

做法：把 8 个行组一个一个弄坏（每次只坏 `id` 列的数据页），
对每个坏掉的文件跑六个读法。表里 **跳过** = 没报错（这个行组没被读），**报错** = 被读了。

| 坏掉的行组 | DuckDB 过滤 | DuckDB 全读 | Polars 过滤 | Polars 关统计 | pa `read_table` | pa `dataset` |
| --- | --- | --- | --- | --- | --- | --- |
| rg0 | 报错 | 报错 | 报错 | 报错 | 报错 | 报错 |
| rg1 | 跳过 | 报错 | 跳过 | 报错 | 报错 | 跳过 |
| rg2 | 跳过 | 报错 | 跳过 | 报错 | 报错 | 跳过 |
| rg3 | 跳过 | 报错 | 跳过 | 报错 | 报错 | 跳过 |
| rg4 | 跳过 | 报错 | 跳过 | 报错 | 报错 | 跳过 |
| rg5 | 跳过 | 报错 | 跳过 | 报错 | 报错 | 跳过 |
| rg6 | 跳过 | 报错 | 跳过 | 报错 | 报错 | 跳过 |
| rg7 | 跳过 | 报错 | 跳过 | 报错 | 报错 | 跳过 |

读法说明：

- DuckDB 过滤 = `sum(id) WHERE id < 100`（过滤进了扫描节点）
- DuckDB 全读 = `sum(id)`（没有过滤，所有行组都得读）
- Polars 过滤 = `scan_parquet(...).filter(id < 100)`（`use_statistics=True`）
- Polars 关统计 = 同上，但 `use_statistics=False`
- pa `read_table` = `pq.read_table(path, columns=['id'])`
- pa `dataset` = `pyarrow.dataset(...).to_table(filter=id < 100)`

四件事，一次测出来：

1. **DuckDB 剪枝**：rg0 报错、rg1~rg7 跳过 —— 过滤条件只落在 rg0 上（`id < 100`），
   reader 把另外 7 个行组跳了。「DuckDB 全读」那一列**每个行组都报错** ——
   同一份文件、同一列，只因为没过滤，就一个行组都没跳。

2. **Polars 也剪枝** —— 这一点以前只靠推测，现在有硬证据了：
   「Polars 过滤」和 DuckDB 一模一样（rg0 报错、其余跳过），
   而「Polars 关统计」**每个行组都报错** ——
   同一个查询、同一份文件，只把 `use_statistics` 翻成 False，剪枝就没了。
   **所以 Polars 跳不跳那个行组，是能测的。**

3. **pyarrow 的两个接口不是一个东西**：`pq.read_table` 压根不剪（每行组都报错），
   `pyarrow.dataset` 剪（rg1~rg7 跳过）。
   → 「pyarrow 支不支持行组裁剪」这个问题问得太粗 —— 得先问「哪个 API」。

4. **坏一列不影响另一列**：单独跑 `sum(v)`（不碰 `id` 列）在所有坏文件上都是「跳过」——
   说明探针坏的是**一个列块**，不是整个行组，也没有波及别的读法。

### 4. 元数据捷径：`count(*)` 和 `min()` 连列块都不碰

同一批查询跑在三份文件上：好的、坏了 rg0 的、坏了 rg1 的。

| 查询 | 好的文件 | 坏 rg0 | 坏 rg1 |
| --- | --- | --- | --- |
| `count(*)` | 1,000,000 | 1,000,000 | 1,000,000 |
| `count(*) WHERE id >= 0` | 1,000,000 | 1,000,000 | 1,000,000 |
| `min(id)` | 0 | 0 | 0 |
| `sum(id) WHERE id >= 0` | 499,999,500,000 | 报错 | 报错 |
| `count(*) WHERE id < 100` | 100 | 报错 | 100 |

- `count(*)` —— 行数直接取自行组元数据（`row_group_num_rows`），一个字节的列数据都不用读。
  这在「先 count 一下再决定要不要细查」的场景里非常值钱：count 完再去读明细等于读了两遍文件，
  count 直接从元数据来，只读一遍。
- `min(id)` —— 直接取 zonemap 里的 `stats_min`。同一个文件里 rg0 的 `stats_min` 就是全局最小值，
  所以连 rg0 都不用读。
- `sum(id)` 必须真的把列读出来，所以坏 rg0 / 坏 rg1 都报错。

最后一行是**剪枝本身**的证据：`count(*) WHERE id < 100` 在坏 rg1 的文件上照样给出 100
（rg1 被跳过了，只有 rg0 被读），在坏 rg0 的文件上报错（rg0 必须读）。

> ⚠️ 一个容易被误读的地方：**`count(*)` 报错不代表「没剪枝」**。
> 坏 rg0 上它报错，是因为 rg0 恰好是唯一被保留下来要读的行组 —— 跟剪不剪枝无关。
> 判断剪枝看的是**被跳过的那些行组**。

### 5. 裁剪归谁管：把 DuckDB 的优化器开关逐个关掉

DuckDB 2.0 里能单独关掉的优化器里，有两个跟「过滤下推」沾边。
把它们逐个关掉，再跑同一条查询、同一份坏掉 rg1 的文件：

| 关掉的优化器 | 扫描节点里的 `Filters:` | 坏 rg1 的文件 |
| --- | --- | --- |
| （默认） | 有 | 跳过 |
| `row_group_pruner` | 有 | 跳过 |
| `filter_pushdown` | 没有 | 报错 |
| 两个都关 | 没有 | 报错 |

- **关掉 `filter_pushdown`，坏 rg1 的文件立刻报错** —— 过滤没进扫描节点，
  reader 拿不到谓词，也就无从剪枝。这就是「计划层面」和「统计层面」的分界：

  ```
  下推到扫描节点   → reader 拿得到谓词 → 可能剪
  下推到 reader     → reader 拿 min/max 一比 → 真的剪
  ```

- **关掉 `row_group_pruner` 没有任何影响** —— 说明 parquet 的行组裁剪不是那个优化器干的：
  过滤进了扫描节点之后，是 **reader 自己**拿着每个行组的 min/max 决定读不读。
  （`row_group_pruner` 管的是关系代数层的行组裁剪，跟 parquet 无关。）
  这也解释了为什么 Polars 那边只要 `use_statistics=False` 就够了 ——
  它对应的是「reader 拿不拿统计」这一层，而不是「过滤有没有进扫描」。

### 6. 计时能回答吗：同一个问题，两种测法

探针给的是「跳 / 没跳」这个确定答案。计时给的是「快了多久」——
同一件事，两种测法，量一下它们的差别。

计时这一节刻意用**同一条查询**做 A/B —— 结果完全一样，变的只有「剪不剪」：

- DuckDB：关掉 `filter_pushdown`（过滤不进扫描节点，reader 拿不到谓词）
- Polars：`use_statistics=False`（reader 拿不到统计）

100 万行 / 8 个行组（本机实测，**串行跑**，重复 5 次取中位数；8 核共享开发机，load1 = 1.9）：

| 读法 | 中位数 (ms) | 最快 (ms) |
| --- | --- | --- |
| DuckDB `sum(id) WHERE id < 100`（下推 → 剪到 1/8 行组） | 3.2 | 3.0 |
| DuckDB 同一条查询，关掉 `filter_pushdown`（8/8 行组） | 4.9 | 3.6 |
| Polars `id < 100`，`use_statistics=True`（剪） | 2.6 | 2.5 |
| Polars 同一条查询，`use_statistics=False`（不剪） | 2.9 | 2.8 |

→ DuckDB：不剪比剪慢 **1.53×**（4.9 / 3.2）；Polars：不剪比剪慢 **1.12×**（2.9 / 2.6）。

→ 计时能看出「快慢」，但**看不出「跳了哪几个行组」**：两边快慢的量级差不多
（都是同一套 parquet + 同一套统计），可计时是个**连续量** —— 差 0.1ms 是「剪了」还是「没剪」？
机器一忙、磁盘一缓存，这个差别就没了。探针是个**二值量**：跳过 / 报错，一个字都不用猜。

→ 所以这两件事是**互补的，不是替代关系**：计时回答「值不值得」，探针回答「到底做了什么」。

### 7. 这一节推翻了 README 里的一句话

在本节之前，主表第 276 条写的是：

> Polars 侧 ——（Polars 没有 IO 计数器，这层测不了）

**这句话不准确**：Polars 侧没有计数器，但**不需要**计数器。
探针把「剪枝有没有发生」变成了「读没读到那段字节」，两个引擎用同一把尺子量。
第 276 条现在改成了「Polars 也剪（实测出来的）」，第 277 条新增了「跳没跳过能不能测」。

顺便把上一节 `### 4. Polars 侧：只有一个开关，看不到过程` 的结论也修正一下 ——
Polars 仍然**不告诉你**剪掉了多少行组（这没错），
但「它到底剪没剪」是能测的，只是量法不是数计数器，而是看报不报错。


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

## 排名函数全家桶：DuckDB 有 9 个，Polars 直接对齐 4 个

`uv run python src/ranking_demo.py`

`window_demo.py` 讲了 frame、命名窗口、QUALIFY、LAG/LEAD，但**排名这一族**散在两边。
这个 demo 把 9 个排名/位置类函数逐个对账，结论是四种结局：

- **4 个直接对得上** —— `row_number` / `rank` / `dense_rank` / `first_value`；
- **3 个得手搓** —— `percent_rank` / `cume_dist` / `ntile`，Polars 里**完全没有**，
  但公式能推出来，本 demo 验过逐行一致；
- **1 个语义不同** —— `last_value`，DuckDB 受 frame 支配，Polars 没有 frame；
- **1 个根本没有** —— `nth_value`。

### 1. 9 个函数各给什么

8 行小表，**故意造出并列**：

```
  g     v     tag
  -----------------------
  a     10    x
  a     20    y
  a     20    z     ← 并列
  a     30    w
  b     5     v
  b     5     u     ← 头尾都有并列
  b     40    t
  b     40    s
```

a 组 = `[10, 20, 20, 30]`，b 组 = `[5, 5, 40, 40]`。

| 函数 | 含义 | a 组结果 | b 组结果 |
| --- | --- | --- | --- |
| `row_number()` | 第几行（并列也往下数） | `1, 2, 3, 4` | `1, 2, 3, 4` |
| `rank()` | 第几名（并列同名次，**跳号**） | `1, 2, 2, 4` | `1, 1, 3, 3` |
| `dense_rank()` | 第几名（并列同名次，**不跳号**） | `1, 2, 2, 3` | `1, 1, 2, 2` |
| `percent_rank()` | `(rank − 1) / (行数 − 1)` | `0, 0.333, 0.333, 1` | `0, 0, 0.667, 0.667` |
| `cume_dist()` | `≤ 当前值的行数 / 行数` | `0.25, 0.75, 0.75, 1` | `0.5, 0.5, 1, 1` |
| `ntile(3)` | 第几档 | `1, 1, 2, 3` | `1, 1, 2, 3` |
| `first_value(v)` | frame 里第一个值 | `10, 10, 10, 10` | `5, 5, 5, 5` |
| `last_value(v)` | frame 里最后一个值 | `10, 20, 20, 30` | `5, 5, 40, 40` |
| `nth_value(v, 2)` | frame 里第 2 个值 | `NULL, 20, 20, 20` | `5, 5, 5, 5` |

**同一组里 9 个函数给出 9 种不同的「名次」** —— 它们不是同一个东西的 9 种写法，
是 9 个**各有各的用途**的函数。选错一个，口径就变了。

### 2. 能对齐的三个：row_number / rank / dense_rank

| 函数 | DuckDB | Polars | 逐行一致 |
| --- | --- | --- | --- |
| `row_number()` | `row_number() OVER (...)` | `cum_count().over(g, order_by=v)` | ✅ |
| `rank()` | `rank() OVER (...)` | `rank('min').over(g, order_by=v)` | ✅ |
| `dense_rank()` | `dense_rank() OVER (...)` | `rank('dense').over(g, order_by=v)` | ✅ |

**注意 Polars 的 `rank()` 默认是 `average`**（并列取平均名次）——
对应的是 SQL 的 `RANK()` **加**并列求平均，DuckDB 没有这个函数。
所以 Polars 侧要显式写 `rank('min')`，别用默认值。

**还有一条更容易踩的：排序键超过一列时，两边的并列口径就分叉了。**

demo 里的小表是 8 行（a 组 4 行 + b 组 4 行），`tag` 列每行都不同，正好当并列打破键：

| 排序键 | DuckDB `rank()` | Polars `rank('min')` | 一致 |
| --- | --- | --- | --- |
| `ORDER BY v`（单键） | `1, 2, 2, 4, 1, 1, 3, 3` | `1, 2, 2, 4, 1, 1, 3, 3` | ✅ |
| `ORDER BY v, tag`（双键） | `1, 2, 3, 4, 1, 2, 3, 4` | `1, 2, 2, 4, 1, 1, 3, 3` | ❌ |

DuckDB 把 `(v, tag)` 当**一个**排序键：`v` 相同但 `tag` 不同的两行**不算并列**。
Polars 的 `rank('min')` 是**按被排名的值**算名次：`v` 相同就并列同名次。

→ **DuckDB 的 rank 是「行序的名次」，Polars 的 rank 是「值的名次」。**
要两边对齐，Polars 侧得按 `(v, tag)` 的**组合**去排名，而不是只按 `v` ——
「加个唯一 tiebreaker」恰恰是最常见的做法，也恰恰是踩到这个坑的时刻。

### 3. 没有的三个：percent_rank / cume_dist / ntile

在 Polars 的命名空间里搜一遍：

```
pl.percent_rank   顶层：没有      pl.Expr.percent_rank ：没有
pl.cume_dist      顶层：没有      pl.Expr.cume_dist    ：没有
pl.ntile          顶层：没有      pl.Expr.ntile        ：没有
```

**不是「藏在别处」，是真的没有。** 这三个在 DuckDB 里都是一行 SQL。

但都能手搓出来，本 demo **逐行验过和 DuckDB 一致**：

| 函数 | 手搓公式 | 逐行一致 |
| --- | --- | --- |
| `percent_rank()` | `(rank('min') − 1) / (行数 − 1)` | ✅ |
| `cume_dist()` | `rank('max') / 行数` | ✅ |
| `ntile(k)` | `((cum_count() − 1) × k) // 行数 + 1` | ✅ |

```python
# percent_rank
(pl.col("v").rank("min").over("g", order_by="v") - 1) / (pl.len().over("g") - 1)
# cume_dist
pl.col("v").rank("max").over("g", order_by="v") / pl.len().over("g")
# ntile(k)
((pl.col("v").cum_count().over("g", order_by="v") - 1) * k) // pl.len().over("g") + 1
```

差别在**可读性**和**责任**：DuckDB 一行，Polars 这三行要自己推导公式，
公式一变（换引擎版本、改排名口径）就得重新验一遍。

### 4. last_value：同名不同义

DuckDB 的 `last_value` **受 frame 支配**，默认 frame 是
`RANGE BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW` —— 右端是**当前行**。

a 组（按 v 排序：`10, 20, 20, 30`）：

| v | `last_value(v)` 默认 frame | 显式 `UNBOUNDED FOLLOWING` |
| --- | --- | --- |
| 10 | 10 | 30 |
| 20 | 20 | 30 |
| 20 | 20 | 30 |
| 30 | 30 | 30 |

**DuckDB 的 `last_value` 默认给的是「当前行自己的值」** —— 因为 frame 的右端就是当前行。
要「分区的最后一行」，必须显式写全 frame。

Polars 侧 `first().over(g)` / `last().over(g)` 给的是**整个分区的首 / 尾**：

```
first() → [10, 10, 10, 10, 5, 5, 5, 5]
last()  → [30, 30, 30, 30, 40, 40, 40, 40]
```

**同一个想法，两个引擎给的答案不一样。**

| 要什么 | DuckDB | Polars |
| --- | --- | --- |
| 分区的最后一行 | `last_value(v) OVER (ORDER BY v ROWS BETWEEN UNBOUNDED PRECEDING AND UNBOUNDED FOLLOWING)` | `pl.col('v').last().over('g')` |
| 当前行的值 | `last_value(v) OVER (ORDER BY v)`（默认 frame 就行） | 没有直接对应的，得自己用 shift / cum_* 拼 |

### 5. ntile 的分桶规则：三个容易搞错的地方

**坑一：桶的大小最多差 1，多出来的那行给前面的桶。**

| 写法 | 桶号 | 每桶行数 |
| --- | --- | --- |
| `ntile(2)` | `1, 1, 2, 2` | `2, 2` |
| `ntile(3)` | `1, 1, 2, 3` | `2, 1, 1` |
| `ntile(5)` | `1, 2, 3, 4` | `1, 1, 1, 1` |

**坑二：ntile 是按分区分的，不是全局分位。** a 组和 b 组各自从 1 开始编号，
所以 `ntile(4)` **绝不等价于**「全局四分位」—— 想做全局分位得按全局排序算，
或者用 `quantile` 切阈值。

**坑三：桶数比行数还多时，多出来的桶是空的。** 4 行的分区 `ntile(9)` → 桶号 `1, 2, 3, 4`，
第 5~9 号桶**没有行**。所以「桶号 ≤ 4」不等于「所有行」，统计的时候要当心。

### 6. nth_value：Polars 没有

DuckDB 的 `nth_value(v, 2)` 在 frame 不够长时给 **NULL**（第一行只有 1 个值，要第 2 个就取不到）：

```
a 组：[(10, None), (20, 20), (20, 20), (30, 20)]
```

Polars **完全没有** `nth_value`（`pl.Expr` 里也没有）。

### 7. 边界：单行分区

一个只有 1 行的分区，几个函数各给什么：

| 函数 | DuckDB | 手搓的 Polars 版 |
| --- | --- | --- |
| `row_number()` | 1 | 1 |
| `rank()` | 1 | 1 |
| `dense_rank()` | 1 | 1 |
| `percent_rank()` | **0.0** | **NaN** |
| `cume_dist()` | 1.0 | 1.0 |
| `ntile(3)` | 1 | 1 |

DuckDB 给 `percent_rank` = **0.0**（不是 NaN、不是除零报错）。
但**手搓**的 Polars 版在同一个场景下是 **NaN** —— 行数 − 1 = 0，除零。

**DuckDB 给 0.0，手搓给 NaN** —— 手搓版本要自己兜住这个边界，
不然 NaN 会顺着下游流进报表。

这就是「DuckDB 有 3 个现成函数，Polars 得手搓 3 个公式」的**真实代价**：
不只是多写几行，是**边界情况要自己一个个补**。

### 8. 代价：排名算得有多快

20 万行 × 1,000 个分区，同一个排序键（v）上各跑一遍。

计时**只包住「算出结果」这一段**，两边出口统一成 **Arrow**
（DuckDB 侧走 `rel.arrow()`，Polars 侧本来就活在 Arrow 里）——
**不能**用 `fetchall()`，那量到的是「物化成 Python 对象」的代价，不是「算排名」的代价。

| 函数 | Polars 侧写法 | DuckDB 中位 | Polars 中位 | Polars / DuckDB |
| --- | --- | --- | --- | --- |
| `row_number` | `cum_count().over(g, order_by=v)` | 15.0 ms | 6.3 ms | 0.42× |
| `rank` | `rank('min').over(g, order_by=v)` | 14.9 ms | 5.7 ms | 0.38× |
| `dense_rank` | `rank('dense').over(g, order_by=v)` | 16.3 ms | 8.0 ms | 0.49× |
| `percent_rank` | 手搓：`(rank−1)/(n−1)` | 15.6 ms | 9.6 ms | 0.61× |
| `cume_dist` | 手搓：`rank('max')/n` | 15.1 ms | 8.1 ms | 0.54× |
| `ntile(4)` | 手搓：`(cum_count−1)*4÷n +1` | 16.3 ms | 11.3 ms | 0.69× |

> 口径：同一份数据（Polars 造，Arrow 零拷贝灌进 DuckDB），
> 两边**交错**跑 3 轮取中位数和最快（避免「谁先跑谁吃亏」）。
> 共享开发机，单次数字会抖，看趋势。

**6 个函数 Polars 全部更快，差距在 0.38~0.69 倍之间** —— 排名本身不是瓶颈
（Polars 侧是原生算子，DuckDB 侧要过一遍通用窗口框架）。
手搓的那三个（percent_rank / cume_dist / ntile）差距最小，
因为公式本身要算好几遍 `rank` —— **越依赖手搓公式，越追不上现成函数**。

**但这不等于「两边可以换着用」**：percent_rank / cume_dist / ntile 这三个是手搓的，
性能上的领先换不来语义上的自动对齐 —— 公式要自己负责，
边界情况（比如单行分区）也要自己负责。

### 9. 小结

| 函数 | DuckDB | Polars |
| --- | --- | --- |
| `row_number` | 有 | 有：`cum_count().over()` |
| `rank` | 有 | 有：`rank('min').over()` |
| `dense_rank` | 有 | 有：`rank('dense').over()` |
| `percent_rank` | 有 | ❌ **没有**，得手搓 |
| `cume_dist` | 有 | ❌ **没有**，得手搓 |
| `ntile` | 有 | ❌ **没有**，得手搓 |
| `first_value` | 有（默认 frame 恰好对齐） | 有：`first().over()`，**没有 frame** |
| `last_value` | 有（默认 frame **不对齐**） | 有：`last().over()`，**语义不同** |
| `nth_value` | 有 | ❌ **没有** |

**实务建议**：

- 排名口径只用到 `row_number` / `rank` / `dense_rank` → 两边都能直接写；
- 要 `percent_rank` / `cume_dist` / `ntile` → 优先在 **DuckDB 侧**算，
  别在 Polars 侧手搓（公式要自己负责，边界也要自己负责）；
- 要「分组最后一行」→ **别用 `last_value`**，DuckDB 侧写全 frame，Polars 侧写 `last().over()`；
- 要「组内第 k 名」→ 记得加一个**唯一的** tiebreaker，不然并列行的名次是不确定的；**但加了之后要重算口径** —— DuckDB 的 rank 会变成「不并列」，Polars 的 `rank('min')` 仍然是「按值并列」。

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

## 读 parquet 到底谁快：四个 reader 的口径对照

`uv run python src/reader_demo.py` 把**同一个 parquet 文件**交给四个 reader 各读一遍：
DuckDB、Polars、pyarrow，外加可选的 carquet（第三方纯 C 的 Parquet 库，
`uv sync --group demo` 才装；没装就跳过它那一行，其余照跑 —— 跟 `fts_demo.py` 装不装扩展一个道理）。

前面的 demo 比的是**引擎**：同样的 SQL，DuckDB 和 Polars 谁快。
这一层往下一格：**同一个文件，换个 reader，能差多少？**

### 1. 口径不对，数字能差百倍

100 万订单 × 10 列、ZSTD、**1 个行组**（`data/orders.parquet`，15.1 MB）：

| reader | 冷进程（中位） | 热进程第 2 次 | 热进程第 3 次 | 对账 |
| --- | --- | --- | --- | --- |
| DuckDB | 128.3 | 113.1 | 103.7 | ✅ |
| Polars | 67.5 | 25.6 | 22.7 | ✅ |
| pyarrow | 116.3 | 34.7 | 38.4 | ✅ |
| carquet | 74.2 | 43.8 | 37.9 | ✅ |

> 口径：同一份代码连跑 5 遍，上表每格再取一次中位数；本节下面几张表同理。

口径是这样定的（不写清楚，下面每个数字都没法解释）：

- **冷进程** = 每次测量起一个新进程、只读一次，取中位数。
  必须另起进程：同一个进程里重复读同一个文件，各 reader 都会吃到自己的内部缓存
  （pyarrow 实测首读 116 ms、第二次 35 ms —— 差的不是 IO，是缓存命中）。
- **热进程** = 同一个进程里连读三次，这里列第 2、3 次。
- **端点** = 各自「物化好的内存表」（DuckDB 取它的 Arrow 导出）。
- **对账** = 跟 pyarrow 读出来的逐列比（数值列比和，字符串/时间戳列逐值比）——
  四个 reader 读出来的数据**逐列一致**。

**结论**：光「读 parquet」这一件事，四个 reader × 冷热两种进程状态，
实测跨度 **15 ms ~ 1535 ms**（最慢的是 DuckDB 的 `fetchall()`，一百万行变 python 元组），
**差 102 倍**。报一个「读 parquet 花了 X ms」而不说口径，等于没报。
（最快的那 15 ms 是 `.arrow()` 那个**惰性**端点 —— 数据还没解码，
它跟最慢那头的 1535 ms 本来就不是一件事，这也正是「口径」两个字的意思。）

### 2. 「读 parquet 慢」经常是**物化**慢

DuckDB 自己的 profiler 把账拆得很清楚（`SELECT * FROM read_parquet(...)` → Arrow）：

| 阶段 | 耗时 (ms) | 占比 |
| --- | --- | --- |
| 扫 parquet（TABLE_SCAN） | 52.0 | 32% |
| 收集结果（RESULT_COLLECTOR） | 95.8 | 60% |
| 转 Arrow（墙钟减去前两项） | 13.9 | 8% |
| **合计墙钟** | **163.2** | 100% |

**扫 parquet 只占三成**，剩下七成是「把结果变成你要的那个东西」。

同一份扫描，线程数从 1 加到 8 —— **扫 parquet 的时间几乎没变**：

| 线程数 | 扫 parquet (ms) |
| --- | --- |
| 1 | 53.0 |
| 2 | 52.2 |
| 4 | 52.5 |
| 8 | 51.4 |

原因：parquet 的扫描是**按行组并行**的 —— 这份文件只有 1 个行组，
只有一个可并行的单元，线程加上去只是多一份等待。

同一个 DuckDB 查询，物化成不同的东西，代价差一个数量级：

| 物化端点 | 耗时 (ms) |
| --- | --- |
| `.arrow()`（惰性流，数据还没解码） | 15.0 |
| `sql().to_arrow_table()` | 152.6 |
| `execute().to_arrow_table()` | 113.4 |
| `.pl()`（交 polars） | 157.6 |
| `fetchall()`（python 元组） | 1535.0 |

- `.arrow()` 在 DuckDB 2.0 里返回的是 **RecordBatchReader**（惰性流），
  数据还没解码 —— **不能拿它报「读文件花了多久」**；
- `fetchall()` 一百万行要 1.5 秒 —— 下游要 python 对象就是这个价；
- 所以「读 parquet 慢」这句话，得先问一句：**慢的是读，还是变成你要的那个形状？**

另外，一次性初始化也是一笔钱（新进程里第一次用）：

| reader | 初始化 (ms) | 之后的读 (ms) | 合计 (ms) |
| --- | --- | --- | --- |
| DuckDB | 29.3 | 143.8 | 177.8 |
| Polars | 0.3 | 72.9 | 73.2 |
| pyarrow | 2.6 | 177.7 | 178.5 |
| carquet | 19.1 | 51.4 | 70.1 |

读一个只有 1 万行的小文件时，DuckDB 那 29.3 ms 的初始化就盖过读本身 ——
**「第一次打开这个文件」和「第二个文件」不是一个量级的成本。**

### 3. 行组数决定谁能用上并行

同一份数据，切成 8 个行组再读一遍（ZSTD 压缩，行组每组 125,000 行）：

| reader | 1 个行组 (ms) | 8 个行组 (ms) | 拆开后 |
| --- | --- | --- | --- |
| DuckDB | 107.1 | 48.5 | **快 2.2×** |
| Polars | 28.7 | 21.3 | 快 1.3× |
| pyarrow | 39.8 | 28.4 | 快 1.4× |
| carquet | 41.2 | 43.1 | 没变 |

- **变快** = 它的并行粒度是**行组**，行组一多就吃上多核（DuckDB、Polars）；
- **没变 / 变慢** = 单线程 SIMD（carquet）吃不到并行红利，还多读了字节。

⚠️ 这里有个容易被忽略的代价：**文件变大了**（15.1 MB → 18.8 MB）。
ZSTD 是**按行组独立压缩**的，行组切碎就没有冗余可压 ——
所以拆行组本质是**拿文件体积换并行**：多核的 reader 净赚，单线程的 reader 没占到便宜
（中位数 41.2 → 43.1，幅度在噪声里；5 轮重跑里有 4 轮是变慢的）。

### 4. 顺带一个反直觉：连「用哪个 API」都会被行组数翻转

DuckDB 自己会警告：

```
Arrow output on a DB-API result makes an extra copy of the rows,
use con.sql(query).to_arrow_table() instead.
```

**但那说的是内存，不是时间。** 时间上哪条路快，取决于文件的行组数（实测，同一份数据）：

| 文件 | `execute().to_arrow_table()` | `sql().to_arrow_table()` | 谁快 |
| --- | --- | --- | --- |
| 1 个行组 | 109.0 ms | 151.5 ms | `execute()` 快 1.39× |
| 8 个行组 | 45.6 ms | 36.9 ms | `sql()` 快 1.24× |

两条路的**结果完全一样**。**别照着警告改代码，也别照着某一次测量改代码。**
（`materialize_demo.py` 里也测了同一件事，那是另一个规模、更窄的表。）

### 5. 小结

1. **报「读 parquet 花了 X ms」之前，先把口径说清楚。** 冷热进程、整表还是单列、
   哪个物化端点 —— 口径就是结论的一部分。
2. **「读慢」和「物化慢」是两回事。** DuckDB 的扫描只占三成，七成在产物管道上。
3. **行组数是选 reader 之前必须看的第一个数。** 1 个行组的文件和 8 个行组的文件，
   能用的 reader 根本不是同一批。
4. **「列式」还是那个结论，但更精确了一层。** 差的不只是格式（Parquet vs CSV vs `.duckdb`），
   还有 **reader** —— 同一个格式，换个 reader 能差 4.6 倍。
   引擎之间的比较（前面的 demo）只是这个问题的一半。
5. **carquet 是可选加彩，不是必须。** 它的强项（mmap 零拷贝）在 ZSTD + 字典编码的文件上吃不到；
   它是第三方 0.x 的纯 C 库，进依赖要掂量。
   真正值得抄的是它提醒的那件事：**reader 本身是个可以选的部件。**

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

## 目录结构

```
duckdb-polars-demo/
├── README.md
├── pyproject.toml          # uv 项目定义与依赖
├── .python-version         # 锁定 Python 3.13
├── .github/
│   └── workflows/
│       └── ci.yml          # CI：Linux + macOS matrix，跑全部 demo 并把输出存成 artifact
├── data/                   # 生成的数据（.gitignore 排除，用脚本重新生成）
│   ├── orders.parquet
│   ├── users.parquet
│   ├── demo.duckdb
│   ├── big_orders.parquet      # streaming_demo.py 的大数据（按需生成）
│   ├── stream_*.parquet        # streaming_demo.py 的流式写出产物
│   ├── scale_orders.parquet    # scaling_demo.py 的大数据（按需生成）
│   ├── scale_users.parquet
│   ├── asof_trades.parquet     # asof_demo.py：成交
│   ├── asof_quotes.parquet     # asof_demo.py：报价
│   ├── json_events.ndjson      # json_demo.py：事件流
│   ├── json_bigint.ndjson      # json_demo.py：大整数样本
│   ├── json_docs.ndjson        # json_full_demo.py：主线数据源
│   ├── json_mixed.ndjson       # json_full_demo.py：同一个键类型不一致
│   ├── json_dirty.ndjson       # json_full_demo.py：第 2 行是坏的
│   ├── json_array.json         # json_full_demo.py：顶层是 JSON 数组
│   ├── index_customers_sorted_*.parquet  # index_demo.py：按主键排序
│   ├── index_customers_shuf_*.parquet    # index_demo.py：打乱行序
│   ├── decimal_amounts_*.parquet         # decimal_demo.py：金额样本
│   ├── write_demo/                       # write_demo.py：写入产物
│   ├── csv_demo/                         # csv_demo.py：CSV 样本与产物
│   ├── tz_demo/                          # tz_demo.py：两边各写一份时间戳
│   ├── bounds_demo/                      # bounds_demo.py：上界值与正常值的 parquet
│   ├── compress_demo/                    # compress_demo.py：压缩参数 / 行组大小的产物
│   └── parquet_meta/                     # parquet_meta_demo.py：排好序 / 打乱两份同内容 parquet
├── src/
│   ├── common.py           # 唯一事实来源：口径常量 + 结果等价性校验 + 终端排版
│   ├── gen_data.py         # 造数
│   ├── duckdb_demo.py      # DuckDB / SQL 实现
│   ├── polars_demo.py      # Polars / DataFrame 实现
│   ├── sql.py              # 临时跑一条 SQL（不依赖 duckdb CLI 的版本）
│   ├── interop.py          # 互操作演示：Parquet / Arrow 接力 / 类型对齐
│   ├── dialect_demo.py     # 方言差异专场：8 个静默算错的场景
│   ├── streaming_demo.py   # 流式 vs 物化：内存随数据量怎么变
│   ├── udf_demo.py         # 自定义函数：两边的 UDF 代价差很多
│   ├── scaling_demo.py     # 线程扩展性：加速比 / 并行效率 / 轮间波动
│   ├── asof_demo.py        # ASOF JOIN：时间序列 join 的语义差异
│   ├── json_demo.py        # JSON 与嵌套类型：类型推断 / 精度 / 互转
│   ├── index_demo.py       # 索引与点查：ART 索引与无索引的点查
│   ├── decimal_demo.py     # 金额与 Decimal：浮点求和误差与精确金额的三条路
│   ├── null_demo.py        # NULL 与三值逻辑：= / JOIN / SUM / COUNT(DISTINCT) / NOT IN
│   ├── join_demo.py        # JOIN 全景：七种连接、输出列结构、重复键放大
│   ├── write_demo.py       # 写入路径与事务：覆盖 / 原子替换 / ACID
│   ├── csv_demo.py         # CSV 读写：类型推断 / 采样窗口 / 往返保真
│   ├── tz_demo.py          # 日期时间与时区：精度 / 会话时区 / 夏令时 / Parquet 往返
│   ├── order_demo.py       # 排序稳定性：NULL 位置 / 并列顺序 / LIMIT 后果
│   ├── partition_demo.py   # 多文件与分区表：glob / schema 冲突 / 分区裁剪
│   ├── window_demo.py      # 窗口函数与排名全家桶：frame / 时间滑窗 / EXCLUDE / 动态宽度 / 命名窗口 / QUALIFY / 9 个排名函数
│   ├── agg_demo.py         # 聚合语义：分位数插值 / 众数 / arg_max 并列 / 整数溢出
│   ├── setop_demo.py       # 集合运算与去重：NULL 参与比较 / UNION / DISTINCT ON
│   ├── regex_demo.py       # 正则与字符串：分组编号 / 切分 / 位置 / 字节与字符
│   ├── dml_demo.py         # 增删改：UPDATE / upsert / 子查询快照 / 事务
│   ├── schema_demo.py      # Schema 演进：ALTER TABLE / 大小写 / 读不一致的 schema
│   ├── timeseries_demo.py  # 时间轴与序列生成：端点语义 / 补齐空档 / 截断 / 间隔
│   ├── approx_demo.py      # 近似 vs 精确：HLL 误差 / 近似分位数 / 值不值
│   ├── arith_demo.py       # 算术边界：除法 / 取模符号 / 舍入 / 溢出 / 除零
│   ├── groupsets_demo.py   # 多维聚合：GROUPING SETS / ROLLUP / CUBE
│   ├── pivot_demo.py       # 透视与重塑：PIVOT / UNPIVOT
│   ├── nested_demo.py      # 嵌套类型：LIST / STRUCT / MAP / lambda 语法变更
│   ├── plan_demo.py        # 查询计划：EXPLAIN 与投影裁剪
│   ├── sample_demo.py      # 采样与随机：三种采样方法 / 种子
│   ├── constraint_demo.py  # 约束与完整性：PK / FK / CHECK / 序列
│   ├── ddl_demo.py         # 视图、宏与持久化对象：VIEW / MACRO / SEQUENCE
│   ├── memory_demo.py      # 内存上限与落盘：memory_limit / temp_directory
│   ├── exists_demo.py      # 存在性查询与半连接：EXISTS / IN / NOT IN
│   ├── recursive_demo.py   # 递归 CTE 与迭代计算：WITH RECURSIVE
│   ├── fault_demo.py       # 容错模式与坏数据：ignore_errors / store_errors
│   ├── compress_demo.py    # 压缩与编码：压缩矩阵 / zstd 级别 / 字典 / 行组大小
│   ├── skew_demo.py        # 数据倾斜：热点分布 / GROUP BY / JOIN 的 build 侧悬崖
│   ├── type_demo.py        # 类型系统全景：类型清单 / 对位总表 / Parquet 往返 / 隐式转换
│   ├── enum_demo.py        # ENUM / Categorical：排序 / cast / 未知值 / 物理码 / 往返
│   ├── blob_demo.py        # BLOB / 二进制：字面量 / 编解码 / cast / 长度 / 往返
│   ├── uuid_demo.py        # UUID：原生类型 vs 模拟 / 大小写 / 排序 / 往返
│   ├── quantifier_demo.py  # 量词 ANY/ALL / 相关标量子查询 / LATERAL / UNNEST
│   ├── sql_sugar_demo.py   # SQL 语法糖逐条对账：GROUP BY ALL / EXCLUDE / FILTER …
│   ├── fts_demo.py         # 全文本搜索：fts 扩展 vs Polars 硬扫
│   ├── bounds_demo.py      # 时间戳与日期的边界：值域上界 / 越界报错 / 静默降级
│   ├── collation_demo.py   # 排序规则与中文排序：COLLATE / ICU / Polars 的码点序
│   ├── math_demo.py        # 数学函数语义：log 的底数 / ln / 浮点精度 / NaN 与 inf
│   ├── similarity_demo.py  # 字符串相似度：编辑距离 / Jaro / Jaccard，DuckDB 有 Polars 没有
│   ├── parquet_meta_demo.py # Parquet 元数据内省：zonemap 与行组裁剪
│   ├── concurrency_demo.py  # 并发 / 锁 / 多进程：文件锁、WAL、MVCC、Polars 静默丢数据
│   ├── attach_demo.py       # ATTACH 多库 + catalog 内省：DuckDB 有「库」，Polars 只有文件
│   ├── ranking_demo.py      # 排名函数全家桶：9 个函数逐个对账 / 手搓公式 / frame 语义
│   ├── object_demo.py      # 数据库对象：生成列 / 注释 / 临时表
│   ├── config_demo.py      # 调引擎与改配置：表函数 / CALL / Polars 的 SQL / 会话设置
│   ├── materialize_demo.py  # 结果物化方式的代价：几条通道的代价与语义
│   ├── columnar_demo.py    # 列式存储：行组里按列分段 / 投影下推 / 按列压缩
│   ├── reader_demo.py      # 四个 reader 对照：口径 / 物化代价 / 行组数决定并行
│   ├── arrow_demo.py       # Arrow 三层版本 / ABI 无版本号 / 零拷贝边界 / 三种性格 / 类型断点 / IPC 互通范围 / relation 陷阱
│   ├── prune_probe_demo.py # 行组裁剪的探针：把行组的数据页弄坏，用「报不报错」量「跳没跳过」
│   ├── merge_demo.py       # MERGE INTO：一条语句里的改插删 vs Polars 手工复刻，逐行对账
│   ├── temporal_demo.py    # 时间分桶：closed / label / every / period 四个旋钮，三个会静默改数
│   ├── unicode_demo.py     # Unicode 文本：规范等价性 / 规范化工具箱 / grapheme cluster
│   ├── json_full_demo.py   # JSON 扩展全特性：57 个函数逐个点名 + 覆盖自检
│   ├── polars_sql_demo.py  # Polars 自带的 SQL：2.2 补上的 DML / 视图 / 宏 / frame / PIVOT，逐条跟 DuckDB 对账
│   └── benchmark.py        # 计时 + 等价性校验
└── scripts/
    ├── bench.sh            # 一键跑完整流程
    └── ci_demos.sh         # CI 用的批量跑法：跑全部 demo，出汇总表
```

## 设计约定

- **唯一事实来源**：时间窗口、维度取值、列顺序、比较主键全部集中在 `src/common.py`，两个实现共用，避免口径漂移。
- **结果先对账再比快慢**：`common.compare_frames()` 先按主键排序消除行序差异，再逐列比对（浮点用相对/绝对容差，其余列要求完全相等，含 NULL 位置；NaN 与 NaN 视为相等，因为 `math.isclose(nan, nan)` 是 False）。任一查询不一致，基准测试以退出码 1 结束。
- **计时口径**：只覆盖查询执行与结果物化，不含进程启动和连接建立；默认预热 1 次（Polars 的惰性计划在首次 `collect()` 时才编译）。UDF 对比先把输入物化，量的是「算这条规则」的代价，不含扫描 Parquet 的时间。
- **内存口径**：不用 RSS 差值下结论（子进程会继承父进程峰值、分配器 arena 会污染差值），改用对象自己报的字节数（`nbytes` / `estimated_size()`），确定性可复现。
- **输入先物化再计时**：性能对比前先把输入准备好（Parquet 落盘、DataFrame 物化成表），别把「读文件」和「算」混在同一个数字里；两者确实有先后依赖时（ASOF JOIN 的排序）就分别列出来。
- **交错轮次**：共享机器上负载会漂，所以把所有「引擎 × 线程数 × 查询」的组合**交错跑若干轮**（每轮把全部组合测一遍），而不是「一个组合测完再测下一个」。同时给出「各轮中位数的中位数」和「所有轮次里的最快一次」两个口径。
- **结论跟着测量走**：数字和叙事冲突时改叙事，不改数字；脚本每次都打印当时的机器状态（核数 + load1），方便判断数字是不是在有竞争时测到的。
- **可复现**：造数固定随机种子，基准测试打印 Python / 引擎版本、CPU 核数、平台与进程峰值 RSS。
- **演示脚本都要能独立跑通**：每个脚本自己造数、自己对账，退出码非 0 就是有问题。
- **临时数据用 `tempfile.mkdtemp()`**：新 demo 需要现造文件（多文件、分区目录、CSV 样本）时一律落到系统临时目录，用完即弃 —— **绝不覆盖 `data/` 下已有的文件**，也不做无条件的 `rm -rf`。
- **DuckDB 连接要读干净**：一次 `execute()` 之后必须把结果 `fetchall()` 取完，否则连接上留着未完成的结果，下一次查询会抛 `ResourceInUseException`；用 `con.sql()` 拿到的 relation 要显式 `close()`。
- **DuckDB 的 TIMESTAMPTZ 取成 Python 对象**：2.0.0 需要 **pytz**（没装会报 `Required module 'pytz' failed to import`），2.0.1 改成用标准库 `zoneinfo`，不再多这个依赖；走 Arrow 那条路两个版本都不需要。Polars 一直用标准库 `zoneinfo`。

## 参考资料

- DuckDB 文档：<https://duckdb.org/docs/>
- Polars 文档：<https://docs.pola.rs/>
- DuckDB 与 Arrow 互操作：<https://duckdb.org/docs/guides/python/sql_on_arrow>
- Arrow C Data Interface（跨框架共享的 ABI 规范，本项目 demo 读的就是它）：<https://arrow.apache.org/docs/format/CDataInterface.html>
- Arrow 列式格式规范（IPC 文件 / MessageVersion）：<https://arrow.apache.org/docs/format/Columnar.html>
- DuckDB ASOF JOIN：<https://duckdb.org/docs/guides/sql_features/asof_join>
- DuckDB JSON：<https://duckdb.org/docs/stable/data/json/overview>
- Polars `join_asof`：<https://docs.pola.rs/api/python/stable/reference/dataframe/api/polars.DataFrame.join_asof.html>
- Polars `str.json_decode`：<https://docs.pola.rs/api/python/stable/reference/expressions/api/polars.Expr.str.json_decode.html>
- DuckDB DECIMAL：<https://duckdb.org/docs/stable/sql/data_types/numeric>
- DuckDB 时间类型：<https://duckdb.org/docs/stable/sql/data_types/timestamp>
- DuckDB 排序规则（COLLATE / ICU）：<https://duckdb.org/docs/stable/sql/collations>
- DuckDB `icu_sort_key`：<https://duckdb.org/docs/stable/sql/functions/icu>
- Polars `Datetime` 与时间类型：<https://docs.pola.rs/api/python/stable/reference/dataframe/api/polars.DataFrame.schema.html>
- DuckDB 时区：<https://duckdb.org/docs/stable/guides/timezones>
- DuckDB 多文件读取：<https://duckdb.org/docs/stable/data/parquet/overview>
- DuckDB Hive 分区：<https://duckdb.org/docs/stable/data/parquet/hive_partitioning>
- DuckDB CSV 读取：<https://duckdb.org/docs/stable/data/csv/overview>
- DuckDB 事务：<https://duckdb.org/docs/stable/connect/concepts>
- DuckDB 并发与文件锁：<https://duckdb.org/docs/current/connect/concurrency>
- DuckDB `ATTACH`：<https://duckdb.org/docs/stable/sql/statements/attach>
- DuckDB 元数据（`duckdb_tables()` 等）：<https://duckdb.org/docs/stable/sql/meta/duckdb_tables>
- DuckDB `INFORMATION_SCHEMA`：<https://duckdb.org/docs/stable/sql/information_schema>
- Polars `scan_parquet`：<https://docs.pola.rs/api/python/stable/reference/polars/api/polars.scan_parquet.html>
- Polars `replace_time_zone` / `convert_time_zone`：<https://docs.pola.rs/api/python/stable/reference/expressions/api/polars.Expr.dt.replace_time_zone.html>
- Polars `read_csv`：<https://docs.pola.rs/api/python/stable/reference/polars/api/polars.read_csv.html>
- Polars `write_parquet`：<https://docs.pola.rs/api/python/stable/reference/polars/api/polars.DataFrame.write_parquet.html>
- Polars `sort`（`maintain_order`）：<https://docs.pola.rs/api/python/stable/reference/dataframe/api/polars.DataFrame.sort.html>
- Polars `n_unique`：<https://docs.pola.rs/api/python/stable/reference/expressions/api/polars.Expr.n_unique.html>
- DuckDB 窗口函数：<https://duckdb.org/docs/stable/sql/functions/window_functions>
- DuckDB 排名函数（`rank` / `percent_rank` / `cume_dist` / `ntile` / `nth_value`）：<https://duckdb.org/docs/stable/sql/functions/window_functions#rank-functions>
- Polars `rank`（`method` 取值）：<https://docs.pola.rs/api/python/stable/reference/expressions/api/polars.Expr.rank.html>
- DuckDB Arrow 输出：<https://duckdb.org/docs/stable/guides/python/sql_on_arrow>
- Polars `to_numpy`（`masked` 参数）：<https://docs.pola.rs/api/python/stable/reference/dataframe/api/polars.DataFrame.to_numpy.html>
- Polars `collect_batches` / `sink_batches`：<https://docs.pola.rs/api/python/stable/reference/lazyframe/api/polars.LazyFrame.collect_batches.html>
- DuckDB 正则表达式：<https://duckdb.org/docs/stable/sql/functions/regular_expressions>
- DuckDB 集合运算：<https://duckdb.org/docs/stable/sql/query_syntax/setops>
- DuckDB ALTER TABLE：<https://duckdb.org/docs/stable/sql/statements/alter>
- DuckDB 近似聚合函数：<https://duckdb.org/docs/stable/sql/functions/aggregate_functions>
- Polars `over`：<https://docs.pola.rs/api/python/stable/reference/expressions/api/polars.Expr.over.html>
- Polars `upsample`：<https://docs.pola.rs/api/python/stable/reference/dataframe/api/polars.DataFrame.upsample.html>
- Polars `approx_quantile`：<https://docs.pola.rs/api/python/stable/reference/expressions/api/polars.Expr.approx_quantile.html>
- DuckDB GROUPING SETS：<https://duckdb.org/docs/stable/sql/query_syntax/groupby>
- DuckDB PIVOT：<https://duckdb.org/docs/stable/sql/statements/pivot>
- DuckDB 嵌套类型：<https://duckdb.org/docs/stable/sql/data_types/struct>
- DuckDB 宏：<https://duckdb.org/docs/stable/sql/macro>
- DuckDB 约束：<https://duckdb.org/docs/stable/sql/constraints>
- DuckDB 采样：<https://duckdb.org/docs/stable/sql/samples>
- DuckDB 内存管理：<https://duckdb.org/docs/stable/guides/performance/how_to_tune_workloads>
- DuckDB `WITH RECURSIVE`：<https://duckdb.org/docs/stable/sql/query_syntax/with>
- DuckDB 算术函数：<https://duckdb.org/docs/stable/sql/functions/math>
- Polars `pivot` / `unpivot`：<https://docs.pola.rs/api/python/stable/reference/dataframe/api/polars.DataFrame.pivot.html>
- Polars `LazyFrame.explain`：<https://docs.pola.rs/api/python/stable/reference/lazyframe/api/polars.LazyFrame.explain.html>
- Polars `sample`：<https://docs.pola.rs/api/python/stable/reference/dataframe/api/polars.DataFrame.sample.html>
- Polars `List` 命名空间：<https://docs.pola.rs/api/python/stable/reference/series/api/polars.Series.list.html>
- Polars `join`（semi / anti）：<https://docs.pola.rs/api/python/stable/reference/dataframe/api/polars.DataFrame.join.html>
- DuckDB 数据类型总表：<https://duckdb.org/docs/stable/sql/data_types/overview>
- DuckDB UUID：<https://duckdb.org/docs/stable/sql/data_types/uuid>
- DuckDB ENUM：<https://duckdb.org/docs/stable/sql/data_types/enum>
- DuckDB BLOB / 编码函数：<https://duckdb.org/docs/stable/sql/functions/encoding>
- Polars `Enum` / `Categorical`：<https://docs.pola.rs/api/python/stable/reference/dataframe/api/polars.DataFrame.cast.html>
- Polars `bin` 命名空间：<https://docs.pola.rs/api/python/stable/reference/series/api/polars.Series.bin.html>
- Parquet 逻辑类型标注：<https://github.com/apache/parquet-format/blob/master/LogicalTypes.md>
