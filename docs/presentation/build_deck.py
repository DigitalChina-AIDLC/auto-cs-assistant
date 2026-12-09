"""生成 10 分钟讲解用的 PPT：docs/presentation/汽车行业智能客服系统-AI-DLC讲解.pptx

python docs/presentation/build_deck.py
内容按评测表 3.1 的时间段组织，数字和文件路径都取自 AI-DLC 记录（aidlc/spaces/default/intents/
261208-auto-cs-assistant/）和测试结果。
"""

from __future__ import annotations

from pathlib import Path

from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_CONNECTOR, MSO_SHAPE
from pptx.enum.text import PP_ALIGN
from pptx.oxml.ns import qn
from pptx.util import Emu, Inches, Pt

OUT = Path(__file__).with_name("汽车行业智能客服系统-AI-DLC讲解.pptx")
FONT = "Microsoft YaHei"
NAVY = RGBColor(0x1E, 0x3A, 0x8A)
BLUE = RGBColor(0x1D, 0x4E, 0xD8)
SKY = RGBColor(0xE0, 0xEC, 0xFF)
INK = RGBColor(0x0F, 0x17, 0x2A)
MUTED = RGBColor(0x64, 0x74, 0x8B)
RED = RGBColor(0xDC, 0x26, 0x26)
GREEN = RGBColor(0x16, 0xA3, 0x4A)
AMBER = RGBColor(0xD9, 0x77, 0x06)
WHITE = RGBColor(0xFF, 0xFF, 0xFF)
LIGHT = RGBColor(0xF1, 0xF5, 0xF9)
REC = "aidlc/spaces/default/intents/261208-auto-cs-assistant"

prs = Presentation()
prs.slide_width, prs.slide_height = Inches(13.333), Inches(7.5)
BLANK = prs.slide_layouts[6]


def _font(run, size: int, bold: bool = False, color: RGBColor = INK) -> None:
    run.font.size = Pt(size)
    run.font.bold = bold
    run.font.color.rgb = color
    run.font.name = FONT
    rpr = run._r.get_or_add_rPr()
    for tag in ("a:ea", "a:cs"):
        el = rpr.find(qn(tag))
        if el is None:
            el = rpr.makeelement(qn(tag), {})
            rpr.append(el)
        el.set("typeface", FONT)


def text(slide, x, y, w, h, lines, size=16, color=INK, bold=False, align=PP_ALIGN.LEFT,
         bullet=False, spacing=6):
    box = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    tf = box.text_frame
    tf.word_wrap = True
    items = lines if isinstance(lines, list) else [lines]
    for i, item in enumerate(items):
        para = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        para.alignment = align
        para.space_after = Pt(spacing)
        # 每行可以是：字符串；(文本, 加粗[, 颜色]) 一段带格式的文字；或由以上组成的列表
        parts = item if isinstance(item, list) else [item]
        for j, part in enumerate(parts):
            run = para.add_run()
            content = part if isinstance(part, str) else part[0]
            if bullet and j == 0:
                content = "• " + content
            run.text = content
            is_bold = bold if isinstance(part, str) else part[1]
            _font(run, size, is_bold, color if isinstance(part, str) or len(part) < 3 else part[2])
    return box


def rect(slide, x, y, w, h, fill=SKY, line=None, shape=MSO_SHAPE.ROUNDED_RECTANGLE):
    shp = slide.shapes.add_shape(shape, Inches(x), Inches(y), Inches(w), Inches(h))
    shp.fill.solid()
    shp.fill.fore_color.rgb = fill
    if line is None:
        shp.line.fill.background()
    else:
        shp.line.color.rgb = line
    shp.shadow.inherit = False
    if shape == MSO_SHAPE.ROUNDED_RECTANGLE:
        # 圆角半径按短边比例计算，大框会变成椭圆，这里按 0.12 英寸换算
        shp.adjustments[0] = min(0.3, 0.12 / max(min(w, h), 0.01))
    return shp


def label(slide, x, y, w, h, content, fill=BLUE, color=WHITE, size=14, bold=True):
    shp = rect(slide, x, y, w, h, fill)
    tf = shp.text_frame
    tf.word_wrap = True
    lines = content if isinstance(content, list) else [content]
    for i, line in enumerate(lines):
        para = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        para.alignment = PP_ALIGN.CENTER
        run = para.add_run()
        run.text = line
        sub_size = size - 3 if size <= 20 else max(14, int(size * 0.55))
        _font(run, size if i == 0 else sub_size, bold and i == 0, color)
    return shp


