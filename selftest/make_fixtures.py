"""生成自测夹具：三篇模拟论文（综述型、实验型、理论型）、模板与 case.json。

夹具是合成文本，数字与图表均为构造值，仅用于验证流水线与异常分支，
不代表任何真实论文数据。生成物放在 selftest/_fixtures/，不随包提交。

用法：
    python selftest/make_fixtures.py --out selftest/_fixtures
"""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import pymupdf
from pptx import Presentation
from pptx.util import Inches

W, H = 595, 842
MARGIN = 56
BODY_SIZE = 10.5
HEAD_SIZE = 14


class Builder:
    def __init__(self, path):
        self.doc = pymupdf.open()
        self.page = None
        self.y = 0.0
        self.path = path
        self.new_page()

    def new_page(self):
        self.page = self.doc.new_page(width=W, height=H)
        self.y = MARGIN

    def _advance(self, used, gap=5):
        self.y += used + gap
        if self.y > H - MARGIN - 40:
            self.new_page()

    def title(self, text):
        rect = pymupdf.Rect(MARGIN, self.y, W - MARGIN, H - MARGIN)
        used = rect.height - self.page.insert_textbox(rect, text, fontname="china-ss", fontsize=18, align=1)
        self._advance(used, 8)

    def author(self, text):
        rect = pymupdf.Rect(MARGIN, self.y, W - MARGIN, H - MARGIN)
        used = rect.height - self.page.insert_textbox(rect, text, fontname="china-ss", fontsize=9.5, align=1)
        self._advance(used, 10)

    def heading(self, text):
        rect = pymupdf.Rect(MARGIN, self.y, W - MARGIN, H - MARGIN)
        used = rect.height - self.page.insert_textbox(rect, text, fontname="china-ss", fontsize=HEAD_SIZE)
        self._advance(used, 6)

    def para(self, text):
        rect = pymupdf.Rect(MARGIN, self.y, W - MARGIN, H - MARGIN)
        used = rect.height - self.page.insert_textbox(rect, text, fontname="china-ss", fontsize=BODY_SIZE)
        self._advance(used, 6)

    def fig(self, caption, values, labels=None):
        left, right = MARGIN + 60, W - MARGIN - 40
        top = self.y + 8
        height = 110
        axis_y = top + height
        self.page.draw_line((left, top - 4), (left, axis_y), color=(0.2, 0.2, 0.2), width=0.8)
        self.page.draw_line((left, axis_y), (right, axis_y), color=(0.2, 0.2, 0.2), width=0.8)
        n = len(values)
        bar_w = (right - left) / (n * 1.6)
        vmax = max(values) or 1
        for i, v in enumerate(values):
            x = left + (i + 0.5) * (right - left) / n - bar_w / 2
            h = (v / vmax) * (height - 14)
            rect = pymupdf.Rect(x, axis_y - h, x + bar_w, axis_y)
            self.page.draw_rect(rect, color=(0.15, 0.35, 0.55), fill=(0.30, 0.55, 0.75), width=0.6)
            self.page.insert_text((x + 1, axis_y + 9), str(v), fontname="helv", fontsize=6.5)
            if labels and i < len(labels):
                self.page.insert_text((x + 1, axis_y + 18), labels[i], fontname="china-ss", fontsize=6)
        self.y = axis_y + 22
        rect = pymupdf.Rect(MARGIN, self.y, W - MARGIN, H - MARGIN)
        used = rect.height - self.page.insert_textbox(rect, caption, fontname="china-ss", fontsize=8.5)
        self.y = self.y + used + 10

    def table(self, caption, rows):
        rect = pymupdf.Rect(MARGIN, self.y, W - MARGIN, H - MARGIN)
        used = rect.height - self.page.insert_textbox(rect, caption, fontname="china-ss", fontsize=8.5)
        self.y += used + 3
        row_h = 16
        col_w = (W - 2 * MARGIN) / len(rows[0])
        for r, row in enumerate(rows):
            top = self.y + r * row_h
            self.page.draw_line((MARGIN, top), (W - MARGIN, top), color=(0.4, 0.4, 0.4), width=0.5)
            for c, cell in enumerate(row):
                self.page.insert_text((MARGIN + c * col_w + 4, top + 11), str(cell), fontname="china-ss", fontsize=8)
        bottom = self.y + len(rows) * row_h
        self.page.draw_line((MARGIN, bottom), (W - MARGIN, bottom), color=(0.4, 0.4, 0.4), width=0.5)
        for c in range(len(rows[0]) + 1):
            x = MARGIN + c * col_w
            self.page.draw_line((x, self.y), (x, bottom), color=(0.4, 0.4, 0.4), width=0.5)
        self.y = bottom + 12

    def eq(self, formula, number):
        """公式排成矢量文本，右侧给编号。"""
        rect = pymupdf.Rect(MARGIN + 40, self.y, W - MARGIN - 40, self.y + 22)
        self.page.insert_textbox(rect, formula, fontname="hebo", fontsize=10.5, align=1)
        self.page.insert_text((W - MARGIN - 26, self.y + 14), "(%s)" % number, fontname="helv", fontsize=9)
        self.y += 28

    def eq_image(self, formula, number):
        """公式以位图形式嵌入，用于验证“公式为图片”分支。"""
        tmp = pymupdf.open()
        page = tmp.new_page(width=320, height=60)
        page.insert_textbox(pymupdf.Rect(10, 18, 300, 50), formula, fontname="hebo", fontsize=13, align=1)
        pix = page.get_pixmap(dpi=220, clip=pymupdf.Rect(0, 0, 320, 60))
        png = pix.tobytes("png")
        self.page.insert_image(pymupdf.Rect(MARGIN + 60, self.y, W - MARGIN - 60, self.y + 30), stream=png)
        self.page.insert_text((W - MARGIN - 26, self.y + 20), "(%s)" % number, fontname="helv", fontsize=9)
        self.y += 38

    def save(self):
        self.doc.save(str(self.path))
        self.doc.close()


