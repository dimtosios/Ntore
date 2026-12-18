import sys
from pathlib import Path
import numpy as np
from runtime import BASE, SPEAKER
def setup():
    global extractor
    import sherpa_onnx
    dest=BASE/SPEAKER
    if not dest.is_file():raise FileNotFoundError('3D-Speaker')
    config=sherpa_onnx.SpeakerEmbeddingExtractorConfig(model=str(dest),num_threads=2,provider='cpu')
    extractor=sherpa_onnx.SpeakerEmbeddingExtractor(config)
def embed(x):
    if len(x)<12800:return []
    s=extractor.create_stream()
    s.accept_waveform(16000,np.ascontiguousarray(x,dtype=np.float32))
    s.input_finished()
    if not extractor.is_ready(s):return []
    v=np.asarray(extractor.compute(s)).flatten()
    if not np.all(np.isfinite(v)) or np.linalg.norm(v)<1e-6:return []
    return (v/np.linalg.norm(v)).tolist()

def check():
    # Probe the entire native API with generated input. No microphone or files.
    t=np.arange(32000)/16000.
    x=.15*np.sin(2*np.pi*(170*t+12*t*t))+.04*np.sin(2*np.pi*550*t)
    v=embed(x.astype(np.float32))
    if not v or abs(np.linalg.norm(v)-1)>.001:
        raise RuntimeError("empty speaker embedding")
    return len(v)
