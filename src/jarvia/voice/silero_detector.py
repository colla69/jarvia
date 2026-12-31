"""Finds speech with the Silero VAD model, through `onnxruntime`."""

import numpy as np
import onnxruntime

from jarvia.voice.audio_source import SAMPLE_RATE, Sound
from jarvia.voice.model_files import fetch_model_file

MODEL_NAME = "silero-vad-6.3.onnx"
MODEL_URL = (
    "https://github.com/snakers4/silero-vad/raw/refs/tags/v6.3/src/silero_vad/data/silero_vad.onnx"
)
MODEL_SHA256 = "f6f4407b41e05e277e7f5cfd9b9ae957b1dfe763c6076a934734c0b448e09b31"

# The model hears each frame together with the end of the frame before it.
_CONTEXT_SAMPLES = 64
_STATE_SHAPE = (2, 1, 128)
_LOUDEST_SAMPLE = 32768


class SileroDetector:
    """One detector follows one stream of sound, because the model remembers what it heard."""

    def __init__(self) -> None:
        """Load the model. Raise `ModelFileError` if it is missing and cannot be fetched."""
        path = fetch_model_file(MODEL_NAME, MODEL_URL, MODEL_SHA256)
        options = onnxruntime.SessionOptions()
        # The model is tiny. More threads would only keep more processor cores awake.
        options.intra_op_num_threads = 1
        options.inter_op_num_threads = 1
        self._session = onnxruntime.InferenceSession(
            str(path), sess_options=options, providers=["CPUExecutionProvider"]
        )
        self._state = np.zeros(_STATE_SHAPE, dtype=np.float32)
        self._context = np.zeros(_CONTEXT_SAMPLES, dtype=np.float32)

    def speech_probability(self, frame: Sound) -> float:
        samples = frame.astype(np.float32) / _LOUDEST_SAMPLE
        heard = np.concatenate([self._context, samples])
        probability, self._state = self._session.run(
            None,
            {
                "input": heard[np.newaxis, :],
                "state": self._state,
                "sr": np.array(SAMPLE_RATE, dtype=np.int64),
            },
        )
        self._context = heard[-_CONTEXT_SAMPLES:]
        return float(probability[0, 0])