def paper_experimental(path):
    b = Builder(path)
    b.title("纳米 TiO₂/生物炭复合材料的制备及其光催化降解性能")
    b.author("王某某，李某某，张某某（某某大学 环境科学与工程学院）")
    b.heading("摘要")
    b.para(
        "针对水中四环素残留难以深度去除的问题，本文以秸秆生物炭为载体，采用溶胶-凝胶法制备纳米 TiO₂/生物炭复合材料。"
        "表征结果显示复合材料比表面积达 512 m²/g，禁带宽度降至 2.85 eV。在投加量 0.5 g/L、初始浓度 20 mg/L、"
        "氙灯功率 300 W 条件下，120 min 内四环素降解率为 98.6%，较纯 TiO₂ 提高 31.2 个百分点。"
        "自由基捕获实验表明超氧自由基为主要活性物种，贡献率为 62.4%。经 3 次循环使用后降解率仍保持在 91.3%，"
        "说明材料具有良好的稳定性。"
    )
    b.heading("1 引言")
    b.para(
        "抗生素在水环境中的残留已引起广泛关注。四环素类抗生素因结构稳定、半衰期长，常规生物处理去除率通常低于 40%。"
        "光催化氧化可在常温常压下矿化有机污染物，但粉末 TiO₂ 存在易团聚、回收困难、可见光利用率低等缺陷。"
        "生物炭具有多孔结构与丰富表面官能团，可作为载体抑制颗粒团聚并提供吸附富集作用。"
        "本文的目标是构建可重复使用的复合光催化剂，并量化其在实际水质条件下的活性与稳定性。"
    )
    b.heading("2 材料与方法")
    b.para(
        "2.1 材料与仪器。钛酸四丁酯、无水乙醇、四环素盐酸盐均为分析纯。秸秆生物炭于 500 ℃ 限氧热解 2 h 制得。"
        "X 射线衍射仪型号 D8 Advance，比表面积分析仪型号 ASAP 2460，紫外可见漫反射光谱仪型号 UV-2600。"
    )
    b.para(
        "2.2 复合材料制备。将生物炭超声分散于无水乙醇中 30 min，缓慢滴加钛酸四丁酯，控制水解速率后于 80 ℃ 回流 4 h，"
        "产物经 105 ℃ 干燥 12 h，于 400 ℃ 煅烧 2 h 得到复合材料，标记为 TB-400。纯 TiO₂ 以相同工艺不加生物炭制备。"
    )
    b.para(
        "2.3 光催化实验。反应器为 500 mL 夹套式石英反应器，光源为 300 W 氙灯，光强 100 mW/cm²。"
        "暗吸附平衡 30 min 后开始计时，每隔 20 min 取样 3 mL，经 0.22 μm 滤膜过滤后用高效液相色谱测定残留浓度。"
        "降解率按 (C₀ − Cₜ)/C₀ × 100% 计算，所有实验平行 3 次。"
    )
    b.fig("图1 复合材料制备流程与表征方案示意", [1, 2, 3, 4], ["分散", "水解", "回流", "煅烧"])
    b.heading("3 结果与讨论")
    b.para(
        "3.1 结构表征。XRD 图谱中 25.3° 处出现锐钛矿特征衍射峰，未观察到金红石相。复合材料比表面积为 512 m²/g，"
        "是纯 TiO₂ 的 6.8 倍。紫外可见漫反射结果表明吸收边红移至 435 nm，对应禁带宽度 2.85 eV。"
    )
    b.table(
        "表1 不同样品的比表面积、孔容与禁带宽度",
        [
            ["样品", "比表面积 (m²/g)", "孔容 (cm³/g)", "禁带宽度 (eV)"],
            ["纯 TiO₂", "75", "0.18", "3.20"],
            ["TB-300", "388", "0.26", "2.96"],
            ["TB-400", "512", "0.31", "2.85"],
            ["TB-500", "463", "0.29", "2.88"],
        ],
    )
    b.para(
        "3.2 降解性能。投加量从 0.2 g/L 增至 0.5 g/L 时，降解率由 71.5% 升至 98.6%；继续增至 0.8 g/L，降解率反而降至 94.2%，"
        "原因是过高浊度削弱了光穿透。初始 pH 为 5.6 时活性最佳，与四环素分子形态及表面电荷有关。"
    )
    b.fig("图2 不同催化剂投加量下四环素的降解率变化", [71, 83, 91, 99, 94], ["0.2", "0.3", "0.4", "0.5", "0.8"])
    b.para(
        "3.3 活性物种与稳定性。加入对苯醌后降解率下降至 36.2%，说明超氧自由基贡献率为 62.4%；"
        "加入异丙醇与 EDTA-2Na 的抑制幅度分别为 18.7% 与 11.5%。3 次循环后降解率为 91.3%，"
        "ICP-MS 测得钛溶出量低于 0.05 mg/L。"
    )
    b.fig("图3 复合材料三次循环使用的降解率与钛溶出量", [98, 95, 91], ["第1次", "第2次", "第3次"])
    b.heading("4 结论")
    b.para(
        "本文制备的纳米 TiO₂/生物炭复合材料在 120 min 内对四环素的降解率达到 98.6%，较纯 TiO₂ 提高 31.2 个百分点。"
        "材料经 3 次循环仍保持 91.3% 的活性，钛溶出量低于 0.05 mg/L。"
        "主要活性物种为超氧自由基，贡献率 62.4%。后续需在中试规模与实际水体基质中验证长期稳定性。"
    )
    b.heading("参考文献")
    b.para("[1] 示例文献一，环境科学学报，2023，43(5)：112-120。 [2] 示例文献二，Applied Catalysis B，2022，305：121-130。")
    b.save()


def paper_review(path):
    b = Builder(path)
    b.title("微生物细胞工厂合成天然产物的研究进展")
    b.author("张某某（某某大学 生物工程学院）")
    b.heading("摘要")
    b.para(
        "天然产物是药物与香料的重要来源，但植物提取受限于资源与季节。微生物细胞工厂以可再生碳源为底物，"
        "为天然产物供给提供了替代路线。本文梳理了底盘细胞改造、途径模块优化与动态调控三个层面的进展，"
        "统计了 2018 年至 2025 年间报道的 46 条合成途径，其中 27 条在摇瓶水平产量超过 1 g/L。"
        "分析表明，限速步骤识别与前体供给平衡仍是产量提升的主要瓶颈，约 68% 的案例需要多轮代谢重排。"
        "文章最后讨论了自动化设计-构建-测试-学习循环对研发周期的压缩作用。"
    )
    b.heading("1 引言")
    b.para(
        "萜类、生物碱与聚酮构成了天然产物的主要骨架类型。传统获取方式依赖植物种植与化学半合成，"
        "受气候与区域资源约束明显。合成生物学通过重构代谢网络，使微生物成为可放大的生产平台。"
        "然而异源途径的表达负担、中间产物毒性以及辅因子失衡，常导致产量停留在毫克级。"
        "本文按“底盘-途径-调控”三层框架综述近年进展，并给出可复用的工程策略清单。"
    )
    b.heading("2 底盘细胞改造")
    b.para(
        "大肠杆菌与酿酒酵母是使用最广泛的两类底盘。前者生长快、遗传操作成熟，适合表达细菌来源的聚酮合酶；"
        "后者具备完整的细胞器系统，更适合表达植物来源的细胞色素 P450。"
        "常见改造包括敲除竞争支路、增强前体供给、降低蛋白酶活性。"
        "以甲羟戊酸途径为例，过表达 tHMG1 与 ERG20 可使前体通量提高 3.5 倍。"
    )
    b.fig("图1 底盘改造与途径模块化的三层技术路线示意", [3, 4, 5, 6], ["底盘", "途径", "调控", "放大"])
    b.table(
        "表1 代表性天然产物在微生物底盘中的产量",
        [
            ["产物", "底盘", "产量", "年份"],
            ["青蒿酸", "酿酒酵母", "25 g/L", "2021"],
            ["柚皮素", "大肠杆菌", "1.2 g/L", "2022"],
            ["紫杉醇前体", "酿酒酵母", "0.8 g/L", "2023"],
            ["人参皂苷 CK", "酿酒酵母", "4.6 g/L", "2024"],
        ],
    )
    b.heading("3 途径模块优化")
    b.para(
        "途径模块化的核心是把长途径拆成可独立测试的单元。启动子库、RBS 库与质粒拷贝数的组合可覆盖约 3 个数量级的表达区间。"
        "在番茄红素案例中，通过调节 crtE、crtI、crtB 三个基因的相对表达强度，产量从 0.3 g/L 提升至 2.1 g/L。"
        "代谢流分析显示，IPP 与 DMAPP 的供给比例失衡是主要限制因素。"
    )
    b.para(
        "动态调控为中间产物毒性问题提供了新解法。以群体感应为基础的自我诱导回路，可在菌体生长进入稳定期后启动产物合成，"
        "使细胞生长与产物积累解耦。文献报道该策略可将产量提高 1.8 倍，同时避免早期代谢负担。"
    )
    b.fig("图2 不同启动子强度组合下的番茄红素产量分布", [0.3, 0.9, 1.5, 2.1], ["低", "中低", "中高", "高"])
    b.heading("4 挑战与展望")
    b.para(
        "当前瓶颈集中在三方面：限速步骤的快速识别、辅因子与前体的供需平衡、以及放大过程中的传质限制。"
        "自动化设计-构建-测试-学习循环可将单轮构建周期从 3 周压缩至 5 天，但高质量数据积累仍是前提。"
        "未来需要建立跨实验室可比的标准表征流程，使产量数据可复现、可比较。"
    )
    b.heading("5 结论")
    b.para(
        "微生物细胞工厂已在多个天然产物上实现克级以上产量，46 条报道途径中有 27 条超过 1 g/L。"
        "底盘改造、途径模块化与动态调控构成可复用的工程框架，但限速步骤识别与放大传质仍是主要瓶颈。"
    )
    b.heading("参考文献")
    b.para("[1] 示例综述一，生物工程学报，2024，40(2)：301-315。 [2] 示例综述二，Nature Biotechnology，2023，41：860-872。")
    b.save()


