# ChessVision Decision Engine

本目录由智能决策与比赛仿真负责人独立维护。第一阶段先实现、运行和验收独立版，不依赖视觉组员的软件或已训练模型。

## 目录职责

- `decision_engine/`：新决策、规则、世界状态、感知模拟、推棋/路径规划、物理仿真、实验、回放及独立 PySide6 工作台。
- 原有 `vision/`、`control/`、`simulation/`、`dashboard/` 等保留原有所有权及接口；本目录不覆盖它们。
- `studio/`：后续集成应用，独立记录版本，不复制维护两份决策源代码。

开发分支：`feature/decision-engine`。版本采用独立 CHANGELOG 与 Git 提交，验收后可使用 `decision-v0.1.0` 等命名的标签。不得提前标记正式发布。

v0.1.0 已通过用户 11 项人工验收。当前 v0.1.1 等待二次验收。见 [专项报告](v011/REPORT.md)、[任务](DEVELOPMENT_TASK.md) 和 [首轮报告与接口](REPORT.md)。

在仓库根目录使用 PowerShell。已有独立环境可直接从第四行启动。

```powershell
py -3.10 -m venv decision_engine/.venv
$python = "decision_engine/.venv/Scripts/python.exe"
& $python -m pip install -r decision_engine/requirements.txt
decision_engine/.venv/Scripts/python.exe decision_engine/app.py
decision_engine/.venv/Scripts/python.exe -m unittest discover -s decision_engine -v
decision_engine/.venv/Scripts/python.exe decision_engine/qa.py
decision_engine/.venv/Scripts/python.exe decision_engine/batch.py
```

qa.py 需 Windows 桌面并更新 v011 下两张界面截图。batch.py 无需桌面，使用 8 个进程写入 v011/results.csv 和 v011/results.json。请将自己的回放另存为不同文件名。
