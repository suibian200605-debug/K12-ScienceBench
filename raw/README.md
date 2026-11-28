# 原始爬取数据

本次对应2026-11-28的2981题阶段快照，3000题完整审核目标尚未完成。

原始下载附件共509个：151份PDF、8份Word、350张原图。另保存496份原始HTML网页和59份采集清单及日志，原始字节均按SHA-256核对。

Word转换后的8个PDF、页面渲染图、裁题图、OCR文字和模型回答均未计入原始文件。

## 下载与查看

下载仓库根目录的[原始网页及日志补充包](../K12-ScienceBench-raw-metadata-20261128.zip)、[题目及代码包](../K12-ScienceBench-submission-20261128.zip)和[Release](https://github.com/suibian200605-debug/K12-ScienceBench/releases/tag/v0.1.0-snapshot-20261128)中的全部4个evidence ZIP，解压到同一目录。

补充包中的raw/pages保存原始HTML，raw/logs保存原日志。原始附件复用evidence分包中的原字节。manifest.json的storage_path指向evidence文件，restore_target指向raw/assets的原件副本路径，每项记录来源URL、下载时间、SHA-256、原采集路径及对应题目ID。

[原始附件和网页清单](manifest.json)；[原日志指纹清单](log-manifest.json)。

## 本地校验和恢复

使用Python 3.11+，在解压目录运行：

```bash
python scripts/restore_raw.py --inventory-only
python scripts/restore_raw.py --verify-only
python scripts/restore_raw.py
```

第一条只核对HTML和日志。第二条核对全部原附件的本地字节，不复制。第三条核对后复制原附件到raw/assets。脚本不联网、不调用模型、不生成题目。

文件数、网页数与试题数分别统计。原文件用于追溯来源，内容审核状态仍以题目记录为准；各来源开放许可尚未核实。