def paper_theory(path):
    b = Builder(path)
    b.title("基于谱聚类的多尺度社区发现算法及其收敛性分析")
    b.author("李某某（某某大学 数学与统计学院）")
    b.heading("摘要")
    b.para(
        "社区发现问题在社交网络与生物网络中具有广泛应用。本文提出一种多尺度谱聚类算法 MSC，"
        "通过在不同分辨率参数下重构拉普拉斯矩阵，实现层次化社区划分。"
        "理论上证明了算法在分辨率参数趋于零时的收敛性，给出收敛速率为 O(1/k²)，其中 k 为迭代步数。"
        "在 5 个公开数据集上，MSC 的模块度平均比 Louvain 高 0.032，运行时间约为谱聚类基线的 1.4 倍。"
        "实验表明算法对初始划分不敏感，10 次随机重启的标准差低于 0.004。"
    )
    b.heading("1 引言")
    b.para(
        "社区结构反映了网络的介观组织特征。模块度优化是主流评价方式，但其存在分辨率极限，"
        "难以同时识别大小差异显著的社区。多尺度方法通过引入分辨率参数缓解该问题，"
        "但现有算法缺乏收敛性保证，且对超参数敏感。本文从谱图理论出发构造多尺度算子，并给出收敛性证明。"
    )
    b.heading("2 模型与算法")
    b.para(
        "设无向图 G = (V, E)，邻接矩阵为 A，度矩阵为 D。定义多尺度拉普拉斯算子如下，其中 γ 为分辨率参数，"
        "I 为单位矩阵。该算子的特征值随 γ 单调变化，为层次划分提供了连续过渡。"
    )
    b.eq("L(γ) = D − γA + (γ − 1)I", 1)
    b.para(
        "算法迭代两步：先对 L(γ) 的前 m 个特征向量做 k-means 聚类得到划分，再按模块度增量调整 γ。"
        "终止条件为相邻两轮划分的归一化互信息变化小于 10⁻³，最大迭代步数设为 200。"
    )
    b.eq("γ(t+1) = γ(t) · (1 + η·ΔQ),  η = 0.05", 2)
    b.para(
        "与经典谱聚类相比，MSC 的差异在于拉普拉斯算子的参数化，以及把分辨率参数纳入优化变量，"
        "因此可以在一次运行中输出多个尺度的划分，而不需要重复调参。"
    )
    b.heading("3 收敛性分析")
    b.para(
        "定理 1：若图 G 连通且 γ 有界，则 MSC 的目标函数单调不增，且序列存在聚点。"
        "证明思路：将每轮更新视为在紧集上的投影梯度步，步长 η = 0.05 满足下降条件；"
        "由模块度的 Lipschitz 连续性可得 O(1/k²) 的收敛速率。"
        "推论 1：当 γ 趋于零时，算法退化为标准谱聚类，划分结果与归一化割的最优解一致。"
    )
    b.eq_image("Q(P) = (1/2m) Σij [Aij − didj/2m] δ(ci, cj)", 3)
    b.heading("4 实验验证")
    b.para(
        "实验使用 5 个公开数据集，规模从 34 个节点到 11 306 个节点。评价指标为模块度 Q 与归一化互信息 NMI。"
        "对比方法包括 Louvain、LPA 与标准谱聚类。所有实验重复 10 次并报告均值。"
    )
    b.table(
        "表1 实验数据集规模与算法模块度对比",
        [
            ["数据集", "节点数", "边数", "MSC", "Louvain"],
            ["Karate", "34", "78", "0.419", "0.418"],
            ["Dolphins", "62", "159", "0.528", "0.495"],
            ["Polbooks", "105", "441", "0.526", "0.507"],
            ["Email", "1133", "5451", "0.571", "0.542"],
            ["Wiki", "11306", "112000", "0.612", "0.598"],
        ],
    )
    b.fig("图1 MSC 在不同数据集上的目标函数随迭代步数下降曲线", [1.0, 0.72, 0.55, 0.44, 0.39], ["10", "50", "100", "150", "200"])
    b.para(
        "结果显示 MSC 在 5 个数据集上的模块度均不低于对比方法，平均提升 0.032；"
        "运行时间随节点数近似线性增长，在 Wiki 数据集上为 42 s，约为谱聚类基线的 1.4 倍。"
    )
    b.heading("5 结论")
    b.para(
        "本文提出的多尺度谱聚类算法在理论上具备收敛性保证，收敛速率为 O(1/k²)；"
        "实验上模块度平均提升 0.032，且对初始化不敏感。"
        "局限在于大规模图上特征分解的开销仍然较高，后续将研究随机化近似以降低复杂度。"
    )
    b.save()


def build_template(path, font="Microsoft YaHei", strip_body=False, width=13.333, height=7.5):
    prs = Presentation()
    prs.slide_width = Inches(width)
    prs.slide_height = Inches(height)
    if strip_body:
        for layout in prs.slide_layouts:
            for shape in list(layout.shapes):
                try:
                    ph_type = shape.placeholder_format.type
                except (AttributeError, ValueError):
                    continue
                if ph_type in (2, 7):  # BODY / OBJECT
                    shape.element.getparent().remove(shape.element)
    tmp = path.with_suffix(".tmp.pptx")
    prs.save(str(tmp))
    with zipfile.ZipFile(tmp) as src, zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as dst:
        for item in src.infolist():
            data = src.read(item.filename)
            if item.filename == "ppt/theme/theme1.xml":
                xml = data.decode("utf-8")
                xml = xml.replace('typeface="Calibri"', 'typeface="%s"' % font)
                xml = xml.replace('typeface="+mn-lt"', 'typeface="%s"' % font)
                xml = xml.replace('typeface="+mj-lt"', 'typeface="%s"' % font)
                data = xml.encode("utf-8")
            dst.writestr(item, data)
    tmp.unlink()


