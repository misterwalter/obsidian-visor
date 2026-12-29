// The commands of one reply, run one after another, in the order the model wrote them.
//
// A model often makes a file, shows it and finishes in a single reply. pi runs all the tool calls of a reply at
// once, so `show` looked for the file before it was there, and `finish` ended the round before the model could read
// that it had failed. A reply with any "sequential" tool in it is run in order, and so the shell is made one: the same
// tool, with that one setting. Loaded by harness/pi.sh.
import * as pi from "@earendil-works/pi-coding-agent";

export default function (api: any) {
  const make = (pi as any).createBashToolDefinition;
  if (typeof make !== "function") {
    console.error("visor: this pi has no createBashToolDefinition, so a reply's commands may run at the same time");
    return;
  }
  api.registerTool({ ...make(process.cwd()), executionMode: "sequential" });
}
