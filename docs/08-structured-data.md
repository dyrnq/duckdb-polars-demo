# 结构化数据：JSON、嵌套与多维

收录：JSON 与嵌套类型 · JSON 扩展全特性：57 个函数逐个点名 · 多维聚合：GROUPING SETS / ROLLUP / CUBE · 透视与重塑：PIVOT / UNPIVOT · 容错模式与坏数据 · 嵌套类型：LIST / STRUCT / MAP · 采样与随机。完整索引见 [README](../README.md)。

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
