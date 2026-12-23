# resume-proof

**投递前给简历做一次 X 光体检：红笔揪出 AI 偷编数字、透视 ATS 乱序解析、模拟 HR 6 秒眼动热力图。纯本地、中英双语、零 API。**

Catch AI-fabricated numbers, broken ATS parsing, and 6-second recruiter blind spots — local, bilingual, zero API.

![resume-proof demo](assets/demo/demo.gif)

这不是又一份“帮我润色简历”的提示词合集。它是一套能在本地跑完的体检工具：对照原稿抓 AI 新编的数字，把 ATS 真正读到的乱序文本摊开，再按视觉层级模拟招聘官六秒扫视时眼睛会停在哪、会跳过哪。

仓库里的人名、公司和学校全部是虚构的：**Alex Chen**、**陈同学**、**Northstar Tech**、**Example Capital**、**Example University**。示例邮箱只用 `example.com`。

## 三十秒上手

```bash
git clone https://github.com/abccd77/resume-proof.git resume-proof
cd resume-proof
python -m pip install -r requirements.txt
python examples/generate_examples.py
python -m resume_proof --demo --out out/demo
```

中文样例：

```bash
python -m resume_proof \
  --resume examples/zh/fabricated.md \
  --original examples/zh/original.md \
  --clean examples/zh/clean.md \
  --jd examples/zh/jd.md \
  --out out/zh --lang zh
```

Agent Skill 安装：

```bash
npx skills add abccd77/resume-proof
```

跑完后看这些文件：

- `report.json`：给 Agent / CI 用的结构化结果
- `report.html`：离线报告，五个页签，不请求任何 CDN
- `roast-card.png`：能直接转发的评分卡
- `before_after.png`：问题稿 vs 核实稿
- `eyetrack_before_after.png`：六秒注意力热力图对照

![roast card](assets/demo/roast-card.png)

![before after](assets/demo/before_after.png)

## 五个招牌模块

1. **AI 改写测谎** `scripts/fabrication_guard.py`  
   抽出百分比、金额、倍数、时间跨度、日期、数字和专有名词。原稿没有的指标一律标红。`CRITICAL` 打在虚构业绩上，`WARN` 打在范围或主体被改掉的地方。真实度 0–100。缺数字时只写 `[insert verified metric]`，绝不替你编一个。

2. **ATS 解析透视** `scripts/ats_check.py`  
   查双栏、表格、文本框、页眉页脚里的联系方式、不规范标题、缺失邮箱电话、纯图片 PDF，以及阅读顺序被打乱。输出 **What the ATS Actually Reads**。

3. **招聘官六秒热力图** `scripts/eyetrack_sim.py`  
   用 F 型扫视、上三分之一锚定、字号粗细对比、量化结果聚集、大段文字惩罚和留白平衡，算出注意力格子并叠到简历页上。

4. **弱动词与空话** `scripts/bullet_lint.py`  
   中英规则放在 `references/`。`负责`、`参与`、`协助`、`Responsible for`、`Helped` 都会被红笔点出来。

5. **JD 缺口** `scripts/jd_match.py`  
   中英分词后对照任职要求，给出已匹配、缺失关键项、加分项和覆盖率。简历里没有的技能不会被算作命中。

## 和普通提示词包的差别

| | 提示词包 | resume-proof |
| --- | --- | --- |
| AI 偷写“营收提升 37%” | 常常被润色得更像真的 | 标成 CRITICAL，真实度下降 |
| 双栏 PDF | 聊天窗口里看不出来 | 直接给出 ATS 乱序文本 |
| 招聘官扫一眼 | 只能给主观建议 | 热力图 PNG |
| 中英简历 | 看模型发挥 | 共用规则，中文字体能落地 |
| 隐私 | 往往要贴进对话框 | 纯本地 CPU，零 API |

## 字体

中文渲染会按顺序查找 Noto Sans CJK SC、文泉驿微米黑、Droid Sans Fallback。Debian / Ubuntu 可安装：

```bash
sudo apt-get install -y fonts-noto-cjk
```

仓库不捆绑字体文件。

## 诚实说明

- 热力图是**视觉层级启发式模拟**，不是眼动仪实录。
- 分数是确定性规则结果，不是录用预测。
- 工具不会编造业绩数字。
- 请勿把真实简历提交进这个仓库。

英文说明见 [README.md](README.md)。许可见 [LICENSE](LICENSE)。
