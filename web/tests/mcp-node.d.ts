// What the mcp-* tests use of node's API beyond the other tests/*-node.d.ts files.
declare module 'node:child_process' {
  export interface PipedChild {
    stdin: { write(s: string): boolean; end(): void };
    stdout: { on(event: 'data', cb: (c: { toString(): string }) => void): void };
    stderr: { on(event: 'data', cb: (c: { toString(): string }) => void): void };
    on(event: 'exit', cb: (code: number | null) => void): this;
    pid: number;
    kill(): boolean;
  }
  export function spawn(cmd: string, args: string[], opts: { stdio: 'pipe'; cwd?: string }): PipedChild;
}
declare module 'node:http' {
  export interface ClientResponse {
    statusCode?: number;
    on(event: string, cb: (...a: any[]) => void): this;
    resume(): void;
  }
  export interface ClientRequest { on(event: string, cb: (...a: any[]) => void): this; end(): void }
  export function request(
    opts: { host: string; port: number; path: string; method: string; headers: Record<string, string> },
    cb: (res: ClientResponse) => void,
  ): ClientRequest;
}
