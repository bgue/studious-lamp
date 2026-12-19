export interface Product { globalId: string; ifcClass: string; name: string; tag: string; storey: string }
export interface TreeGenOptions { file?: string; ifcFile?: string; dropShare?: number; extra?: number; seed?: number; link?: boolean; props?: boolean }
export function readIfcProducts(text: string): Product[];
export function makeTree(products: Product[], o?: TreeGenOptions): { tree: { format: string; nodes: Array<Record<string, unknown>> } & Record<string, unknown>; kept: Product[] };
export function makeTreeFromIfc(text: string, o?: TreeGenOptions): { tree: { format: string; nodes: Array<Record<string, unknown>> } & Record<string, unknown>; kept: Product[] };
