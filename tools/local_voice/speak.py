"""Runs inside the local voice's own Python (see setup.sh), never inside the kit's.

Reads one JSON line at a time from standard input:
    {"text": "...", "voice": "hf_alpha", "speed": 0.95, "out": "/path/piece.wav"}
and answers each with one JSON line: {"ok": true, "seconds": 3.2} or {"ok": false, "why": "..."}.
The first line it prints says it is ready and lists the Hindi voices.

It runs on this laptop only: it opens two model files and never the network.
"""

import json
import sys
import wave


def main(folder, threads):
    out = sys.stdout
    sys.stdout = sys.stderr            # a chatty library must not break the answers

    def answer(**fields):
        out.write(json.dumps(fields) + "\n")
        out.flush()

    try:
        import numpy
        import onnxruntime
        from kokoro_onnx import Kokoro
        options = onnxruntime.SessionOptions()
        options.intra_op_num_threads = threads
        options.inter_op_num_threads = 1
        options.add_session_config_entry("session.intra_op.allow_spinning", "0")
        session = onnxruntime.InferenceSession(folder + "/models/kokoro-v1.0.onnx", options,
                                               providers=["CPUExecutionProvider"])
        model = Kokoro.from_session(session, folder + "/models/voices-v1.0.bin")
    except Exception as err:           # any failure here means the set-up is not complete
        answer(ready=False, why="%s: %s" % (type(err).__name__, err))
        return 1
    answer(ready=True, voices=sorted(name for name in model.get_voices() if name.startswith("h")))
    for line in sys.stdin:
        try:
            ask = json.loads(line)
            samples, rate = model.create(ask["text"], voice=ask["voice"], speed=float(ask["speed"]), lang="hi")
            samples = numpy.clip(samples, -1.0, 1.0)
            with wave.open(ask["out"], "wb") as sound:
                sound.setnchannels(1)
                sound.setsampwidth(2)
                sound.setframerate(rate)
                sound.writeframes((samples * 32767).astype("<i2").tobytes())
            answer(ok=True, seconds=round(len(samples) / float(rate), 3))
        except Exception as err:
            answer(ok=False, why="%s: %s" % (type(err).__name__, err))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1], int(sys.argv[2])))
