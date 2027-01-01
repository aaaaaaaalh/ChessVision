# ChessVision Decision Engine

本目录由智能决策与比赛仿真负责人独立维护。第一阶段先实现、运行和验收独立版，不依赖视觉组员的软件或已训练模型。

## 目录职责

- `decision_engine/`：新决策、规则、世界状态、感知模拟、推棋/路径规划、物理仿真、实验、回放及独立 PySide6 工作台。
- 原有 `vision/`、`control/`、`simulation/`、`dashboard/` 等保留原有所有权及接口；本目录不覆盖它们。
- `studio/`：后续集成应用，独立记录版本，不复制维护两份决策源代码。

开发分支：`feature/decision-engine`。版本采用独立 CHANGELOG 与 Git 提交，验收后可使用 `decision-v0.1.0` 等命名的标签。不得提前标记正式发布。

请阅读 [首轮开发任务](DEVELOPMENT_TASK.md)。当前仅建立目录和开发约定，不代表实现或测试通过。
