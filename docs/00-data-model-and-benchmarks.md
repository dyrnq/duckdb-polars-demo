# 数据模型与基准结果

收录：数据模型 · 三条对照查询 · 基准结果。完整索引见 [README](../README.md)。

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
