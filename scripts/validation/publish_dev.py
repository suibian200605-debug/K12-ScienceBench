"""Produce a validation-only release after independent score verification."""
import argparse,hashlib,json,subprocess,sys,zipfile
from pathlib import Path
HERE=Path(__file__).resolve().parent
def pct(x):return f"{x:.2%}" if x is not None else "—"
def change(x,y):return f"{(y-x)*100:+.2f}" if x is not None and y is not None else "—"
def read(p):return json.loads(p.read_bytes())
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def name(run):
    size,mode=run.split("-")
    return f"Predictions_qwen3.5-{size}_text-dev-{mode}.json"
def rows(dest,comp):
    docs={run:read(dest/name(run)) for run in comp['runs']}
    lines=["# Qwen3.5 文字验证集对照实验","",
        "本页为外部文字题库的 dev 划分。"+("四个模型的两轮对照均已完成并独立核验。" if comp["complete"] else "本页只显示已完成并核验的轮次，其他轮次仍在运行。"),
        "第 02 组的 [3,000 题正式评测](../qwen3.5-k12-r01/README.md) 单独存放，本次未重跑正式题。","",
        "两个数据包的开发集按 ID 一一对应，共 1,000 题，含 941 道单选、13 道多选、46 道填空。测试集和训练集均未参与本次验证。按题型等权计算宏平均，多选题只有 13 道，全部有效时多答对一道就会使宏平均上升约 2.56 个百分点。","",
        "## 同一模型、相同有效题目","",
        "每行只比较该模型两轮均有效的相同 ID。准确率变化和宏平均变化的单位均为百分点。","",
        "| 模型 | 共同有效 | 直接作答 | 开启思考 | 准确率变化 | 直接宏平均 | 思考宏平均 | 宏平均变化 | 错转对 | 对转错 |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|"]
    for size,pair in comp["pairs"].items():
        x,y=pair["r01"],pair["r02"]
        lines.append("| "+" | ".join([size.upper(),str(pair['n']),pct(x['accuracy']),pct(y['accuracy']),change(x['accuracy'],y['accuracy']),
            pct(x["macro_by_type"]),pct(y["macro_by_type"]),change(x["macro_by_type"],y["macro_by_type"]),
            str(pair["wrong_to_right"]),str(pair["right_to_wrong"])])+" |")
    if not comp["pairs"]:lines.append("| 待第二轮完成 | — | — | — | — | — | — | — | — | — |")
    lines+=["","## 分轮成绩和逐题记录","",
        "各项得分率为正确数除以有效作答数。覆盖率为有效作答数除以 1,000。逐题记录包括模型最终输出、解析后的预测、失分原因、题型和学科。","",
        "| 模型 | 轮次 | 单选 | 多选 | 填空 | 宏平均 | 总体准确率 | 正确 / 有效 | 覆盖率 | 逐题记录 | 完整答卷 |",
        "|---|---|---:|---:|---:|---:|---:|---:|---:|---|---|"]
    for run,doc in docs.items():
        size,mode=run.split("-");s=doc["summary"]
        vals=[size.upper(),"直接" if mode=="r01" else "思考"]+[pct(s["by_type"][k]["accuracy"])for k in ("single_choice","multiple_choice","fill_blank")]
        vals+=[pct(s["macro_by_type"]),pct(s["accuracy"]),f'{s["correct"]} / {s["valid"]}',pct(s["coverage"]),
            "[JSONL](records/"+run+"/)","[JSON]("+name(run)+")"]
        lines.append("| "+" | ".join(vals)+" |")
    lines+=["","## 高中物理、化学和生物","",
        "高中三个学科共 204 题，包括物理 30 道、化学 102 道、生物 72 道。均为纯文字单选。这里只看两轮共同有效题目的正确数和准确率，无法单独验证配图顺序、读图能力或图文多选表现。","",
        "| 模型 | 共同有效 | 直接答对 | 思考答对 | 直接准确率 | 思考准确率 | 变化（百分点） |","|---|---:|---:|---:|---:|---:|---:|"]
    for size,p in comp['pairs'].items():
        x,y=[p[m]['senior_science'] for m in ('r01','r02')]
        lines.append("| "+" | ".join([size.upper(),str(x['valid']),str(x['correct']),str(y['correct']),pct(x['accuracy']),pct(y['accuracy']),change(x['accuracy'],y['accuracy'])])+" |")
    lines+=["","## 全部已完成轮次的交集","",
        f"全体共同有效样本为 {comp['common_n']} 题。各自缺失指每轮在完整的 1,000 道开发题中没有有效答案的题数。","",
        "| 模型和轮次 | 各自缺失 | 交集总体准确率 | 交集宏平均 | 收到返回 | 检测到思考的题数 | 达到生成上限 | 平均生成 token 数 |",
        "|---|---:|---:|---:|---:|---:|---:|---:|"]
    for run,s in comp['all_common'].items():
        a=docs[run]['summary']
        lines.append(f'| {run} | {comp["missing_by_run"][run]} | {pct(s["accuracy"])} | {pct(s["macro_by_type"])} | {a["responses"]} | {a["thinking_detected"]} | {a["finish_reason"].get("length",0)} | {a["generated_tokens"]/a["attempted"]:.1f} |')
    lines+=["","## 口径和复核","",
        "- r01 复用项目首轮的提示词及直接输出格式。r02 开启思考，给出最多 256 个思考 token，提示先核对题意和选项，并按 JSON 结构输出最终答案。两轮共同采用 Q4_K_M 原始权重、温度 0 和随机种子 42。这是两套完整方案的对照，不能把变化单独归因于思考开关。",
        "- 单选核对一个选项键，多选要求选项集合完全匹配，填空按两个数据包核验过的评分键逐空匹配，统一全半角、去首尾空白。没有加设数学容差或额外等价表达式。异常输出单列，未用答案决定重试。",
        "- 每轮均按原 ID 保留 1,000 条记录。没有对权重做训练或微调，未上传参考答案、题库原文或内部思考内容。公开的 raw_output 是模型最终答复。",
        "- [代码和复现说明](../../scripts/validation/README.md) · [完整比较](comparison.json) · [数据核对](data-audit.json) · [独立校验](checks.json) · [文件指纹](manifest.json)"]
    return "\n".join(lines)+"\n"
