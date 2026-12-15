# 证据型 Nanopublication

将论文中的最小可验证断言编译为 JSON 和 RDF TriG。Agent 按原文判断证据是否支持陈述，脚本复核位置、字面数值和字段，再输出可查询图。结构参考 [Nanopublication Guidelines](https://nanopub.net/docs/guidelines/)。

## 安装与运行

将目录复制到 Agent 的 Skill 路径。Bohrium 环境的路径为 `/skills/weekly-skill`。Python 3.8+，TXT/Markdown 只需标准库。PDF 优先使用系统 Poppler 的 `pdftotext`，也可用已安装的 PyMuPDF。脚本离线运行。索引脚本复用了第三题「可核验文献笔记」中的分页、检索和数字处理逻辑。版本 1.0。

示例材料和候选均为自编演示，共包含 20 条断言，与正式案例无关。从仓库根执行：

```bash
python3 scripts/source_index.py index examples/material.txt example-index.json --id demo
python3 scripts/source_index.py find example-index.json 'mean error'
python3 scripts/nanopub_export.py examples/candidates.json example-report.json example.trig --indexes example-index.json
```

命令摘要示意为 `{"exported":20,"issues":{},"merged_duplicates":0,"status":"exported"}`。生成文件可移到独立工作目录。脚本另支持 `view INDEX PAGE`。索引的 TXT 页从 1 开始，以换页符分隔，PDF 页按文件物理页计算。文字索引只是定位依据，图表次序和 OCR 内容需回读材料。

## 入参和出参

| 字段 | 含义 |
|---|---|
| `case_id`、`sources`、`claims` | 案例 ID、原始材料数组、候选断言数组。 |
| 来源 `id`、`file`、`title`、`authors`、`year`、`version`、`identifiers` | 索引 ID、真实输入文件与出处。作者未知为 `[]`，年份和版本未知用 `null`。标识使用如 `{"doi":"…"}` 的键值。仅填写实际可据信息。 |
| `subject`、`predicate`、`object`、`polarity` | 主体、关系、对象与正负极性。极性为 `positive` 或 `negative`。有定义的“未检测到差异”用正极性的 `no_detected_difference` 表示作者报告这个结果。 |
| `statement`、`scope`、`assessment` | 独立可读的断言、字符串组成的条件字典、含 `status` 和 `reason` 的证据判断。数值比较和测量需有 `metric`。因果效应谓词需有 `design`。 |
| `evidence` | 每条证据包含 `source`、可目视回查的 `locator` 和 `basis`（`direct`、`context` 或 `counterevidence`）。 |
| 文本证据 | `kind:"text"`、物理页或文本部分的 `page`、起始行 `start` 和结束行 `end`、逐字 `quote`。引用匹配时统一 Unicode NFC 和空白，并忽略软连字符。 |
| 目视证据 | `kind:"visual"`、实际检查后写 `review:"visually_checked"`，用 `observation` 记录看到的单元格、曲线、符号或其他内容。定位写明页、图或表、行列/分图。 |
| JSON 结果 | `records` 是已通过筛查的断言及稳定 ID，`held` 保留待处理候选、已有证据和具体原因。`sources` 保留元数据；索引存在时含文件 SHA-256。 |
| TriG 结果 | 每条可导出记录各有 head、assertion、provenance、publication info 四个命名图。断言用独立节点保存受限关系和条件，避免只查询裸三元组时丢掉适用范围。来源证据链可沿两段 `prov:wasDerivedFrom` 回查。 |

## 关系选择

| 谓词 | 使用场景 |
|---|---|
| `reports_value`、`observed_in`、`evaluated_on` | 报告一个指标、在某条件或群组观察到现象、在某基准评估。 |
| `higher_than`、`lower_than`、`compares_with` | 同口径的方向性比较或记录比较设计。前两项以主体为出发点。 |
| `associated_with`、`predicts` | 相关或预测关系，保留样本、时间方向与估计条件。 |
| `increases`、`decreases` | 有资料支持的效应，写明设计、比较对象和条件。 |
| `no_detected_difference` | 原文明确报告在给定范围和检验下未发现差异，注明比较和指标。 |
| `uses`、`defines`、`describes`、`derived_from` | 方法或数据采用、术语定义、有出处的性质描述、数据或量的来源。 |
| `implies`、`limits` | 有前提的逻辑推出、原文明示或经标注的适用边界。 |

## 审计边界和复用

- 候选必须为 `supported` 且有通过定位检查的直接文本证据，或由 Agent 实际复核的目视证据。没有这类证据的记录进入 `held`。暂缓情况可在修订后复跑。冲突和推断按案例契约如实交付。
- 归并键由主体、关系、对象、极性、条件和直接来源组成。相同记录的不同引句与理由会合并，改变实验条件或论文版本后分别保存。ID 为本地确定性 UUID，不能当作签名、可信 URI 或已注册记录。
- 数字检查比较断言与直接证据的数值字面，区分百分数和百分点。四则运算、换算、不同统计口径及取整应保存计算过程。字面一致不能保证科学含义正确；关系方向、实体消歧、最小充分性、置信依据和图表对齐需要语义复核。
