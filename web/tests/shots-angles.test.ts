// Camera angles of a shot (src/shots/angles.ts): the conventions of its header, the named views against the view cube, no NaN at the poles.
import { describe, expect, it } from 'vitest';
import { regionView } from '../src/gizmo/maths';
import type { Region } from '../src/gizmo/maths';
import { NAMED_VIEWS, dolly, frameBox, fromAngles, fovToLens, lensToFov, lookAt, named, namedAngles, namedView, orbit, toAngles, withAngles } from '../src/shots/angles';
import type { Pose } from '../src/shots/angles';
import type { Vec3 } from '../src/views/model';

const close = (a: readonly number[], b: readonly number[], eps = 1e-6): void => {
  expect(a.length).toBe(b.length);
  a.forEach((x, i) => expect(x, `[${i}] of ${JSON.stringify(a)} vs ${JSON.stringify(b)}`).toBeCloseTo(b[i]!, -Math.log10(eps)));
};
const unit = (a: readonly number[]): number[] => {
  const l = Math.hypot(...a);
  return a.map((x) => x / l);
};
const cam = (position: Vec3, target: Vec3 = [0, 0, 0], up: Vec3 = [0, 1, 0]): Pose => ({ position, target, up, fov: 50, ortho: false });

describe('toAngles and fromAngles', () => {
  it('azimuth 0 looks north (-Z), 90 east (+X), 180 south, -90 west', () => {
    close(fromAngles([0, 0, 0], { azimuth: 0, elevation: 0, roll: 0, distance: 10 }, 50).position, [0, 0, 10]);
    close(fromAngles([0, 0, 0], { azimuth: 90, elevation: 0, roll: 0, distance: 10 }, 50).position, [-10, 0, 0]);
    close(fromAngles([0, 0, 0], { azimuth: 180, elevation: 0, roll: 0, distance: 10 }, 50).position, [0, 0, -10]);
    close(fromAngles([0, 0, 0], { azimuth: -90, elevation: 0, roll: 0, distance: 10 }, 50).position, [10, 0, 0]);
  });
  it('elevation is the height of the camera above the target level', () => {
    const c = fromAngles([1, 2, 3], { azimuth: 0, elevation: 30, roll: 0, distance: 10 }, 50);
    close(c.position, [1, 2 + 5, 3 + 10 * Math.cos(Math.PI / 6)]);
    close(c.up, [0, Math.cos(Math.PI / 6), -Math.sin(Math.PI / 6)]);
  });
  it('round trips every angle', () => {
    for (const az of [-179, -135, -90, -45, 0, 30, 90, 135, 180]) {
      for (const el of [-80, -30, 0, 15, 45, 89]) {
        for (const roll of [-170, -20, 0, 35, 120]) {
          const c = fromAngles([2, 1, -4], { azimuth: az, elevation: el, roll, distance: 12.5 }, 40);
          const a = toAngles(c);
          expect(a.azimuth, `${az}/${el}/${roll}`).toBeCloseTo(az === 180 ? 180 : az, 6);
          expect(a.elevation).toBeCloseTo(el, 6);
          expect(a.roll).toBeCloseTo(roll, 6);
          expect(a.distance).toBeCloseTo(12.5, 6);
        }
      }
    }
  });
  it('azimuth wraps with wrapDegrees: 270 reads -90, 360 reads 0', () => {
    expect(toAngles(fromAngles([0, 0, 0], { azimuth: 270, elevation: 10, roll: 0, distance: 5 }, 50)).azimuth).toBeCloseTo(-90, 6);
    expect(toAngles(fromAngles([0, 0, 0], { azimuth: 360, elevation: 10, roll: 0, distance: 5 }, 50)).azimuth).toBeCloseTo(0, 6);
    expect(toAngles(fromAngles([0, 0, 0], { azimuth: -190, elevation: 10, roll: 0, distance: 5 }, 50)).azimuth).toBeCloseTo(170, 6);
  });
  it('a roll turns the picture clockwise: the up vector moves to the screen left', () => {
    const c = fromAngles([0, 0, 0], { azimuth: 0, elevation: 0, roll: 90, distance: 10 }, 50);
    close(c.up, [-1, 0, 0]); // camera on +Z looking north: screen right is +X, so up now points -X
  });
  it('does not give NaN at the poles, keeps the azimuth, and reads roll 0', () => {
    for (const el of [90, -90]) {
      for (const az of [-135, 0, 45, 180]) {
        const c = fromAngles([0, 0, 0], { azimuth: az, elevation: el, roll: 0, distance: 10 }, 50);
        c.position.concat(c.up).forEach((n) => expect(Number.isFinite(n)).toBe(true));
        const a = toAngles(c);
        expect(a.elevation).toBeCloseTo(el, 6);
        expect(a.azimuth).toBeCloseTo(az, 6);
        expect(a.roll).toBeCloseTo(0, 6);
      }
    }
    expect(Object.values(toAngles(cam([0, 10, 0], [0, 0, 0], [0, 0, -1]))).every(Number.isFinite)).toBe(true);
    expect(Object.values(toAngles(cam([0, 0, 0], [0, 0, 0]))).every(Number.isFinite)).toBe(true);
  });
  it('orbiting through a pole is continuous: no jump of the screen up', () => {
    let c = fromAngles([0, 0, 0], { azimuth: 20, elevation: 80, roll: 0, distance: 10 }, 50);
    let prevUp = c.up;
    for (let i = 0; i < 8; i++) {
      c = orbit(c, 0, 5);
      expect(Math.hypot(c.up[0] - prevUp[0], c.up[1] - prevUp[1], c.up[2] - prevUp[2])).toBeLessThan(0.3);
      prevUp = c.up;
    }
    expect(toAngles(c).elevation).toBeCloseTo(90, 6);
  });
});

