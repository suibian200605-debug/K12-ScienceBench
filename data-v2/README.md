# data-v2：可解析的题目数据（2026-12-02）

本目录是对仓库中 2026-11-28 快照的重整理结果：把原先混在 OCR 长文本里的题干、选项、答案拆成独立字段，一行一题，UTF-8，可直接被评测脚本读取。

## 文件

| 文件 | 内容 |
| --- | --- |
| `questions.jsonl` | 合格题 2271 条，一行一个 JSON 对象 |
| `questions.csv` | 同内容的表格版（UTF-8 BOM，Excel 直接打开） |
| `problems.jsonl` | 未通过校验的 729 条，附问题码，供逐题补齐 |
| `manifest.json` | 计数、问题码分布、文件 SHA-256 |
| `SHA256SUMS.txt` | 同上校验行 |
| `images-index.csv` | 被引用的 2837 张图的路径、sha256、字节数、引用次数 |

## 字段

11 个字段，全部扁平，无嵌套对象：

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| `id` | string | 题目唯一标识，如 `EOL-AUTO-001c371a621e-01` |
| `subject` | string | 物理 / 化学 / 生物 |
| `grade` | int | 年级，10 或 12 |
| `type` | string | `single` 单选、`multiple` 多选、`short` 简答、`blank` 填空 |
| `question` | string | 题干纯文本（保留 OCR 原文与换行，不含选项、不含图片标记） |
| `options` | object \| null | 选择题为 `{"A":..,"B":..,"C":..,"D":..}`，其余为 `null` |
| `answer` | array | 选择题为选项字母，如 `["D"]`、`["BD"]`；填空/简答为文本，如 `["（1）60 m；（2）U=1000√2 V"]` |
| `images` | array | 图片相对路径，如 `["images/91bc3b….png"]`，无图为 `[]` |
| `answer_source` | string | 答案出处状态，如「已核对参考答案与原题对应关系」 |
| `source` | string | 试卷名与题号，如 `2023年高考山东物理试题及答案 —中国教育在线 ｜ 第1题` |
| `source_url` | string \| null | 来源网页 |

单行示例：

```json
{"id":"EOL-AUTO-001c371a621e-01","subject":"物理","grade":12,"type":"single","question":"1．“梦天号”实验舱携带世界首套可相互比对的冷原子钟组发射升空……该原子钟产生的钟激光的频率为（ ）","options":{"A":"…","B":"…","C":"…","D":"…"},"answer":["D"],"images":["images/91bc3b….png"],"answer_source":"已核对参考答案与原题对应关系","source":"2023年高考山东物理试题及答案 —中国教育在线 ｜ 第1题","source_url":"https://gaokao.eol.cn/shiti/wl/202306/t20230625_2446840.shtml"}
```

把选择题与答案拆开、题图单列，是选择题类数据集的常见结构（如 MMLU 的 `question / choices / answer`、C-Eval 的 `question / A..D / answer`，评测框架接入多选数据也用这套最小字段：[EvalScope 自定义数据集文档](https://evalscope.readthedocs.io/en/v1.11.0/advanced_guides/custom_dataset/llm.html)、[HELM mmlu_scenario](https://github.com/stanford-crfm/helm/blob/main/src/helm/benchmark/scenarios/mmlu_scenario.py)）。本目录没有沿用任何外部数据集的字节格式，字段按上面的最小集自定。

## 覆盖

| 学科 | 条数 | 类型 | 条数 |
| --- | ---: | --- | ---: |
| 物理 | 740 | 单选 | 1743 |
| 化学 | 731 | 多选 | 243 |
| 生物 | 800 | 简答 | 232 |
| | | 填空 | 53 |

2235 条带题图；年级分布：12 年级 2246 条、10 年级 25 条。

## 未通过的 729 条

`problems.jsonl` 每条含 `id / subject / type / issues / question 片段`，问题码：

| 码 | 条数 | 缺什么 |
| --- | ---: | --- |
| `answer_missing` | 584 | 没有结构化答案，需回原卷答案页 |
| `options_missing` | 105 | 选择题选项 OCR 缺失，需读原图 |
| `type_unknown` | 104 | 题型未标注 |
| `grade_unknown` | 99 | 年级未标注 |
| `content_hold` | 40 | 内容待定 |

## 图片与答案证据

`images/` 与 `evidence/` 不在 git 内（约 590 MB），随 Release 附件分发：

- `K12-ScienceBench-images-0{1,2,3}-of-03.zip` → 解压得到 `images/`，放在 `questions.jsonl` 同级即可让 `images` 字段生效
- `K12-ScienceBench-evidence-answers.zip` → 解压得到 `evidence/answers/`，为答案截图证据

核对图片包是否完整：用 `images-index.csv` 的 `sha256` 与 `bytes` 逐条比对。

## 自检

```bash
python scripts/verify_data_v2.py
```

检查字段顺序与类型、选项 A–D 齐全、答案落在选项内、单选仅一个答案、`grade` 为整数；`images/` 缺失时只提示、不判失败。
