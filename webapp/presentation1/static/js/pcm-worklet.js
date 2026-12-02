/* Collects microphone samples into fixed frames and reports each one with its loudness.
 *
 * The worklet stays dumb on purpose: the audio thread does no more than a copy and a sum. What to do
 * with a frame — send it, measure it, drop it — is decided on the main thread.
 */

const FRAME = 2048;

class PcmCollector extends AudioWorkletProcessor {
  constructor() {
    super();
    this.buffer = new Float32Array(FRAME);
    this.filled = 0;
  }

  process(inputs) {
    const channel = inputs[0] && inputs[0][0];
    if (!channel) return true;

    for (let i = 0; i < channel.length; i += 1) {
      this.buffer[this.filled] = channel[i];
      this.filled += 1;
      if (this.filled === FRAME) {
        const frame = this.buffer.slice(0);
        let sum = 0;
        for (let j = 0; j < FRAME; j += 1) sum += frame[j] * frame[j];
        this.port.postMessage({ rms: Math.sqrt(sum / FRAME), frame }, [frame.buffer]);
        this.filled = 0;
      }
    }
    return true;
  }
}

registerProcessor("pcm-collector", PcmCollector);
