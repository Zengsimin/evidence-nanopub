---
name: evidence-nanopub
description: Extract independently verifiable scientific assertions from supplied papers, bind each to minimal source evidence and versioned metadata, audit claim scope, and export structured JSON or Nanopublication TriG. Use for nanopublication generation, assertion review, provenance mapping or evidence-backed knowledge extraction.
---

# 证据型 Nanopublication

将指定材料中的科研陈述拆为可单独核验的记录。案例指定的数据结构和交付物优先，下面的中间协议用于抽取、复核和导出。

## 1. 确认输入与来源

- 阅读 `/input/case.json` 及实际任务文件。确定原始 `case_id`、断言范围和数量、输入角色、评分相关关系类型、原始 `output_contract` 和文件名。在 `/app/work` 工作，把正式结果写入 `/app/output`。
- 核对题名、作者、年份、版本及 DOI/URL 的真实来源。版本或 DOI 不能从文件名猜测。未知信息以空值或空列表保存，在案例允许的字段说明已查范围。将原论文、补充材料和候选清单分开编号，给每个原始材料记录可回查文件名。跨论文同名实体按上下文分别处理。
- 对实际 PDF、TXT 或 Markdown 运行 `python3 /skills/weekly-skill/scripts/source_index.py index INPUT paper-index.json --id paper`。用 `view` 查看物理页及行，用 `find` 搜索原文短片段。先检查相关章节和图表标题。遇到双栏错序、脚注混入、扫描件、不可读公式或图像表格时复看原页。允许时用环境已有 OCR、截图或 PDF 阅读工具，保留页面和面板定位。无可读输入或权限时如实报告部分完成。

## 2. 从证据拆解断言

- 每条只保留一个主体、一个方向明确的关系、一个对象或一个测量值。并列结果按指标、比较组、数据集或终点拆开，结论的范围留在各条里。限定条件、时间窗、对照组、数据集和单位与断言同存。条件本身只有能独立验证且属于题目范围时才另列。
- 把作者报告的测量、关联、比较、干预效应、假设、推断和定义分开。使用 [字段和关系表](README.md)。关系方向明确到谁高于谁。描述性差异用 `higher_than`/`lower_than` 加条件，只有证据支持效应时才用 `increases`/`decreases` 并记录设计。显著性和无显著结果应保留判据，无显著不推出等效或不存在效应，阴性断言须保留实验范围。
- 给每条找最小充分证据。原文复述时收窄到可支撑该条的句子或表格组合。表格条目需包含或指明任务、行、列、单位、比较对象和必要脚注。跨段、跨图表时逐块记录，同一条可绑定多处，区分直接证据、条件补充和反证。不得拼出原文没有的“引句”。
- 原文文本用精确引句、物理页/文本段号、行和章节或表号；有印刷页则另标。图像表格可绑定原页的图表编号、行列或面板，逐字证据与观察性描述分别记录。引用综述中转述的既有结论时，来源标成实际读到的版本和转述关系。
- 给候选逐条评定 `supported`、`inferred`、`uncertain`、`contradicted` 或 `unverified`，附可复核理由。先阅读反例或发布前易误解的上下文。资料冲突时分别保留出处与原值，不用同一条未限定的“事实”覆盖冲突。无足够证据时收窄断言或保留对照状态。先按案例输出可用部分，再清理剩余的合取、缺条件和越界陈述。

## 3. 编译、复核与交付

- 按 README 写 `candidates.json`。每条落到可查询的 `subject`、`predicate`、`object`、`polarity`、`scope`、`statement`、评定及证据。运行 `python3 /skills/weekly-skill/scripts/nanopub_export.py candidates.json audit.json nanopubs.trig --indexes paper-index.json`。必要时传多个来源索引。找不到文本引用时定位并修订，或如实保留提示。观察性证据只在实际检查过图表后标为 `visually_checked`。
- 针对暂缓项检查错页、遗漏比较条件、数值口径和关系类型，核对语义后重新编译。工具确认字面和字段、合并同一来源与条件的重复断言，支持状态由 Agent 根据真实原文判定。请复核每条断言的主体、方向、极性、分母、单位与适用范围。对于必要的计算或转换，保留原值与算式，按案例要求放入推论或变更说明。
- 以原始契约交付 `/app/output/result.json`，保留原始 `case_id`。将断言和证据记录映射到案例指定字段。若原任务指定的关系词表或序列化形态不同，保留其原始约定，将本工具的结果用于复核。TriG 仅在适合案例交付或明确要求时放入输出；若要求导出暂缓项，单独标记状态及证据缺口。检查输出 JSON 和引用文件真实存在。工具的结构化文件采用本地稳定 ID，正式发布、签名或注册由独立授权和流程处理。
