from pathlib import Path
import json
import torch
from ultralytics import YOLO
from ultralytics.utils import ASSETS

if not torch.cuda.is_available():
    raise RuntimeError('CUDA unavailable')
gpu = torch.cuda.get_device_name(0)
print('CUDA available:', True, gpu)
weights = Path('models/yolo26n.pt')
if not weights.exists():
    from ultralytics.utils.downloads import attempt_download_asset
    attempt_download_asset(str(weights))
if not weights.is_file():
    raise FileNotFoundError(weights)
model = YOLO(str(weights))
torch.cuda.reset_peak_memory_stats(0)
conv_devices = []


def record_conv(layer, inputs, output):
    if isinstance(layer, torch.nn.Conv2d):
        conv_devices.append(tuple(str(t.device) for t in (inputs[0], layer.weight, output)))


hook = torch.nn.modules.module.register_module_forward_hook(record_conv)
try:
    result = model.predict(source=str(ASSETS / 'bus.jpg'), device=0, save=True,
                           project=str(Path('runs').resolve()), name='smoke')[0]
finally:
    hook.remove()
torch.cuda.synchronize(0)
output = Path(result.save_dir) / 'bus.jpg'
peak = torch.cuda.max_memory_allocated(0)
report = dict(gpu=gpu, device=str(model.predictor.device), detections=len(result.boxes),
              boxes_device=str(getattr(result.boxes.data, 'device', 'cpu')),
              conv_devices=sorted(set(conv_devices)), conv_calls=len(conv_devices),
              inference_ms=result.speed['inference'],
              peak_bytes=peak, image=str(output.relative_to(Path.cwd())))
print(report)
if not conv_devices or set(conv_devices) != {('cuda:0',) * 3}:
    raise RuntimeError(f'Expected CUDA:0 convolution inputs, weights and outputs: {report}')
if not peak or not len(result.boxes) or not output.stat().st_size:
    raise RuntimeError(f'Missing GPU allocation, detections or saved image: {report}')
(output.parent / 'verification.json').write_text(json.dumps(report, indent=2))