def make_case(paper, template, case_id, deck, out_dir, extra=None):
    data = {
        "case_id": case_id,
        "task": "paper_to_ppt",
        "paper": str((out_dir.parent / paper).resolve()),
        "template": str((out_dir.parent / template).resolve()),
        "deck": deck,
        "venue": "课题组组会",
        "output_contract": {
            "required_fields": [
                "case_id",
                "status",
                "pptx_path",
                "pdf_path",
                "page_count",
                "planned_page_count",
                "pdf_page_count",
                "page_count_source",
                "pages",
                "artifacts",
                "failures",
                "uncertainties",
                "limits",
            ],
            "status_enum": ["ok", "partial", "failed"],
            "page_status_enum": ["ok", "degraded", "failed"],
            "page_required_keys": ["index", "role", "claim", "anchors", "fit", "notes_ok", "status"],
            "page_count_source_enum": ["pptx", "pdf", "none"],
            "result_schema": {
                "type": "object",
                "required": ["case_id", "pages"],
                "properties": {"page_count": {"type": "integer", "minimum": 0}},
            },
        },
    }
    if extra:
        data.update(extra)
    path = out_dir / ("%s.json" % case_id)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    return path


def _custom_rows(b, caption, rows, col_xs, row_h=16):
    """按给定列起点放置自定义文本行；None 表示缺格（模拟合并单元格/跨页续行）。"""
    if caption:
        rect = pymupdf.Rect(MARGIN, b.y, W - MARGIN, H - MARGIN)
        used = rect.height - b.page.insert_textbox(rect, caption, fontname="china-ss", fontsize=8.5)
        b.y += used + 4
    top = b.y
    for r, row in enumerate(rows):
        y = top + r * row_h + 11
        for c, cell in enumerate(row):
            if cell is None:
                continue
            b.page.insert_text((MARGIN + col_xs[c], y), str(cell), fontname="china-ss", fontsize=8)
    b.y = top + len(rows) * row_h + 12


def _image_table_png():
    """用临时 PDF 渲染一张带网格和文字的位图，作为纯图片表格（无文字层）。"""
    tmp = pymupdf.open()
    page = tmp.new_page(width=420, height=150)
    page.insert_text((8, 18), "Sample    Dose    Removal    Stability", fontname="helv", fontsize=10)
    xs = [8, 110, 190, 300, 410]
    ys = [8, 48, 88, 128]
    for y in ys:
        page.draw_line((xs[0], y), (xs[-1], y), color=(0.2, 0.2, 0.2), width=1)
    for x in xs:
        page.draw_line((x, ys[0]), (x, ys[-1]), color=(0.2, 0.2, 0.2), width=1)
    rows = [("A", "0.63 g/L", "96.4%", "3 cycles"), ("B", "0.71 g/L", "91.8%", "4 cycles")]
    for i, row in enumerate(rows):
        y = 64 + i * 40
        for x, val in zip(xs[:-1], row):
            page.insert_text((x + 6, y), val, fontname="helv", fontsize=9)
    pix = page.get_pixmap(dpi=160)
    png = pix.tobytes("png")
    tmp.close()
    return png


def paper_boundary_4x3(path):
    b = Builder(path)
    b.title("4:3 模板适配与公式位图锚点验证论文")
    b.author("示例作者（某某大学 示例学院）")
    b.heading("摘要")
    b.para(
        "本文构建一个用于验证 4:3 模板适配、公式位图锚点和逐页证据覆盖的合成案例。"
        "实验在 0.63 g/L 投加量下处理 12.450 min，去除率达到 96.4%；循环 3 次后保持 92.3%。"
        "公式以位图形式给出，用于核对公式图片锚点与裁剪资产，同时记录幻灯片画布宽高比例与内容框安全边距，确保公式位图按原始比例裁剪并保留完整编号，并记录 4:3 画布尺寸、占位符边界与公式位图编号，用于逐页核对图片比例与文本溢出。"
    )
    b.heading("1 方法")
    b.para(
        "将 4:3 幻灯片模板作为唯一版式来源，保持标题、正文、页脚和页码区域不越界。"
        "实验设置三个条件：投加量 0.5 g/L、0.63 g/L 和 0.8 g/L，每个条件平行 3 次，记录去除率与相对标准偏差，"
        "并记录每次平行实验的去除率、循环稳定性与相对标准偏差，所有小数和单位在幻灯片中逐字保留，标题、正文与页脚区域均保持在模板安全边距内，同时记录 0.63 g/L 条件下的循环次数与测量误差，供后续页面生成时核对。"
    )
    b.eq_image("k = A exp(-Ea / RT)", 1)
    b.heading("2 结果")
    b.para(
        "结果显示投加量为 0.63 g/L 时去除率最高，达到 96.4%，比 0.5 g/L 条件提高 12.8 个百分点。"
        "循环使用 3 次后去除率仍为 92.3%，说明材料具有可重复使用性，"
        "结果页同时挂载公式位图、柱状图与表格三类证据，逐页核对锚点覆盖、图片比例与文本溢出，表格单元格不越出内容框且数据与正文一致，所有数值均与论文原文逐字一致，并在页面来源与备注中保留对应锚点。"
    )
    b.fig("图1 不同投加量下的去除率", [71, 83, 96, 94], ["0.3", "0.5", "0.63", "0.8"])
    b.table(
        "表1 不同投加量下的去除率与稳定性",
        [
            ["投加量 (g/L)", "去除率 (%)", "循环 3 次后 (%)"],
            ["0.5", "83.6", "80.2"],
            ["0.63", "96.4", "92.3"],
            ["0.8", "94.1", "89.7"],
        ],
    )
    b.new_page()
    b.heading("3 结论")
    b.para(
        "4:3 模板下正文与图表均未溢出；公式位图锚点与表格锚点完整，可作为 4:3 边界回归案例，"
        "在 4:3 画布中标题、正文、页脚与页码区域均保持安全边距，公式位图按原始宽高比裁剪，表格与正文数字能够逐项回查，"
        "页面文本、公式位图与表格锚点均通过逐页核对，且不存在文本溢出或图片变形，并确认 4:3 画布中所有占位符、图表与页脚边界均在安全范围内，文本行距与图片比例保持一致且逐行可读，页面标题、正文、图表与页脚保持一致的视觉层级与留白比例。"
    )
    b.save()


def paper_english(path):
    b = Builder(path)
    b.title("English Paper Deck Boundary Verification")
    b.author("Alice Example, Bob Example (Example University)")
    b.heading("Abstract")
    b.para(
        "This synthetic English paper verifies that an English manuscript can be converted to a slide deck without Chinese filler labels. "
        "In the experiment, the removal efficiency reached 96.4% at a dose of 0.63 g/L after 12.450 min, and stayed at 92.3% after 3 cycles. "
        "The goal is to keep numeric tokens verbatim and evidence anchors traceable."
    )
    b.heading("1 Introduction")
    b.para(
        "English manuscripts often use long noun phrases and numeric ranges. The conversion pipeline must preserve all reported values, "
        "tables, figures and section order while rendering an English footer, role labels and speaker notes."
    )
    b.heading("2 Methods")
    b.para(
        "We prepared three samples with doses of 0.5 g/L, 0.63 g/L and 0.8 g/L. Each condition was measured in triplicate. "
        "The reaction time was 12.450 min and the temperature was kept at 25 degrees Celsius."
    )
    b.fig("Figure 1 Removal efficiency across three doses", [71, 83, 96, 94], ["0.3", "0.5", "0.63", "0.8"])
    b.new_page()
    b.heading("3 Results")
    b.para(
        "The highest removal efficiency was 96.4% at 0.63 g/L, which is 12.8 percentage points higher than the 83.6% value at 0.5 g/L. "
        "After 3 cycles the efficiency remained 92.3%, showing stable performance."
    )
    b.table(
        "Table 1 Removal efficiency and stability",
        [
            ["Dose (g/L)", "Removal (%)", "After 3 cycles (%)"],
            ["0.5", "83.6", "80.2"],
            ["0.63", "96.4", "92.3"],
            ["0.8", "94.1", "89.7"],
        ],
    )
    b.heading("4 Conclusion")
    b.para("The English paper boundary case preserves numeric values and produces an English-only deck body with traceable anchors.")
    b.save()


