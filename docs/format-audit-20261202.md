# K12-ScienceBench 交付体检报告

- 受检对象：`https://github.com/suibian200605-debug/K12-ScienceBench`（2026-11-28 快照）+ 本地重做包 `D:\杨文文\k12\`
- 参照基准：`Educational-LLM-Benchmark-science-data-collection-3000`（另组 A，3000 条初中理科）、`EduMathBench-dataset-v0.4-collection`（另组 B，1800 条数学）
- 结论口径：合格 = 能被参照组的读取代码**零改动**读入，且 10 个顶层字段 + `meta_data` 结构可用

---

## 0. 一句话结论

| 交付物 | 判定 | 依据 |
| --- | --- | --- |
| GitHub 现发布包（2981 条） | **不合格（P0，结构性）** | 顶层 31 个自定义键，10 个模板字段只对上 1 个（`subject`）；2981 条图片引用全部指向包内不存在的 `evidence/`；CSV 把对象塞进单元格。老师说的「非法格式、无法直接解析」就是这个原因，不是数据量问题 |
| 本地重做包 `k12/` | **顶层格式合格，整体未达标（P1）** | 10 字段已对齐，但 3000 条里 713 条被自身校验拦下；`meta_data` 的 9 个模板子块全部缺失；年级 524 条为空；1172 张孤儿图 |
| 本次产出 `release-v2/` | **合格（自检全项通过）** | 2271 条，10 字段 + 9 子块齐备，`content_hash` 可复算，`verify_format.py` 退出码 0 |

---

## 1. 老师两条意见的事实核对

### 1.1「旧地址跳转，发布包 2981 条，候选题仍需核对」

属实，且比描述更糟：

- 2981 = 物理 992 + 化学 1000 + 生物 989；有答案 2081、缺答案 900 —— 与 README 自述一致。
- 但仓库里 **`data/` 根本没入库**：`git ls-files` 只有 13 个文件，其中 2 个是大 zip。老师 clone 下来看不到任何 json/jsonl，只能下 zip 再解压。
- `SHA256SUMS.txt` 列了 4 个 `K12-ScienceBench-evidence-0X-of-04.zip`，这 4 个文件在仓库里不存在、本地也没有，校验和无法验证。README 又要求「下载全部 4 个证据包解压到同一目录」——**这一步做不到，所以图片永远拼不出来**。

### 1.2「全部为非法数据、非法格式、无法直接解析」

这是硬伤，可逐项复现：

| 检查 | 旧包实测 | 参照组要求 |
| --- | --- | --- |
| 顶层字段数 | 31 个（`id/subject/paper_title/question_text_candidate/answer/answer_status/…`） | 10 个固定字段 |
| 与模板共同字段 | 仅 `subject` | 10 个全要 |
| 缺哪些 | `question_type / question / img_url / choices / answers / grade / source / source_url / meta_data` 全缺 | — |
| 选项 | 无 `choices`，A/B/C/D 混在 `question_text_candidate` 的 OCR 文本里（2981 条中 2351 条含选项行，630 条连选项行都没有） | `choices` 为 `{A,B,C,D}` 对象 |
| 答案 | 单个字符串 `answer`（如 `"D"`、`"BD"`、整段解答），无数组 | `answers: []` |
| 年级 | 无 `grade` 字段，只有 `stage: "高中"` | 整数 7/8/9（A 组）、7（B 组） |
| 题目对象可解析性 | 无 `question` 字段，题干叫 `question_text_candidate`（且自带警告「可能缺少公式或图表」） | `question` 即题面 |
| 图片 | `package_primary_source` 指向 `evidence/<sha>.png`，**submission zip 53 个条目里 0 个 evidence 文件** → 2981/2981 悬空 | `img_url` 指向包内实文件 |
| CSV | 23 列，`completion_review`/`issues`/`extraction_locations` 整块以 JSON 字符串塞进单元格；布尔写成大写 `FALSE` | 扁平可读 |
| 有效性标记 | `eligible_for_evaluation`：`true` 仅 **108** 条，`false` 2873 条；`verification_status` 待审 2872 条 | A 组 3000 条 `quality.status=source_checked` |

也就是说：把它当评测集读，**0 条可直接构造 prompt**；当 Excel 读，得到一列 OCR 文本和一堆断链。老师那句「无法直接解析」是准确的。

---

## 2. 本地重做包 `k12/` 的进度与缺口

`k12/` 是已经改过的版本（第 02 组，3000 条工作记录），顶层 10 字段已对齐，`open.html` 可离线抽查，`images/` 4007 张、`evidence/answers/` 651 张、`originals/` 387 份（2.3 GB）。**答案证据 1578 条引用全部落在实文件上，这点是对的。**

仍然不合格的地方：

| # | 问题 | 数量 | 影响 |
| --- | --- | ---: | --- |
| 1 | 3000 条里被自身规则拦下的记录 | 713 | 缺答案 584、选择题缺选项 127、题型未定 104、答案不在选项内 127 |
| 2 | `meta_data` 只填了 26 个自定义键，模板 9 个子块（`source/exam/position/content/answer/assets/quality/extensions/provenance`）**一个都没有** | 2287/2287 | A/B 两组靠 `quality.status`、`extensions.content_hash`、`answer.answer_source` 做去重和溯源，缺失后无法与另两组并表 |
| 3 | 年级：`grade` 仅 12（1738 条）、10（25 条）、空（**524** 条） | 524 空 | A 组 3000 条年级全为整数 |
| 4 | 题干残留选项行（选项已抽出但题干里还留着 A./B./C./D.） | 51 | 与 `choices` 重复，模型读题会看到两套选项 |
| 5 | 选择题只有 A/B/C 没有 D | 1（`SCHOOL-684943eb7aa2-15`） | 答案校验必挂 |
| 6 | `images/` 4007 张，只被引用 2835 张 | 孤儿 1172 张 | 发布包虚胖，审核时无法定位 |
| 7 | `content_hold=true` 的 40 条里有 16 条混在「格式通过」集内 | 16 | 内容未定稿却进了可导入集 |
| 8 | 无 `questions.jsonl` 级别的 `manifest.json` / SHA-256（`checksums.json` 覆盖的是图片和 original） | — | 老师无法一次校验数据集本身 |

**答案补齐的实绩**：旧包 2081 条有答案 → 工作集 2416 条有结构化答案（补了 335 条），缺答案从 900 降到 584。老师说的「先处理 2081 条」这步已经做了。

---

## 3. 本次产出：`release-v2/`（按另两组格式重做）

`D:\杨文文\release-v2\`

- `questions.jsonl` — **2271 条严格合格**：物理 740 / 化学 731 / 生物 800；单选 1743 / 多选 243 / 简答 232 / 填空 53；2235 条带原题图
- `questions.csv` — 同内容扁平表，UTF-8 BOM，Excel 双击可开（不再是嵌套 JSON 列）
- `problems.jsonl` — 729 条退回记录，带问题码，可直接派工
- `manifest.json` + `SHA256SUMS.txt` — 计数、退回原因分布、文件校验
- `scripts/verify_format.py` — 自检 8 项：顶层字段集、`meta_data` 九子块、`choices` A–D、`answers ⊆ choices`、`grade` 整数、`quality.status`、`content_hash` 复算、图片实文件
- `scripts/build_release.py` — 转换器，所有推断都留痕（`extensions.grade_basis`、`quality.issues`）
- `images/ evidence/ originals/` — 目录联接指向 `k12/`，**不复制**（磁盘只剩 3.4 GB，无法再存一份 3.1 GB）

自检结果：

```
记录数: 2271
自检项: 全部通过
题型: {single_choice:1743, multiple_choice:243, short_answer:232, fill_blank:53}
年级: {12:2246, 10:25}            # grade_null = 0
quality: {ai_checked:957, needs_review:1314}
```

退回 729 条的原因分布：

| 码 | 数量 | 处理方式 |
| --- | ---: | --- |
| `answer_missing` | 584 | 必须人工从原卷答案页补（不能由模型编） |
| `choices_incomplete` | 105 | 90 条 OCR 完全没出选项，只能看原图手录；15 条可切分但被其他问题一起拦下 |
| `type_undetermined` | 104 | 题型未标，多为简答/实验题，需按原卷题型栏判定 |
| `grade_unconfirmed` | 99 | 补年级即可入库（其中 23 条除了年级没别的问题） |
| `content_hold` | 40 | 内容待定，暂不进评测 |

自动救回：23 条「选择题缺选项但题干可顺序切出 A–D」的，已切分入库并打 `choices_split_from_stem`；另删掉题干里与 `choices` 完全重复的选项行。

---

## 4. 距离「合格交付」还差什么

按老师的原话拆成三件事：

1. **补 2081 条已有来源答案的题** → 已完成 2416 条，其中 2271 条已在 `release-v2` 里格式合格。
2. **900 条缺结构化答案** → 现为 584 条缺答案 + 105 条缺选项 + 104 条题型未定 + 40 条内容待定（有交叠）。这 729 条只能逐题看原图/原卷答案页，无法自动化。
3. **补核对后的题目 JSON、原题图片、答案出处** → 图片与答案证据都在 `k12/images`、`k12/evidence/answers`，`release-v2` 已用相对路径接好；**但要真正发布，必须把图片和 `originals` 一起打包上传到 release，否则又是 2981 条断链的翻版**。

发布动作（尚未执行，等你确认）：

```bash
cd D:\杨文文\K12-ScienceBench
# 1) 把新包放进仓库（替换旧的 20261128 快照）
#    data/questions.jsonl  ← release-v2/questions.jsonl
#    data/questions.csv    ← release-v2/questions.csv
#    data/problems.jsonl   ← release-v2/problems.jsonl
#    data/manifest.json    ← release-v2/manifest.json
# 2) 图片/证据/原件分卷压缩后上传 release（4 个 evidence 包必须真实存在并可校验）
# 3) git add -A && git commit -m "data: 按十字段模板重做数据集，2271 条合格入库，729 条退回明细"
# 4) git push && gh release create v0.2.0 data/*.zip --notes "格式对齐 3000/EduMath 模板"
```

---

## 5. 复现方式

```bash
cd D:\杨文文
python audit/audit_k12.py       # 旧包 vs 新包 vs 参照组基线
python audit/audit_detail.py    # k12 细节问题
python audit/profile_blocked.py # 713 条分类
python audit/build_release.py   # 重建 release-v2
python audit/verify_v2.py       # 自检（退出码 0 = 合格）
```
