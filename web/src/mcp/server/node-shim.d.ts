// The slice of node's API used by src/mcp/server (the project has no @types/node; these merge with the declarations in tests/*-node.d.ts).
declare module 'node:crypto' {
  interface Hash {
    digest(): Uint8Array;
  }
  export function timingSafeEqual(a: Uint8Array, b: Uint8Array): boolean;
}
declare module 'node:buffer' {
  export class Buffer extends Uint8Array {
    static concat(parts: Uint8Array[]): Buffer;
    toString(encoding?: 'utf8'): string;
  }
}
declare module 'node:os' {
  export function platform(): string;
}
declare module 'node:net' {
  export interface AddressInfo { address: string; family: string; port: number }
}
declare module 'node:events' {
  export interface EventLike {
    on(event: string, cb: (...args: any[]) => void): this;
    once(event: string, cb: (...args: any[]) => void): this;
    off(event: string, cb: (...args: any[]) => void): this;
  }
}
declare module 'node:stream' {
  import type { EventLike } from 'node:events';
  export interface Readable extends EventLike {}
  export interface Writable extends EventLike {
    write(chunk: string | Uint8Array): boolean;
    end(chunk?: string | Uint8Array): void;
  }
}
declare module 'node:readline' {
  import type { Readable } from 'node:stream';
  import type { EventLike } from 'node:events';
  export interface Interface extends EventLike {}
  export function createInterface(opts: { input: Readable; crlfDelay?: number }): Interface;
}
declare module 'node:http' {
  import type { EventLike } from 'node:events';
  import type { Writable } from 'node:stream';
  import type { AddressInfo } from 'node:net';
  export interface IncomingMessage extends EventLike {
    method?: string;
    url?: string;
    headers: Record<string, string | string[] | undefined>;
    destroy(): void;
  }
  export interface ServerResponse extends Writable {
    statusCode: number;
    headersSent: boolean;
    writeHead(status: number, headers?: Record<string, string>): this;
  }
  export interface Server extends EventLike {
    listen(port: number, host: string, cb: () => void): this;
    address(): AddressInfo | string | null;
    close(cb?: () => void): this;
    closeAllConnections(): void;
  }
  export function createServer(handler: (req: IncomingMessage, res: ServerResponse) => void): Server;
}
declare module 'node:child_process' {
  export interface ChildHandle {
    on(event: string, cb: (...args: any[]) => void): this;
    unref(): void;
  }
  export function spawn(cmd: string, args: string[], opts?: { stdio?: 'ignore'; detached?: boolean }): ChildHandle;
  export function spawnSync(cmd: string, args: string[], opts: { cwd?: string; stdio?: Array<'ignore' | number>; shell?: boolean }): { status: number | null };
}
