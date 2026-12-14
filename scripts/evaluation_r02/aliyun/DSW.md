# 在阿里云 PAI-DSW 跑 K12Benchmark 27B

这个上传包对应 k12-r02。包含 3,000 道盲测输入、1,739 张独立配图、Linux x86_64 推理程序与启动脚本。模型权重从服务器下载，完整评分键和首轮成绩留在本机，无需填写任何 API Key。

## 选实例

1. 在 [PAI 控制台](https://pai.console.aliyun.com/) 选择有库存的地域，进入工作空间，选择「交互式建模 DSW」和「新建实例」。先看免费试用是否有额度和库存。无可用额度时，选公共资源按量付费，创建前核对控制台的小时价格。[创建说明](https://help.aliyun.com/zh/pai/create-and-manage-dsw-instances) · [试用说明](https://help.aliyun.com/zh/pai/product-overview/free-trial-guide)
2. 本项目用 Q4_K_M 量化权重，首选 ecs.gn7i-c8g1.2xlarge，1 张 A10 24 GB，8 vCPU，30 GiB 内存。保留默认系统盘，工作目录需有约 25 GiB 以上空余空间。若 A10 缺货，先尝试其他地域。若预算允许且控制台有库存，可改用 ecs.gn8is.2xlarge，1 张 L20 48 GB。[显卡规格](https://help.aliyun.com/zh/ecs/user-guide/gpu-accelerated-compute-optimized-and-vgpu-accelerated-instance-families-1)
3. 选择官方 PyTorch GPU 镜像，Linux x86_64、Ubuntu 24.04、Python 3.12，优先选择 CUDA 12.8。镜像名中可查找 py312 和 ubuntu24.04。包内程序依赖 glibc 2.38 及以上。若只有 Ubuntu 24.04 的 CUDA 13 镜像，启动脚本会尝试在项目子目录补齐缺少的 CUDA 12 运行库，保留镜像原有环境。[官方镜像说明](https://help.aliyun.com/zh/pai/pai-official-mirror)
4. 保持可访问公网下载公开模型，无需映射推理服务端口。预先设置费用提醒，留意当前账户免费额度和用尽后的计费方式。实例运行即可能产生费用，关闭网页不会停止计费。[计费说明](https://help.aliyun.com/zh/pai/product-overview/dsw-billing-description)

## Ubuntu 22.04 的 ModelScope GPU 镜像

如果已经使用 Ubuntu 22.04、Python 3.12 和 CUDA 13 的 A10 开发机，可以在项目目录解包兼容库。此路径适用于本文的 3,000 题上传包，勿与下方原版启动器同时运行。建议至少留出 45 GiB 空间用于分块、合并和校验。

1. 在 JupyterLab 的 `/mnt/workspace` 放置私有的 `K12-27B-DSW.zip`，确认包的来源和 SHA-256 后解压到 `k12` 目录。确认 `k12/launch.py` 存在。将 [k12_27b.py](k12_27b.py) 和 [K12-27B.ipynb](K12-27B.ipynb) 下载原文件放在同一级 `/mnt/workspace` 下。须保留 LF 换行，笔记本会核对脚本摘要。
2. 打开笔记本，运行第一格查看进度，第二格启动或续跑，第三格刷新进度。也可以在工作目录执行 `python3 k12_27b.py stage` 仅下载及校验，再执行 `python3 k12_27b.py start` 排队启动评测。`python3 k12_27b.py status` 显示当前状态。重复启动会检查现有任务锁。
3. 程序用系统的 Ubuntu 签名密钥校验软件源索引，按摘要验证 glibc、C++、CUDA 12.8 组件和两份权重。兼容库只供推理进程使用。推理入口、实际引擎和动态加载器的摘要见 `k12/runtime-info.json`。下载与启动日志分别为 `k12/stage.log` 和 `k12/job.log`。若进程中止，查看日志后重新运行前两格。重新打开笔记本后先运行第一格。
4. 一旦生成 `k12/results27-r02.zip`，按下方“结果回传”操作。程序不会代为停止实例。若实例因闲置关机，请检查剩余试用额度再重启，已写入的分块和每道作答可复用。

## Ubuntu 24.04 上传与启动

将 K12-27B-DSW.zip 整包上传至 DSW 工作目录，在同一目录打开终端。可用 ls 查看当前目录。只需在首次使用时解压。[上传与下载文件](https://help.aliyun.com/zh/pai/upload-or-download-data-files)

```bash
python3 -m zipfile -e K12-27B-DSW.zip k12
cd k12
python3 launch.py
```

程序先校验数据、CUDA 和可用显存，再从[魔搭](https://modelscope.cn/models/unsloth/Qwen3.5-27B-GGUF)按需下载两份文件。备选源为 Hugging Face。下载结束后以 [Q4_K_M 权重](https://huggingface.co/unsloth/Qwen3.5-27B-GGUF/blob/main/Qwen3.5-27B-Q4_K_M.gguf)和 [F16 视觉投影](https://huggingface.co/unsloth/Qwen3.5-27B-GGUF/blob/main/mmproj-F16.gguf)的 SHA-256 逐一复核，总计约 17.67 GB。推理服务只监听 127.0.0.1。脚本使用已打包的 [llama.cpp b12478 发行版](https://github.com/ggml-org/llama.cpp/releases/tag/b12478)，含原项目许可。

任务在后台运行。用下面两条命令查看状态和最后 30 行日志，建议启动后先确认通过红蓝读图测试和第一批作答。等待 100 题后可按实测吞吐量估计剩余时长和费用。付费和系统停止由你在控制台管理。

```bash
python3 launch.py status
tail -n 30 job.log
```

## 结果回传

出现“完成”后，在 k12 目录下载 results27-r02.zip。核对压缩包可读并保留备份，随后在 DSW 控制台停止实例，确认状态为已停止。若存在另购存储或其他附加资源，请另外核对其计费状态。[停止计费说明](https://help.aliyun.com/zh/pai/product-overview/stop-billing-guide)

只需把回传包发给负责本地评分的人。回传包包含 run.json、raw.jsonl、complete.json。每条记录包含最终作答与运行统计。3,000 个 ID 核对完整后才打包。不得把盲测包、题库或本地评分键上传到公开仓库。

## 故障排查

- 检查数据但暂不启动推理，在 k12 目录运行 python3 launch.py check。单独检查 GPU 环境可运行 python3 launch.py gpu。
- 若网络中断，确认上一进程已经停止，回到 k12 目录再执行 python3 launch.py。它会复用核验通过的文件、续传未下载完成的文件，并跳过已保存的题号。
- 若刚启动时显存不够，先关闭其他 GPU 任务。首次生成 run/raw/27b/run.json 前可使用 python3 launch.py --slots 1 降低并发。已生成配置的续跑会沿用原并发度，勿覆盖既有结果。
- 长时间无进度时请检查 job.log 和 run/logs 目录。未启动成功也应及时停止空闲实例。此脚本不访问阿里云控制面，不会自动停止实例。