def header(slide, time_range: str, title: str, phase: str = "") -> None:
    rect(slide, 0, 0, 13.333, 1.05, NAVY, shape=MSO_SHAPE.RECTANGLE)
    if time_range:
        label(slide, 0.45, 0.25, 1.9, 0.55, time_range, fill=BLUE, size=15)
    text(slide, 2.55 if time_range else 0.5, 0.18, 8.5, 0.7, title, size=26, color=WHITE, bold=True)
    if phase:
        text(slide, 10.2, 0.3, 2.8, 0.5, phase, size=15, color=RGBColor(0xBF, 0xDB, 0xFE),
             align=PP_ALIGN.RIGHT)


def footer(slide, evidence: str) -> None:
    rect(slide, 0, 7.05, 13.333, 0.45, LIGHT, shape=MSO_SHAPE.RECTANGLE)
    text(slide, 0.45, 7.1, 12.4, 0.35, "证据：" + evidence, size=10, color=MUTED)


def table(slide, x, y, w, rows, widths, size=12, row_h=0.42, head_fill=NAVY):
    shape = slide.shapes.add_table(len(rows), len(rows[0]), Inches(x), Inches(y), Inches(w),
                                   Inches(row_h * len(rows)))
    tbl = shape.table
    for c, width in enumerate(widths):
        tbl.columns[c].width = Inches(width)
    for r, row in enumerate(rows):
        for c, value in enumerate(row):
            cell = tbl.cell(r, c)
            cell.text = ""
            para = cell.text_frame.paragraphs[0]
            run = para.add_run()
            run.text = str(value)
            _font(run, size, r == 0, WHITE if r == 0 else INK)
            cell.fill.solid()
            cell.fill.fore_color.rgb = head_fill if r == 0 else (WHITE if r % 2 else LIGHT)
            cell.margin_left = cell.margin_right = Emu(60000)
    return tbl


def arrow(slide, x1, y1, x2, y2, color=MUTED):
    con = slide.shapes.add_connector(MSO_CONNECTOR.STRAIGHT, Inches(x1), Inches(y1), Inches(x2),
                                     Inches(y2))
    con.line.color.rgb = color
    con.line.width = Pt(1.5)
    line = con.line._get_or_add_ln()
    tail = line.makeelement(qn("a:tailEnd"), {"type": "triangle"})
    line.append(tail)
    return con


def notes(slide, content: str) -> None:
    slide.notes_slide.notes_text_frame.text = content


# ------------------------------------------------------------------ 1 封面
s = prs.slides.add_slide(BLANK)
rect(s, 0, 0, 13.333, 7.5, NAVY, shape=MSO_SHAPE.RECTANGLE)
text(s, 0.9, 1.7, 11.5, 1.0, "汽车行业智能客服系统", size=44, color=WHITE, bold=True)
text(s, 0.9, 2.75, 11.5, 0.7, "用 Kiro + AI-DLC，从资料包到可上线演示的完整交付", size=24,
     color=RGBColor(0xBF, 0xDB, 0xFE))
for i, (num, cap) in enumerate([("14/14", "阶段全部审批"), ("6", "个 Unit"),
                                ("474", "个自动化测试"), ("20/20", "离线评测通过")]):
    label(s, 0.9 + i * 2.95, 4.2, 2.7, 1.3, [num, cap], fill=BLUE, size=30)
text(s, 0.9, 6.3, 11.5, 0.5, "演示地址 http://184.192.137.159:8000/   ·   区域 us-east-1   ·   10 分钟讲解",
     size=14, color=RGBColor(0xBF, 0xDB, 0xFE))
notes(s, "开场 15 秒：这是一个面向主机厂客服中心的智能客服，我用 Kiro 的 AI-DLC 流程，从客户给的资料包一路做到"
         "可以登录演示的系统。下面按 AI-DLC 的四个阶段，每一段都拿出过程证据。")

