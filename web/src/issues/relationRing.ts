// Issue relations: the radius around the reference pin of an active "within N m" relation: a translucent sphere (3D distance) or a flat
// disc with a ring (distance in plan). One Group, built on `set`, emptied on `clear`; nothing runs per frame. Design section 4.

import { CircleGeometry, DoubleSide, Group, Mesh, MeshBasicMaterial, RingGeometry, SphereGeometry } from 'three';
import type { Vec3 } from '../bcf/model';

const COLOUR = 0xffc43d;

export class RelationRing {
  /** Add this to the scene. */
  readonly object = new Group();
  private key = '';

  constructor() {
    this.object.name = 'xray-relation-ring';
    this.object.visible = false;
  }

  get visible(): boolean {
    return this.object.visible;
  }

  /** Show the radius around `centre` (viewer frame, metres). `plan`: a disc lying at the pin height instead of a sphere. */
  set(centre: Vec3, radius: number, plan: boolean): void {
    const key = `${centre.join(',')}|${radius}|${plan}`;
    if (key === this.key) return;
    this.key = key;
    this.dispose();
    const mat = (opacity: number): MeshBasicMaterial => new MeshBasicMaterial({ color: COLOUR, transparent: true, opacity, depthWrite: false, side: DoubleSide });
    if (plan) {
      const disc = new Mesh(new CircleGeometry(radius, 96), mat(0.16));
      const ring = new Mesh(new RingGeometry(Math.max(radius - Math.max(0.05, radius * 0.012), 0), radius, 96), mat(0.85));
      for (const m of [disc, ring]) { m.rotation.x = -Math.PI / 2; this.object.add(m); }
    } else {
      this.object.add(new Mesh(new SphereGeometry(radius, 48, 24), mat(0.14)));
    }
    for (const m of this.object.children) m.renderOrder = 30;
    this.object.position.set(centre[0], centre[1], centre[2]);
    this.object.visible = true;
  }

  clear(): void {
    this.key = '';
    this.dispose();
    this.object.visible = false;
  }

  private dispose(): void {
    for (const c of [...this.object.children]) {
      this.object.remove(c);
      const m = c as Mesh;
      m.geometry.dispose();
      (m.material as MeshBasicMaterial).dispose();
    }
  }
}
