from pathlib import Path
import yaml

cfg = yaml.safe_load(Path('configs/train.yaml').read_text())
data = yaml.safe_load(Path(cfg['data']).read_text())
if not data['names'] or not data['path']:
    raise SystemExit('Pending team approval of classes and dataset root.')
raise SystemExit('validate is reserved for the dataset phase.')
