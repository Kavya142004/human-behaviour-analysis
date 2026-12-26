// Both networks also run on the phone: the person sees the activity at once, and a fall is found without a connection.
import * as ort from "onnxruntime-web/wasm";
import wasmUrl from "onnxruntime-web/ort-wasm-simd-threaded.wasm?url";
import activityUrl from "../../../backend/app/ml/artifacts/activity.onnx?url";
import fallsUrl from "../../../backend/app/ml/artifacts/falls.onnx?url";
import fallsCard from "../../../backend/app/ml/artifacts/falls_card.json";
import { strength, unpack, VALUES } from "./motion";

ort.env.wasm.wasmPaths = { wasm: wasmUrl };
ort.env.wasm.numThreads = 1; // more threads need special headers from the server

// The same numbers as in backend/app/ml/signal.py and backend/app/ml/falls.py
const WINDOW = 64;
const STEP = 32;
export const HIT = 1.6; // g
export const BEFORE = 36;
export const AFTER = 64;
const NEAR = 25;

type Network = (motion: Float32Array, samples: number) => Promise<number[]>;
export type Networks = { activity: Network; fall: Network };

let networks: Promise<Networks> | null = null;

export function loadNetworks(): Promise<Networks> {
  const load = async (url: string): Promise<Network> => {
    const session = await ort.InferenceSession.create(url);
    return async (motion, samples) => {
      const tensor = new ort.Tensor("float32", motion, [1, samples, VALUES]);
      const answer = await session.run({ motion: tensor });
      return [...(answer[session.outputNames[0]].data as Float32Array)];
    };
  };
  networks ??= Promise.all([load(activityUrl), load(fallsUrl)])
    .then(([activity, fall]) => ({ activity, fall }))
    .catch((error) => {
      networks = null; // try again next time
      throw error;
    });
  return networks;
}

/** Is the sample number BEFORE the strongest hit within one second? "g" has 100 values. */
export function isHit(g: number[]): boolean {
  const middle = g[BEFORE];
  return (
    middle >= HIT &&
    middle > Math.max(...g.slice(BEFORE - NEAR, BEFORE)) &&
    middle >= Math.max(...g.slice(BEFORE, BEFORE + NEAR + 1))
  );
}

/** Looks at every sample when it is measured. It only remembers the last four seconds. */
export class Recognizer {
  chances: number[] = [];
  private last: number[] = [];
  private bytes: number[] = [];
  private g: number[] = [];
  private count = 0;
  private readonly networks: Networks;
  private readonly onFall: (chance: number) => void;

  constructor(networks: Networks, onFall: (chance: number) => void) {
    this.networks = networks;
    this.onFall = onFall;
  }

  async add(sample: Int8Array): Promise<void> {
    this.bytes.push(...sample);
    this.g.push(strength(sample, 0));
    if (this.g.length > BEFORE + AFTER) {
      this.g.shift();
      this.bytes.splice(0, VALUES);
    }
    this.count++;
    if (this.g.length === BEFORE + AFTER && isHit(this.g)) {
      const [chance] = await this.networks.fall(
        unpack(this.bytes),
        BEFORE + AFTER,
      );
      if (chance >= fallsCard.limit) this.onFall(chance);
    }
    if (this.count >= WINDOW && this.count % STEP === 0) {
      const now = await this.networks.activity(
        unpack(this.bytes.slice(-WINDOW * VALUES)),
        WINDOW,
      );
      // The mean with the last answer makes the result calmer
      this.chances = now.map((c, i) => (c + (this.last[i] ?? c)) / 2);
      this.last = now;
    }
  }
}
