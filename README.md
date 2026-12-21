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

## 文档索引

这个项目一共 69 个可独立运行的 demo，结论分散在 11 篇里。**要找某一条结论，先看下面的「语义差异总表」** —— 323 条差异逐条对过账，是这个项目最有价值的部分；其余各篇按主题展开，每篇都是实测的。

| 篇目 | 讲什么 | 收录的小节 |
| --- | --- | --- |
| [数据模型与基准结果](docs/00-data-model-and-benchmarks.md) | 数据长什么样、三条对照查询是什么、基准结果怎么读。 | 数据模型 · 三条对照查询 · 基准结果 |
| [执行模型、内存与并发](docs/01-execution-and-memory.md) | 两个引擎怎么执行：流式还是物化、线程怎么扩、内存怎么管、计划长什么样、并发怎么锁。 | 流式处理与内存 · 线程扩展性 · 查询计划：EXPLAIN 与投影裁剪 · 列式存储：行组里按列分段 · 内存上限与落盘 · 并发、锁与多进程访问：DuckDB 拒绝，Polars 不设防 · ATTACH 与 catalog 内省：DuckDB 有「库」，Polars 只有「文件」 |
| [类型、数值与空值](docs/02-types-and-numbers.md) | 两边各有哪些类型、Parquet 往返会不会变型，以及整数溢出、除零、舍入这些算术边界。 | 金额与 Decimal · NULL 与三值逻辑 · 数值与算术边界 · 类型系统全景对照 · ENUM / Categorical：三种枚举，三种脾气 · BLOB / 二进制：字节、编码、base64 · UUID：原生类型 vs 自己模拟 · 数学函数语义：同一个 log()，两个底数 |
| [时间、排序与文本](docs/03-time-and-text.md) | 时区、夏令时、时间轴与分桶，中文排序规则，以及肉眼一样但字节不一样的 Unicode。 | 日期时间与时区 · 排序稳定性 · 时间轴与序列生成 · 时间分桶：同一批时间戳，两边怎么切 · 时间戳与日期的边界：能表示到哪一年，越界时谁报错 · 排序规则与中文排序：DuckDB 有 COLLATE，Polars 没有 · Unicode 文本：肉眼一样，字节可以不一样 |
| [查询语义：聚合、集合、正则与量词](docs/04-query-semantics.md) | 分位数怎么插值、NULL 怎么参与比较、正则怎么分组、量词怎么判 UNKNOWN —— 静默算错的重灾区。 | 聚合函数语义 · 集合运算与去重 · 正则与字符串 · 近似计算 vs 精确 · 存在性查询与半连接 · 量词与相关子查询：SQL 的一等公民 · SQL 语法糖对照：八条糖逐条对账 · 全文本搜索：DuckDB 有扩展，Polars 没有 · 字符串相似度与编辑距离：DuckDB 有 8 个，Polars 有 0 个 |
| [连接、窗口与递归](docs/05-joins-and-windows.md) | 七种连接的输出列结构、热点键怎么扛、frame 家族、9 个排名函数、递归 CTE 的收敛边界。 | ASOF JOIN（时间序列 join） · JOIN 全景 · 数据倾斜：key 分布不均的时候谁更抗造 · 窗口函数 · 递归 CTE 与迭代计算 · 排名函数全家桶：DuckDB 有 9 个，Polars 直接对齐 4 个 |
| [写入、事务与数据库对象](docs/06-write-and-objects.md) | 覆盖还是追加、原子性、UPDATE/upsert/MERGE 的语义、schema 演进、视图与宏、生成列与约束。 | 写入路径与事务 · 增删改（DML） · MERGE INTO：一条语句里的改、插、删 · Schema 演进 · 约束与完整性 · 视图、宏与持久化对象 · 数据库对象：生成列、注释、临时表 · 调引擎与改配置：表函数、CALL、会话设置 |
| [文件格式：CSV、Parquet 与索引](docs/07-file-formats.md) | 压缩编码怎么选、行组大小怎么定、分区裁剪靠不靠谱、zonemap 剪掉了多少、四个 reader 谁快。 | 索引与点查 · 压缩与编码：parquet 文件到底该存成什么样 · CSV 读写与往返保真 · 多文件与分区表 · Parquet 元数据内省与行组裁剪：zonemap 在哪儿，剪掉了多少 · 行组裁剪的探针：把「跳没跳过」变成「报没报错」 · 读 parquet 到底谁快：四个 reader 的口径对照 |
| [结构化数据：JSON、嵌套与多维](docs/08-structured-data.md) | JSON 扩展 57 个函数逐个点名、LIST/STRUCT/MAP、多维小计、透视重塑、采样、坏数据容错。 | JSON 与嵌套类型 · JSON 扩展全特性：57 个函数逐个点名 · 多维聚合：GROUPING SETS / ROLLUP / CUBE · 透视与重塑：PIVOT / UNPIVOT · 容错模式与坏数据 · 嵌套类型：LIST / STRUCT / MAP · 采样与随机 |
| [互操作、物化与 Arrow](docs/09-interop-and-arrow.md) | 两个引擎能在什么层面通用、结果拿出引擎的几条通道各有代价、Arrow 的三层版本和零拷贝的边界。 | 互操作：两个引擎能通用到什么程度 · 方言差异专场 · 自定义函数（UDF） · 结果物化方式的代价：把数据拿出引擎的几条通道 · Arrow 的三层版本，和「零拷贝」到底在哪儿断 |
| [语义差异总表](docs/10-semantic-differences.md) | 两条引擎之间、以及 Polars 2.1 → 2.2 之间，一共 323 条逐条对过账的差异 —— 查结论先查这里。 | 语义差异（踩坑记录） |