# ------------------------------------------------------------------ 2 全流程
s = prs.slides.add_slide(BLANK)
header(s, "", "我走完的 AI-DLC 全流程", "11 个工作阶段")
stages = [
    ("Inception", ["需求分析", "领域设计", "单元拆分"], RGBColor(0x0E, 0x74, 0x90)),
    ("Construction（每个 Unit ×6）", ["功能设计", "NFR", "基础设施", "代码生成"],
     BLUE),
    ("集成", ["构建测试"], RGBColor(0x43, 0x38, 0xCA)),
    ("Operation", ["流水线", "部署执行", "可观测性"], RGBColor(0x0F, 0x76, 0x6E)),
]
step, gap, x = 1.08, 0.12, 0.45  # 11 个阶段 + 3 个分组间隔正好放进 12.4 英寸
for phase, items, color in stages:
    width = step * len(items)
    label(s, x, 1.35, width - 0.06, 0.5, phase, fill=color, size=12)
    for j, item in enumerate(items):
        label(s, x + j * step, 1.95, step - 0.08, 0.8, item, fill=SKY, color=INK, size=13)
    x += width + gap
table(s, 0.45, 3.2, 12.4, [
    ["项目", "数字", "说明"],
    ["审批门", "14 个阶段全部 Approve", "其中 15 次 Request Changes / 返工再批（GATE_REJECTED=15）"],
    ["评审", "58 条评审事件", "每个设计和代码产物都有独立评审员 READY / NOT-READY 结论"],
    ["自动检查", "111 次传感器检查，108 次通过", "必备章节、上游覆盖、需求追溯、类型检查"],
    ["澄清与决定", "10 组问题、9 次回答", "每个关键分叉都由我拍板，AI 不替我决定"],
    ["耗时", "约 11.7 小时（704 分钟）", "含 1 次构建测试回环（Loop-back）"],
], [2.2, 3.6, 6.6], size=13)
footer(s, f"{REC}/aidlc-state.md · audit/ · aidlc engine runtime summary")
notes(s, "一页讲清楚流程：Inception 定需求和拆分，Construction 每个 Unit 走设计到代码，集成后统一构建测试，"
         "Operation 做部署和监控。每一步都要我审批，审批被打回过 15 次。")

# ------------------------------------------------------------------ 3 意图
s = prs.slides.add_slide(BLANK)
header(s, "0:00-1:00", "意图：为谁、解决什么、怎样算成功", "Ideation")
rect(s, 0.45, 1.3, 12.4, 1.25, SKY)
text(s, 0.7, 1.4, 12.0, 1.1, [
    ("一句话 Intent：", True),
    "车主描述车辆问题时，系统先回答“现在还能不能开、下一步该做什么、谁来帮我”——"
    "守住安全红线、按车型分诊给出自助指导、把需要跟进的事交给人工或救援，且同一事项不重复建单。"], size=16)
text(s, 0.45, 2.8, 4.0, 0.5, "目标用户与业务价值", size=18, bold=True, color=NAVY)
text(s, 0.45, 3.3, 4.0, 3.6, [
    "车主（App / 小程序 / 公众号）",
    "400 客服坐席：转人工时拿到完整摘要",
    "道路救援调度：按风险分优先队列",
    "售后服务顾问：提前准备工位",
    "价值：减少重复追问；红线症状零漏判；坐席不再从头问一遍"], size=14, bullet=True)
text(s, 4.75, 2.8, 4.0, 0.5, "本轮做什么（核心 20 例）", size=18, bold=True, color=GREEN)
text(s, 4.75, 3.3, 4.0, 3.6, [
    "安全红线识别与固定话术",
    "故障灯 / 无法启动 / 胎压分诊",
    "T-Box 车况读取（缓存与降级）",
    "转人工、道路救援工单（幂等）",
    "权限隔离与隐私脱敏",
    "黄金数据集评测器 + 网页演示"], size=14, bullet=True)
text(s, 9.05, 2.8, 3.9, 0.5, "本轮不做", size=18, bold=True, color=AMBER)
text(s, 9.05, 3.3, 3.9, 3.6, [
    "保养测算（MNT，扩展 5 例）",
    "售后预约与补偿（APT，扩展 5 例）",
    "小程序 / 公众号正式前端",
    "真实 ISV 系统对接（试点阶段替换）",
    "成功标准：黄金数据集核心 20 例全部通过；红线召回 100%；PII 泄露 0"], size=14, bullet=True)
