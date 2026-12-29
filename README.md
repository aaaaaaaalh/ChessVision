# ChessVision

智能车光电象棋对抗项目。三人分别负责视觉、控制和仿真，共用一个 `main.py` 入口。目标平台为 Jetson Orin NX、STM32 和前后 UVC 摄像头。

## 先跑离线示例

在仓库根目录使用 Python 3.10 即可运行，不需要 GPU、相机或底盘。已按组内指南创建虚拟环境的同学可以把 `py -3.10` 换成 `.\.venv\Scripts\python.exe`。

```powershell
py -3.10 main.py
py -3.10 main.py --team white --seed 7
py -3.10 -m unittest discover -s tests -v
```

默认生成 32 枚棋子，选取己方分值最高的目标，同分取最近。终端会显示初始轮速以及 10 秒模拟前后的距离。正常情况下，距离降至约 200 mm，平移速度归零。

当前使用理想坐标和固定朝向，直接积分车体速度。示例不打开摄像头或串口，不发送电机指令。轮速只用于检查运动学。车身几何参数为示例值，尚未模拟障碍、推棋、碰撞或计分。

## 三人分工

| 分支 | 主要目录 | 负责内容 |
| --- | --- | --- |
| [vision](https://github.com/aaaaaaaalh/ChessVision/tree/vision) | `vision/`、`scripts/` | 采集、检测、标定测距和训练 |
| [control](https://github.com/aaaaaaaalh/ChessVision/tree/control) | `control/` | 选目标、路径、麦轮和通信 |
| [simulation](https://github.com/aaaaaaaalh/ChessVision/tree/simulation) | `simulation/` | 生成场景、模拟运动、后续碰撞及计分 |
| [main](https://github.com/aaaaaaaalh/ChessVision/tree/main) | `main.py`、`tests/`、`configs/` | 三人共同维护接口和稳定版本 |

已有本地仓库的同学先用 `git status` 确认没有待保存的工作，再执行以下命令。按分工将 vision 换成自己的分支名，Git 会自动跟踪同名远程分支。

```powershell
git fetch origin
git switch vision
git pull --ff-only
```

每次开始工作前，在自己的分支执行 `git fetch origin` 和 `git merge origin/main`。测试通过后提交并推送，在 GitHub 上向 main 发起 Pull Request。由另一位成员检查，合并时选择 Create a merge commit，保留长期分支。不要强推。接口变动请同时更新测试和文档。

## 模块接口

- 控制输入为棋子列表，例如 `[{"team":"red","score":10,"x":650,"y":120}]`。team 为 red 或 white，x 向前、y 向左，单位为毫米，原点为车体中心。
- `control.planning.approach` 输出 `(vx, vy, wz)`，平移单位 m/s，逆时针角速度单位 rad/s。无目标时输出全零。
- `vision.detector.detect` 接受已加载的模型和图像，返回像素中心、类别编号和置信度。待全组确定类别表后再映射阵营和分值。
- `vision.localization.pixel_to_robot` 要求提供对应相机的标定矩阵，输入为去畸变后的棋子顶面中心。采集真实数据后需验证检测框中心与顶面中心之间的误差。

## Windows 视觉环境

```powershell
git clone https://github.com/aaaaaaaalh/ChessVision.git
cd ChessVision
py -3.10 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m pip check
.\.venv\Scripts\python.exe scripts/predict.py
```

使用 Python 3.10.11 和锁定依赖。最后一步需要 CUDA，首次运行可能下载 YOLO26n 权重，用自带公交车图片验证环境。详见[环境记录](docs/ENVIRONMENT.md)。

相机到货后核对 `configs/camera.yaml` 的设备编号。运行 `.\.venv\Scripts\python.exe -m vision.camera --side front`，后摄改为 rear。旧命令 `python camera/capture.py --side front` 和 `from opencv.image_utils import to_gray` 继续可用。

## 数据与模型

三人先确认 `datasets/chess.yaml` 类别编号，按拍摄场次切分数据。训练与验证脚本目前仅为占位入口。图片、视频、模型权重及本地环境不提交到 Git。项目代码采用 MIT 许可，使用 Ultralytics 前请单独核对其许可。参见[开发计划](docs/DEVELOPMENT_PLAN.md)。
