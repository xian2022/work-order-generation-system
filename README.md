# 加工单计算系统 v0.7

自用单机系统：录入数据源 → 后端按可编辑规则计算 → 导出 Excel（A:AE）。

## 目录结构

```
jiagongdan/
├── backend/
│   ├── app/
│   │   ├── engine/        # 规则引擎：词法→解析→拓扑求值（AST 白名单，不用 eval）
│   │   ├── services/      # 计算/字典/单据/导入/导出/规则版本
│   │   ├── routers/       # FastAPI 路由
│   │   ├── main.py        # 入口
│   │   └── models.py      # ORM 模型
│   ├── data/              # 数据库、种子规则、回归基准、字段元数据、输出
│   ├── templates/         # 输出模板（已从新表剥离输入区）
│   ├── requirements.txt
│   ├── seed.py            # 从新表生成种子规则/系数/回归基准
│   ├── gen_fields.py      # 生成字段元数据
│   └── make_template.py   # 生成输出模板
└── frontend/              # Vue3 + Vite + Element Plus
```

## 启动

**最简单**：双击 `jiagongdan/start.bat`。

它会自动检查 Python / Node、按需安装依赖，然后分别打开两个窗口启动后端和前端，最后自动打开浏览器 http://127.0.0.1:5173。关掉那两个窗口即停止服务。

> Node.js 是 WorkBuddy 自带的，位于 `C:\Users\闫妮\.workbuddy\binaries\node\versions\22.23.4-6`，**没有写入系统/用户 PATH**。`start.bat` 会自动找到它并临时加入 PATH，所以双击可用。Python 在用户 PATH 中指向 `Python312`，首次双击时脚本会把依赖装到那个解释器里（和在 WorkBuddy 终端里用的 3.13 是两套，各自独立）。

首次启动会自动：建库、写入种子规则版本 v1（146 条）、从新表数据验证导入字典。

**手动启动**（如需分别控制）：