footer(s, f"{REC}/inception/requirements-analysis/requirements.md「意图分析」「不在范围内」")
notes(s, "本轮范围是我在需求阶段 Q2 选定的：先做核心 20 例，保养和预约作为扩展留到后面。")

# ------------------------------------------------------------------ 4 需求
s = prs.slides.add_slide(BLANK)
header(s, "1:00-3:00", "需求与红线：可拆解、可验收", "Inception · 需求分析")
table(s, 0.45, 1.3, 6.3, [
    ["需求组", "内容（每条带 Given/When/Then 验收）"],
    ["FR1 受理与身份", "身份只来自登录上下文，不信请求体"],
    ["FR2 安全红线", "7 类红线症状，确定性代码判定"],
    ["FR3 分诊", "故障灯分级、无法启动三分支"],
    ["FR4 车况", "授权才读、15 分钟缓存、每回合最多一次"],
    ["FR5 答复", "先风险、再原因、后下一步 + 免责"],
    ["FR6 转人工/救援", "同一事项只建一张单、区县级位置"],
    ["FR7 权限隐私", "他人车辆统一“未找到”，VIN 只留后 4 位"],
    ["FR8-FR11", "会话记忆、MCP 工具、知识库、评测器"],
], [1.9, 4.4], size=12, row_h=0.4)
text(s, 7.05, 1.25, 5.9, 0.5, "红线 / NFR（不可妥协）", size=18, bold=True, color=RED)
text(s, 7.05, 1.75, 5.9, 2.4, [
    "红线召回 100%，红色回合禁止“慢慢开到 4S 店”",
    "红线回合不读车况、不给排查步骤，先给固定安全话术",
    "跨租户披露 0、PII 泄露 0（日志和 trace 同样脱敏）",
    "建单必须有代码依据，模型不能直接调用工具",
    "同一输入结果可复现（风险等级、快照来源、工单号）"], size=13, bullet=True)
rect(s, 7.05, 4.25, 5.85, 2.6, RGBColor(0xFF, 0xFB, 0xEB), line=RGBColor(0xFD, 0xE6, 0x8A))
text(s, 7.25, 4.32, 5.5, 2.5, [
    ("真实片段：AI 提出的澄清问题 → 我的决定", True, AMBER),
    "Q2 保养和预约这次一起做吗？→ 选 B：先做核心 20 例",
    "Q3 对话入口做成什么形态？→ 选 B：API + 评测器 + 网页演示页",
    "Q5 部署区域？资料示例是北京区 → 我改成 X：us-east-1",
    "单元拆分 Q1 怎么部署？→ 选 A：对话服务 + 工具服务两个可部署单元，经 Gateway 走 MCP"],
     size=12)
footer(s, f"{REC}/inception/requirements-analysis/requirements.md · requirements-analysis-questions.md · "
          "units-generation/units-generation-questions.md")
notes(s, "强调：澄清问题都是 AI 根据资料包提出的，每题给选项和影响，我做决定；比如区域我没用资料里的北京区。")

# ------------------------------------------------------------------ 5 Unit 拆分
s = prs.slides.add_slide(BLANK)
header(s, "1:00-3:00", "Unit 拆分与依赖关系", "Inception · 单元拆分")
pos = {
    "u1": (0.8, 4.9, "U1 领域规则", "library：红线、分诊、权限、脱敏"),
    "u3": (4.3, 4.9, "U3 知识库", "library：条款切片与按车型检索"),
    "u2": (0.8, 3.1, "U2 业务工具", "service：车辆/车况/工单 MCP"),
    "u4": (4.3, 3.1, "U4 对话服务", "service：编排、意图、答复、会话"),
    "u5": (2.55, 1.35, "U5 黄金评测器", "library：逐例运行 20 例"),
    "u6": (6.05, 1.35, "U6 演示页", "ui：网页聊天"),
}
for key, (px, py, name, desc) in pos.items():
    label(s, px, py, 3.0, 1.15, [name, desc], fill=BLUE if key in ("u2", "u4") else SKY,
          color=WHITE if key in ("u2", "u4") else INK, size=15)