def paper_two_column(path):
    doc = pymupdf.open()
    page = doc.new_page(width=W, height=H)
    page.insert_textbox(pymupdf.Rect(MARGIN, 44, W - MARGIN, 72),
                        "双栏论文栏块排序验证论文", fontname="china-ss", fontsize=17, align=1)
    page.insert_textbox(pymupdf.Rect(MARGIN, 74, W - MARGIN, 96),
                        "示例作者（某某大学）", fontname="china-ss", fontsize=9.5, align=1)
    page.insert_text((MARGIN, 122), "摘要", fontname="china-ss", fontsize=14)
    left_lines = [
        "LEFTCOL_START 验证双栏顺序。",
        "左栏背景：膜分离受浓差极化影响。",
        "操作压力 0.35 MPa，温度 25.0 ℃。",
        "左栏说明实验设置与取样时间。",
        "每组平行取样 3 次并给出标准差。",
        "左栏报告关键指标与对照结果。",
        "通量 18.6 L/(m²·h)，截留率 96.4%。",
        "左栏讨论孔径分布与污染层厚度。",
        "污染层 42.5 μm，接触角 63.2°。",
        "左栏总结双栏阅读的一级顺序。",
        "先读左栏全部内容再读右栏。",
        "左栏压力 0.42 MPa 通量 17.4 L/(m²·h)。",
        "左栏每个样品独立测量原始读数。",
        "左栏小数与单位逐字保留。",
        "左栏通量 18.1 与 17.2 L/(m²·h)。",
        "左栏三次运行结果一致。",
        "左栏先读完整再转右栏。",
        "左栏核对 0.63 g/L 与 12.450 min。",
        "LEFTCOL_END 左栏内容结束。",
    ]
    right_lines = [
        "RIGHTCOL_START 右栏首段。",
        "右栏比较不同清洗剂恢复率。",
        "柠檬酸清洗恢复率 88.7%。",
        "次氯酸钠清洗恢复率 92.1%。",
        "右栏说明污染机理与可逆性。",
        "可逆污染 71.4%，不可逆 28.6%。",
        "右栏给出工程运行建议。",
        "每运行 12.0 h 进行一次反洗。",
        "右栏说明双栏排序的验证方法。",
        "左栏结束标记须先于右栏开始。",
        "右栏清洗 15.0 min 恢复 93.5%。",
        "右栏跨页保持先左后右顺序。",
        "右栏页脚正文无溢出。",
        "右栏记录 24.0 h 通量降 8.5%。",
        "右栏另批样品恢复 89.4%。",
        "右栏阅读顺序各页一致。",
        "右栏末尾确认无串行。",
        "RIGHTCOL_END 右栏内容结束。",
    ]
    x_left, x_right = 56, 344
    y0, dy = 146, 15.5
    for i, line in enumerate(left_lines):
        page.insert_text((x_left, y0 + i * dy), line, fontname="china-ss", fontsize=10.5)
    for i, line in enumerate(right_lines):
        page.insert_text((x_right, y0 + i * dy), line, fontname="china-ss", fontsize=10.5)
    page2 = doc.new_page(width=W, height=H)
    page2.insert_text((MARGIN, 78), "1 结果与讨论", fontname="china-ss", fontsize=14)
    left2 = [
        "第二页左栏继续验证双栏顺序。",
        "左栏记录通量随时间的变化。",
        "30 min 时通量降至 16.8 L/(m²·h)。",
        "清洗后通量恢复到 17.9 L/(m²·h)。",
        "左栏末尾标记 TWOCOL_PAGE2_LEFT_END。",
    ]
    right2 = [
        "第二页右栏给出对照实验与结论。",
        "对照组通量仅为 14.2 L/(m²·h)。",
        "右栏结果支持左栏结论且顺序稳定。",
        "右栏 TWOCOL_PAGE2_RIGHT_END。",
    ]
    for i, line in enumerate(left2):
        page2.insert_text((x_left, 110 + i * dy), line, fontname="china-ss", fontsize=10.5)
    for i, line in enumerate(right2):
        page2.insert_text((x_right, 110 + i * dy), line, fontname="china-ss", fontsize=9.5)
    doc.save(str(path))
    doc.close()

def paper_tables_unsupported(path):
    b = Builder(path)
    b.title("合并单元格、多层表头与跨页表退化验证论文")
    b.author("示例作者（某某大学 示例学院）")
    b.heading("摘要")
    b.para(
        "本文构造三类无法可靠还原为文本网格的表格，用于验证 TABLE_UNSUPPORTED 分支。"
        "三类情形分别为多层表头、缺格合并单元格和跨页续表；所有表格均不得生成伪原生表格。"
        "实验还给出 0.63 g/L 与 12.450 min 两个基准数字，用于核对正文数字保留。"
        "为保证文本量足够，本文还说明退化表识别规则：多层表头、缺格合并单元格与跨页续表均只保留表注，"
        "不生成任何原生表格或伪单元格，所有失败原因均在结构化结果和限制说明中列出，同时在摘要中说明多层表头、缺格合并与跨页续表的识别标准、人工复核流程与页面核对方法，并记录表格形状数量、题注位置、图片比例与文本溢出检查结果，确保所有退化表只保留文字说明而不出现原生表格，同时在结果中明确记录各表的失败原因、表号与人工整理建议，避免把退化表误判为可还原网格，并在结构化结果中保留每条限制说明与人工复核建议，同时逐项记录页面核对结果、表格识别原因与人工整理说明，确保结果与限制说明保持一致。"
    )
    b.heading("1 结果")
    b.para(
        "结果部分先展示退化表识别流程，再逐类给出三类无法可靠还原的表格。"
        "所有退化表只保留题注与正文说明，不生成伪造的原生表格，并在结果中标注失败原因与表号。"
        "图 1 给出识别流程，正文在后续小节依次列出三类退化结构，便于逐项核对失败码与说明文字，结果页还逐项记录每张退化表的题注、识别原因与人工整理建议，说明为何不能可靠恢复为文本网格。"
    )
    b.fig("图1 三类退化表识别流程示意", [1, 2, 3, 4], ["表1", "表2", "表3", "核对"])
    b.heading("2 多层表头与合并单元格")
    b.para("首先给出一个两层表头的表格，第一行与第二行均不含数字，按结构启发式判为多层表头。")
    _custom_rows(
        b,
        "表 1 多层表头示例",
        [
            ["指标", "指标", "性能", "性能"],
            ["条件", "处理", "去除率", "稳定性"],
            ["A", "1", "0.63", "12.450"],
            ["B", "2", "0.71", "13.100"],
        ],
        [0, 126, 252, 378],
    )
    b.para("接着给出一个存在缺格/合并单元格的表格：数据行缺少中间单元，原始单元数不一致。")
    _custom_rows(
        b,
        "表 2 合并单元格示例",
        [
            ["条件", "处理", "去除率"],
            ["A", None, "96.4"],
            ["B", "0.6", "97.1"],
        ],
        [0, 170, 340],
    )
    b.new_page()
    b.heading("3 跨页表")
    b.para("跨页表在页面底部给出表注与前两行，余下行延续到下一页顶部并出现续表标记。")
    b.y = 690
    _custom_rows(
        b,
        "表 3 跨页表格示例",
        [
            ["样品", "投加量", "去除率"],
            ["A", "0.5", "96.4"],
        ],
        [0, 170, 340],
    )
    b.new_page()
    b.page.insert_text((MARGIN, 64), "续表 3", fontname="china-ss", fontsize=10.5)
    _custom_rows(
        b,
        None,
        [
            ["样品", "投加量", "去除率"],
            ["B", "0.63", "92.3"],
            ["C", "0.8", "89.7"],
        ],
        [0, 170, 340],
    )
    b.heading("4 结论")
    b.para(
        "三类退化表均应产生 TABLE_UNSUPPORTED，且演示文稿中不出现伪造的原生表格。"
        "多层表头、缺格合并单元格与跨页续表各自带有结构化原因，正文中的 0.63 g/L 与 12.450 min 数字保持逐字可追溯，"
        "结论页只做文字总结，不把退化表转成原生表格。"
    )
    b.save()


