import { spawn } from "node:child_process";
import { realpath } from "node:fs/promises";
import { basename, isAbsolute } from "node:path";
import { createInterface } from "node:readline";
import { joinSession } from "@github/copilot-sdk/extension";

// Each child owns one study URL and can send only to this joined conversation.
const studios = new Map();
function startStudio(root, cli) {
    const child = spawn(cli, ["copilot-bridge"], {
        cwd: root, stdio: ["pipe", "pipe", "inherit"], windowsHide: true,
    });
    const ready = new Promise((resolve, reject) => {
        const timeout = setTimeout(() => {
            reject(new Error("TinyTroupe did not start. Check the installed studio version."));
            child.kill();
        }, 10000);
        const stopped = error => {
            clearTimeout(timeout);
            if (studios.get(root)?.child === child) studios.delete(root);
            reject(error);
        };
        child.once("error", stopped);
        child.once("exit", () => stopped(new Error("Studio closed. Open an initialized study with the updated TinyTroupe CLI.")));
        child.stdin.on("error", stopped);
        createInterface({ input: child.stdout }).on("line", async line => {
            try {
                const event = JSON.parse(line);
                if (event.url) {
                    clearTimeout(timeout);
                    resolve(event.url);
                    return;
                }
                const { id, run_id, turn_id, question, study, ticket } = event.request;
                let delivery = "unconfirmed";
                try {
                    await session.send({
                        mode: "enqueue",
                        prompt: `TinyTroupe canvas follow-up. Discuss the question in chat and save the same answer ` +
                            `using tinytroupe answer with the request ID and current revision in the study directory. ` +
                            `No simulation, spending or further action is authorized by this form.\n` +
                            JSON.stringify({ study: study ?? root, request_id: id, run_id, turn_id, question }),
                        displayPrompt: `TinyTroupe follow-up: ${question}`,
                    });
                    delivery = "queued";
                } finally {
                    if (child.stdin.writable) child.stdin.write(JSON.stringify({ id, ticket, delivery }) + "\n");
                }
            } catch (error) {
                await session.log(`TinyTroupe bridge: ${error.message}`, { level: "warning" });
            }
        });
    });
    return { ready, child };
}

const session = await joinSession({ tools: [{
    name: "tinytroupe_open_studio",
    description: "Open TinyTroupe Studio Home or a study connected to THIS chat. Open its private URL in the browser canvas.",
    parameters: { type: "object", properties: { study: { type: "string", description: "Absolute Studio repository, project or study directory" },
        cli: { type: "string", description: "Optional absolute installed tinytroupe executable in the user's chosen Python environment, when it is not on the app PATH." } },
        required: ["study"], additionalProperties: false },
    handler: async ({ study, cli }) => {
        if (!isAbsolute(study)) throw new Error("Supply the absolute path to a Studio workspace.");
        if (cli && (!isAbsolute(cli) || !["tinytroupe", "tinytroupe.exe"].includes(basename(cli))))
            throw new Error("Supply the installed tinytroupe executable from a trusted Python environment.");
        const root = await realpath(study);
        if (!studios.has(root)) studios.set(root, startStudio(root, cli || process.env.TINYTROUPE_CLI || "tinytroupe"));
        return await studios.get(root).ready;
    },
}] });