describe('true north', () => {
  it('adds the rotation of the model to the azimuth and back', () => {
    const c = fromAngles([0, 0, 0], { azimuth: 100, elevation: 10, roll: 0, distance: 5 }, 50, { north: 'true', trueNorth: 30 });
    expect(toAngles(c).azimuth).toBeCloseTo(70, 6); // project north
    expect(toAngles(c, { north: 'true', trueNorth: 30 }).azimuth).toBeCloseTo(100, 6);
    expect(toAngles(c, { north: 'project', trueNorth: 30 }).azimuth).toBeCloseTo(70, 6);
  });
});

describe('moves', () => {
  it('orbit changes azimuth and elevation and keeps the distance, the target and the roll', () => {
    const c = fromAngles([1, 1, 1], { azimuth: 10, elevation: 20, roll: 15, distance: 8 }, 50);
    const o = orbit(c, 30, 25);
    const a = toAngles(o);
    expect(a.azimuth).toBeCloseTo(40, 6);
    expect(a.elevation).toBeCloseTo(45, 6);
    expect(a.roll).toBeCloseTo(15, 6);
    expect(a.distance).toBeCloseTo(8, 6);
    close(o.target, [1, 1, 1]);
    expect(toAngles(orbit(c, 0, 200)).elevation).toBe(90);
    expect(toAngles(orbit(c, 0, -300)).elevation).toBe(-90);
  });
  it('dolly sets the distance or multiplies it', () => {
    const c = fromAngles([0, 0, 0], { azimuth: 30, elevation: 20, roll: 0, distance: 10 }, 50);
    expect(toAngles(dolly(c, { distance: 4 })).distance).toBeCloseTo(4, 6);
    expect(toAngles(dolly(c, { factor: 0.5 })).distance).toBeCloseTo(5, 6);
    expect(toAngles(dolly(c, { factor: 0.5 })).azimuth).toBeCloseTo(30, 6);
  });
  it('withAngles changes only the angles it is given', () => {
    const c = fromAngles([0, 0, 0], { azimuth: 30, elevation: 20, roll: 0, distance: 10 }, 50);
    const w = withAngles(c, { elevation: 60 });
    const a = toAngles(w);
    expect([a.azimuth, a.elevation, a.distance].map((n) => Math.round(n * 1e6) / 1e6)).toEqual([30, 60, 10]);
  });
  it('lookAt keeps the position and turns the target', () => {
    const c = cam([0, 0, 10], [0, 0, 0]);
    const l = lookAt(c, [10, 0, 10]);
    close(l.position, [0, 0, 10]);
    close(l.target, [10, 0, 10]);
    expect(toAngles(l).azimuth).toBeCloseTo(90, 6); // looking east
    expect(Math.hypot(...l.up)).toBeCloseTo(1, 6);
    expect(Object.values(lookAt(c, [0, -5, 10]).up).every(Number.isFinite)).toBe(true); // straight down: no NaN
  });
});

describe('the lens', () => {
  it('converts a 35 mm focal length and the vertical field of view', () => {
    expect(lensToFov(50)).toBeCloseTo(26.99, 1);
    expect(fovToLens(lensToFov(35))).toBeCloseTo(35, 9);
    expect(fovToLens(50)).toBeCloseTo(25.73, 2);
    expect(lensToFov(12)).toBeCloseTo(90, 6);
  });
});