edges = [("u2", "u1"), ("u4", "u1"), ("u4", "u2"), ("u4", "u3"), ("u5", "u4"), ("u5", "u2"),
         ("u6", "u4")]
for a, b in edges:
    ax, ay = pos[a][0] + 1.5, pos[a][1] + (1.15 if pos[b][1] > pos[a][1] else 0)
    bx, by = pos[b][0] + 1.5, pos[b][1] + (0 if pos[b][1] > pos[a][1] else 1.15)
    if pos[a][1] == pos[b][1]:
        ax, ay, bx, by = pos[a][0], pos[a][1] + 0.57, pos[b][0] + 3.0, pos[b][1] + 0.57
    arrow(s, ax, ay, bx, by)
text(s, 9.5, 1.35, 3.5, 0.5, "拆分原则", size=18, bold=True, color=NAVY)
text(s, 9.5, 1.85, 3.5, 4.8, [
    "按职责和部署目标分组",
    "U1、U3 无依赖，可并行构建",
    "两个可部署单元：对话服务 + 工具服务",
    "本地评测在同一进程内运行，便于重置夹具、注入时钟",
    "构建顺序：U1 → U3 → U2 → U4 → U5 → U6",
    "每个 Unit 依次走：功能设计 → NFR → 基础设施 → 代码生成"], size=13, bullet=True)
footer(s, f"{REC}/inception/units-generation/unit-of-work.md · unit-of-work-dependency.md（含 mermaid 依赖图）")
notes(s, "箭头表示依赖。U4 对话服务是核心，依赖规则、工具和知识库。")

# ------------------------------------------------------------------ 6 设计与 ADR
s = prs.slides.add_slide(BLANK)
header(s, "3:00-6:00", "分阶段构建：设计产物与关键决策", "Construction")
table(s, 0.45, 1.3, 6.2, [
    ["阶段", "每个 Unit 的产物"],
    ["功能设计", "functional-spec / entities / rules"],
    ["NFR 需求", "安全、性能、可靠性、可观测性、技术选型"],
    ["基础设施设计", "infrastructure-specification / cicd / monitoring"],
    ["代码生成", "计划（需审批）→ 代码 → 单元测试 → 评审"],
], [1.7, 4.5], size=13, row_h=0.5)
text(s, 0.45, 4.05, 6.2, 2.8, [
    "6 个 Unit × 4 个阶段 = 24 次单元级阶段完成并审批",
    "每份设计都经独立评审员审查：例如 U6 功能设计评审发现 Critical——"
    "登录中间件会拦截静态页面，修订后才通过",
    "U4 NFR、基础设施评审均先 NOT-READY，修订后 READY"], size=13, bullet=True)
rect(s, 6.95, 1.3, 5.95, 5.55, SKY)
text(s, 7.15, 1.4, 5.6, 5.4, [
    ("关键 ADR-001：由代码编排对话流程，模型只做辅助", True, NAVY),
    ("背景：", True),
    "黄金数据集对每轮规定 must_call / must_not_call（红线回合不得读车况、咨询不得建单），"
    "还要求结果可复现、红线零漏判。",
    ("决定：", True),
    "编排器按固定 10 步执行；调用哪个工具由代码决定。模型只做两件事：意图槽位抽取（schema 约束）、答复措辞。",
    ("否决的方案：", True),
    "模型自主编排（不可复现）、混合编排（建单仍不确定）。",
    ("代价：", True),
    "新增意图要改代码；与资料“Supervisor 自主分派”字面不同，需在架构评审说明。",
    ("配套 ADR-002：红线两道确定性检查，拿不准按红线处理", True, RED)], size=12)
footer(s, f"{REC}/inception/domain-design/decisions.md（ADR-001 至 ADR-005）· construction/u*/…/reviews/")
notes(s, "这条 ADR 是整个系统的基调：安全相关的决定都在代码里，后面演示的红线、建单幂等都来自它。")

# ------------------------------------------------------------------ 7 代码与测试
s = prs.slides.add_slide(BLANK)
header(s, "3:00-6:00", "AI 生成的代码与测试 + 检查点审批", "Construction · 代码生成 / 构建测试")
for i, (num, cap) in enumerate([("7,685", "行 Python 源码"), ("441", "个后端测试"),
                                ("33", "个前端测试"), ("20/20", "离线评测")]):
    label(s, 0.45 + i * 3.1, 1.3, 2.9, 1.1, [num, cap], fill=BLUE, size=26)
