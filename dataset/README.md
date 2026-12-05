# K12-ScienceBench 第02组 · 全量数据集（3000 条）

生成日期：2026-12-05　来源：K12-ScienceBench-第2组-v18-展示 / 02-处理好的数据

## 构成
- 总条数：**3000**（已核对导出 575 + 字段待核对 1810 + 必填待补 615）
- 有配图：**1561**　无配图：**1439**
- 模板完全合规：**2385**　存在模板问题：615（明细见 export_report.json）

## 文件
| 文件 | 说明 |
| --- | --- |
| questions.jsonl | 每行一题，标准 JSON，UTF-8 |
| questions.json | 同一批数据的 JSON 数组 |
| images/ | 所有被引用的图片（题图、整题截图、答案证据），路径与字段一致 |
| splits/with_figures.jsonl | 有配图子集（1561 条） |
| splits/text_only.jsonl | 无配图（纯文字题，1439 条） |
| splits/template_valid.jsonl | 模板校验通过子集（2385 条），建议评测优先用这份 |
| export_report.json | 条数、模板校验、重复、图片缺失统计 |

## 字段（10 个，与《数据集收集模板》一致）
question_type / question / img_url / choices / answers / grade / subject / source / source_url / meta_data

- `img_url`：题干配图相对路径（如 images/figures/<sha256>.png），无图填 null；
  `meta_data.img_urls` 保存全部题干配图（多图时以数组为准）。
- `meta_data.question_crop_evidence`：整题截图，仅供复核，不是配图。
- `answers`：选择题为选项编号数组；填空/简答为可接受的完整答案（候选之间是"或"）。
- `meta_data`：采集与审核信息（id、题号、来源、答案证据、图片来源区域、裁切溯源等）。

## 已知情况
- 配图中 1274 条由整题截图自动裁切得到（另有 1724 条为人工/原卷独立配图）；
  自动裁切的质量以 `03-修订记录/裁图纯净度复核.csv` 为准，建议图像题评测只用「合格」子集。
- 重复样本编号 0 个；题干重复 15 组（未删除，按"不擅自删样本"保留）。
- 图片缺失 0 处。

## 快速自检
```python
import json
rows = [json.loads(l) for l in open("questions.jsonl", encoding="utf-8")]
print(len(rows), rows[0]["meta_data"]["id"], rows[0]["img_url"])
```
