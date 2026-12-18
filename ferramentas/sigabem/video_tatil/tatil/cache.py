"""Reuse colour-independent decoding/motion when only analysis hints change."""
import json,shutil
from pathlib import Path

def reuse_preprocessing(root,directory,digest,fps,interval_ms=None):
    directory=Path(directory)
    if (directory/'frames/decoded.json').exists():return None
    for previous in sorted(Path(root).glob(digest[:16]+'-*')):
        if previous==directory:continue
        try:
            meta=json.loads((previous/'result.json').read_text(encoding='utf-8'))
            if meta['algorithm']!='shape-joints-v2.0' or meta['video']['sha256']!=digest or meta['settings']['sample_fps']!=fps:continue
            if meta['settings'].get('interval_ms')!=interval_ms:continue
            frames=previous/'frames';manifest=json.loads((frames/'decoded.json').read_text(encoding='utf-8'));files=sorted(frames.glob('frame-*.jpg'))
            if manifest['sample_fps']!=fps or len(files)!=manifest['frames']:continue
            if manifest.get('interval_ms')!=interval_ms:continue
        except (OSError,ValueError,KeyError):continue
        target=directory/'frames';target.mkdir(parents=True,exist_ok=True)
        for file in files:shutil.copy2(file,target/file.name)
        shutil.copy2(frames/'decoded.json',target/'decoded.json')
        if (previous/'motion.npz').exists() and (previous/'motion.json').exists():
            for name in ['motion.npz','motion.json']:shutil.copy2(previous/name,directory/name)
        return previous.name
    return None
