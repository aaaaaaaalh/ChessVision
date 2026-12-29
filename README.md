# ChessVision

智能车光电象棋对抗。三个模块分别负责视觉、控制和仿真。默认只在内存里运行，不访问摄像头、串口或网络，不加载 PyTorch，不保存图片和比赛录像。

## 在 VS Code 里运行

打开仓库根目录，使用 PowerShell 和项目已有的 Python 3.10 虚拟环境。下列命令相互独立。

```powershell
# 最轻量的完整常规赛，使用理想坐标，模拟 120 秒
.\.venv\Scripts\python.exe -B main.py

# 看 15 秒双车比赛，空格暂停或继续，R 重开，Q 退出
.\.venv\Scripts\python.exe -B main.py --show --seconds 15

# 用合成图像识别结果控制机器人
.\.venv\Scripts\python.exe -B main.py --visual --seconds 5

# 重新布棋的金球赛，首个有效进球或 60 秒结束
.\.venv\Scripts\python.exe -B main.py --golden --seed 7

# 回归测试，无需训练和真实相机
.\.venv\Scripts\python.exe -B -m unittest discover -s tests -v
```

可组合 `--team red` 或 `--team white` 单车运行，默认双车。预览显示 PREVIEW，正式计时结束或金球进球显示 FINAL。常规赛平局后可另选种子运行金球赛。仿真不裁决犯规、暂停纠纷及最终质量判胜。

## 三人协作

| 分支 | 主要目录 | 已实现 |
| --- | --- | --- |
| [vision](https://github.com/aaaaaaaalh/ChessVision/tree/vision) | vision、scripts | 前后相机接口、颜色分割、YOLO 适配、平面标定、目标跟踪和训练入口 |
| [control](https://github.com/aaaaaaaalh/ChessVision/tree/control) | control | 目标选择、推棋对准、局部绕行、卡滞恢复、麦轮限速、PID 和通信编解码 |
| [simulation](https://github.com/aaaaaaaalh/ChessVision/tree/simulation) | simulation | 32 枚棋子、碰撞推动、计分、计时、可视化和合成画面 |
| [main](https://github.com/aaaaaaaalh/ChessVision/tree/main) | main.py、tests、configs | 通用入口、测试和稳定版本 |

已有本地仓库时先用 `git status` 检查并保存工作，再同步。将 vision 换成自己的分支。

```powershell
git fetch origin
git switch vision
git pull --ff-only
git merge origin/main
```

测试后推送个人分支并向 main 提交 Pull Request。由另一位成员检查，合并时保留长期分支。不要强推。接口和测试约定见[联调说明](docs/DEVELOPMENT_PLAN.md)。

## 视觉与训练

首次配置使用 Python 3.10.11，参见[环境记录](docs/ENVIRONMENT.md)。

```powershell
git clone https://github.com/aaaaaaaalh/ChessVision.git
cd ChessVision
py -3.10 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m pip check
```

- `main.py --source sample.jpg` 读取单张图片，`--source front --frames 60 --show` 读取前摄，后摄用 rear。只在显式指定前后摄时打开 UVC，编号见 configs/camera.yaml。真实输入默认只识别黑底棋子的红白阵营，分值未知时为 None。
- `--visual` 仅用于模拟。数字代替真实汉字，虚拟相机理想俯视全场。实车仅使用车载传感器，不能用场外相机决策。需要训练过的棋子权重和类别映射才能按棋种输出实际分值。
- `scripts/predict.py` 是原有 CUDA 公交车示例，可能下载官方权重并保存结果。旧的 `camera/capture.py --side front` 会保存一张照片，`opencv.image_utils.to_gray` 仍可用。
- 三人确认类别 ID 后配置独立的本地数据 YAML，含绝对路径 path、相对目录 train 和 val、类别 names，按拍摄场次拆分。先用 `python -B scripts/train.py --data local.yaml --check` 检查路径。去掉 --check 才训练，默认 1 轮、batch 2、workers 0。验证使用 `python -B scripts/validate.py --data local.yaml --weights models/best.pt`。训练和验证可能产生框架输出，默认仿真不会调用它们。

请勿提交图片、视频、权重、虚拟环境和本地标定数据。项目代码采用 MIT 许可，使用 Ultralytics 前请单独核对其许可。