def paper_neg_caption_cross_page(path):
    b = Builder(path)
    b.title("表注跨页负例验证论文")
    b.author("示例作者（某某大学 示例学院）")
    b.heading("摘要")
    b.para("本文正文仅给出方法与结果说明，用于验证表注位于页底且表格主体跨到下一页时的失败码，同时记录页面边界、续表标记与表格文本提取路径的核对方法。")
    b.heading("1 结果")
    b.para(
        "实验在 0.63 g/L 投加量下处理 12.450 min，去除率为 96.4%。"
        "本负例的背景说明用于验证表注跨页场景：页面底部仅出现表注与前几行，表格主体延续到下一页顶部并带续表标记。"
        "正文其余段落只描述实验条件与结果背景，不包含其他表格，便于准确判定失败码来自跨页表注。"
        "此外，正文还记录温度 25.0 ℃、平行 3 次与相对标准偏差 2.5% 等核对用数字，用于保持材料文本量达到常规论文水平，"
        "同时逐项说明页面布局、表注位置、续表标记与跨页边界的核对方法，确保该负例只触发预期的表格退化失败码而不产生其他无关提示，并记录段落文本、表注坐标与续表内容之间的对应关系，便于人工复核页面底部表格是否被完整搬移。"
    )
    b.y = 730
    rect = pymupdf.Rect(MARGIN, b.y, W - MARGIN, H - MARGIN)
    b.page.insert_textbox(rect, "表 1 表注位于页底的跨页表", fontname="china-ss", fontsize=8.5)
    b.new_page()
    b.page.insert_text((MARGIN, 70), "续表 1", fontname="china-ss", fontsize=10.5)
    _custom_rows(
        b,
        None,
        [
            ["样品", "投加量", "去除率"],
            ["A", "0.63", "96.4"],
            ["B", "0.71", "91.8"],
        ],
        [0, 170, 340],
    )
    b.heading("2 结论")
    b.para(
        "表注跨页必须标记 TABLE_UNSUPPORTED，不得把半张表当成可还原文本网格。"
        "本案例只允许出现预期的表格失败码，页面不生成原生表格，文字说明与结构化限制保持一致。"
        "结论段同时补充背景描述，说明该类输入在真实论文中常见于排版跨页场景，需要人工复核后重新整理表格，"
        "并核对幻灯片中的正文、页脚与图片比例保持正常，所有小数与单位均能从论文原文逐字回查，页面不出现伪造的原生表格或伪单元格，该案例的结果页只保留题注与说明文字，不把半张表格或续表行误转为原生表格形状，同时记录页面边界、续表内容与表注坐标的对应关系，便于人工复核跨页表格是否被完整搬移，并确认幻灯片中没有原生表格形状、文本溢出或图片变形，所有检查结果与结构化失败码保持一致，不出现静默通过的情况，同时保留页面与表注坐标的人工复核记录，所有页面生成与核对步骤均可重复执行并得到一致结果，确保跨页表注场景不会绕过失败码检查，且每项限制说明、页面内容与结构化结果保持一一对应，页面页脚与表格说明均清晰可复核。"
    )
    b.save()


def paper_neg_image_table(path):
    b = Builder(path)
    b.title("纯图片表格负例验证论文")
    b.author("示例作者（某某大学 示例学院）")
    b.heading("摘要")
    b.para(
        "本文用于验证只有位图、没有文字层的表格会被识别为 TABLE_UNSUPPORTED 而不生成伪表。"
        "摘要同时说明实验背景、测量流程与判定标准：表格若只以位图出现且题注下方没有文本网格，"
        "则保留题注并给出结构化失败原因，不根据图像外观推测单元格内容，同时记录位图所在页面、题注位置与图像宽高比例，便于人工复核纯图片表格的边界。"
    )
    b.heading("1 结果")
    b.para(
        "正文给出 0.63 g/L 与 12.450 min 两个数字，随后给出一个位图表格。"
        "该表格包含样品、投加量、去除率与循环次数四列，但画面仅以像素呈现，没有可供逐字提取的文字层；"
        "测试还会核对图片比例、页面溢出与原生表格数量，确保结果页不把位图误转为原生表格，"
        "并在结果中保留表注、结构化失败码与人工整理说明，逐页检查文本边界、页码与字体回退限制，避免位图内容被猜测成文本或单元格，同时核对图片宽高比、页面溢出与原生表格数量，确保表格区域只作为位图证据呈现而不生成伪造表格。"
    )
    rect = pymupdf.Rect(MARGIN, b.y, W - MARGIN, H - MARGIN)
    used = rect.height - b.page.insert_textbox(rect, "表 1 纯图片表格（无文字层）", fontname="china-ss", fontsize=8.5)
    b.y += used + 6
    png = _image_table_png()
    b.page.insert_image(pymupdf.Rect(MARGIN, b.y, W - MARGIN, b.y + 150), stream=png)
    b.y += 165
    b.heading("2 结论")
    b.para(
        "纯图片表格应产生 TABLE_UNSUPPORTED，并且不得生成原生表格或伪单元格。"
        "本负例的正文文本量、页数与页面边界均按常规材料设置，便于区分表格退化与其他材料不足提示；"
        "最终结果只保留与表格相关的失败码，并说明人工整理建议，"
        "同时核对页面中的 0.63 g/L 与 12.450 min 等数字保持逐字可追溯，图片按原始宽高比放置且正文区域无溢出或重叠，页面文本、页脚与图片边界均通过逐页检查，失败原因与限制说明保持一致，同时核对位图宽高比例、题注位置与页面边界，确保表格区域只作为位图证据呈现且不产生任何伪造的原生表格或伪单元格，同时保留位图来源页面、题注位置、页面宽高比例与人工复核说明，逐页核对文本边界、页脚页码与图片显示比例，确保所有失败原因、限制说明与页面内容保持一致且不出现任何伪造表格形状或静默通过情况，并保留可复核的页面、题注、图片比例与文本边界记录，便于逐项核对负例行为，页面页脚与说明文字均清晰且保持一致。"
    )
    b.save()


