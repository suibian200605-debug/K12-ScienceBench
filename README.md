# K12-ScienceBench

中国大陆高中物理、化学、生物真实试题的爬虫采集与大模型评测课程项目。

当前提交为 **2026-11-28 阶段快照，共2981道候选题**：物理992、化学1000、生物989。2081道已有来源答案，900道缺少已确认的结构化答案。108道通过完整AI内容审核，教师审核0道。3000道完整审核目标仍未完成。

## 格式对齐版数据（2026-12-02 补充，data-v2/）

`data-v2/` 是把上述 2026-11-28 快照按课程十字段模板（与 `Educational-LLM-Benchmark-science-data-collection-3000`、`EduMathBench-dataset-v0.4-collection` 同构）重做后的可解析数据：

| 项 | 数量 |
| --- | ---: |
| 工作记录（含未完成） | 3000 |
| **格式合格入库** | **2271**（物理740 / 化学731 / 生物800） |
| 退回明细 `problems.jsonl` | 729（缺答案584 / 缺选项105 / 题型未定104 / 年级未定99 / 内容待定40） |

- 数据：[data-v2/questions.jsonl](data-v2/questions.jsonl)、[questions.csv](data-v2/questions.csv)、[problems.jsonl](data-v2/problems.jsonl)、[manifest.json](data-v2/manifest.json)、[README](data-v2/README.md)
- 体检报告：[docs/format-audit-20261202.md](docs/format-audit-20261202.md)（旧快照为何被判非法格式、逐项差异、退回原因）
- 自检与转换：`python scripts/verify_format.py`（退出码 0 即合格）、`python scripts/build_release.py`
- 图片与答案证据不在 git 内（约 590 MB），见 `data-v2/README.md` 的图片包说明与 `data-v2/images-index.csv` 的完整性核对表。

2026-11-28 快照仍按下述方式下载，保留作过程记录：

## 下载

- [处理后的题目及代码包](K12-ScienceBench-submission-20261128.zip)：Excel、CSV、JSON/JSONL、分科数据、来源许可登记、审核记录、爬虫及评测代码、校验和导出程序。
- [未经处理的原始网页及采集记录](K12-ScienceBench-raw-metadata-20261128.zip)：496份原始HTML、59份原始采集清单、原始附件索引和本地恢复/校验脚本。
- [原始数据说明及清单](raw/README.md)。
- [完整原始附件及图片分包](https://github.com/suibian200605-debug/K12-ScienceBench/releases/tag/v0.1.0-snapshot-20261128)：下载全部4个 `K12-ScienceBench-evidence-*.zip`，与上面两个包解压至同一目录。证据分包为独立ZIP，无须拼接。

## 原始数据与处理结果

原始下载文件共509个，按SHA-256去重：151份PDF、8份Word、350张原图。原始网页共496份，每份保留采集时的HTML字节、来源URL、采集时间和指纹。原始附件与现有证据文件共用字节存储，索引中的 `storage_path` 指向分包解压后的 `evidence/` 文件，`restore_target` 是 `raw/assets/` 下的原件副本路径。

解压所有包后运行：

```bash
# Python 3.11+
python scripts/restore_raw.py
python scripts/restore_raw.py --verify-only
python scripts/verify_submission.py
```

`restore_raw.py` 只从本地已解压的证据复制原字节并检查指纹，不联网、不调用模型、不生成题目。8个由Word转换的PDF、PDF页面渲染图、裁题图、OCR文字和模型回答均不计入原始下载文件。

原始网页/附件数量与试题数量分别统计。同一试卷含多道题，原网页也可能包含导航或邻题。上述原始文件用于追溯当前2981条候选记录，清单保留各题ID与原件的对应关系。

## 数据质量和来源

题干OCR是检索用候选文字，可能遗漏公式、上下标、表格和插图。阅读或评测请查看原卷，并使用已审核的题目图像。记录中的“有答案”、程序校验通过、AI内容审核通过分别表示不同检查阶段。

数据由爬虫采集真实来源网页及其试卷附件，包括中国教育在线、北京高考在线等。当前提交未导入AGIEval、E-Eval等现成数据集，也未生成题目或答案补缺。各来源的开放许可尚未逐项核实，保留原有来源声明与水印，不声称获得统一开放授权。

代码包包含网页/附件采集、限速与请求日志、OCR/清洗参考程序、来源指纹校验、DeepSeek API调用及基础评分程序。API密钥未放入提交包。已实际进行的AI审核与代码支持的模型范围在包内README中分别说明，未声称完成2981题的全量多模型比较。

## 团队

陈振国、王康杰、王佳源、刘星辰、张桓鸣、纪淳皓。
