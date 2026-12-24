# K12-ScienceBench

中国大陆高中物理、化学、生物真实试题的爬虫采集与大模型评测课程项目。

当前课程复核版为 **v18.1**。3,000 道采集记录可查，物理、化学、生物各 1,000 道。2,287 道通过课程模板格式校验，其中 979 道同时通过 AI 内容审核。713 道仍需补齐必填信息，教师已验收 0 道。

## 2026-12-05 全量 3000 条数据集（含题图字段修订）

本版把第02组 **全部 3,000 条候选**（已核对 575 + 字段待核对 1,810 + 必填待补 615）导出为可直接用于评测的数据集，
并按老师模板保留 10 个字段。同时把「原题图」字段（`img_url`）全部过了一遍：能把整题截图裁成配图的自动裁切入库，
纯文字题保持 `null`，裁不干净的（会把题干文字一起裁进去）一律退回。

- 数据目录：[`dataset/`](dataset/) —— `questions.jsonl` / `questions.json` / `splits/` / `images/figures/`
- 主包：[`K12-ScienceBench-dataset-20261205.zip`](K12-ScienceBench-dataset-20261205.zip)（数据 + 脚本 + 复核文档，不含图片）
- 图片：`dataset/images/figures/`（1,582 张，与字段路径一一对应）；逐张 SHA-256 见 [`dataset/SHA256SUMS-figures.txt`](dataset/SHA256SUMS-figures.txt)
- 整题截图与选项图（3,913 份）：发布页 [v0.1.2](https://github.com/suibian200605-debug/K12-ScienceBench/releases/tag/v0.1.2-dataset-20261205) 的 `K12-ScienceBench-screenshots-20261205-0N-of-07.zip` 共 7 卷
- 答案证据（971 份）：同发布页的 `K12-ScienceBench-evidence-20261205-0N-of-03.zip` 共 3 卷
- 全部素材解压到本目录后，`meta_data.question_crop_evidence`、`meta_data.answer_evidence` 里的相对路径即可直接打开
- 统计：`metadata/statistics-20261205.json`；导出校验：`dataset/export_report.json`

| 指标 | 数量 |
| --- | --- |
| 记录总数 | 3,000（物理 1,014 / 化学 999 / 生物 987） |
| 有题干配图 / 无配图 | 1,561 / 1,439 |
| 模板完全合规 | 2,403（其余 597 条：详见 [docs/数据缺口清单.csv](docs/数据缺口清单.csv)） |
| 配图来源 | 原卷独立配图 287 + 自动裁切 1,274（其中纯净度合格 633、夹带少量文字 641、退回 695）；另从题干内联文本修复 15 条选择题选项，并从答案证据图转录补齐 4 条简答答案 |
| 重复编号 / 重复题干组 | 0 / 5（按"不擅自删样本"保留） |

评测建议：先跑 `dataset/splits/template_valid.jsonl`（2,403 条）保证评分不被数据问题污染；
图像题用 `with_figures.jsonl`，纯文字题用 `text_only.jsonl`。
`meta_data.question_crop_evidence` 是整题截图，仅作复核证据，不是题干配图。

## DeepSeek Flash 图文评测

[直接作答与低强度思考](results/deepseek-k12-r02/README.md) · [逐题输出与评分](results/deepseek-k12-r02/records/) · [同题对比](results/deepseek-k12-r02/comparison.json) · [复现与核验](scripts/evaluation_deepseek/README.md)

两种设置分别归档，使用与 Qwen3.5 第二轮相同的题面、图片和评分规则。对照表列出题型宏平均、有效作答准确率和覆盖率。配对统计只比较双方都有有效作答的同一批题。

## Qwen3.5 图文评测

[第三轮重测与逐题记录](results/qwen3.5-k12-r03/README.md) · [879 题复核索引](results/k12-review-879/README.md) · [单独补评结果](results/qwen3.5-k12-r03/supplemental/README.md) · [复现与核验](scripts/evaluation_r03/README.md)

第三轮在相同盲测输入上重新推理。逐题文件每 250 条归档，完成 3,000 题后再发布该模型的完整成绩。原 2,121 题的主评分范围不变。其余 879 题中，119 题按库内答案补评，57 题仅用临时参考探索性补评，703 题仍待核。两组补评独立报告，未判分项不记为答错。

[首轮逐题结果](results/qwen3.5-k12-r01/README.md) · [第二轮逐题结果](results/qwen3.5-k12-r02/README.md) · [外部文字验证集对照](results/qwen3.5-dev-r02/README.md) · [图文验证与输入顺序对照](results/qwen3.5-vision-dev/README.md) · [运行说明与评分规则](scripts/evaluation/README.md) · [输入核对](scripts/evaluation/prepare.py) · [图文推理](scripts/evaluation/run.py) · [评分与对比](scripts/evaluation/score.py)

各轮均以仓库的 3,000 条记录为全量输入，与第 02 组 v19 浏览页逐 ID 核对。配图、选项及评分键采用仓库修订版，选项图片从 v19 的对应路径读取。四个本地模型均使用 Qwen3.5 原始量化权重与配套视觉投影。外部文字题库仅用于验证。

每份答卷保留 3,000 个 ID。2,121 道单选、多选和填空题有统一自动评分规则，另外 282 道简答和 597 道数据存在缺口的题单独记录。报告分别列出全量请求、可评分题覆盖率、三类题型宏平均及共同有效样本成绩。逐题记录包含模型原始输出和评分。评测工作目录中的评分键、题库副本与证据材料不纳入结果文件。

## 课程复核版下载

- [v18.1 发布页](https://github.com/suibian200605-debug/K12-ScienceBench/releases/tag/v0.1.1-teacher-review-v18) · [处理后的题库主包](https://github.com/suibian200605-debug/K12-ScienceBench/releases/download/v0.1.1-teacher-review-v18/K12-ScienceBench-teacher-review-v18.1.zip) · [SHA-256 校验文件](https://github.com/suibian200605-debug/K12-ScienceBench/releases/download/v0.1.1-teacher-review-v18/SHA256SUMS.txt)
- 原始文件分卷 [1](https://github.com/suibian200605-debug/K12-ScienceBench/releases/download/v0.1.0-teacher-review-v18/K12-ScienceBench-originals-01-of-03.zip)、[2](https://github.com/suibian200605-debug/K12-ScienceBench/releases/download/v0.1.0-teacher-review-v18/K12-ScienceBench-originals-02-of-03.zip)、[3](https://github.com/suibian200605-debug/K12-ScienceBench/releases/download/v0.1.0-teacher-review-v18/K12-ScienceBench-originals-03-of-03.zip)

将主包和三个原件分卷解压到同一个目录，双击 `open.html` 离线复查。`questions.json` 是分行缩进的题库数据，`questions.jsonl` 用于按行导入。两份数据均使用老师模板的 10 个字段。主包附老师原版填写规范。

v18.1 对照原题图校对了 3 道题，并清理另外 125 个选项末尾的独立页码。其他题的公式仍需逐题核对。

## 2026-11-28 历史快照

此版本为 **2026-11-28 阶段快照，共2981道候选题**：物理992、化学1000、生物989。2081道已有来源答案，900道缺少已确认的结构化答案。108道通过完整AI内容审核，教师审核0道。3000道完整审核目标仍未完成。

- [处理后的题目及代码包](K12-ScienceBench-submission-20261128.zip)：Excel、CSV、JSON/JSONL、分科数据、来源许可登记、审核记录、爬虫及评测代码、校验和导出程序。
- [未经处理的原始网页及采集记录](K12-ScienceBench-raw-metadata-20261128.zip)：496份原始HTML、59份原始采集清单、原始附件索引和本地恢复/校验脚本。
- [原始数据说明及清单](raw/README.md)。
- [完整原始附件及图片分包](https://github.com/suibian200605-debug/K12-ScienceBench/releases/tag/v0.1.0-snapshot-20261128)：下载全部4个 `K12-ScienceBench-evidence-*.zip`，与上面两个包解压至同一目录。证据分包为独立ZIP，无须拼接。

## 历史快照的原始数据与处理结果

原始下载文件共509个，按SHA-256去重：151份PDF、8份Word、350张原图。原始网页共496份，每份保留采集时的HTML字节、来源URL、采集时间和指纹。原始附件与现有证据文件共用字节存储，索引中的 `storage_path` 指向分包解压后的 `evidence/` 文件，`restore_target` 是 `raw/assets/` 下的原件副本路径。

解压所有包后运行：

```bash
# Python 3.11+
python scripts/restore_raw.py
python scripts/restore_raw.py --verify-only
python scripts/verify_submission.py
```

`restore_raw.py` 只从本地已解压的证据复制原字节并检查指纹，不联网、不调用模型、不生成题目。8个由Word转换的PDF、PDF页面渲染图、裁题图、OCR文字和模型回答均不计入原始下载文件。

原始网页/附件数量与试题数量分别统计。同一试卷含多道题，原网页也可能包含导航或邻题。上述原始文件用于追溯该快照的2981条候选记录，清单保留各题ID与原件的对应关系。

## 数据质量和来源

题干OCR是检索用候选文字，可能遗漏公式、上下标、表格和插图。阅读或评测请查看原卷，并使用已审核的题目图像。记录中的“有答案”、程序校验通过、AI内容审核通过分别表示不同检查阶段。

数据由爬虫采集真实来源网页及其试卷附件，包括中国教育在线、北京高考在线等。当前提交未导入AGIEval、E-Eval等现成数据集，也未生成题目或答案补缺。各来源的开放许可尚未逐项核实，保留原有来源声明与水印，不声称获得统一开放授权。

代码包包含网页/附件采集、限速与请求日志、OCR/清洗参考程序、来源指纹校验、DeepSeek API调用及基础评分程序。API密钥未放入提交包。已实际进行的AI审核与代码支持的模型范围在包内README中分别说明，未声称完成2981题的全量多模型比较。

## 团队

陈振国、王康杰、王佳源、刘星辰、张桓鸣、纪淳皓,杨文文。