describe('frameBox', () => {
  const box = { min: [-5, 0, -2] as Vec3, max: [5, 3, 2] as Vec3 };
  const inside = (c: Pose, aspect: number, margin = 1): boolean => {
    // project all corners with the camera and check they are inside the frustum
    const back = unit([c.position[0] - c.target[0], c.position[1] - c.target[1], c.position[2] - c.target[2]]);
    const right = unit([c.up[1] * back[2]! - c.up[2] * back[1]!, c.up[2] * back[0]! - c.up[0] * back[2]!, c.up[0] * back[1]! - c.up[1] * back[0]!]);
    const th = Math.tan((c.fov * Math.PI) / 360);
    return [box.min[0], box.max[0]].every((x) => [box.min[1], box.max[1]].every((y) => [box.min[2], box.max[2]].every((z) => {
      const rel = [x - c.position[0], y - c.position[1], z - c.position[2]];
      const depth = -(rel[0]! * back[0]! + rel[1]! * back[1]! + rel[2]! * back[2]!);
      const px = rel[0]! * right[0]! + rel[1]! * right[1]! + rel[2]! * right[2]!;
      const py = rel[0]! * c.up[0] + rel[1]! * c.up[1] + rel[2]! * c.up[2];
      return depth > 0 && Math.abs(px) <= depth * th * aspect * margin + 1e-9 && Math.abs(py) <= depth * th * margin + 1e-9;
    })));
  };
  it('fits the box and is tight without a margin', () => {
    for (const d of [{ azimuth: 0, elevation: 0 }, { azimuth: -45, elevation: 35 }, { azimuth: 90, elevation: 90 }, { azimuth: 200, elevation: -20, roll: 10 }]) {
      const c = frameBox(box, 50, 16 / 9, d, { margin: 1 });
      expect(inside(c, 16 / 9), JSON.stringify(d)).toBe(true);
      const tight = frameBox(box, 50, 16 / 9, d, { margin: 0.97 });
      expect(inside(tight, 16 / 9), `tight ${JSON.stringify(d)}`).toBe(false);
    }
  });
  it('looks at the middle of the box and a narrower picture stands further away', () => {
    const wide = frameBox(box, 50, 2, { azimuth: 0, elevation: 0 });
    const narrow = frameBox(box, 50, 0.6, { azimuth: 0, elevation: 0 });
    close(wide.target, [0, 1.5, 0]);
    expect(toAngles(narrow).distance).toBeGreaterThan(toAngles(wide).distance);
  });
  it('a box that is a point still gets a camera', () => {
    const c = frameBox({ min: [1, 1, 1], max: [1, 1, 1] }, 50, 1.5, { azimuth: 0, elevation: 0 });
    expect(toAngles(c).distance).toBeCloseTo(0.5, 6);
  });
});

describe('the named views against the view cube', () => {
  const CUBE: Record<string, Region> = {
    top: [0, 1, 0], bottom: [0, -1, 0], front: [0, 0, 1], back: [0, 0, -1], left: [-1, 0, 0], right: [1, 0, 0],
    'iso se': [1, 1, 1], 'iso sw': [-1, 1, 1], 'iso ne': [1, 1, -1], 'iso nw': [-1, 1, -1],
  };
  const box = { min: [-3, 0, -3] as Vec3, max: [3, 4, 3] as Vec3 };
  for (const [name, region] of Object.entries(CUBE)) {
    it(`${name} looks from the side of the cube region ${region.join(',')} with the cube's screen up`, () => {
      const c = named(name, box)!;
      const want = regionView(region);
      const back = unit([c.position[0] - c.target[0], c.position[1] - c.target[1], c.position[2] - c.target[2]]);
      close(back, want.direction, 1e-6);
      close(c.up, want.up, 1e-6);
    });
  }
  it('knows its names, spellings and iso as iso se', () => {
    expect(NAMED_VIEWS).toContain('iso ne');
    expect(namedView('Iso  NE')).toBe('iso ne');
    expect(namedView('isometric')).toBe('iso');
    expect(namedView('iso-sw')).toBe('iso sw');
    expect(namedView('side')).toBeNull();
    expect(namedAngles('iso')).toEqual(namedAngles('iso se'));
    expect(named('sideways', box)).toBeNull();
  });
  it('a named view keeps its direction under true north', () => {
    const c = named('front', box, 50, 1.6, { north: 'true', trueNorth: 40 })!;
    expect(toAngles(c).azimuth).toBeCloseTo(0, 6);
    expect(toAngles(c, { north: 'true', trueNorth: 40 }).azimuth).toBeCloseTo(40, 6);
  });
});
