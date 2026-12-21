# 时间、排序与文本

收录：日期时间与时区 · 排序稳定性 · 时间轴与序列生成 · 时间分桶：同一批时间戳，两边怎么切 · 时间戳与日期的边界：能表示到哪一年，越界时谁报错 · 排序规则与中文排序：DuckDB 有 COLLATE，Polars 没有 · Unicode 文本：肉眼一样，字节可以不一样。完整索引见 [README](../README.md)。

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
