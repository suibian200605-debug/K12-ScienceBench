# 第 02 组 · 3,000 题图文评测

以本仓库 dataset/questions.jsonl 的 3,000 条候选为统一测试范围。对应数据版本为 05326d9。此前的文字题库仅作外部验证，单独存放。Qwen3.5 使用已部署的 Q4_K_M 权重直接作答，未训练或微调。

## 数据来源

- v19 的 review-data.js 中，rows 575 道、layout_pending 1,810 道、blocked 615 道。合起来与仓库 3,000 个 ID 一一对应。retired_duplicates 中的历史归档不计入评测。
- 全部题干、题型和学科相同。以仓库修订结果为准，包含 1,275 处主图差异、15 处选项修复和 4 处答案补录。配图取 meta_data.img_urls，首图与 img_url 一致。选项图取 choices 中的 Markdown 引用，从 v19 的 02-处理好的数据 目录补齐 157 份。仅使用题干和选项所需图片，不读取整题截图、解析图或答案证据作为模型输入。
- 共 1,571 道实际包含图像，其中 10 道只有选项图。纯文字 1,429 道。共 1,745 次图片引用，按内容哈希去重后 1,739 个文件。641 道已有裁图标注为夹带文字，保留原状。图片质量、OCR 公式和答案尚需课程复核。
- 输入目录 blind 只含盲测数据和图像。每次请求仅包含题型指令、题面、选项及所引用的图片。评分键保存在 grading 子目录。中途切勿更换权重、评分键、输入或脚本。

## 复现步骤

要求 Python 3.11 以上，预处理需要 Pillow。命令在仓库根目录执行。用实际目录替换尖括号中的内容。工作目录和结果目录可放在仓库外。已有的 Ollama GGUF 文件可直接复用。通过 Ollama 安装目录下的 lib/ollama/llama-server.exe 加载语言权重和单独的 F16 视觉投影，不会改写现有 Ollama 模型标签。

    python scripts/evaluation/prepare.py --repo . --v19 "<v19-题图修订目录>" --work "<本机工作目录>"
    python scripts/evaluation/test_score.py
    python scripts/evaluation/run.py --check --blind "<本机工作目录>/blind"
    python scripts/evaluation/download_mmproj.py --out "<投影文件目录>"
    python scripts/evaluation/run.py --blind "<本机工作目录>/blind" --out "<结果目录>/raw" --blobs "<Ollama模型目录>/blobs" --server "<llama-server.exe路径>" --projectors "<投影文件目录>"
    python scripts/evaluation/publish.py --work "<本机工作目录>" --out "<结果目录>"

投影下载工具会校验 SHA-256，默认依次获取 0.8B、2B、4B、9B 的 F16 投影。若使用本机代理，下载命令可另传 --proxy。也可按 models.json 中的摘要从对应 Unsloth 分发页手工准备文件。每个数组中的第一项为语言权重摘要，第二项为投影摘要。

- [0.8B](https://huggingface.co/unsloth/Qwen3.5-0.8B-GGUF)　[2B](https://huggingface.co/unsloth/Qwen3.5-2B-GGUF)　[4B](https://huggingface.co/unsloth/Qwen3.5-4B-GGUF)　[9B](https://huggingface.co/unsloth/Qwen3.5-9B-GGUF)　[27B](https://huggingface.co/unsloth/Qwen3.5-27B-GGUF)

推理用固定顺序逐题进行，温度 0、种子 42、关闭思考、上下文 8,192、每图最多 1,024 个视觉 token。单选与多选使用合法选项语法约束，多选按升序输出。生成上限为选择题 12、填空 256、简答 384、未知题型 24 个 token。读图测试用两张独立色块，与正式题无关。请求失败限三次尝试，模型作答内容不触发重试。

支持断点续跑。中断后在原目录执行相同推理命令即可跳过完成的 ID。请勿并发启动两个相同进程。每个模型目录中保留配置、逐题原始返回和完成标记。最后一次运行若已写满 3,000 条但未写完成标记，可重新执行原命令核对并补齐标记。新实验需要使用单独目录和独立轮次标识。

## 评分口径

1. 原始 3,000 题全部发起推理。模板通过 2,403 题，其中单选 1,799、多选 247、填空 75，共 2,121 题能按统一规则自动计分。另有 282 道简答题缺少统一判分细则，保留待人工评阅。模板未通过的 597 道按优先级分为 103 道缺题型、83 道选择题缺选项、411 道其他缺答案。共 509 道缺答案，包含已归入题型缺失的 98 道。待评和待核题都保留原始作答，不计为答错。
2. 单选比对一个合法选项键。多选按集合完全一致判分，区分漏选、多选及两者兼有。填空按分号拆分并维持顺序，逐段去首尾空白，重新拼为完整答案，与参考候选逐一匹配。统一全半角，不额外消去题号、单位和数学符号，未设额外数值容差或等价表达式。75 道中有 59 道的参考文本含“（1）”。提示词要求仅列答案，编号、换行等差异会压低严格匹配率。填空分数须结合原始输出解释。
3. 每个 JSON 包含 3,000 条逐题记录。无完整可交预测时 prediction 和 score 均为 null，具体异常见 loss_reason，达到生成上限归入 invalid_format。待核题有可读返回时保留预测，score 为 null。所有原始返回均可复查。数据本身的 879 道非自动评分 ID 独立列于 review-index.json，遇到作答异常时该题的最终状态优先记为异常。
4. summary 给出全量状态，coverage 为有分数的题数除以 3,000。summary.auto_scope 给出 2,121 道应评题的覆盖率、异常率、题型宏平均、学段和学科等明细。正确率分母为有效作答数。某题型无有效作答时该题型和主成绩均为 null。comparison.json 的 common 为所有模型都能有效评分的相同题目，另列缺失数量。choice_only 为选择题辅助指标。
5. K12-3000-Predictions.zip 仅包含逐模型正式结果。K12-3000-local-review.zip 含题面、图片、答案、模型原始输出和复现程序，仅供本地复核，勿发送到推理服务器。逐题页面可按题型、学科、数据缺口、输出异常或模型得分分歧筛选。

## 单独评测 27B

    python scripts/evaluation/remote.py pack --work "<本机工作目录>" --out "<结果目录>"

只需把生成的 Qwen3.5-27B-K12-3000-blind.zip 传至获准使用的服务器，参照包内 README.txt 运行。回传 results27.zip 后，在本机执行下列命令。建议指定新的合并结果目录，预先将本机四个模型各自的 raw 子目录复制到合并结果目录的 raw 下。原有四模型对比应单独保留。

    python scripts/evaluation/remote.py import --archive results27.zip --work "<本机工作目录>" --out "<合并结果目录>"
    python scripts/evaluation/publish.py --work "<本机工作目录>" --out "<合并结果目录>" --sizes 0.8b 2b 4b 9b 27b
## 导出 GitHub 逐题结果

    python scripts/evaluation/export_records.py --work "<本机工作目录>" --out "<结果目录>" --dest "results/qwen3.5-k12-r01"

每个 JSONL 文件含 250 个原题 ID 的模型原始输出、解析后的预测、得分、异常或失分原因、输入图片数量及请求统计。原文达到生成上限时仍保留。原始回答和正式 Predictions 可以通过 id 对照。命令仅生成本地文件，完成 publish.py 的独立校验后再运行一次即可补齐正式答卷、对照表和完整性清单。

本轮的[逐题作答与评测进度](../../results/qwen3.5-k12-r01/README.md)随各模型出卷更新。
