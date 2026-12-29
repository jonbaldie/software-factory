import { realpath } from "node:fs/promises";
import { isAbsolute, relative, resolve, sep } from "node:path";

const READ_TOOLS = new Set(["read", "grep", "find", "ls"]);

function containsParentTraversal(pattern) {
  return pattern
    .replaceAll("\\", "/")
    .split("/")
    .some((part) => part === ".." || part.startsWith("..:"));
}

function outside(root, target) {
  const rel = relative(root, target);
  return rel === ".." || rel.startsWith(`..${sep}`) || isAbsolute(rel);
}

export async function isWorkspacePath(cwd, requestedPath) {
  try {
    const root = await realpath(cwd);
    const lexical = resolve(root, requestedPath);
    if (outside(root, lexical)) return false;
    const actual = await realpath(lexical);
    return !outside(root, actual);
  } catch {
    return false;
  }
}

export default function workspaceOnly(pi) {
  pi.on("tool_call", async (event, ctx) => {
    if (!READ_TOOLS.has(event.toolName)) return undefined;

    const requestedPath = event.input.path ?? ".";
    if (!(await isWorkspacePath(ctx.cwd, requestedPath))) {
      return { block: true, reason: `Read access is limited to the workspace; path "${requestedPath}" was blocked.` };
    }
    if (event.toolName === "find" && (isAbsolute(event.input.pattern) || containsParentTraversal(event.input.pattern))) {
      return { block: true, reason: "File searches may not traverse outside the workspace." };
    }
    if (event.toolName === "grep" && event.input.glob &&
        (isAbsolute(event.input.glob) || containsParentTraversal(event.input.glob))) {
      return { block: true, reason: "File globs may not traverse outside the workspace." };
    }
    return undefined;
  });
}