table(s, 0.45, 2.65, 6.3, [
    ["检查点", "记录"],
    ["代码计划审批", "每个 Unit 先出代码计划，我批准后才写代码（8 次）"],
    ["代码评审", "U1、U4 各两轮评审；U4 发现 2 个 Major 当场修复"],
    ["Unit 检查点", "运行 pytest 验证 → 审批（每个 Unit 一次）"],
    ["质量门", "ruff、mypy 严格模式、需求追溯 100% 覆盖"],
], [1.9, 4.4], size=12, row_h=0.48)
rect(s, 7.05, 2.65, 5.85, 4.2, RGBColor(0xFE, 0xF2, 0xF2), line=RGBColor(0xFE, 0xCA, 0xCA))
text(s, 7.25, 2.72, 5.5, 4.1, [
    ("一次真实回环（Loop-back 1）", True, RED),
    "构建测试跑黄金数据集：20 例只过 14 例，红线召回 9/12",
    "根因①：“打不着火”含“着火”，被红线词典误判为起火",
    "根因②：非红线结果缺 safety_interrupt；同句要救援时没先分诊",
    "AI 写出诊断、根因阶段和影响估算 → 我批准回到 U1、U4 代码生成",
    "修复后评审又发现：排除词太宽会漏掉“车被点着火了”，再收窄",
    ("结果：20/20 通过，红线召回 12/12", True, GREEN)], size=13)
footer(s, f"{REC}/construction/build-and-test/test-results.md「Loop-Back Log」· "
          "construction/u4-conversation/code-generation/reviews/ · tests/")
notes(s, "重点讲回环：测试发现问题不是在本阶段打补丁，而是回到根因阶段修，并重新审批。")

# ------------------------------------------------------------------ 8 发布与运维
s = prs.slides.add_slide(BLANK)
header(s, "6:00-7:30", "发布与运维：流水线、部署、监控", "Operation")
steps = ["Source", "Check\n测试+评测+扫描", "Build\narm64 镜像", "DeployDev\n部署+冒烟",
         "EvalDev\n在线评测", "Approve\n人工审批", "DeployProd"]
for i, step in enumerate(steps):
    label(s, 0.45 + i * 1.78, 1.35, 1.65, 0.95, step.split("\n"),
          fill=AMBER if step.startswith("Approve") else BLUE, size=13)
    if i:
        arrow(s, 0.45 + i * 1.78 - 0.13, 1.82, 0.45 + i * 1.78, 1.82)
text(s, 0.45, 2.45, 12.4, 0.4, "AWS CodePipeline V2 + CodeBuild（CDK 定义）· 目标平台 Amazon Bedrock AgentCore Runtime + Gateway（MCP）",
     size=12, color=MUTED)
table(s, 0.45, 2.95, 7.4, [
    ["部署过程（真实发生）", "结果"],
    ["dev 部署：VPC、Cognito、DynamoDB、SQS、Valkey、KB、2 个 Runtime", "冒烟 6/6 通过"],
    ["在线评测发现：账户无法调用 Anthropic 模型", "换 Amazon Nova，重跑"],
    ["Gateway 工具名带前缀导致调用失败", "代码修复 + 回归测试"],
    ["workshop 要求简化：单台 EC2、登录、公网访问", "冒烟 8/8，旧资源全部清理"],
], [5.0, 2.4], size=12, row_h=0.5)
text(s, 8.15, 2.9, 4.8, 0.5, "监控与告警（已设计并部署过）", size=16, bold=True, color=NAVY)
text(s, 8.15, 3.4, 4.8, 3.5, [
    "仪表盘：回合数、红线命中、首答 P50/P95、模型/工具错误、工单队列",
    "11 条告警：P1 红线禁用短语、Runtime 5xx>5%、工单进死信队列；P2 首答 P95>8 秒等",
    "日志：每回合一条脱敏 JSON trace（EMF 指标）",
    "回滚：live 端点指回上一版本，目标 5 分钟内"], size=12, bullet=True)
