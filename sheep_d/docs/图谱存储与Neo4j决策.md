# 图谱存储与 Neo4j 决策

> 问题：知识图谱要不要转成 Neo4j？
> 结论：**现在不转。** 用 CSV + 内存索引作主路径，Neo4j 只作为可选的只读旁路。

---

## 一、实测数据（本地真实图谱，1,396 节点 / 17,183 边）

| 操作 | 延迟 |
|---|---|
| 冷加载 + 建三张倒排索引 | **156 ms** |
| 一句话对齐（10 条例句，含别名与部位消歧） | 中位 **0.1 ms**，最大 0.2 ms |
| 单组全量打分（平均 9.2 个病、220 条边） | 中位 **0.09 ms**，P95 0.20 ms |
| 完整诊断链路（路由 + 打分 + 排序） | 中位 **11.3 ms**，最大 13.8 ms |
| 反查（节点 → 病） | 0.0001 ms |
| 常驻内存 | **27.4 MB** |
| 数据体积 | **3.4 MB**（10 个 CSV） |

结论：**性能维度上，Neo4j 没有任何收益空间**。整份图谱比一张手机照片还小，内存里全量展开后查询是微秒级；Neo4j 单次网络往返通常 1–5 ms，反而更慢。

---

## 二、为什么不迁（三条硬理由）

### 1. 算分逻辑进不了 Cypher

图谱的价值不在"能查"，而在四类计分单元：

- **或组**：组内任一命中，只计一次，取最高；
- **且组**：全部命中才计，缺一不算；
- **组合**：命中后**替代**成员分，不叠加；
- **同一症状只归一个或组**（全库 200 处跨组重复）。

这些是"折叠"语义，不是"遍历"语义。写进 Cypher 要么变成多层 `WITH` 子查询，要么在应用层再做一遍——**最后 DB 只承担了取数，算分仍在代码里**。那 Neo4j 就成了一个更慢的 KV 存储。

### 2. 双源真相（SSOT）会漂移

现在 `final_csv` 是唯一真相，所有改动走脚本重生成、可 diff、可回退。引入 Neo4j 后变成"CSV 是源、Neo4j 是副本"，必须维护增量同步、版本号、失败重放。图谱还在频繁修订（本月已改十余轮），同步成本会持续消耗在运维上，而不是诊断效果上。

### 3. 运维面扩大，收益不匹配

Neo4j 要备份、要监控、要内存调优、要处理升级。当前是单机、单用户、86 病的场景，这些成本换不来任何诊断能力提升。

---

## 三、现在该怎么"处理"图谱：三层职责

```
① 真相层（唯一可写）
   final_csv/*.csv  ──  人工与脚本只改这里，git 可 diff
        │
        │ 构建脚本链（s4 → s5 → s7 → s12）
        ▼
② 产物层（只读、可重建）
   final_csv 里 10 个文件 + kb_v3/修改日志.md
        │
        │ 启动时一次性载入
        ▼
③ 运行时层（进程内索引）
   engine/KB：短语→节点、组→池、节点→病、病→单元
   常驻 27MB，查询微秒级
```

三条纪律：

1. **任何修改只改真相层**，运行时不写回；
2. **产物可随时重建**（一条命令），不手工编辑 CSV；
3. **运行时只读**，多实例部署时各自加载同一份 CSV，天然一致。

---

## 四、什么情况下该迁（触发条件）

出现下列任一条，再考虑 Neo4j：

| 触发条件 | 说明 |
|---|---|
| 边数 > 20 万 | 内存展开开始吃 GB，冷启动变慢 |
| 需要图算法 | 社区发现、中心性、相似病推荐（这些内存里也能写，但 Cypher GDS 现成） |
| 专家要自由探索 | 兽医想自己写查询"哪些病同时有 A 和 B 但没有 C"，不能每次改代码 |
| 多租户 / 权限隔离 | 不同客户看不同子图 |
| 需要在线可视化 | 前端要交互式点开关系图 |

现在的状态：**五条一条都不满足**。

---

## 五、如果要迁：最小方案（1–2 天）

### 5.1 图模型

```cypher
// 节点
(:Group   {id, name})
(:Disease {name, group, pool})
(:Symptom {id, part, feature, df, aliases})     // 部位×性质
(:Concept {id, name})                            // 上位概念，不建边不计分
(:Background {id, category, text})
(:Measure {id, name, value})
(:Unit    {id, logic, weight, text})             // 或/且
(:Combo   {id, weight, text})

// 关系
(:Group)-[:HAS_DISEASE]->(:Disease)
(:Disease)-[:HAS_SYMPTOM {weight, unit_ids}]->(:Symptom)
(:Disease)-[:HAS_BACKGROUND {weight}]->(:Background)
(:Disease)-[:HAS_MEASURE {weight}]->(:Measure)
(:Symptom)-[:IS_A]->(:Concept)
(:Disease)-[:USES_UNIT {role:'or'|'and'}]->(:Unit)
(:Unit)-[:MEMBER]->(:Symptom)
(:Disease)-[:HAS_COMBO]->(:Combo)
(:Combo)-[:MEMBER]->(:Symptom)
```

### 5.2 典型查询

```cypher
// 病画像（按权值降序）
MATCH (d:Disease {name:$name})-[r:HAS_SYMPTOM]->(s)
RETURN s.part, s.feature, r.weight ORDER BY r.weight DESC;

// 两跳解释：病的表现 → 上位概念 → 同类兄弟表现
MATCH (d:Disease {name:$name})-[:HAS_SYMPTOM]->(s)-[:IS_A]->(c)<-[:IS_A]-(sib)
RETURN c.name, collect(DISTINCT s.feature), collect(DISTINCT sib.feature);

// 反查：这个症状见于哪些病
MATCH (s:Symptom {id:$id})<-[:HAS_SYMPTOM]-(d)-[:HAS_DISEASE]-(g)
RETURN g.name, d.name ORDER BY d.name;

// 或组成员（取候选，不做折叠）
MATCH (d:Disease {name:$name})-[:USES_UNIT]->(u:Unit {logic:'or'})-[:MEMBER]->(s)
RETURN u.id, u.weight, collect(s.feature);
```

⚠️ **注意最后一条**：Cypher 只负责"把候选和权值取出来"，**折叠与去重仍在应用层**。这是把 Neo4j 当存储而不是当计算引擎的边界。

### 5.3 迁移步骤

1. 写 `etl/to_cypher.py`：读 final_csv → 生成 `LOAD CSV` 文件（节点、关系各一份）；
2. 导入后跑一致性校验：节点数、边数、每条边的权值总和与 CSV 对账；
3. **保留 CSV 为 SSOT**，Neo4j 设为只读副本（应用不写入）；
4. 每次图谱修订后重建副本，不增量同步（3.4MB 全量导入只要几秒）。

---

## 六、推荐落地形态

**主路径不变**：智能体的工具层（`resolve_route` / `score` / `discriminate`）直接调 `engine/KB`，走内存索引。

**可选旁路**：如果兽医团队需要"自己看看这张网"，再起一个 Neo4j 只读实例做探索与可视化——它不影响线上诊断链路，挂了也不影响业务。

一句话：**把 Neo4j 当"给人看的望远镜"，别当"给机器用的发动机"。**
