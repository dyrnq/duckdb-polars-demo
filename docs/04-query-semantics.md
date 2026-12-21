# 查询语义：聚合、集合、正则与量词

收录：聚合函数语义 · 集合运算与去重 · 正则与字符串 · 近似计算 vs 精确 · 存在性查询与半连接 · 量词与相关子查询：SQL 的一等公民 · SQL 语法糖对照：八条糖逐条对账 · 全文本搜索：DuckDB 有扩展，Polars 没有 · 字符串相似度与编辑距离：DuckDB 有 8 个，Polars 有 0 个。完整索引见 [README](../README.md)。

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

不写就静默不一样 —— 这一条[语义差异总表](10-semantic-differences.md)里也记着（第 8 条）。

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