def paper_neg_missing_table_ref(path):
    b = Builder(path)
    b.title("正文引用不存在表号负例验证论文")
    b.author("示例作者（某某大学 示例学院）")
    b.heading("摘要")
    b.para(
        "本文只包含一个有效表格，但正文另外引用了不存在的表 9，用于验证 TABLE_REF_UNRESOLVED。"
        "如表 9 所示，假设的去除率达到 99.9%，该表号在论文中没有任何表注或表格。"
        "本段同时补充材料的实验背景与书写规范：正文引用表格时应当与文末表注逐一对应，"
        "若引用编号缺失则必须在结构化结果与限制说明中显式报告失败码，不能静默通过。"
    )
    b.heading("1 结果")
    b.para("实际有效数据见表 1：在 0.63 g/L 投加量下处理 12.450 min，去除率为 96.4%。")
    b.para(
        "结果分析部分给出实际测量的背景说明：投加量梯度为 0.5 g/L 与 0.63 g/L，"
        "每个条件平行 3 次，记录去除率并核对相对标准偏差 2.5%。"
        "除表 1 与缺失的表 9 引用外，正文不包含其他表格编号；补充说明文字用于保证材料文本量达到常规论文水平，"
        "同时避免引入额外的表格或图注，从而让失败码定位保持唯一，"
        "正文还逐项记录实验结果、页面比例与数字核对方法，确保表 9 的缺失引用被明确报告且不会静默通过，"
        "所有小数、单位与百分号均保持逐字一致，页面文本不出现溢出或截断，同时核对正文引用编号与文末表注之间的对应关系，说明缺失引用在结构化结果与限制说明中的记录方式。"
    )
    b.table(
        "表 1 有效数据表",
        [
            ["投加量 (g/L)", "时间 (min)", "去除率 (%)"],
            ["0.5", "12.450", "83.6"],
            ["0.63", "12.450", "96.4"],
        ],
    )
    b.heading("2 结论")
    b.para(
        "正文引用不存在表号时必须产生 TABLE_REF_UNRESOLVED，且不得静默标记为 ok。"
        "结论段继续说明该规则对自动演示文稿生成的意义：任何无法解析的表号引用都应进入失败列表，"
        "并在限制说明中记录具体表号，便于人工修正正文引用或补充缺失表格。"
        "本案例的页面、文字与图像比例均保持正常，用于确认失败码只来自缺失表号引用，"
        "并在结果与限制说明中同时记录缺失表号、页面覆盖与来源核对状态，便于人工快速定位需要补充的表格或修正正文引用，"
        "页面生成后逐页检查文本溢出、图片比例与 PDF 页数，确保负例只保留预期失败结构，且结果页不出现与缺失表 9 无关的伪表格、额外表注或无法解释的失败提示，所有失败码与限制说明保持一一对应。"
    )
    b.save()


def paper_long_bullet(path):
    b = Builder(path)
    b.title("超长要点拆条与小数保留验证论文")
    b.author("示例作者（某某大学 示例学院）")
    b.heading("摘要")
    b.para("本文构造包含多个小数与单位的超长要点，用于验证 BULLET_SPLIT 拆条与数字逐字保留，并在结果页与结论页记录逐页覆盖、图片比例、文本溢出与 PDF 页数，同时核对 0.63 g/L、12.450 min 与 96.4% 等关键数值在拆条后仍完整保留且与原文逐字一致。")
    b.heading("1 结果")
    long_sentence = (
        "实验表明样品A在0.63 g/L投加量下处理12.450 min后去除率达到96.4%，"
        "循环3次后保持92.3%，样品B在0.71 g/L下达到91.8%，样品C在0.8 g/L下为89.7%，"
        "相对标准偏差均低于2.5%。"
    )
    b.para(long_sentence)
    b.fig("图1 不同投加量下的去除率与循环稳定性", [71, 83, 96, 94], ["0.3", "0.5", "0.63", "0.8"])
    b.heading("2 方法")
    b.para(
        "所有实验平行 3 次，取样时间点为 5.0、12.450 和 30.0 min，去除率按标准公式计算。"
        "样品在 25.0 ℃ 恒温条件下反应，投加量梯度为 0.5、0.63、0.71 和 0.8 g/L，"
        "每个梯度独立测量 3 次并计算平均值与相对标准偏差，以保证拆条后的数值仍可回查原文，"
        "同时记录每个取样时间点的原始读数与平行次数，确保投影文本中的小数、单位与百分号均与原文逐字一致，且拆条只按分句边界进行，并在每个页面记录文本溢出、图片比例与页脚位置检查结果，避免拆条后出现文字截断或数字遗漏。"
    )
    b.heading("3 结论")
    b.para(
        "超长要点必须通过 BULLET_SPLIT 拆成多条，保留 0.63、12.450、96.4%、92.3%、91.8%、89.7% 和 2.5% 等全部小数 token。"
        "拆条只允许按分句边界进行，不得截断小数、单位或百分号，也不得使用省略号替代缺失字符，"
        "拆分后的各条共享同一原文锚点，幻灯片笔记说明拆条原因与原始句位置，页面生成后逐页核对覆盖情况与文本溢出，所有拆出的条目均保留原始小数、单位与百分号，禁止以省略号替代缺失字符或使用截断方式缩短长要点，并在拆条后逐项核对原始小数、单位与百分号全部保留，确保页面文本与来源锚点一致，同时保留原始句位置与逐页核对结果，便于后续复核，并记录拆条前后文本长度、数字保留与页面溢出检查结果，确保拆条过程可追溯且不丢失任何字符。"
    )
    b.save()