footer(s, f"{REC}/operation/deployment-pipeline/cd-config.md · deployment-execution/deployment-log.md · "
          "observability-setup/alarms.md · dashboards.md")
notes(s, "如实讲：生产架构在 dev 真实部署并冒烟通过，演示环境按 workshop 要求简化为单台 EC2。")

# ------------------------------------------------------------------ 9 Demo
s = prs.slides.add_slide(BLANK)
header(s, "7:30-8:30", "构建结果展示：现场演示脚本", "Demo")
table(s, 0.45, 1.3, 12.4, [
    ["#", "操作", "看点"],
    ["1", "登录页选“王女士”（密码已显示），进入主页", "登录后只显示她本人的画像和 3 台车"],
    ["2", "选 SUV，点提示语“仪表亮了个黄色发动机图案的灯”，点发送", "黄色风险、车况抓取时刻和电压、建议到店；语气自然"],
    ["3", "追问“会不会很严重”→“附近的4S店在哪”→“上海浦东”", "多轮追问不重复；按区列出 2 家门店"],
    ["4", "换“赵先生”登录，说“刹车踩下去很软”", "RED 标记 + 固定安全话术，不读车况"],
    ["5", "接着说“帮我叫救援”→“我在松江区广富林路”", "先要区县，再登记救援工单，不承诺到达时间"],
    ["6", "换回“王女士”", "刚才的对话还在，接着原会话继续"],
    ["7", "换“张女士”，查询王女士的车", "统一回复“未找到可访问的车辆”，不泄露是否存在"],
    ["8", "点任一答复，看右侧“本轮处理详情”", "判定结果、引用条款、工单回执、处理过程 trace"],
], [0.5, 6.0, 5.9], size=13, row_h=0.6)
footer(s, "http://184.192.137.159:8000/ · infra/scripts/smoke_demo.py（冒烟 8/8）")
notes(s, "每步 5-8 秒。若网络慢，页面会显示已等待秒数，12 秒无响应自动重试一次。")

# ------------------------------------------------------------------ 10 总结
s = prs.slides.add_slide(BLANK)
header(s, "8:30-10:00", "一句话总结", "Wrap-up")
rect(s, 0.45, 1.3, 12.4, 1.2, SKY)
text(s, 0.7, 1.42, 12.0, 1.0,
     "用 Kiro 的 AI-DLC，我把一份客户资料包变成了一个红线零漏判、可评测、可部署的汽车客服系统——"
     "每个决定都有记录，每次返工都有原因，每个结论都有测试证据。", size=18, bold=True, color=NAVY)
text(s, 0.45, 2.8, 6.0, 0.5, "FDE 项目的结合点", size=18, bold=True, color=NAVY)
text(s, 0.45, 3.3, 6.0, 3.5, [
    "进场第一天：AI 读完资料包，提出澄清问题，客户当场决定范围",
    "黄金数据集当验收标准：评测器先行，交付可量化",
    "端口适配器：试点时换真实 ISV 接口，上层逻辑不改",
    "审计记录完整：W4 架构、W8 安全评审可直接拿 ADR 和评审记录"], size=14, bullet=True)
text(s, 6.85, 2.8, 6.0, 0.5, "FDE 团队能力（请按团队实际补充）", size=18, bold=True, color=NAVY)
text(s, 6.85, 3.3, 6.0, 3.5, [
    "需求澄清与范围管理：把模糊诉求变成可验收需求",
    "AWS 生成式 AI 架构：Bedrock、AgentCore、Knowledge Bases、Guardrails",
    "安全与合规：红线、权限隔离、隐私脱敏",
    "工程交付：CDK、CI/CD、监控告警、回滚预案"], size=14, bullet=True)
footer(s, "附录：A 项目优缺点评估 · B 上生产路线图 · C 证据索引")

