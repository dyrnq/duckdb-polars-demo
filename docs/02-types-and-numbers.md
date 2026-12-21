# 类型、数值与空值

收录：金额与 Decimal · NULL 与三值逻辑 · 数值与算术边界 · 类型系统全景对照 · ENUM / Categorical：三种枚举，三种脾气 · BLOB / 二进制：字节、编码、base64 · UUID：原生类型 vs 自己模拟 · 数学函数语义：同一个 log()，两个底数。完整索引见 [README](../README.md)。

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
