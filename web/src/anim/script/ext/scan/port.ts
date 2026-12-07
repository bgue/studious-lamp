// The seam between the scan extension and the viewer's point cloud (src/plugins/scriptExt/scan.ts sets it).
export interface ScanPort {
  /** Is a point cloud open (and loaded)? */
  hasCloud(): boolean;
}
let port: ScanPort | null = null;
export function setScanPort(p: ScanPort | null): () => void {
  port = p;
  return () => {
    if (port === p) port = null;
  };
}
export const scanPort = (): ScanPort | null => port;
