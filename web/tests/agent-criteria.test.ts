// The agent's query tool takes criteria as written after `select where` in a script; raw query text with single quotes passes through.
import { describe, expect, it } from 'vitest';
import { agentCriteria } from '../src/agent/host';

describe('agent query criteria', () => {
  it('reads bare words as values, like a script', () => {
    expect(agentCriteria('class = IfcBeam')).toBe("class = 'IfcBeam'");
    expect(agentCriteria('storey = "Level 2" and class IN (IfcBeam, IfcWall)')).toBe("storey = 'Level 2' AND class IN ('IfcBeam', 'IfcWall')");
  });
  it('passes raw query text with single quotes through', () => {
    expect(agentCriteria("name LIKE 'P-1%'")).toBe("name LIKE 'P-1%'");
    expect(agentCriteria("class = 'IfcBeam'")).toBe("class = 'IfcBeam'");
  });
});
