# K12Benchmark 图文评测第二轮

[本轮 3,000 题逐题记录](../../results/qwen3.5-k12-r02/README.md) · [首轮成绩](../../results/qwen3.5-k12-r01/README.md) · [图文验证](../../results/qwen3.5-vision-dev/README.md)

## 评测设计

所有模型都用同一套 K12 正式题、选项、图像和评分键。数据冻结于仓库版本 05326d9。0.8B、2B、4B、9B 使用本地 Qwen3.5 Q4_K_M 和 F16 视觉投影，27B 使用相同格式单独部署。仅在收到完整的 27B 归档并通过校验后汇总其结果。无训练或微调。

基于独立图文验证，统一选择图在题后、启用思考、输出 JSON 的方案，便于在固定配置下比较模型。验证样本只有 32 题，调换图文顺序的效果不一致。不能由此确定所有模型的最优配置。首轮原始答卷和本轮答卷分别存放。

- 题面仅含指令、题干、选项与题目引用的图像，按图号排序。模型每次收到独立请求。程序先使用红蓝色块确认视觉通道。推理只读取 blind 目录。评分程序读取本地 grading 数据并核对摘要。
- 温度为 0，种子为 42，每图最多 1,024 个视觉 token。思考预算 256 个 token，选择、填空、简答和未标题型的总生成上限分别为 320、512、640 和 384 个 token。每个答案写入 prediction 字符串数组，一个选项字母占一个元素。思考正文由服务端单独返回，推理程序不保存，只记录通道是否非空及生成 token 总数。
- 根据首轮记录的输入 token 数预先安排上下文。输入大于 1,200 个 token 的 45 题见 [long.json](long.json)，使用单槽 8,192 上下文。其余 2,955 题每槽 2,048。分配依据只有输入长度，题目均完整发送。并发度和权重摘要见各模型的 run.json。
- 每条作答完成后立即写入本地并同步至磁盘，续跑时核对配置和已保存的 ID。传输异常最多尝试 3 次，内容错误和截断不重试。每 250 题形成一份固定的上传文件。按原题 ID 汇合全部 3,000 题后生成正式答卷。
- JSON 解析后复用[首轮评分规则](../evaluation/score.py)。单选要求唯一合法选项，多选按集合完全匹配，填空按顺序比较全部答案，统一全半角和首尾空白。截断和格式错误标为异常。282 道简答待人工评价，597 道题存在数据缺口。879 道均保留作答，不进入自动计分。运行完整的模型按共同有效 ID 比较，每个模型还与其自身首轮结果配对。

## 在仓库根目录运行

使用 Python 3.11 或更新版本。数据预处理和权重准备见[首轮说明](../evaluation/README.md)。用本机路径替换示例路径。服务器仅监听回环地址。重复运行同一条推理命令可以断点续跑，切勿并发写入同一模型目录。

```bash
python scripts/evaluation/run.py --check --blind work/blind
python scripts/evaluation_r02/run_r02.py --blind work/blind --out experiment --blobs /path/to/blobs --projectors /path/to/vision --server /path/to/llama-server
python scripts/evaluation_r02/publish_r02.py --work work --out experiment
python scripts/evaluation_r02/verify_release.py --release experiment/release
```

已有公开答卷时，可直接用以下命令核对文件摘要、批次、ID、汇总与配对统计。离线核对不需要模型权重。独立重新判分需要持有本地评分键。

```bash
python scripts/evaluation_r02/verify_release.py
```

## 独立运行 27B

```bash
python scripts/evaluation_r02/server27.py pack --blind work/blind --out experiment
```

仅将生成的盲测包交给获准的服务器。按包内 README.txt 运行后，回传 results27-r02.zip。在本机核验并合并答卷。

```bash
python scripts/evaluation_r02/server27.py import --blind work/blind --out experiment --archive results27-r02.zip
python scripts/evaluation_r02/publish_r02.py --work work --out experiment
```

公开文件包含模型最终答复、逐题评分、推理配置和运行统计。未随结果附上输入资料、参考答案表、证据文件或思考正文。

### 生成阿里云 PAI-DSW 上传包

先按上文生成本轮的 27B 盲测包，另从 [llama.cpp b12478 官方发行页](https://github.com/ggml-org/llama.cpp/releases/tag/b12478)取得 Linux x86_64 CUDA 12.8 归档。下列命令会核对运行程序的 SHA-256、盲测题摘要、1,739 个图片文件和本仓库脚本。生成的 K12-27B-DSW.zip 仅用于上传到自己的 DSW 实例，权重在服务器校验下载。

```bash
python scripts/evaluation_r02/aliyun/assemble.py --blind-zip experiment/Qwen3.5-27B-K12-3000-r02-blind.zip --runtime llama-b12478-bin-ubuntu-cuda-12.8-x64.tar.gz --out experiment
```

[选择机型、启动和下载结果](aliyun/DSW.md)