def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("--data",type=Path,required=True);ap.add_argument("--out",type=Path,required=True)
    a=ap.parse_args()
    for file in ("test_validation.py","score_dev.py","verify_dev.py"):
        cmd=[sys.executable,"-B",str(HERE/file)]
        if file!="test_validation.py":cmd+=["--data",str(a.data),"--out",str(a.out)]
        subprocess.run(cmd,check=True)
    dest=a.out/"release"
    comp=read(dest/"comparison.json")
    (dest/"README.md").write_bytes(rows(dest,comp).encode("utf8"))
    paths=[dest/f for f in ("README.md","comparison.json","checks.json","data-audit.json")]
    for run in comp["runs"]:
        paths.append(dest/name(run))
        paths+=sorted((dest/"records"/run).glob("*.jsonl"))
    manifest={"split":"dev","models":[dict(model=r,records=1000,formal=name(r))for r in comp["runs"]],
        "files":{f.relative_to(dest).as_posix():sha(f) for f in paths}}
    file=dest/"manifest.json"
    file.write_bytes((json.dumps(manifest,indent=2)+"\n").encode());paths.append(file)
    if comp["complete"]:
        archive=a.out/"Qwen3.5-dev-validation.zip"
        with zipfile.ZipFile(archive,"w",zipfile.ZIP_DEFLATED) as z:
            for f in paths:z.write(f,f.relative_to(dest).as_posix())
        with zipfile.ZipFile(archive) as z:
            if z.testzip() or len(z.namelist())!=len(paths):raise ValueError("incomplete ZIP")
            for f in paths:
                if z.read(f.relative_to(dest).as_posix())!=f.read_bytes():raise ValueError(str(f))
        print("Verified archive",archive.name)
if __name__=="__main__":main()
