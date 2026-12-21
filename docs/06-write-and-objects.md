# 写入、事务与数据库对象

收录：写入路径与事务 · 增删改（DML） · MERGE INTO：一条语句里的改、插、删 · Schema 演进 · 约束与完整性 · 视图、宏与持久化对象 · 数据库对象：生成列、注释、临时表 · 调引擎与改配置：表函数、CALL、会话设置。完整索引见 [README](../README.md)。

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
- 数据字典（列是干什么的）→ DuckDB 的 `COMMENT ON` 写进文件，比在文档里维护一张表可靠；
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
