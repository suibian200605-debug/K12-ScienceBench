# K12-ScienceBench v2 发布包（格式与另两组对齐）

本包把仓库里 2026-11-28 的自定义字段快照，重做成与下列两组**完全同构**的十字段模板数据集：

- `Educational-LLM-Benchmark-science-data-collection-3000/data/questions.jsonl`
- `EduMathBench-dataset-v0.4-collection/questions.jsonl`

模板（顶层 10 字段）：

```
question_type | question | img_url | choices | answers | grade | subject | source | source_url | meta_data
```

## 收录

| 项 | 数量 |
| --- | ---: |
| 工作记录（k12/ 全量） | 3000 |
| **本包严格合格入库** | **2271** |
| 物理 / 化学 / 生物 | 740 / 731 / 800 |
| 单选 / 多选 / 简答 / 填空 | 1743 / 243 / 232 / 53 |
| 带原题图 | 2235 |
| AI 内容复核通过（quality.status=ai_checked） | 957 |
| 待教师复核（needs_review） | 1314 |
| 退回明细（problems.jsonl） | 729 |

## 文件

| 文件 | 说明 |
| --- | --- |
| `questions.jsonl` | 数据集主体，UTF-8，每行一个对象，顶层 10 字段 |
| `questions.csv` | 同内容的扁平表（UTF-8 BOM，Excel 直接打开）；`choices`/`answers`/`issues` 三列为 JSON 字面量 |
| `problems.jsonl` | 729 条退回记录：`{id, issues[], record}`，可直接派工给教师逐题补 |
| `manifest.json` | 计数、退回原因统计、文件 SHA-256 |
| `SHA256SUMS.txt` | 同 manifest 的校验行 |
| `scripts/verify_format.py` | 自检：字段、选项、答案、年级、content_hash 全项 |
| `scripts/build_release.py` | 由 `k12/` 重建本包的转换器（含可复核的推断规则） |
| `images/` `evidence/` `originals/` | 目录联接（junction）指向 `../k12/`，不复制、不占额外磁盘 |

`img_url` 形如 `images/<sha256>.png`，`meta_data.extensions.answer_provenance.evidence` 指向 `evidence/answers/<sha256>.png`，与 `k12/` 内文件逐字节一致。

## 与模板的对齐细节

- `meta_data` 九个模板子块齐备：`source / exam / position / content / answer / assets / quality / provenance / extensions`。
- `grade` 全为整数（3000 组同款）。高考真题按「高考=高三年级」迁移为 12，依据记在 `extensions.grade_basis`；无法判定年级的 23 条不放入严格集。
- `extensions.content_hash` 与 3000 组同算法：`sha256(json.dumps([question, choices, [图像 sha256…]], ensure_ascii=False, sort_keys=True, separators=(", ", ": ")))`，`verify_format.py` 会重算校验。
- `quality.status` 取 `ai_checked` / `needs_review`；`quality.issues` 与 `extensions.risk_flags` 记录该条的机器可读问题码。
- 选择题 `choices` 强制 A–D 齐全、`answers ⊆ choices`；非选择题 `choices` 为 `{}`。
- 题干内嵌 `![原题图](images/…)` 的写法与 3000 组一致（该组 534 条同样这么写）。

## 问题码

| 码 | 含义 | 本包计数 |
| --- | --- | ---: |
| `answer_missing` | 无结构化答案 | 584 |
| `choices_incomplete` | 选择题缺选项（OCR 未出选项，需读原图） | 105 |
| `type_undetermined` | 题型无法判定 | 104 |
| `grade_unconfirmed` | 年级未确认 | 99 |
| `content_hold` | 内容待定（不进评测） | 40 |
| `duplicate_option_block_removed` | 已删除题干中重复的选项行 | 见 quality.issues |
| `choices_split_from_stem` | 选项由题干切分得到（入库但标记） | 23 |
| `stem_contains_subquestion_options` | 简答/填空内含小题式 A–D 选项，题型待复判 | 50 |
| `stem_option_lines_unmatched` | 题干选项文本与 choices 不一致（OCR 变体） | 19 |

## 复核

```bash
python scripts/verify_format.py        # 全项自检，退出码 0 表示合格
python scripts/build_release.py        # 从 ../audit/*.json 重建（可选）
```

---

## 本仓库中的位置与图片包

本目录只放元数据（JSON/CSV/明细/索引），**不含图片字节**：

- `img_url` 形如 `images/<sha256>.png`，`meta_data.extensions.answer_provenance.evidence` 形如 `evidence/answers/<sha256>.png`。
- 图片与答案证据分卷压缩后作为 Release 附件发布，解压到本目录同级即可使路径生效（`images/`、`evidence/`）。
- `images-index.csv` 列出被引用的全部 2,837 张图、字节数与引用次数，用于核对图片包是否完整：按 `sha256` 与 `bytes` 逐一比对即可。
- 原始卷面（PDF/DOCX/网页字节，约 2.3 GB）不在 git 内，随原始数据包单独分发。

在校验图片包完整性之前，直接跑自检会输出 `提示: {"image_pack_absent": N}`，这是预期行为，不影响其它检查项。
