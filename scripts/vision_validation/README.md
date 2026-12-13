# K12Benchmark 图文配置验证

[图文验证结果与逐题记录](../../results/qwen3.5-vision-dev/README.md) · [文字验证](../validation/README.md) · [正式题库首轮](../../results/qwen3.5-k12-r01/README.md)

## 题目来源与边界

本地从项目先前抓取的高中试卷中单独选出 32 道带一张配图、四个选项且有原卷参考答案的题目。来源包括 5 份物理卷和 8 份化学卷。筛选以原始资料可核对、题干与选项完整、能直接提取独立配图为准。通过 PDF 原页核对数学符号、文字和参考答案，按试卷说明标注单选或不定项。思考配置和图文顺序之间共用同一份盲测输入，不根据评分键透露不定项选择题中正确选项的个数。

- 先排除与正式 3,000 题有相同题号、来源页或试卷 SHA-256 的候选资料。去重时取题干及选项中的汉字，去除不定项题型提示后按连续五字片段比对正式集和外部 1,000 道文字验证题，并复查相似候选。保留题目与参考题最大片段重合比例约 27%，分母为候选题的不重复片段数。
- 采用原页嵌入的配图，保留图内必要的坐标、符号和标注。与正式集的 1,739 个配图文件核对 SHA-256 和灰度差异哈希，未发现相同文件。筛查不能完全排除概念相近、改写题或预训练见过的题。
- 该样本属于独立的配置诊断，覆盖高中物理和化学。缺少生物、填空、文字简答与多图题，且不定项占比较大。不得把它与正式成绩合并，也不能用其估计正式题库的总体正确率。

## 对照设计

每个模型对同一批题跑九轮。每次使用独立请求，温度 0，种子 42，无微调。模型权重沿用项目中的 Qwen3.5 Q4_K_M 和对应的 F16 视觉投影，使用本地 llama-server 的图文接口。每个模型在直接作答阶段先用两个颜色样本核对图片通道，颜色样本不计分。每个并发槽上下文 2,048 个 token，图像上限 1,024 个 token，传输异常最多尝试 3 次。每条答复完成后立即落盘。恢复时按题号去重并校验配置，禁止按分数重试。

| 标识 | 作答设置 | 总生成上限 |
|---|---|---:|
| r01 | 沿用首轮字母约束，关闭思考。按原卷题型把多选提示改成不定项 | 12 |
| r02off | 沿用文字验证的 JSON 提示与结构约束，关闭思考 | 64 |
| r02 | 与 r02off 提交完全相同的用户消息和 JSON 结构，开启 256 token 的思考预算 | 320 |

每种作答设置各跑三种输入顺序。last 先放题干与选项，后放图号和图。first 先放图号和图，后放同一段文字。none 移除图号和图像输入，保留原文字里对图的引用，模拟缺图。部分题目仅凭文字也可能作答。模型从图中获取的信息和图片作为上下文对生成的干扰都会影响差值。

判断顺序影响时固定作答设置。判断思考开关影响时固定顺序，比较 r02off 与 r02，思考预算和总生成上限随开关同步变化。r01 与 r02 还改变提示词、输出格式和生成上限。每轮只运行一次，未估计重复运行时的波动。

## 复核已发布结果

从仓库根目录使用 Python 3.11 或更新版本运行以下命令。公开核验不需要 GPU 或标准答案。它检查脚本和文件哈希、题号、记录数、预测与最终输出、各分组汇总和所有配对差值。重新判断答对与否需要有权限的本地评分键。

```bash
python scripts/vision_validation/verify_release.py
```

## 持有本地资料时重新运行

仓库仅发布脚本与作答。试卷、配图、完整输入、评分键和思考正文均未上传。原项目机器上的本地数据按以下方式组织。

- `data/blind/dev.json` 包含 32 项，每项为 id、question_type、question、choices、stem_count、images。题型取 single_choice 或 multiple_choice，选项键按 A 到 D 排列。stem_count 为 1。images 仅含图片文件名。
- `data/blind/figures/` 中使用 SHA-256 作为图片文件名，扩展名为 png 或 jpg。
- `data/grading/dev.json` 为同顺序评分表，字段为 id、question_type、choice_keys、canonical_prediction、subject、stage。评分键中的选项字母数组升序且不重复。
- 权重目录含 `sha256-<摘要>` 文件，投影目录含 `mmproj-<规格>-F16.gguf` 文件。摘要见 [模型清单](../evaluation/models.json)。实际路径按本地环境替换。新实验请在独立输出目录执行。

```bash
python scripts/vision_validation/run_vision.py --data data/blind --out experiment --server /path/to/llama-server --blobs /path/to/blobs --projectors /path/to/projectors
python scripts/vision_validation/score_vision.py --data data --out experiment
python scripts/vision_validation/verify_release.py --release experiment/release
```

评分复用 [验证集评分程序](../validation/score_dev.py)。单选只接受一个合法字母，不定项按选项集合完全匹配，漏选或多选得 0 分。无效答案保留异常原因。分母采用有效作答数，同时列出覆盖率和异常数。无填空题，三题型宏平均为 null。每组对照按两轮共同有效 ID 统计，另给出全部轮次的交集。