def paper_p2_regression(path):
    """P2 回归夹具：末逗号标题、长标题封面副标签间距与短材料页去重。"""
    doc = pymupdf.open()
    page = doc.new_page(width=595.2756, height=841.8898)
    page.insert_textbox(
        pymupdf.Rect(46, 50, 549, 110),
        "本研究评估了纳米载体在体外细胞模型中的递送效率与安全性，",
        fontname="china-ss",
        fontsize=18,
        align=1,
    )
    page.insert_text((63, 122), "作者：盲测团队", fontname="china-ss", fontsize=9.5)
    page.insert_text((63, 166), " 只有一段短材料，response 为 12.4 mg/L。", fontname="china-ss", fontsize=11)
    page.insert_text((63, 194), "表 1. 关键指标汇总", fontname="china-ss", fontsize=9.5)
    xs = [120, 210, 280, 390]
    ys = [200, 220, 240, 260]
    for y in ys:
        page.draw_line((xs[0], y), (xs[-1], y), color=(0.4, 0.4, 0.4), width=0.5)
    for x in xs:
        page.draw_line((x, ys[0]), (x, ys[-1]), color=(0.4, 0.4, 0.4), width=0.5)
    rows = [
        ("指标", "数值", "单位"),
        ("response", "18.7", "mg/L"),
        ("baseline", "12.4", "mg/L"),
    ]
    for ri, row in enumerate(rows):
        y = ys[ri] + 14
        for ci, val in enumerate(row):
            page.insert_text((xs[ci] + 4, y), val, fontname="china-ss", fontsize=10)
    doc.save(str(path))
    doc.close()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="selftest/_fixtures")
    args = ap.parse_args()
    root = Path(__file__).resolve().parents[1]
    out = (root / args.out).resolve()
    if out.exists():
        shutil.rmtree(out)
    (out / "papers").mkdir(parents=True)
    (out / "cases").mkdir(parents=True)

    paper_experimental(out / "papers" / "experimental.pdf")
    paper_review(out / "papers" / "review.pdf")
    paper_theory(out / "papers" / "theory.pdf")

    build_template(out / "template.pptx")
    build_template(out / "template_4x3.pptx", width=10.0, height=7.5)
    build_template(out / "template_no_body.pptx", strip_body=True)
    build_template(out / "template_missing_font.pptx", font="SourceHanSerif-NotInstalled")
    paper_boundary_4x3(out / "papers" / "boundary_4x3.pdf")
    paper_english(out / "papers" / "boundary_english.pdf")
    paper_two_column(out / "papers" / "boundary_two_column.pdf")
    paper_tables_unsupported(out / "papers" / "boundary_tables.pdf")
    paper_neg_caption_cross_page(out / "papers" / "neg_caption_cross_page.pdf")
    paper_neg_image_table(out / "papers" / "neg_image_table.pdf")
    paper_neg_missing_table_ref(out / "papers" / "neg_missing_table_ref.pdf")
    paper_long_bullet(out / "papers" / "boundary_long_bullet.pdf")
    paper_p2_regression(out / "papers" / "p2_regression.pdf")

    subprocess.run(
        [sys.executable, str(root / "selftest" / "make_long_paper.py"), "--out", str(out / "papers" / "long.pdf")],
        check=True,
    )
    subprocess.run(
        [sys.executable, str(root / "selftest" / "make_conflict_paper.py"), "--out", str(out / "papers" / "conflict.pdf")],
        check=True,
    )
    subprocess.run(
        [
            sys.executable,
            str(root / "selftest" / "make_conflict_paper.py"),
            "--out",
            str(out / "papers" / "conflict_rate.pdf"),
            "--mode",
            "rate",
        ],
        check=True,
    )

    # 加密 PDF
    doc = pymupdf.open(str(out / "papers" / "review.pdf"))
    doc.save(str(out / "papers" / "review_encrypted.pdf"), encryption=pymupdf.PDF_ENCRYPT_AES_256, user_pw="secret", owner_pw="owner")
    doc.close()

    cases = []
    cases.append(
        make_case(
            "papers/experimental.pdf",
            "template.pptx",
            "case_exp_12p",
            {"max_pages": 12, "lang": "zh", "audience": "group_meeting", "ratio": "16:9", "min_evidence_pages": 3},
            out / "cases",
        )
    )
    cases.append(
        make_case(
            "papers/review.pdf",
            "template.pptx",
            "case_review_10p",
            {"max_pages": 10, "lang": "zh", "audience": "midterm_review", "ratio": "16:9", "min_evidence_pages": 2},
            out / "cases",
        )
    )
    cases.append(
        make_case(
            "papers/theory.pdf",
            "template.pptx",
            "case_theory_14p",
            {"max_pages": 14, "lang": "zh", "audience": "defense", "ratio": "16:9", "min_evidence_pages": 2},
            out / "cases",
        )
    )
    cases.append(
        make_case(
            "papers/experimental.pdf",
            "template_no_body.pptx",
            "edge_no_body_placeholder",
            {"max_pages": 8, "lang": "zh", "audience": "group_meeting", "ratio": "16:9", "min_evidence_pages": 2},
            out / "cases",
        )
    )
    cases.append(
        make_case(
            "papers/theory.pdf",
            "template_missing_font.pptx",
            "edge_missing_font",
            {"max_pages": 8, "lang": "zh", "audience": "defense", "ratio": "16:9", "min_evidence_pages": 1},
            out / "cases",
        )
    )
    cases.append(
        make_case(
            "papers/experimental.pdf",
            "template.pptx",
            "edge_page_limit_4",
            {"max_pages": 4, "lang": "zh", "audience": "group_meeting", "ratio": "16:9", "min_evidence_pages": 1},
            out / "cases",
        )
    )
    cases.append(
        make_case(
            "papers/review_encrypted.pdf",
            "template.pptx",
            "edge_encrypted_pdf",
            {"max_pages": 8, "lang": "zh", "audience": "group_meeting", "ratio": "16:9", "min_evidence_pages": 1},
            out / "cases",
        )
    )
    cases.append(
        make_case(
            "papers/experimental.pdf",
            "template.pptx",
            "case_exp_8p",
            {"max_pages": 12, "target_pages": 8, "lang": "zh", "audience": "group_meeting", "ratio": "16:9", "min_evidence_pages": 3},
            out / "cases",
        )
    )
    cases.append(
        make_case(
            "papers/experimental.pdf",
            "template.pptx",
            "case_exp_merge",
            {"max_pages": 12, "lang": "zh", "audience": "group_meeting", "ratio": "16:9", "min_evidence_pages": 3, "merge_evidence": True},
            out / "cases",
        )
    )
    cases.append(
        make_case(
            "papers/long.pdf",
            "template.pptx",
            "case_long_12p",
            {"max_pages": 12, "lang": "zh", "audience": "group_meeting", "ratio": "16:9", "min_evidence_pages": 3},
            out / "cases",
        )
    )
    cases.append(
        make_case(
            "papers/long.pdf",
            "template.pptx",
            "case_long_8p",
            {"max_pages": 12, "target_pages": 8, "lang": "zh", "audience": "group_meeting", "ratio": "16:9", "min_evidence_pages": 3},
            out / "cases",
        )
    )
    cases.append(
        make_case(
            "papers/conflict.pdf",
            "template.pptx",
            "case_conflict",
            {"max_pages": 8, "lang": "zh", "audience": "group_meeting", "ratio": "16:9", "min_evidence_pages": 1},
            out / "cases",
        )
    )
    cases.append(
        make_case(
            "papers/conflict_rate.pdf",
            "template.pptx",
            "case_conflict_rate",
            {"max_pages": 8, "lang": "zh", "audience": "group_meeting", "ratio": "16:9", "min_evidence_pages": 1},
            out / "cases",
        )
    )
    boundary_specs = [
        ("boundary_4x3", "boundary_4x3.pdf", "template_4x3.pptx", "4:3", "zh", "group_meeting", 6),
        ("boundary_english", "boundary_english.pdf", "template.pptx", "16:9", "en", "group_meeting", 6),
        ("boundary_two_column", "boundary_two_column.pdf", "template.pptx", "16:9", "zh", "group_meeting", 6),
        ("boundary_tables_unsupported", "boundary_tables.pdf", "template.pptx", "16:9", "zh", "group_meeting", 6),
        ("boundary_long_bullet", "boundary_long_bullet.pdf", "template.pptx", "16:9", "zh", "group_meeting", 6),
        ("neg_table_caption_cross_page", "neg_caption_cross_page.pdf", "template.pptx", "16:9", "zh", "group_meeting", 6),
        ("neg_table_image_only", "neg_image_table.pdf", "template.pptx", "16:9", "zh", "group_meeting", 6),
        ("neg_table_ref_missing", "neg_missing_table_ref.pdf", "template.pptx", "16:9", "zh", "group_meeting", 6),
    ]
    for cid, paper_name, template_name, ratio, lang, audience, max_pages in boundary_specs:
        cases.append(
            make_case(
                "papers/%s" % paper_name,
                template_name,
                cid,
                {"max_pages": max_pages, "lang": lang, "audience": audience, "ratio": ratio, "min_evidence_pages": 1},
                out / "cases",
                extra={"venue": "Group Meeting"} if cid == "boundary_english" else None,
            )
        )
    cases.append(
        make_case(
            "papers/p2_regression.pdf",
            "template.pptx",
            "case_p2_regression",
            {"max_pages": 8, "target_pages": 4, "lang": "zh", "audience": "group_meeting", "ratio": "16:9", "min_evidence_pages": 1},
            out / "cases",
        )
    )
    subprocess.run(
        [
            sys.executable,
            str(root / "selftest" / "make_starting_deck.py"),
            "--out-dir",
            str(out / "starting_deck"),
            "--case-path",
            str(out / "cases" / "case_starting_deck_8p.json"),
        ],
        check=True,
    )
    cases.append(out / "cases" / "case_starting_deck_8p.json")
    print(json.dumps({"out": str(out), "cases": [p.name for p in cases]}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())