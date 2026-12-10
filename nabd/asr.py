import json
import logging
import os
import traceback
from concurrent.futures import ThreadPoolExecutor

from vosk import KaldiRecognizer, Model, SetLogLevel  # type: ignore


class ASR:
    """
    Class handling automatic speech recognition, with Vosk.

    The models are the Nabaztag Kaldi models (asr/kaldi-nabaztag-*.tar.xz,
    constrained by the Nabaztag grammar), laid out the way Vosk expects them
    by install.sh (see asr/vosk-layout.sh).
    """

    MODELS_DIR = os.getenv("NABD_ASR_MODELS", "/opt/vosk/model")
    MODELS = {
        "fr_FR": "kaldi-nabaztag-fr-adapt-r20200203",
        "en_GB": "kaldi-nabaztag-en-adapt-r20191222",
        "en_US": "kaldi-nabaztag-en-adapt-r20191222",
    }
    DEFAULT_LOCALE = "fr_FR"
    SAMPLE_RATE = 16000

    @staticmethod
    def get_locale(locale):
        if locale in ASR.MODELS:
            return locale
        else:
            return ASR.DEFAULT_LOCALE

    def __init__(self, locale):
        self.executor = ThreadPoolExecutor(max_workers=1)
        self.model = None
        self.recognizer = None
        self._load_model(locale)

    def _load_model(self, locale):
        SetLogLevel(-1)
        locale = ASR.get_locale(locale)
        path = os.path.join(ASR.MODELS_DIR, ASR.MODELS[locale])
        self.model = Model(path)
        self.recognizer = KaldiRecognizer(self.model, ASR.SAMPLE_RATE)
        self._decoded = ""

    def decode_chunk(self, samples, finalize):
        self.executor.submit(
            lambda s=samples, f=finalize: self._decode_chunk(s, f)
        )

    def _decode_chunk(self, frames, finalize):
        try:
            if frames:
                self.recognizer.AcceptWaveform(bytes(frames))
            if finalize:
                result = json.loads(self.recognizer.FinalResult())
                self._decoded = result.get("text", "")
                # Ready for next utterance
                self.recognizer.Reset()
        except Exception:
            print(traceback.format_exc())

    async def get_decoded_string(self, sync):
        if sync:
            future = self.executor.submit(lambda: self._get_decoded_string())
            return future.result()
        else:
            return self._decoded

    def _get_decoded_string(self):
        decoded = self._decoded
        self._decoded = ""
        logging.debug(f"ASR: {decoded}")
        return decoded