后端（终端 1）：
```bash
cd jiagongdan/backend
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

前端（终端 2）：
```bash
cd jiagongdan/frontend
npm run dev
```

## 功能

- **录入与计算**：上下布局。上方录入区展示 **108 个需要人工输入的字段**（104 个 AG:BI 输入格 + 4 个 A:AE 直填格），按 4 组折叠、一行 3~6 项；数据以**对象**形式存储 `{分组: {字段: 值}}`，不再使用单元格地址。AG1/AG3/AL3 等固定标题、标签、单位属于 Excel 模板内容，不出现在录入表单。字典字段可搜索下拉、输入新值回车即创建。
  - 4 个直填字段在「换位导线」组：纸绝缘厚度-最小(X21)、纸绝缘厚度-最大(Y21)、塑料盘-内径(X22)、塑料盘-外径(Y22)。它们不参与计算，录入后直接写入导出 Excel 对应格（原模板 W21:X21 合并、X22/Y22 硬编码值已按新模板拆开/清空）。
- **计算结果**：下方按工序分组展示 146 项结果，每项显示**业务含义 + 数值 + 单位**（如"首轴理论重量 193.97 kg"），不再显示 D3/AE12 这类单元格地址。
  - **预览 Excel**：点「预览 Excel」在弹窗内直接查看填充后的加工单（只读、保留合并单元格版式，无需下载或改动）。
  - **导出 Excel**：下载填充后的 xlsx。导出/预览均基于用户提供的「导出模板.xlsx」（仅含 A:AE），写出前清除模板残留公式（含 Y49 的 #REF!），成品纯值无公式。
- AG29/AN29/AU29 三条"特殊性"固定文本被输出公式引用，作为常量自动注入计算，不需要也不能在表单里改。
- **数据源导入**：上传历史 xlsx，只读 AG:BI 输入列，预览后覆盖当前表单（自动备份、可撤销），导入后立即按当前规则重算。
- **单据中心**：保存、查询、查看、载入录入、重算、软删除。
- **数据字典**：10 类字典，从新表数据验证导入初始值，可新增词条。字典下拉输入新值回车会调用后端真正写入字典库（并提示「已新建」），不是仅前端临时选项。
- **规则台**：按**对象维度**展示——每条规则显示「输出属性 ← 依赖属性 + 语义化计算逻辑」，单元格地址只在编辑时可见。分直接引用/条件判断/公式计算三类。点击可编辑原始公式（Excel 语法），保存即语法校验，存为新全局版本。
- **公式版本管理**：查看任意历史版本的完整规则、对比任意两版本公式差异、回滚。
- **系数版本管理**：查看各版本系数快照、对比差异、编辑当前系数并存为新版本。
- **计算引擎选型**：输入/输出按对象存储，但计算仍由后端 Python 安全表达式引擎完成（非 JS、非 eval）。对象化只作用于存储与展示层；表达式求值、服务端校验、版本快照、回归基准都保留在后端。

## 计算口径（v0.7 定稿）

- 基准：新表 147 条公式，排除 Y49（查表显示格）、AK40（无用数据）→ **146 条规则**。
- AE12/AE13 的 HLOOKUP 已固化成 BC43（高密度 0.8）；AE14 固定 BF43（代尼松 1.05）。**不做纸种类→系数自动匹配**。
- 高密度系数 0.8，其余：电缆纸 0.9、代尼松 1.05、网格带 0.85、耐热纸 0.85，全部可编辑。
- 系数共 5 个（BC43/BE43/BF43/BG43/BH43 密度系数）。早期遗留的 11 个命名系数（rect_area_factor/weight_factor/coil_offset/pi/fill_124/fill_115/div_013/div_015/threshold_1/2/3）经核实无任何规则引用，2026-12-11 已从种子与版本快照中清除；公式里的换算常量（0.8584、1.7168 等）是硬编码字面量，与这批系数无关。
- 全程不 round，保留双精度原值。
- 回归基准 146 格，绝对误差 ≤ 1e-6（已验证 146/146 通过）。

## 数据文件

- `backend/data/app.db`：SQLite 数据库
- `backend/data/seed_rules.json`：146 条种子规则
- `backend/data/regression.json`：回归测试集（新表输入 + 146 格期望值）
- `backend/data/field_meta.json`：108 个录入字段（104 输入格 + 4 直填格，含对象路径 `key`）
- `backend/templates/加工单输出模板.xlsx`：来自用户桌面「导出模板.xlsx」（仅 A:AE，258 个合并区）；旧版备份为 `.bak.xlsx`
- `backend/data/output_meta.json`：146 个结果项的业务含义、分组、单位
- `backend/data/input_cells.json`：可编辑输入格与固定格清单
- `backend/data/static_values.json`：规则引用但不可编辑的固定文本
- `backend/data/seed_coeffs.json`：系数

## 重新生成数据

改动源表后，依次运行（后端目录下）：
```bash
python analyze_workbook.py <新表路径> <输出目录>   # 在工作区根目录，解析公式
python seed.py                                      # 重新生成规则/系数/回归基准
python gen_fields.py                                # 重新生成录入字段元数据
python gen_output_meta.py                           # 重新生成结果业务含义元数据
python make_template.py                             # 重新生成输出模板
```
然后删除 `data/app.db` 重启后端，种子会重新写入。

## 技术说明

- 规则引擎用自研递归下降解析器（AST 白名单）替代 Lark：Excel 公式语法简单（仅 IF/HLOOKUP + 算术），少一个依赖、依赖提取更准。函数白名单执行，禁止 eval。
- 规则「可编辑」= 编辑公式原文，保存即校验语法，存为新全局版本。
- 输出模板用 openpyxl 从新表复制并清空输入区/公式格生成，保留全部合并区域与数字格式。

## 打包与发布（三平台）

| 平台 | 云端构建（GitHub Actions） | 本地构建 |
|---|---|---|
| Windows | 自动：`jiagongdan-windows` | `scripts\build_windows.bat` |
| Linux | 自动：`jiagongdan-linux` | `scripts/build_linux.sh` |
| macOS | 自动：`jiagongdan-macos` | `bash scripts/build_mac.sh` |

推送到 master/main 自动触发 `.github/workflows/build.yml`（三平台并行构建），
到仓库 Actions 页对应运行记录的 Artifacts 下载；也可在 Actions 页手动触发（workflow_dispatch）。

打包产物为**单文件桌面程序**：双击启动即弹出软件窗口（pywebview 内嵌页面），
无需浏览器、无黑色 cmd 窗口、无需安装 Python/Node。
首次运行会在 exe 同级生成 `data/`（数据库）、`templates/`（模板）与 `run.log`（启动日志）；
启动异常会写入 `error.log`，反馈问题时请附上这两个日志。
