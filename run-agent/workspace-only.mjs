import { realpath } from "node:fs/promises";
import { dirname, isAbsolute, relative, resolve, sep } from "node:path";

const PATH_TOOLS = new Set(["read", "grep", "find", "ls", "edit", "write"]);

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

export async function isWorkspacePath(cwd, requestedPath, allowMissing = false) {
  if (/^file:\/\//i.test(requestedPath) ||
      requestedPath === "~" ||
      requestedPath.startsWith("~/") ||
      requestedPath.startsWith("~\\")) {
    return false;
  }
  try {
    const root = await realpath(cwd);
    const lexical = resolve(root, requestedPath);
    if (outside(root, lexical)) return false;
    try {
      const actual = await realpath(lexical);
      return !outside(root, actual);
    } catch {
      if (!allowMissing) return false;
      let parent = dirname(lexical);
      while (parent !== dirname(parent)) {
        try {
          return !outside(root, await realpath(parent));
        } catch {
          parent = dirname(parent);
        }
      }
      return false;
    }
  } catch {
    return false;
  }
}

export async function isProtectedWritePath(cwd, requestedPath) {
  try {
    const root = await realpath(cwd);
    const lexical = resolve(root, requestedPath);
    const candidates = [lexical];
    try {
      candidates.push(await realpath(lexical));
    } catch {
      try { candidates.push(await realpath(dirname(lexical))); } catch {}
    }
    return candidates.some((candidate) => {
      const first = relative(root, candidate).split(sep)[0];
      return first === ".git" || first === ".github";
    });
  } catch {
    return true;
  }
}

export default function workspaceOnly(pi) {
  pi.on("tool_call", async (event, ctx) => {
    if (!PATH_TOOLS.has(event.toolName)) return undefined;

    const requestedPath = event.input.path ?? ".";
    if (!(await isWorkspacePath(ctx.cwd, requestedPath, event.toolName === "write"))) {
      return { block: true, reason: `File access is limited to the workspace; path "${requestedPath}" was blocked.` };
    }
    if ((event.toolName === "edit" || event.toolName === "write") &&
        await isProtectedWritePath(ctx.cwd, requestedPath)) {
      return { block: true, reason: "The factory owns .git and .github; agent writes there are blocked." };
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
