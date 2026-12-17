# 879 题补充复核

公开的 [逐题索引](../../results/k12-review-879/) 可用 Python 3.10 以上版本离线核验，无需安装依赖。

```sh
python scripts/review_879/verify.py results/k12-review-879
```

有权访问原始数据的复核者可增加 `--gold` 指定冻结的 grading/gold.json，核对题号、原始缺口及版本。原题、标准答案、模型复核内容和参考草案仅保存在私有工作目录中。

## 生成顺序

各脚本接受同一组参数。依次运行 review.py、crops.py、report.py。前两步会向 DeepSeek 提交题目和必要图像，可能产生 API 费用。可在终端隐式输入密钥，请勿写入命令、代码或版本库。已有逐题响应可恢复。只复核已有记录或验证发布包不需要调用 API。

| 参数 | 路径与用途 |
|---|---|
| `--work` | 包含 blind/questions.json、blind/figures、grading/gold.json 的冻结目录 |
| `--dataset` | 含原始 questions.jsonl 的元数据目录 |
| `--media` | 用于校验原卷截图及证据图片哈希的目录 |
| `--connection` | scripts/evaluation_deepseek 所在目录 |
| `--previous` | results/deepseek-k12-r02，含两轮先前盲答文件及清单 |
| `--out` | 独立输出目录，private 保存逐题响应，review 保存内部核查包，只有 release 可公开 |
| `--cap` | 本次复核的估算费用限额，按请求用量保守估计。运行前需核对当时的实际费率 |
| `--workers` | 并发请求数，默认 36 |

模型结果存在随机性。复现同一份统计须在原始响应缓存上运行 report.py。更换数据、模型或提示时应使用新目录。选择题先核对题型、四个选项和字母集合。非选择题要求题型一致及完整作答，模型存在共同误判的可能。原卷截图只用于校勘，不补入已冻结的模型输入。需结合图片、手绘答案或原件才能判定的项目按保守口径留待复核。