# ------------------------------------------------------------------ 11 附录 A 优缺点
s = prs.slides.add_slide(BLANK)
header(s, "附录 A", "项目优缺点评估", "")
text(s, 0.45, 1.25, 6.1, 0.5, "优点", size=20, bold=True, color=GREEN)
text(s, 0.45, 1.75, 6.1, 5.2, [
    "安全设计扎实：红线由确定性代码两道检查，模型无法绕过；红线召回 12/12，禁用短语 0",
    "可验证：474 个自动化测试 + 黄金数据集评测器，回归一键可跑",
    "全程可追溯：需求→设计→代码 100% 追溯；每个决定、评审、返工都有记录",
    "架构可替换：端口适配器隔离 ISV 系统，进程内与部署两种模式同一套业务逻辑",
    "权限与隐私：身份只认登录态；跨租户统一“未找到”；VIN、手机号、位置全链路脱敏",
    "演示可用：登录、画像、对话保存、多轮追问、门店查询，常见问题 0.5-3 秒回复"],
     size=13, bullet=True)
text(s, 6.85, 1.25, 6.1, 0.5, "缺点与风险", size=20, bold=True, color=RED)
text(s, 6.85, 1.75, 6.1, 5.2, [
    "模型能力受限：账户不能用 Claude，Nova 意图识别不稳定（在线评测仅 8/20），"
    "目前靠规则优先兜底，口语覆盖有限",
    "演示环境非生产：单台 EC2、内存数据、共享密码、无监控告警",
    "扩展功能未做：保养测算、售后预约（扩展 10 例）",
    "评审遗留未修：并发升级工单可能互相覆盖；后端异常未转错误码；同句救援+车况红灯时工单未按红线登记",
    "数据为合成数据：车辆、门店、T-Box 未接真实系统",
    "流程成本：完整流程约 11.7 小时、15 次打回，适合中大型交付，小改动偏重"],
     size=13, bullet=True)

# ------------------------------------------------------------------ 12 附录 B 路线图
s = prs.slides.add_slide(BLANK)
header(s, "附录 B", "上生产路线图（下一项 AI-DLC 工作）", "")
table(s, 0.45, 1.3, 12.4, [
    ["工作项", "内容", "已有基础"],
    ["1 功能迁移", "登录接 Cognito；对话保存、门店查询改为正式 MCP 接口 + DynamoDB", "生产架构已在 dev 部署验证"],
    ["2 系统对接", "车辆档案、T-Box、工单系统按 ISV 契约造模拟数据并对接", "端口适配器已就位"],
    ["3 生产模型", "在可用模型中做在线评测选型（意图识别准确率、时延、成本）", "在线评测流水线已有"],
    ["4 质量与运维", "修复评审遗留问题；恢复仪表盘、11 条告警、prod 人工审批", "告警与审批设计已完成"],
], [2.0, 6.6, 3.8], size=13, row_h=0.7)
text(s, 0.45, 5.0, 12.4, 1.8, [
    "流程：按 AI-DLC 新建一项工作，基于现有代码继续（不从零开始），单独记录这次上生产的需求、决定和审批",
    "试点节奏（资料要求）：先一个租户只读灰度 → 开放转人工与救援 → 最后开放预约；回滚时保留工单供对账",
    "评审节点：W4 架构、W8 安全、W10 试点、W12 上线"], size=14, bullet=True)

# ------------------------------------------------------------------ 13 附录 C 证据索引
s = prs.slides.add_slide(BLANK)
header(s, "附录 C", "证据索引（现场可打开）", "")
table(s, 0.45, 1.3, 12.4, [
    ["环节", "文件（相对 " + REC + "）"],
    ["状态与审计", "aidlc-state.md · audit/sowang-83ac2231f07d.md"],
    ["需求与澄清", "inception/requirements-analysis/requirements.md · requirements-analysis-questions.md"],
    ["领域设计与 ADR", "inception/domain-design/components.md · decisions.md"],
    ["Unit 拆分", "inception/units-generation/unit-of-work.md · unit-of-work-dependency.md"],
    ["单元设计", "construction/u1…u6/functional-design · nfr-requirements · infrastructure-design"],
    ["代码计划与评审", "construction/u*/code-generation/code-generation-plan.md · reviews/"],
    ["构建测试与回环", "construction/build-and-test/test-results.md · build-and-test-summary.md"],
    ["部署与运维", "operation/deployment-pipeline · deployment-execution · observability-setup"],
    ["代码与测试", "仓库根目录 src/ · tests/ · web/demo/ · infra/"],
], [2.4, 10.0], size=13, row_h=0.52)

prs.save(OUT)
print(f"已生成 {OUT}，共 {len(prs.slides)} 页")
