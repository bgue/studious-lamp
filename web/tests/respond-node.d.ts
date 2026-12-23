// More of node's API for the tests of the call-backs (the project has no @types/node; merges with the other *-node.d.ts files).
declare module 'node:fs' {
  export function utimesSync(path: string, atime: Date, mtime: Date): void;
}
