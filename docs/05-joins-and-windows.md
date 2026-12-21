# 连接、窗口与递归

收录：ASOF JOIN（时间序列 join） · JOIN 全景 · 数据倾斜：key 分布不均的时候谁更抗造 · 窗口函数 · 递归 CTE 与迭代计算 · 排名函数全家桶：DuckDB 有 9 个，Polars 直接对齐 4 个。完整索引见 [README](../README.md)。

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
