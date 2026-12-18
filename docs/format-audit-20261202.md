# 2026-11-28 快照的数据格式问题与 data-v2 处理说明

日期：2026-12-02
范围：仓库根目录的 `K12-ScienceBench-submission-20261128.zip` 及其解压内容，以及本仓库新增的 `data-v2/`。

## 1. 结论

| 对象 | 判定 | 说明 |
| --- | --- | --- |
| 2026-11-28 快照（2981 条） | 不可直接解析 | 题干、选项、答案混在同一段 OCR 文本里；图片引用指向包内不存在的文件 |
| `data-v2/`（2271 条） | 可解析 | 一行一题，字段扁平，答案与选项分开，图片路径独立成列 |

## 2. 快照的具体问题（可复现）

1. **单条记录 31 个字段**，其中 `question_text_candidate` 是整段 OCR 文本，A/B/C/D 选项以文本行混在里面（2981 条中 2351 条含选项行，630 条连选项行都没有）。
2. **答案只有一个字符串字段** `answer`：2081 条有值，900 条为空；多选题形如 `"BD"`，简答题直接是整段文字。
3. **没有独立的题型与年级字段**：只有 `stage: "高中"`，无法按题型或年级切分。
4. **图片全部断链**：`package_primary_source` 指向 `evidence/<sha256>.png`，而 submission zip 的 53 个条目里没有任何 evidence 文件，2981 条引用全部指向不存在的路径。`SHA256SUMS.txt` 列出的 4 个 `K12-ScienceBench-evidence-*.zip` 在仓库中不存在。
5. **CSV 不可读**：`completion_review`、`issues`、`extraction_locations` 等单元格里塞的是 JSON 字面量，布尔值写成 `FALSE`；`Import-Csv` 能读入 2981 行，但拿到的是嵌套字符串。
6. **有效性标记几乎全为否**：`eligible_for_evaluation` 为 `true` 的仅 108 条，`verification_status` 为「待人工审核」的 2872 条。
7. **数据本体没进 git**：仓库只跟了 13 个文件（含 2 个大 zip），`data/` 目录不在版本库里，克隆后必须解压 zip 才能看到数据。

## 3. data-v2 做了什么

- 每行一条记录，11 个扁平字段：`id / subject / grade / type / question / options / answer / images / answer_source / source / source_url`。
- 从 `question_text_candidate` 里按 A→D 顺序切出选项，题干只留题面；题干中与 `options` 完全重复的选项行删除。
- 答案统一成数组：选择题存选项字母，填空/简答存文本。
- 题图路径写入 `images` 数组，不再混进题干。
- 只保留能通过校验的记录：2271 条入库，729 条进 `problems.jsonl` 并附问题码。
- 数据量：`questions.jsonl` 2.5 MB（快照 `questions.json` 16 MB），`problems.jsonl` 289 KB。

## 4. 729 条未通过的原因

| 码 | 条数 | 处理方式 |
| --- | ---: | --- |
| `answer_missing` | 584 | 需回原卷答案页补结构化答案 |
| `options_missing` | 105 | 其中 90 条 OCR 未出选项，需看原图手录 |
| `type_unknown` | 104 | 需按原卷题型栏判定 |
| `grade_unknown` | 99 | 补年级即可入库（其中 23 条除年级外无其他问题） |
| `content_hold` | 40 | 内容待定，暂不进评测 |

另有 23 条选择题的选项由题干切分得到，已入库并在 `type`/`options` 上做了归一，计数见 `manifest.json` 的 `notes`。

## 5. 图片与答案证据

- 被引用图片 2837 张，清单另存 `data-v2/images-index.csv`（路径、sha256、字节数、引用次数）。
- 已按此表打包 `K12-ScienceBench-images-0{1,2,3}-of-03.zip`（合计约 362 MB）。
- 答案截图证据 651 张，打包为 `K12-ScienceBench-evidence-answers.zip`（约 184 MB）。
- 原始卷面（PDF/DOCX/网页字节，约 2.3 GB）本次未随 Release 上传，仍以原始数据包为准。

## 6. 复现

```bash
python scripts/build_data_v2.py    # 由工作集重建 data-v2（需 audit/ 中间文件）
python scripts/verify_data_v2.py   # 字段与一致性自检，退出码 0 即合格
```