「语义差异总表」里的「第 N~M 条在某某里展开」都改成了链接，点进去就是那一节。

## 版本升级记录

上面的 11 篇按**主题**分。这一组按**版本**分 —— 每篇是一次依赖升级的逐条实测记录：
这次改了什么、怎么测出来的、哪些结论跟着变了。

| 升级 | 查出的变更 | 总表行 |
| --- | --- | --- |
| [DuckDB 2.0.0 → 2.0.1](docs/changes/duckdb-2.0.0-to-2.0.1.md) | 10 处（另 1 处只在 demo 里） | 第 297~304 条 |
| [Polars 2.1.0 → 2.2.0](docs/changes/polars-2.1.0-to-2.2.0.md) | 19 处（另 1 处只在 demo 里） | 第 305~323 条 |

[升级流程与模板](docs/changes/README.md)里写着**下次升级照着怎么走** —— 从「旧版钉在独立 venv 里」
到「写死的版本号改成从库里取」，共 12 步，每步都有判据。

## 目录结构

```
duckdb-polars-demo/
├── README.md                # 入口页：项目是什么、怎么跑、去哪篇找哪条结论
├── docs/                    # 分册文档：README 拆出来的实测记录，按主题分 11 篇
│   ├── 00-data-model-and-benchmarks.md
│   ├── 01-execution-and-memory.md
│   ├── 02-types-and-numbers.md
│   ├── 03-time-and-text.md
│   ├── 04-query-semantics.md
│   ├── 05-joins-and-windows.md
│   ├── 06-write-and-objects.md
│   ├── 07-file-formats.md
│   ├── 08-structured-data.md
│   ├── 09-interop-and-arrow.md
│   ├── 10-semantic-differences.md
│   └── changes/             # 版本升级记录：每次依赖升级的逐条实测（另算一条轴）
│       ├── README.md        # 升级流程与模板：下次升级照这份走
│       ├── duckdb-2.0.0-to-2.0.1.md
│       └── polars-2.1.0-to-2.2.0.md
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
