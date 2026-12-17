# DeepSeek Flash 图文评测

[逐题数据与同题比较](../../results/deepseek-k12-r02/README.md) · [数据准备](../evaluation/README.md) · [Qwen3.5 第二轮](../evaluation_r02/README.md)

## 校验已发布的结果

在仓库根目录用 Python 3.11 或更高版本运行下列命令。核对已发布数据不需要联网、API 密钥或参考答案。

```bash
python scripts/evaluation_deepseek/verify_deepseek.py
```

程序核对文件哈希、逐题 ID、每批数量、提示词和运行配置、结构化预测与最终输出、各题型分母及模型间的配对结果。未持有本地评分键时，只能复核记录和统计的一致性。要重新判断每道题对错，需使用下述离线评分程序。

## 复现实验

使用 [题库版本 05326d9](https://github.com/suibian200605-debug/K12-ScienceBench/tree/05326d9e7407dc94d8466ef8703796d638d7f298) 和修订版选项图，按数据准备说明生成 work/k12。两个正式模式复用第二轮的题面、JSON 提示、配图顺序和判分程序。输入 SHA-256 与 Qwen3.5 的五份答卷一致。先做本地检查。

```bash
python scripts/evaluation_deepseek/run_deepseek.py --blind work/k12/blind --out experiment --action check
```

下列推理命令会向 [DeepSeek 官方接口](https://api-docs.deepseek.com/zh-cn/guides/vision/) 提交题面、选项及图片，产生 API 费用。请先核对数据使用许可、最新价格和余额。通过环境变量 DEEPSEEK_API_KEY 或终端的隐藏输入提供密钥。程序只向固定的官方接口发起请求，未配置联网工具，推理过程不读取本地标准答案。不同实验应使用独立输出目录。每次只在一个目录运行一个进程。

直接作答使用温度 0 和 JSON 对象模式。低强度思考使用 [reasoning_effort 的 low 选项](https://api-docs.deepseek.com/zh-cn/guides/thinking_mode/)，与 Qwen 的思考长度控制存在差异。两轮每题的生成上限相同，单选、多选及题型未定题为 3,072 token，填空、简答为 4,096 token。单独生成的思考文本不保存。模型名是服务别名，后续版本可能不同。

```bash
python scripts/evaluation_deepseek/run_deepseek.py --blind work/k12/blind --out experiment --workers 56 --mode disabled --action run
python scripts/evaluation_deepseek/run_thinking.py --blind work/k12/blind --out experiment/thinking --workers 64 --cap-cny 18.50
```

第二条命令将思考模式的用量估算上限设为 18.50 元。原实验期间曾因预算预留暂时停止发送请求，续跑保持原模型、题面、推理设置和评分方式，只发送此前没有返回记录的题。脚本按运行当日[空闲时段费率](https://api-docs.deepseek.com/zh-cn/quick_start/pricing/)估算费用，缓存命中也按未命中预留。在工作日高峰前五分钟至该时段结束期间暂停派发。客户端估算值可能受重试、价格调整、并发和结算延迟影响，实际费用以服务方账单为准。

每个请求独立发送。每条返回立即落盘，同一参数和目录重跑可跳过已存题号。传输失败至多尝试三次，无效输出和截断均保留，不根据答案正误重试。思考模式优先发送选择和填空，随后发送题型未定题和简答题。低强度思考使用独立的 run_thinking.py 及实验编号 k12-r02-ds02，直接作答为 k12-r02-ds01。

## 独立验证与本地判分

原实验先测试红蓝色块，再单独运行 32 道独立的图文选择题。持有配套开发集时可用第一条命令分别指定 low 和 disabled 两种模式。开发集与正式题使用不同文件。第二条命令完全离线，读取两份原始答卷、同一批评分键和五份 Qwen3.5 答卷。没有开发集时省略验证步骤及发布命令的 --dev 参数。

```bash
python scripts/evaluation_deepseek/run_deepseek.py --blind work/k12/blind --out experiment --dev work/k12-vision-dev/blind --mode low --action dev
python scripts/evaluation_deepseek/publish_deepseek.py --out experiment --work work/k12 --dev work/k12-vision-dev
python scripts/evaluation_deepseek/verify_deepseek.py --release experiment/release
```

程序在 experiment/release 下按每批最多 250 题写入实际收到的最终回答和分数。完整答卷包含 3,000 个题号。如果思考模式因预算暂停，且只剩不进入自动评分的简答题，可以在发布命令末尾添加 --partial。此时配置标记为 partial，未尝试条目保留原题号，预测和得分均为 null。JSONL 只列出实际返回，缺失题号另存为 not-attempted.json。

eligibility 表示题库是否满足自动判分条件，loss_reason 表示本次作答状态。格式异常优先写入 loss_reason，按 eligibility 单独统计待评题可避免重复计数。思考模式暂停时保留原始记录，续跑后使用新的发布目录归档，避免覆盖以前的统计。
