# ChessVision Studio — 集成工作台

这是后续整合视觉识别与智能决策的独立目录，不是算法独立版的替代品。

## 当前状态
未开始集成。先完成并验收 decision_engine/，再在独立集成分支（建议 feature/studio-integration）开发本目录。

## 上游基线（已核对）
- 主分支基线：f6a1591dbfaa392e5fd98d92e07cde542326747b
- 视觉实验台分支：feature/usb-dashboard-v1
- 视觉实验台快照：99023161f1eca4f7c16db85c812cce8f3508e70d
- 已上传的新增目录：dashboard/
- 原有视觉识别适配器：vision/detector.py、vision/localization.py、vision/camera.py
- dashboard/ 是本机 Web 双摄实验台，具有相机参数、图像处理、标定与测距、采集等功能；不是完整的已训练象棋 AI。模型与数据集未提交（datasets/chess.yaml 的 names 为空）。真实识别率、真实双摄运行尚待实机验收。

## 集成原则
- 使用 PySide6 桌面工作台提供统一入口、中文导航与深浅主题。
- 视觉实验台可评估通过 QtWebEngine 内嵌其本地 Web 服务或提供适配页面，保留功能，勿贸然重写组员的 JS/Python。
- 仿真与决策通过 API 引用 decision_engine 源代码，避免复制维护第二份算法。
- 真实视觉需通过适配器接入，不得把相机像素直接作为场地坐标。现有 detector 输出 u,v,class_id,confidence，分类映射及标定可提供车体系 x,y（mm，X向前、Y向左）；全局位姿仍待解决。
- dashboard 本地服务的生命周期、端口和相机独占须实测；启动时默认不打开真实硬件，不把内部专用路由泄露到日志/仓库。
- 集成前固定并记录决策版本、视觉 commit 及依赖；两模块分别做回归。仅在集成后使用 studio-v0.1.0 等独立发布标签。正式比赛必须车载自主运行，工作台用于研发调试。

本目录当前只保留集成约定，不宣称已开发合并版本。
